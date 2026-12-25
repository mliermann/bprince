"""Flat-top 20x23 hex grid math and edge topology (rivers, roads, bridges).

Verified mathematically against BarbarianPrince_Rules.pdf r205d (p.5):
Starting in 1017 and crossing east into 1118 leaves 1016, 1117, 1118 adjacent across the river.
This corresponds to 0-indexed odd-q offset (1-indexed even columns shifted down by +0.5 hex).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

HexId = str

# Clockwise direction vectors matching rulebook: 1-N, 2-NE, 3-SE, 4-S, 5-SW, 6-NW
DIR_LABELS = ("N", "NE", "SE", "S", "SW", "NW")
_EVEN_Q_DIRS = ((0, -1), (1, -1), (1, 0), (0, 1), (-1, 0), (-1, -1))  # q % 2 == 0 (odd 1-indexed col)
_ODD_Q_DIRS = ((0, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0))     # q % 2 == 1 (even 1-indexed col)


def parse_hex_id(hex_id: HexId) -> tuple[int, int]:
    """Return 0-indexed (q, row) from canonical 'CCRR' hex ID."""
    return int(hex_id[:2]) - 1, int(hex_id[2:]) - 1


def format_hex_id(q: int, row: int) -> HexId:
    return f"{q + 1:02d}{row + 1:02d}"


def offset_to_axial(q: int, row: int) -> tuple[int, int]:
    """Convert 0-indexed odd-q offset to axial (q, r)."""
    r = row - (q - (q & 1)) // 2
    return q, r


def hex_distance(a: HexId, b: HexId) -> int:
    aq, ar = offset_to_axial(*parse_hex_id(a))
    bq, br = offset_to_axial(*parse_hex_id(b))
    dq = aq - bq
    dr = ar - br
    ds = (-aq - ar) - (-bq - br)
    return (abs(dq) + abs(dr) + abs(ds)) // 2


def hex_center_pixel(hex_id: HexId, radius: float) -> tuple[float, float]:
    """Return flat-top world pixel center (y-up, top row has largest y)."""
    q, row = parse_hex_id(hex_id)
    h = math.sqrt(3.0) * radius
    x = q * 1.5 * radius
    y_down = row * h + (h * 0.5 if (q & 1) else 0.0)
    return x, -y_down


def pixel_to_hex(px: float, py: float, radius: float, width: int = 20, height: int = 23) -> HexId | None:
    """Invert flat-top world pixel coordinates (y-up) to closest valid HexId."""
    # Convert y-up back to y-down space
    y_down = -py
    qf = (2.0 / 3.0) * px / radius
    rf = ((-1.0 / 3.0) * px + (math.sqrt(3.0) / 3.0) * y_down) / radius
    sf = -qf - rf

    rq, rr, rs = round(qf), round(rf), round(sf)
    qd, rd, sd = abs(rq - qf), abs(rr - rf), abs(rs - sf)
    if qd > rd and qd > sd:
        rq = -rr - rs
    elif rd > sd:
        rr = -rq - rs

    row = rr + (rq - (rq & 1)) // 2
    if 0 <= rq < width and 0 <= row < height:
        return format_hex_id(rq, row)
    return None


@dataclass(frozen=True)
class HexInfo:
    id: HexId
    col: int
    row: int
    terrain: str
    structures: tuple[str, ...] = ()
    name: str | None = None
    lord: str | None = None
    has_oasis: bool = False
    is_north_of_tragoth: bool = False
    is_partial: bool = False
    region: str | None = None

    @property
    def is_town(self) -> bool:
        return "town" in self.structures

    @property
    def is_castle(self) -> bool:
        return "castle" in self.structures

    @property
    def is_temple(self) -> bool:
        return "temple" in self.structures

    @property
    def is_ruins(self) -> bool:
        return "ruins" in self.structures

    @property
    def is_settlement(self) -> bool:
        return self.is_town or self.is_castle or self.is_temple

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "col": self.col,
            "row": self.row,
            "terrain": self.terrain,
            "structures": list(self.structures),
            "name": self.name,
            "lord": self.lord,
            "has_oasis": self.has_oasis,
            "is_north_of_tragoth": self.is_north_of_tragoth,
            "is_partial": self.is_partial,
            "region": self.region,
        }


@dataclass(frozen=True)
class RiverEdge:
    a: HexId
    b: HexId
    name: str
    has_bridge: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"a": self.a, "b": self.b, "type": "river", "name": self.name, "has_bridge": self.has_bridge}


def _edge_key(a: HexId, b: HexId) -> tuple[HexId, HexId]:
    return (a, b) if a < b else (b, a)


class HexMap:
    """In-memory graph of the 20x23 Barbarian Prince map."""

    def __init__(
        self,
        hexes: dict[HexId, HexInfo],
        rivers: list[RiverEdge],
        roads: list[tuple[HexId, HexId]],
        width: int = 20,
        height: int = 23,
    ) -> None:
        self.width = width
        self.height = height
        self.hexes = hexes
        self.rivers: dict[tuple[HexId, HexId], RiverEdge] = {_edge_key(r.a, r.b): r for r in rivers}
        self.roads: set[tuple[HexId, HexId]] = {_edge_key(a, b) for a, b in roads}

    def get(self, hex_id: HexId) -> HexInfo:
        return self.hexes[hex_id]

    def in_bounds(self, q: int, row: int) -> bool:
        return 0 <= q < self.width and 0 <= row < self.height

    def neighbor_in_direction(self, hex_id: HexId, direction_1_to_6: int) -> HexId | None:
        """Return adjacent hex in direction 1-N, 2-NE, 3-SE, 4-S, 5-SW, 6-NW, or None if off map."""
        q, row = parse_hex_id(hex_id)
        dirs = _EVEN_Q_DIRS if (q % 2 == 0) else _ODD_Q_DIRS
        dq, dr = dirs[direction_1_to_6 - 1]
        nq, nrow = q + dq, row + dr
        if self.in_bounds(nq, nrow):
            return format_hex_id(nq, nrow)
        return None

    def neighbors(self, hex_id: HexId) -> list[tuple[int, HexId]]:
        result: list[tuple[int, HexId]] = []
        for d in range(1, 7):
            nh = self.neighbor_in_direction(hex_id, d)
            if nh is not None:
                result.append((d, nh))
        return result

    def has_road(self, a: HexId, b: HexId) -> bool:
        return _edge_key(a, b) in self.roads

    def river_between(self, a: HexId, b: HexId) -> RiverEdge | None:
        return self.rivers.get(_edge_key(a, b))

    def has_river_bank(self, hex_id: HexId) -> bool:
        return any(self.river_between(hex_id, nh) is not None for _, nh in self.neighbors(hex_id))

    def is_across_bridge(self, a: HexId, b: HexId) -> bool:
        edge = self.river_between(a, b)
        return edge is not None and (edge.has_bridge or self.has_road(a, b))

    def nearest_settlement(self, origin: HexId, max_dist: int = 3) -> tuple[HexInfo, int] | None:
        """BFS for nearest town, castle, or temple within max_dist (used by e050 Constabulary)."""
        seen = {origin}
        queue: deque[tuple[HexId, int]] = deque([(origin, 0)])
        while queue:
            hid, dist = queue.popleft()
            if dist > max_dist:
                continue
            info = self.hexes[hid]
            if info.is_settlement:
                return info, dist
            if dist == max_dist:
                continue
            for _, nh in self.neighbors(hid):
                if nh not in seen:
                    seen.add(nh)
                    queue.append((nh, dist + 1))
        return None
