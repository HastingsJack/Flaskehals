"""The nodes and relationships around one developer."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class GraphNode:
    id: str
    labels: tuple[str, ...]
    properties: Mapping[str, str | int | float | bool]


@dataclass(frozen=True)
class GraphEdge:
    id: str
    type: str
    source: str  # node id; the arrow points source -> target
    target: str


@dataclass(frozen=True)
class DeveloperGraph:
    developer_id: str
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]

    def relationship_counts(self) -> dict[str, int]:
        """Connected nodes per relationship type, direct neighbours only."""
        direct = Counter(
            edge.type
            for edge in self.edges
            if self.developer_id in (edge.source, edge.target)
        )
        return dict(sorted(direct.items()))
