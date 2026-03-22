"""Shared data models for the lineage graph."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

NodeType = Literal[
    "page",
    "widget",
    "endpoint",
    "api_field",
    "db_table",
    "db_view",
    "db_column",
    "etl_stage",
]

EdgeRelation = Literal[
    "contains",       # page → widget
    "calls",          # widget → endpoint
    "returns",        # endpoint → api_field
    "reads_from",     # api_field → db_table | db_view | db_column
    "writes_to",      # etl_stage → db_table
    "derived_from",   # db_view → db_table
    "has_column",     # db_table | db_view → db_column
]


@dataclass
class Node:
    id: str
    type: NodeType
    label: str
    metadata: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {"id": self.id, "type": self.type, "label": self.label, "metadata": self.metadata}


@dataclass
class Edge:
    source: str
    target: str
    relation: EdgeRelation
    metadata: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "target": self.target,
            "relation": self.relation,
            "metadata": self.metadata,
        }


@dataclass
class LineageGraph:
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    _node_ids: set[str] = field(default_factory=set, repr=False)
    _edge_keys: set[tuple[str, str, str]] = field(default_factory=set, repr=False)

    def add_node(self, node: Node) -> None:
        if node.id not in self._node_ids:
            self.nodes.append(node)
            self._node_ids.add(node.id)

    def add_edge(self, edge: Edge) -> None:
        key = (edge.source, edge.target, edge.relation)
        if key not in self._edge_keys:
            self.edges.append(edge)
            self._edge_keys.add(key)

    def has_node(self, node_id: str) -> bool:
        return node_id in self._node_ids

    def to_dict(self) -> dict[str, object]:
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "stats": {
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
                "node_types": self._type_counts(),
            },
        }

    def _type_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for node in self.nodes:
            counts[node.type] = counts.get(node.type, 0) + 1
        return counts

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)
