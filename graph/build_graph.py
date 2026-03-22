"""Assemble the full lineage graph from all ingested sources."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from ingest.fetcher import fetch_file
from ingest.models import Edge, LineageGraph, Node
from ingest.parse_dashboard_registry import (
    parse_dashboard_registry,
    parse_etl_stages,
)
from ingest.parse_routers import parse_all_routers
from ingest.parse_schema_sql import parse_full_schema

logger = logging.getLogger(__name__)


# ── ID helpers (must stay in sync with parse_dashboard_registry.py) ───────────

def _db_table_id(name: str) -> str:
    return f"db_table:{name}"


def _db_view_id(name: str) -> str:
    return f"db_view:{name}"


def _db_column_id(table_or_view: str, column: str, is_view: bool = False) -> str:
    prefix = "db_view" if is_view else "db_table"
    return f"db_column:{prefix}:{table_or_view}:{column}"


# ── Main builder ───────────────────────────────────────────────────────────────

def build(
    registry_path: str | Path,
    etl_stages_path: str | Path,
    repo_sources_path: str | Path,
) -> LineageGraph:
    """
    Build the full lineage graph.

    Steps:
      1. Parse dashboard_registry.yaml → page/widget/endpoint/api_field nodes + edges
      2. Parse etl_stages.yaml → etl_stage nodes + writes_to edges
      3. Fetch schema.sql + views.sql → db_table/db_view/db_column nodes + structural edges
      4. Fetch router files → validate endpoints (warn on unknown)
    """
    graph = LineageGraph()

    # Step 1: Dashboard registry
    logger.info("Parsing dashboard registry...")
    parse_dashboard_registry(registry_path, graph)

    # Step 2: ETL stages
    logger.info("Parsing ETL stages...")
    parse_etl_stages(etl_stages_path, graph)

    # Step 3: Database schema
    logger.info("Fetching and parsing DB schema...")
    repo_cfg: dict[str, Any] = yaml.safe_load(
        Path(repo_sources_path).read_text(encoding="utf-8")
    )
    etl_cfg = repo_cfg["battery_etl"]

    try:
        schema_sql = fetch_file(etl_cfg, etl_cfg["schema_sql"])
        views_sql = fetch_file(etl_cfg, etl_cfg["views_sql"])
        schema_result = parse_full_schema(schema_sql, views_sql)
        _add_schema_nodes(graph, schema_result)
    except Exception as exc:
        logger.warning("Could not fetch DB schema: %s — skipping", exc)

    # Step 4: Validate endpoints from router files
    logger.info("Fetching and parsing API routers for validation...")
    dashboard_cfg = repo_cfg["battery_dashboard"]
    _validate_registry_endpoints(graph, dashboard_cfg)

    logger.info(
        "Graph built: %d nodes, %d edges",
        len(graph.nodes),
        len(graph.edges),
    )
    return graph


def _add_schema_nodes(graph: LineageGraph, schema_result: object) -> None:
    """Add db_table, db_view, db_column nodes and structural edges."""
    from ingest.parse_schema_sql import SchemaResult

    assert isinstance(schema_result, SchemaResult)

    for table in schema_result.tables:
        table_id = _db_table_id(table.name)
        graph.add_node(Node(
            id=table_id,
            type="db_table",
            label=table.name,
            metadata={"column_count": len(table.columns)},
        ))
        for col in table.columns:
            col_id = _db_column_id(table.name, col.name, is_view=False)
            graph.add_node(Node(
                id=col_id,
                type="db_column",
                label=f"{table.name}.{col.name}",
                metadata={
                    "table": table.name,
                    "data_type": col.data_type,
                    "nullable": col.nullable,
                },
            ))
            graph.add_edge(Edge(
                source=table_id,
                target=col_id,
                relation="has_column",
            ))

    for view in schema_result.views:
        view_id = _db_view_id(view.name)
        graph.add_node(Node(
            id=view_id,
            type="db_view",
            label=view.name,
            metadata={
                "is_materialized": view.is_materialized,
                "source_tables": view.source_tables,
            },
        ))
        # derived_from edges to source tables
        for src_table in view.source_tables:
            src_id = _db_table_id(src_table)
            if graph.has_node(src_id):
                graph.add_edge(Edge(
                    source=view_id,
                    target=src_id,
                    relation="derived_from",
                ))


def _validate_registry_endpoints(
    graph: LineageGraph, dashboard_cfg: dict[str, str]
) -> None:
    """
    Fetch FastAPI router files and warn about endpoints in the registry
    that don't exist in the codebase (possible drift).
    """
    _ROUTER_FILES = [
        "overview.py", "runs.py", "analysis.py", "kpi.py",
        "alerts.py", "campaigns.py", "live.py", "embeddings.py",
        "search.py", "chat.py", "admin.py",
    ]
    routers_dir: str = dashboard_cfg.get("routers_dir", "app/backend/routers")
    router_sources: dict[str, str] = {}

    for fname in _ROUTER_FILES:
        path = f"{routers_dir}/{fname}"
        try:
            source = fetch_file(dashboard_cfg, path)
            router_sources[fname] = source
        except Exception as exc:
            logger.debug("Could not fetch router %s: %s", fname, exc)

    if not router_sources:
        logger.warning("No router files fetched; skipping endpoint validation")
        return

    parsed = parse_all_routers(router_sources)
    discovered = parsed.endpoint_set()

    # Collect endpoints declared in the registry
    registry_endpoints: set[str] = {
        node.label
        for node in graph.nodes
        if node.type == "endpoint"
    }

    for ep in registry_endpoints:
        # Normalize: strip path params to check method+prefix
        method, *rest = ep.split(" ")
        path = rest[0] if rest else ""
        base_path = path.split("/{")[0]  # strip /{session_id}/... suffix

        found = any(
            d.startswith(f"{method} {base_path}")
            for d in discovered
        )
        if not found:
            logger.warning("Registry endpoint not found in routers: %s", ep)

    logger.info(
        "Endpoint validation: %d registry endpoints, %d discovered in routers",
        len(registry_endpoints),
        len(discovered),
    )
