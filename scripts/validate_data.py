#!/usr/bin/env python3
"""Static data integrity validator for Barbarian Prince JSON tables and hex map."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    hexes_raw = json.loads((DATA / "map_hexes.json").read_text(encoding="utf-8"))
    edges_raw = json.loads((DATA / "map_edges.json").read_text(encoding="utf-8"))
    travel = json.loads((DATA / "travel_tables.json").read_text(encoding="utf-8"))
    actions = json.loads((DATA / "action_tables.json").read_text(encoding="utf-8"))
    events = json.loads((DATA / "events_catalog.json").read_text(encoding="utf-8"))["events"]
    treasure = json.loads((DATA / "treasure_table.json").read_text(encoding="utf-8"))
    combat = json.loads((DATA / "combat_table.json").read_text(encoding="utf-8"))

    # 1. Check 460 hexes
    hexes = hexes_raw["hexes"]
    if len(hexes) != 460:
        errors.append(f"Expected 460 hexes, found {len(hexes)}")
    valid_terrains = {"farmland", "countryside", "forest", "hills", "mountains", "desert", "swamp"}
    for col in range(1, 21):
        for row in range(1, 24):
            hid = f"{col:02d}{row:02d}"
            if hid not in hexes:
                errors.append(f"Missing hex {hid}")
            elif hexes[hid]["terrain"] not in valid_terrains:
                errors.append(f"Invalid terrain {hexes[hid]['terrain']} in {hid}")

    # 2. Check edge adjacency symmetry
    def neighbors(hid: str) -> set[str]:
        q, row = int(hid[:2]) - 1, int(hid[2:]) - 1
        dirs = (
            [(0, -1), (1, -1), (1, 0), (0, 1), (-1, 0), (-1, -1)]
            if q % 2 == 0
            else [(0, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
        )
        return {
            f"{q + dq + 1:02d}{row + dr + 1:02d}"
            for dq, dr in dirs
            if 0 <= q + dq < 20 and 0 <= row + dr < 23
        }

    for kind in ("rivers", "roads"):
        for edge in edges_raw.get(kind, []):
            a, b = edge["a"], edge["b"]
            if a not in hexes or b not in hexes:
                errors.append(f"{kind} edge references invalid hex: {a}-{b}")
            elif b not in neighbors(a):
                errors.append(f"{kind} edge {a}-{b} is not adjacent!")

    # 3. Check r207 -> r231-r280 -> events cross-refs
    for line_key, row in travel["r207"].items():
        for ref in row["refs"]:
            if ref == "r281" or ref == "r230":
                continue
            if ref.startswith("r") and ref not in travel["travel_refs"]:
                errors.append(f"r207 {line_key} references missing {ref}")
            elif ref.startswith("e") and ref not in events:
                errors.append(f"r207 {line_key} references missing {ref}")

    for ref_id, entries in travel["travel_refs"].items():
        if len(entries) != 6:
            errors.append(f"{ref_id} has {len(entries)} entries (expected 6)")
        for e in entries:
            if e.startswith("e") and e not in events:
                errors.append(f"{ref_id} references missing event {e}")

    # 4. Known print errata checks (warnings, not errors when mapped)
    for roll, ev in travel["r230_raft_events"].items():
        if ev not in events and ev != "r232":
            if roll in travel.get("r230_errata", {}) and travel["r230_errata"][roll] in events:
                warnings.append(f"r230 roll {roll} print typo '{ev}' mapped via errata to '{travel['r230_errata'][roll]}'")
            else:
                errors.append(f"r230 roll {roll} references missing '{ev}'")

    for line, items in treasure["possession_lines"].items():
        for iid in items:
            if iid not in events:
                errors.append(f"r226 line {line} references missing item {iid}")

    for key, val in actions["r208_ruins"].items():
        if val not in events:
            errors.append(f"r208 roll {key} references missing {val}")

    if len(combat["wounds_by_total"]) != 14:
        warnings.append(f"r220c has {len(combat['wounds_by_total'])} explicit keys (expected 14)")

    for w in warnings:
        print(f"WARN: {w}")
    for e in errors:
        print(f"ERROR: {e}")

    if errors:
        print(f"\nValidation FAILED with {len(errors)} error(s).")
        return 1
    print(
        f"Validation PASSED: {len(hexes)} hexes, "
        f"{len(edges_raw['rivers'])} river edges, "
        f"{len(edges_raw['roads'])} road edges, "
        f"{len(travel['travel_refs'])} travel ref tables, "
        f"{len(events)} catalog events, "
        f"{len(warnings)} errata note(s)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
