"""JSON data loader for Star Smuggler (Pavonis Sector, tables, events catalog)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "star_smuggler"


@dataclass
class NodeInfo:
    id: str
    name: str
    terrain: str
    level: str  # "sector" | "system" | "surface"
    group: str
    sys_id: str
    sys_name: str
    planet_idx: int | None
    planet_name: str
    gravity: int
    planet_air: str
    good_air: bool
    access: str  # "white" | "yellow" | "red" | "purple"
    banking: bool
    medical: bool
    moves_out: int | None
    x: float
    y: float
    tags: tuple[str, ...]


@dataclass
class EdgeInfo:
    src: str
    dst: str
    edge_type: str  # "touching" | "land_steps" | "sublight" | "orbital_drop" | "station_dock"
    hours: int
    steps: int
    touching: bool


@dataclass
class SystemInfo:
    id: str
    name: str
    code: str
    wealth: int
    tech: int
    sx: float
    sy: float
    entry: dict[str, str]
    has_asteroids: bool
    planets: list[dict[str, Any]]


@dataclass
class GameData:
    data_dir: Path
    sector_name: str
    start_system: str
    start_node: str
    systems: dict[str, SystemInfo]
    patterns: dict[str, list[tuple[str, str]]]
    nodes: dict[str, NodeInfo]
    adjacency: dict[str, list[EdgeInfo]]
    tables: dict[str, Any]
    events: dict[str, dict[str, Any]]

    def system_meta(self, sys_id: str) -> SystemInfo:
        return self.systems[sys_id]

    def node_meta(self, node_id: str) -> NodeInfo:
        return self.nodes[node_id]

    def event_meta(self, event_id: str) -> dict[str, Any] | None:
        return self.events.get(event_id)

    def event_title(self, event_id: str) -> str:
        meta = self.events.get(event_id)
        if meta and meta.get("title"):
            return str(meta["title"])
        return event_id

    def event_text(self, event_id: str) -> str:
        meta = self.events.get(event_id)
        if meta and meta.get("text"):
            return str(meta["text"])
        return ""

    def event_image_path(self, event_id: str) -> Path | None:
        if re.fullmatch(r"[A-Za-z0-9_-]+", event_id) is None or event_id not in self.events:
            return None
        path = self.data_dir / "event_images" / f"{event_id}.png"
        return path if path.is_file() else None

    def equipment_meta(self, item_id: str) -> dict[str, Any]:
        eq = self.tables.get("r236_equipment", {})
        return dict(eq.get(item_id, {"name": item_id.replace("_", " ").title(), "cu": 1, "base_price": 100, "category": "cargo", "illegal": False}))

    def surface_nodes_for_planet(self, sys_id: str, planet_idx: int) -> list[NodeInfo]:
        return [
            n
            for n in self.nodes.values()
            if n.level == "surface" and n.sys_id == sys_id and n.planet_idx == planet_idx
        ]

    def asteroid_nodes_for_system(self, sys_id: str) -> list[NodeInfo]:
        return [
            n
            for n in self.nodes.values()
            if n.level == "surface" and n.sys_id == sys_id and n.terrain == "Asteroids"
        ]

    def system_nodes_for(self, sys_id: str) -> list[NodeInfo]:
        return [n for n in self.nodes.values() if n.level == "system" and n.sys_id == sys_id]


_CACHE: dict[Path, GameData] = {}


def load_game_data(data_dir: Path | None = None, force_reload: bool = False) -> GameData:
    resolved = (data_dir or DEFAULT_DATA_DIR).resolve()
    if not force_reload and resolved in _CACHE:
        return _CACHE[resolved]

    sector_raw = json.loads((resolved / "sector_map.json").read_text(encoding="utf-8"))
    tables_raw = json.loads((resolved / "tables.json").read_text(encoding="utf-8"))
    events_raw = json.loads((resolved / "events_catalog.json").read_text(encoding="utf-8"))

    systems: dict[str, SystemInfo] = {}
    for sid, s in sector_raw["systems"].items():
        systems[sid] = SystemInfo(
            id=s["id"],
            name=s["name"],
            code=s["code"],
            wealth=int(s["wealth"]),
            tech=int(s["tech"]),
            sx=float(s["sx"]),
            sy=float(s["sy"]),
            entry=dict(s.get("entry", {})),
            has_asteroids=bool(s.get("has_asteroids", False)),
            planets=list(s.get("planets", [])),
        )

    patterns: dict[str, list[tuple[str, str]]] = {
        pid: [(pair[0], pair[1]) for pair in pairs]
        for pid, pairs in sector_raw["patterns"].items()
    }

    nodes: dict[str, NodeInfo] = {}
    adjacency: dict[str, list[EdgeInfo]] = {}
    for n in sector_raw["nodes"]:
        ni = NodeInfo(
            id=n["id"],
            name=n["name"],
            terrain=n["terrain"],
            level=n["level"],
            group=n["group"],
            sys_id=n["sys_id"],
            sys_name=n["sys_name"],
            planet_idx=n.get("planet_idx"),
            planet_name=n.get("planet_name", ""),
            gravity=int(n.get("gravity", 0)),
            planet_air=str(n.get("planet_air", "no")),
            good_air=bool(n.get("good_air", False)),
            access=str(n.get("access", "white")),
            banking=bool(n.get("banking", False)),
            medical=bool(n.get("medical", False)),
            moves_out=int(n["moves_out"]) if n.get("moves_out") is not None else None,
            x=float(n.get("x", 500.0)),
            y=float(n.get("y", 300.0)),
            tags=tuple(n.get("tags", [])),
        )
        nodes[ni.id] = ni
        adjacency[ni.id] = []

    for e in sector_raw["edges"]:
        a = e["from"]
        b = e["to"]
        if a not in adjacency or b not in adjacency:
            continue
        edge_ab = EdgeInfo(
            src=a,
            dst=b,
            edge_type=e["edge_type"],
            hours=int(e.get("hours", 1)),
            steps=int(e.get("steps", 0)),
            touching=bool(e.get("touching", False)),
        )
        edge_ba = EdgeInfo(
            src=b,
            dst=a,
            edge_type=e["edge_type"],
            hours=int(e.get("hours", 1)),
            steps=int(e.get("steps", 0)),
            touching=bool(e.get("touching", False)),
        )
        adjacency[a].append(edge_ab)
        adjacency[b].append(edge_ba)

    gd = GameData(
        data_dir=resolved,
        sector_name=str(sector_raw.get("name", "Pavonis Sector")),
        start_system=str(sector_raw.get("start_system", "regari")),
        start_node=str(sector_raw.get("start_node", "regari_p1R_spaceport")),
        systems=systems,
        patterns=patterns,
        nodes=nodes,
        adjacency=adjacency,
        tables=tables_raw,
        events=events_raw,
    )
    _CACHE[resolved] = gd
    return gd
