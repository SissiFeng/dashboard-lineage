"""Rule engine: analyse the lineage graph and emit recommendations."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal

from ingest.models import LineageGraph

logger = logging.getLogger(__name__)

Severity = Literal["warning", "info", "error"]


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    message: str
    affected_nodes: list[str] = field(default_factory=list)
    suggestion: str = ""


@dataclass
class RuleReport:
    findings: list[Finding] = field(default_factory=list)

    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]

    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    def infos(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "info"]

    def to_dict(self) -> dict[str, object]:
        return {
            "total": len(self.findings),
            "error_count": len(self.errors()),
            "warning_count": len(self.warnings()),
            "info_count": len(self.infos()),
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "severity": f.severity,
                    "message": f.message,
                    "affected_nodes": f.affected_nodes,
                    "suggestion": f.suggestion,
                }
                for f in self.findings
            ],
        }


# ── Rule implementations ────────────────────────────────────────────────────────

def _rule_heavily_reused_table(graph: LineageGraph, threshold: int = 3) -> list[Finding]:
    """Tables read by 3+ widgets should be materialized (if not already a materialized view)."""
    table_widget_map: dict[str, set[str]] = {}

    for edge in graph.edges:
        if edge.relation == "reads_from":
            target = edge.target
            # Walk back to find the widget
            api_field_id = edge.source
            # Find widget(s) that return this api_field
            for e2 in graph.edges:
                if e2.relation == "returns" and e2.target == api_field_id:
                    # e2.source is the endpoint; find widgets calling it
                    ep_id = e2.source
                    for e3 in graph.edges:
                        if e3.relation == "calls" and e3.target == ep_id:
                            widget_id = e3.source
                            table_widget_map.setdefault(target, set()).add(widget_id)

    findings = []
    for table_id, widgets in table_widget_map.items():
        if len(widgets) >= threshold:
            node = next((n for n in graph.nodes if n.id == table_id), None)
            label = node.label if node else table_id
            node_type = node.type if node else "unknown"
            if node_type == "db_table":
                findings.append(Finding(
                    rule_id="R001_heavily_reused_table",
                    severity="warning",
                    message=f"Table '{label}' is read by {len(widgets)} widgets",
                    affected_nodes=[table_id] + list(widgets),
                    suggestion=(
                        f"Consider creating or using a materialized view over '{label}' "
                        "to reduce repeated query load."
                    ),
                ))
    return findings


def _rule_unmapped_widgets(graph: LineageGraph) -> list[Finding]:
    """Widgets that call an endpoint but have no reads_from edge (mapping gap)."""
    # Find api_field nodes with no outgoing reads_from edge
    fields_with_reads: set[str] = {
        e.source for e in graph.edges if e.relation == "reads_from"
    }
    all_api_fields: set[str] = {n.id for n in graph.nodes if n.type == "api_field"}
    unmapped_fields = all_api_fields - fields_with_reads

    # Find parent widgets for unmapped fields
    field_to_widget: dict[str, str] = {}
    for e in graph.edges:
        if e.relation == "returns" and e.target in unmapped_fields:
            ep_id = e.source
            for e2 in graph.edges:
                if e2.relation == "calls" and e2.target == ep_id:
                    field_to_widget[e.target] = e2.source

    findings = []
    for field_id, widget_id in field_to_widget.items():
        node = next((n for n in graph.nodes if n.id == field_id), None)
        label = node.label if node else field_id
        findings.append(Finding(
            rule_id="R002_unmapped_api_field",
            severity="warning",
            message=f"API field '{label}' has no DB mapping",
            affected_nodes=[field_id, widget_id],
            suggestion="Add a maps_to entry in dashboard_registry.yaml for this widget.",
        ))
    return findings


def _rule_deep_upstream_chain(graph: LineageGraph, max_depth: int = 4) -> list[Finding]:
    """
    Endpoints where the DB path is deeper than max_depth hops
    (view → table → table → ...) — suggests complex runtime query.
    """
    import networkx as nx

    # Build a directed graph for reachability
    G = nx.DiGraph()
    for node in graph.nodes:
        G.add_node(node.id, type=node.type)
    for edge in graph.edges:
        G.add_edge(edge.source, edge.target, relation=edge.relation)

    findings = []
    for node in graph.nodes:
        if node.type != "endpoint":
            continue
        # Find all db_table nodes reachable from this endpoint
        try:
            lengths = nx.single_source_shortest_path_length(G, node.id)
        except nx.NetworkXError:
            continue

        deep_tables = [
            nid for nid, dist in lengths.items()
            if dist > max_depth and nid.startswith("db_table:")
        ]
        if deep_tables:
            findings.append(Finding(
                rule_id="R003_deep_upstream_chain",
                severity="info",
                message=(
                    f"Endpoint '{node.label}' has {len(deep_tables)} table(s) "
                    f"more than {max_depth} hops away"
                ),
                affected_nodes=[node.id] + deep_tables[:5],
                suggestion=(
                    "Consider pre-aggregating into a materialized view "
                    "to flatten the query chain."
                ),
            ))
    return findings


def _rule_missing_grain(graph: LineageGraph) -> list[Finding]:
    """Widgets where maps_to.grain is not set."""
    findings = []
    for edge in graph.edges:
        if edge.relation == "reads_from":
            grain = str(edge.metadata.get("grain", ""))
            if not grain:
                # Find the widget
                field_id = edge.source
                for e2 in graph.edges:
                    if e2.relation == "returns" and e2.target == field_id:
                        ep_id = e2.source
                        for e3 in graph.edges:
                            if e3.relation == "calls" and e3.target == ep_id:
                                widget_id = e3.source
                                findings.append(Finding(
                                    rule_id="R004_missing_grain",
                                    severity="info",
                                    message=f"Widget '{widget_id}' has no grain declared",
                                    affected_nodes=[widget_id, field_id],
                                    suggestion="Add grain: (session|experiment|cycle|...) in dashboard_registry.yaml",
                                ))
                                break
    return findings


def _rule_etl_stage_covers_all_tables(graph: LineageGraph) -> list[Finding]:
    """DB tables that have no etl_stage writing to them (orphaned tables)."""
    tables_written: set[str] = {
        e.target for e in graph.edges if e.relation == "writes_to"
    }
    all_tables: set[str] = {n.id for n in graph.nodes if n.type == "db_table"}
    orphaned = all_tables - tables_written

    findings = []
    for table_id in orphaned:
        node = next((n for n in graph.nodes if n.id == table_id), None)
        label = node.label if node else table_id
        # Only warn if this table is also read by the dashboard
        is_read = any(
            e.target == table_id or e.target.startswith(f"db_column:db_table:{label}:")
            for e in graph.edges
            if e.relation == "reads_from"
        )
        if is_read:
            findings.append(Finding(
                rule_id="R005_no_etl_for_table",
                severity="info",
                message=f"Table '{label}' is read by the dashboard but no ETL stage writes to it",
                affected_nodes=[table_id],
                suggestion="Check etl_stages.yaml — this table may be written via a migration or trigger.",
            ))
    return findings


# ── Public API ─────────────────────────────────────────────────────────────────

def run_all_rules(graph: LineageGraph) -> RuleReport:
    """Run all rules and return a combined report."""
    report = RuleReport()

    for rule_fn in [
        _rule_heavily_reused_table,
        _rule_unmapped_widgets,
        _rule_deep_upstream_chain,
        _rule_missing_grain,
        _rule_etl_stage_covers_all_tables,
    ]:
        try:
            findings = rule_fn(graph)
            report.findings.extend(findings)
            logger.debug("%s: %d findings", rule_fn.__name__, len(findings))
        except Exception as exc:
            logger.warning("Rule %s failed: %s", rule_fn.__name__, exc)

    logger.info(
        "Rules complete: %d findings (%d errors, %d warnings, %d info)",
        len(report.findings),
        len(report.errors()),
        len(report.warnings()),
        len(report.infos()),
    )
    return report
