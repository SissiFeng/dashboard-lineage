"""Parse dashboard_registry.yaml and etl_stages.yaml → nodes + edges."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from .models import Edge, LineageGraph, Node

logger = logging.getLogger(__name__)


# ── Internal helpers ──────────────────────────────────────────────────────────

def _node_id_page(page_id: str) -> str:
    return f"page:{page_id}"


def _node_id_widget(page_id: str, widget_id: str) -> str:
    return f"widget:{page_id}:{widget_id}"


def _node_id_endpoint(endpoint_str: str) -> str:
    # e.g. "GET /overview" → "endpoint:GET:/overview"
    parts = endpoint_str.strip().split(" ", 1)
    method = parts[0].upper()
    path = parts[1] if len(parts) > 1 else "/"
    return f"endpoint:{method}:{path}"


def _node_id_api_field(endpoint_str: str, field_path: str) -> str:
    ep_id = _node_id_endpoint(endpoint_str)
    return f"api_field:{ep_id}:{field_path}"


def _node_id_db_table(name: str) -> str:
    return f"db_table:{name}"


def _node_id_db_view(name: str) -> str:
    return f"db_view:{name}"


def _node_id_db_column(table_or_view: str, column: str, is_view: bool = False) -> str:
    prefix = "db_view" if is_view else "db_table"
    return f"db_column:{prefix}:{table_or_view}:{column}"


def _node_id_etl_stage(stage_id: str) -> str:
    return f"etl_stage:{stage_id}"


# ── Registry parser ────────────────────────────────────────────────────────────

def parse_dashboard_registry(registry_path: str | Path, graph: LineageGraph) -> None:
    """
    Read dashboard_registry.yaml and populate graph with:
      - page nodes
      - widget nodes
      - endpoint nodes (deduplicated across widgets)
      - api_field nodes
      - edges: page→widget, widget→endpoint, endpoint→api_field, api_field→db_table/db_view
    """
    data: dict[str, Any] = yaml.safe_load(Path(registry_path).read_text(encoding="utf-8"))
    pages: list[dict[str, Any]] = data.get("pages", [])

    for page in pages:
        page_id: str = page["id"]
        page_node = Node(
            id=_node_id_page(page_id),
            type="page",
            label=page["label"],
            metadata={
                "route": page.get("route", ""),
                "file": page.get("file", ""),
            },
        )
        graph.add_node(page_node)

        for widget in page.get("widgets", []):
            widget_id: str = widget["id"]
            endpoint_str: str = widget["endpoint"]
            response_field: str = widget["response_field"]
            maps_to: dict[str, Any] = widget.get("maps_to", {})

            # Widget node
            w_node = Node(
                id=_node_id_widget(page_id, widget_id),
                type="widget",
                label=widget["label"],
                metadata={
                    "page": page_id,
                    "component": widget.get("component", ""),
                    "endpoint": endpoint_str,
                    "response_field": response_field,
                },
            )
            graph.add_node(w_node)

            # Endpoint node (deduplicated)
            ep_node_id = _node_id_endpoint(endpoint_str)
            if not graph.has_node(ep_node_id):
                parts = endpoint_str.strip().split(" ", 1)
                ep_node = Node(
                    id=ep_node_id,
                    type="endpoint",
                    label=endpoint_str,
                    metadata={
                        "method": parts[0].upper(),
                        "path": parts[1] if len(parts) > 1 else "/",
                        "service": "battery-dashboard",
                    },
                )
                graph.add_node(ep_node)

            # API field node
            field_node_id = _node_id_api_field(endpoint_str, response_field)
            field_node = Node(
                id=field_node_id,
                type="api_field",
                label=f"{response_field}",
                metadata={
                    "endpoint": endpoint_str,
                    "field_path": response_field,
                },
            )
            graph.add_node(field_node)

            # Edges: page → widget → endpoint → api_field
            graph.add_edge(Edge(
                source=_node_id_page(page_id),
                target=_node_id_widget(page_id, widget_id),
                relation="contains",
            ))
            graph.add_edge(Edge(
                source=_node_id_widget(page_id, widget_id),
                target=ep_node_id,
                relation="calls",
            ))
            graph.add_edge(Edge(
                source=ep_node_id,
                target=field_node_id,
                relation="returns",
            ))

            # Edge: api_field → db_table / db_view
            if "db_table" in maps_to:
                table_name: str = maps_to["db_table"]
                table_node_id = _node_id_db_table(table_name)
                col_name: str | None = maps_to.get("db_column")

                target_id = table_node_id
                if col_name:
                    target_id = _node_id_db_column(table_name, col_name, is_view=False)

                graph.add_edge(Edge(
                    source=field_node_id,
                    target=target_id,
                    relation="reads_from",
                    metadata={
                        "grain": maps_to.get("grain", ""),
                        "note": maps_to.get("note", ""),
                    },
                ))

            elif "db_view" in maps_to:
                view_name: str = maps_to["db_view"]
                view_node_id = _node_id_db_view(view_name)
                col_name = maps_to.get("db_column")

                target_id = view_node_id
                if col_name:
                    target_id = _node_id_db_column(view_name, col_name, is_view=True)

                graph.add_edge(Edge(
                    source=field_node_id,
                    target=target_id,
                    relation="reads_from",
                    metadata={
                        "grain": maps_to.get("grain", ""),
                        "note": maps_to.get("note", ""),
                    },
                ))

    logger.info(
        "Parsed dashboard registry: %d pages, %d nodes total",
        len(pages),
        len(graph.nodes),
    )


# ── ETL stages parser ──────────────────────────────────────────────────────────

def parse_etl_stages(etl_stages_path: str | Path, graph: LineageGraph) -> None:
    """
    Read etl_stages.yaml and populate graph with:
      - etl_stage nodes
      - edges: etl_stage → db_table (writes_to)
    """
    data: dict[str, Any] = yaml.safe_load(Path(etl_stages_path).read_text(encoding="utf-8"))
    stages: list[dict[str, Any]] = data.get("stages", [])

    for stage in stages:
        stage_id: str = stage["id"]
        stage_node = Node(
            id=_node_id_etl_stage(stage_id),
            type="etl_stage",
            label=stage["label"],
            metadata={
                "file": stage.get("file", ""),
                "writes_to": stage.get("writes_to", []),
            },
        )
        graph.add_node(stage_node)

        for table_name in stage.get("writes_to", []):
            graph.add_edge(Edge(
                source=_node_id_etl_stage(stage_id),
                target=_node_id_db_table(table_name),
                relation="writes_to",
            ))

    logger.info("Parsed ETL stages: %d stages", len(stages))
