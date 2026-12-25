"""Pluggable board viewport adapters (hex_flat_odd_q, graph_p2p, track_linear, none)."""

from __future__ import annotations

import math
from typing import Any

from ..pack import CompiledPack
from ..state import ViewSnapshot
from ..topology import BaseTopology, HexOddQTopology


class BoardViewport:
    """Manages pan, zoom, screen-to-world projection, and auto-fitting bounding boxes."""

    def __init__(self, width: float, height: float) -> None:
        self.center_x = 0.0
        self.center_y = 0.0
        self.zoom = 1.0
        self.screen_width = width
        self.screen_height = height

    def world_to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        sx = self.screen_width * 0.5 + (wx - self.center_x) * self.zoom
        sy = self.screen_height * 0.5 + (wy - self.center_y) * self.zoom
        return sx, sy

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        wx = self.center_x + (sx - self.screen_width * 0.5) / self.zoom
        wy = self.center_y + (sy - self.screen_height * 0.5) / self.zoom
        return wx, wy


class HexBoardAdapter:
    """Renders flat-top odd-q hex map with terrain fills, rivers, roads, and markers."""

    def __init__(self, pack: CompiledPack) -> None:
        self.pack = pack
        self.topology = pack.topology
        self.radius = 52.0
        self.show_hex_ids = True
        self.show_rivers = True
        self.show_roads = True

    def center_pixel(self, hex_id: str) -> tuple[float, float]:
        if not isinstance(self.topology, HexOddQTopology):
            return 0.0, 0.0
        from ..topology import _parse_col_row

        try:
            col, row = _parse_col_row(str(hex_id))
        except Exception:
            return 0.0, 0.0
        w3 = self.radius * math.sqrt(3.0)
        h2 = self.radius * 1.5
        cx = col * w3 + w3 * 0.5
        cy = row * h2 + self.radius
        return cx, cy

    def pick_hex(self, wx: float, wy: float) -> str | None:
        if not isinstance(self.topology, HexOddQTopology):
            return None
        best_nid: str | None = None
        best_dist = 999.0
        for nid in self.topology.nodes:
            cx, cy = self.center_pixel(nid)
            d = math.hypot(wx - cx, wy - cy)
            if d < self.radius * 0.92 and d < best_dist:
                best_dist = d
                best_nid = nid
        return best_nid


class GraphBoardAdapter:
    """Renders point-to-point node graphs (sectors, systems, campaign nodes) with level filtering."""

    def __init__(self, pack: CompiledPack) -> None:
        self.pack = pack
        self.topology = pack.topology
        self.active_level = "surface"
        self._positions: dict[str, tuple[float, float]] = {}
        self._compute_layout()

    def _compute_layout(self) -> None:
        nodes = list(self.topology.nodes.values())
        count = len(nodes)
        if count == 0:
            return
        # Simple circular / grid spring layout derived from node IDs or attributes
        for i, nd in enumerate(nodes):
            angle = (2.0 * math.pi * i) / max(1, count)
            radius = 240.0 + (i % 3) * 60.0
            self._positions[nd.id] = (math.cos(angle) * radius, math.sin(angle) * radius)

    def node_pixel(self, nid: str) -> tuple[float, float]:
        return self._positions.get(str(nid), (0.0, 0.0))

    def pick_node(self, wx: float, wy: float) -> str | None:
        best_nid: str | None = None
        best_dist = 99.0
        for nid, (nx, ny) in self._positions.items():
            d = math.hypot(wx - nx, wy - ny)
            if d < 36.0 and d < best_dist:
                best_dist = d
                best_nid = nid
        return best_nid


def create_board_adapter(pack: CompiledPack) -> Any:
    topo = pack.topology
    if topo.kind == "hex_flat_odd_q":
        return HexBoardAdapter(pack)
    if topo.kind == "graph_p2p":
        return GraphBoardAdapter(pack)
    return HexBoardAdapter(pack)
