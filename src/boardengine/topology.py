"""Pluggable spatial Topology abstractions (hex_flat_odd_q, graph_p2p, track_linear, none)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from .types import ValidationError


@dataclass
class NodeData:
    id: str
    terrain: str = ""
    name: str = ""
    tags: set[str] = field(default_factory=set)
    attrs: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "terrain": self.terrain,
            "name": self.name,
            "tags": sorted(self.tags),
            "attrs": dict(self.attrs),
        }


class BaseTopology:
    """Generic board topology supporting nodes, undirected/directed edges, tags, and BFS."""

    kind: str = "none"

    def __init__(self, spec: dict[str, Any] | None = None) -> None:
        raw = spec or {}
        self.kind = str(raw.get("kind", self.kind))
        self.nodes: dict[str, NodeData] = {}
        self.edges: dict[tuple[str, str], dict[str, Any]] = {}
        self._adj: dict[str, list[str]] = {}
        self._load_nodes_and_edges(raw)

    def _load_nodes_and_edges(self, raw: dict[str, Any]) -> None:
        for n in raw.get("nodes", []):
            nid = str(n["id"])
            self.nodes[nid] = NodeData(
                id=nid,
                terrain=str(n.get("terrain", "")),
                name=str(n.get("name", "")),
                tags=set(n.get("tags", [])),
                attrs=dict(n.get("attrs", {})),
            )
            self._adj.setdefault(nid, [])
        for e in raw.get("edges", []):
            a = str(e["from"])
            b = str(e["to"])
            attrs = dict(e.get("attrs", {}))
            if "kind" in e:
                attrs.setdefault("kind", e["kind"])
            bidir = bool(e.get("bidirectional", True))
            self.edges[(a, b)] = attrs
            self._adj.setdefault(a, [])
            if b not in self._adj[a]:
                self._adj[a].append(b)
            if bidir:
                self.edges[(b, a)] = dict(attrs)
                self._adj.setdefault(b, [])
                if a not in self._adj[b]:
                    self._adj[b].append(a)

    def get_node(self, node_id: str) -> NodeData | None:
        return self.nodes.get(str(node_id))

    def has_node(self, node_id: str) -> bool:
        return str(node_id) in self.nodes

    def neighbors(self, node_id: str, edge_tag: str | None = None) -> list[str]:
        nids = list(self._adj.get(str(node_id), []))
        if edge_tag is None:
            return nids
        return [b for b in nids if self.edge_attr(node_id, b, edge_tag)]

    def edge_attr(self, a: str, b: str, key: str, default: Any = None) -> Any:
        attrs = self.edges.get((str(a), str(b)))
        if not attrs:
            return default
        return attrs.get(key, default)

    def distance(self, a: str, b: str) -> int:
        if a == b:
            return 0
        if a not in self.nodes or b not in self.nodes:
            return 9999
        seen = {a}
        q: deque[tuple[str, int]] = deque([(a, 0)])
        while q:
            cur, d = q.popleft()
            for nb in self.neighbors(cur):
                if nb == b:
                    return d + 1
                if nb not in seen:
                    seen.add(nb)
                    q.append((nb, d + 1))
        return 9999

    def bfs_nearest(
        self,
        start_id: str,
        predicate: Callable[[NodeData], bool],
        max_dist: int = 100,
    ) -> str | None:
        if start_id not in self.nodes:
            return None
        seen = {start_id}
        q: deque[tuple[str, int]] = deque([(start_id, 0)])
        while q:
            cur, d = q.popleft()
            node = self.nodes[cur]
            if predicate(node):
                return cur
            if d >= max_dist:
                continue
            for nb in self.neighbors(cur):
                if nb not in seen:
                    seen.add(nb)
                    q.append((nb, d + 1))
        return None


def _parse_col_row(hex_id: str) -> tuple[int, int]:
    if len(hex_id) != 4 or not hex_id.isdigit():
        raise ValidationError(f"Invalid odd-q hex ID {hex_id!r}; expected 'CCRR'")
    return int(hex_id[:2]), int(hex_id[2:])


def _format_col_row(col: int, row: int) -> str:
    return f"{col:02d}{row:02d}"


def _odd_q_to_cube(col: int, row: int) -> tuple[int, int, int]:
    x = col
    z = row - (col - (col & 1)) // 2
    y = -x - z
    return x, y, z


class HexOddQTopology(BaseTopology):
    """Generic flat-top odd-q hex grid topology (zero game-specific flags)."""

    kind = "hex_flat_odd_q"

    def __init__(self, spec: dict[str, Any]) -> None:
        self.cols = int(spec.get("cols", 0))
        self.rows = int(spec.get("rows", 0))
        super().__init__(spec)
        # Auto-derive adjacency for any adjacent hex nodes present on the board
        for hid in list(self.nodes):
            col, row = _parse_col_row(hid)
            offsets = (
                ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (0, 1))
                if (col % 2 == 1)
                else ((1, 1), (1, 0), (0, -1), (-1, 0), (-1, 1), (0, 1))
            )
            for dc, dr in offsets:
                nb = _format_col_row(col + dc, row + dr)
                if nb in self.nodes and nb not in self._adj.setdefault(hid, []):
                    self._adj[hid].append(nb)

    def distance(self, a: str, b: str) -> int:
        if a not in self.nodes or b not in self.nodes:
            return 9999
        c1, r1 = _parse_col_row(a)
        c2, r2 = _parse_col_row(b)
        x1, y1, z1 = _odd_q_to_cube(c1 - 1, r1 - 1)
        x2, y2, z2 = _odd_q_to_cube(c2 - 1, r2 - 1)
        return max(abs(x1 - x2), abs(y1 - y2), abs(z1 - z2))


class GraphTopology(BaseTopology):
    """Point-to-point node graph topology (gamebooks, campaigns, city maps)."""

    kind = "graph_p2p"


class TrackTopology(BaseTopology):
    """Linear ordered track topology (0..length-1 or explicit nodes)."""

    kind = "track_linear"

    def __init__(self, spec: dict[str, Any]) -> None:
        if "nodes" not in spec and "length" in spec:
            length = int(spec["length"])
            nodes = [{"id": str(i), "name": f"Space {i}"} for i in range(length)]
            edges = [{"from": str(i), "to": str(i + 1), "bidirectional": False} for i in range(length - 1)]
            spec = {**spec, "nodes": nodes, "edges": edges}
        super().__init__(spec)


class NullTopology(BaseTopology):
    """Empty topology for pure narrative gamebooks without a spatial board."""

    kind = "none"


def build_topology(spec: dict[str, Any] | None) -> BaseTopology:
    if not spec:
        return NullTopology()
    kind = str(spec.get("kind", "none"))
    if kind == "hex_flat_odd_q":
        return HexOddQTopology(spec)
    if kind == "graph_p2p":
        return GraphTopology(spec)
    if kind == "track_linear":
        return TrackTopology(spec)
    if kind == "none":
        return NullTopology(spec)
    raise ValidationError(f"Unsupported board topology kind: {kind!r}")
