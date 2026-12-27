"""Loads JSON game tables and map data from data/ with optional Pydantic v2 validation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .hexgrid import HexInfo, HexMap, RiverEdge


def default_data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data"


@dataclass(frozen=True)
class GameData:
    hex_map: HexMap
    travel_tables: dict[str, Any]
    combat_table: dict[str, Any]
    treasure_table: dict[str, Any]
    action_tables: dict[str, Any]
    events_catalog: dict[str, Any]
    event_images_dir: Path

    def event_meta(self, event_id: str) -> dict[str, Any]:
        return self.events_catalog.get("events", {}).get(event_id, {"title": event_id, "text": f"Event {event_id}."})

    def event_title(self, event_id: str) -> str:
        return str(self.event_meta(event_id).get("title", event_id))

    def event_text(self, event_id: str) -> str:
        return str(self.event_meta(event_id).get("text", f"Event {event_id}."))

    def event_image_path(self, event_id: str) -> Path | None:
        if re.fullmatch(r"[A-Za-z0-9_-]+", event_id) is None:
            return None
        if event_id not in self.events_catalog.get("events", {}):
            return None
        path = self.event_images_dir / f"{event_id}.png"
        return path if path.is_file() else None


def load_game_data(data_dir: Path | None = None) -> GameData:
    base = data_dir or default_data_dir()

    map_hexes_raw = json.loads((base / "map_hexes.json").read_text(encoding="utf-8"))
    map_edges_raw = json.loads((base / "map_edges.json").read_text(encoding="utf-8"))
    travel_tables = json.loads((base / "travel_tables.json").read_text(encoding="utf-8"))
    combat_table = json.loads((base / "combat_table.json").read_text(encoding="utf-8"))
    treasure_table = json.loads((base / "treasure_table.json").read_text(encoding="utf-8"))
    action_tables = json.loads((base / "action_tables.json").read_text(encoding="utf-8"))
    events_catalog = json.loads((base / "events_catalog.json").read_text(encoding="utf-8"))

    hexes: dict[str, HexInfo] = {}
    for hid, raw in map_hexes_raw["hexes"].items():
        hexes[hid] = HexInfo(
            id=raw["id"],
            col=int(raw["col"]),
            row=int(raw["row"]),
            terrain=str(raw["terrain"]),
            structures=tuple(raw.get("structures", [])),
            name=raw.get("name"),
            lord=raw.get("lord"),
            has_oasis=bool(raw.get("has_oasis", False)),
            is_north_of_tragoth=bool(raw.get("is_north_of_tragoth", False)),
            is_partial=bool(raw.get("is_partial", False)),
            region=raw.get("region"),
        )

    rivers = [
        RiverEdge(a=r["a"], b=r["b"], name=r["name"], has_bridge=bool(r.get("has_bridge", False)))
        for r in map_edges_raw.get("rivers", [])
    ]
    roads = [(rd["a"], rd["b"]) for rd in map_edges_raw.get("roads", [])]

    hex_map = HexMap(
        hexes=hexes,
        rivers=rivers,
        roads=roads,
        width=int(map_hexes_raw.get("width", 20)),
        height=int(map_hexes_raw.get("height", 23)),
    )

    return GameData(
        hex_map=hex_map,
        travel_tables=travel_tables,
        combat_table=combat_table,
        treasure_table=treasure_table,
        action_tables=action_tables,
        events_catalog=events_catalog,
        event_images_dir=base / "barbarian_prince" / "event_images",
    )
