#!/usr/bin/env python3
"""Generate initial 460-hex map data from reference scans (map1.jpg / map2.jpg).

Coordinate system (mathematically verified against r205d 1017 -> 1016, 1117, 1118):
  - Flat-top hexes, 20 columns (01..20) x 23 rows (01..23) = 460 hexes
  - 0-indexed odd-q offset (even 1-indexed columns shifted DOWN by +0.5 hex)

Use `uv run bp-map-editor` to visually verify and fine-tune every hex & edge
directly over `reference/barbarianprince/barbarianprince_onepiecemap.jpg`.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# Terrain shorthand:
# C = countryside, F = farmland, W = forest (woods), H = hills, M = mountains, D = desert, S = swamp
TERRAIN_MAP = {
    "C": "countryside",
    "F": "farmland",
    "W": "forest",
    "H": "hills",
    "M": "mountains",
    "D": "desert",
    "S": "swamp",
}

# 23 rows x 20 cols read carefully from BarbarianPrince_map1.jpg & BarbarianPrince_map2.jpg.
# Each string has length 20 corresponding to columns 01..20.
TERRAIN_ROWS = [
    # Row 01: Ogon(0101), Jakor(0801), Weshor(1501)
    "CMWHCHCHMHHCHCFHMHCM",
    # Row 02:
    "CHWMCHCMWMHHSSWCHHMC",
    # Row 03:
    "CWMHWMCWWWHSHCCWCCMC",
    # Row 04:
    "CMMCWHWWHWCCWWCMMWCH",
    # Row 05:
    "HMMWCWWHWCCMMWWMWMCC",
    # Row 06:
    "DDCCWCHWCWCMMHMHWMCM",
    # Row 07:
    "DDCDWCHWCCCHMMDDDHCH",
    # Row 08:
    "CCWCWCCWHHCHMDDDDDMM",
    # Row 09:
    "CWWHWCCCWFFHHDDDDDHH",
    # Row 10:
    "CWCCCSCCCFHHHHDDDDHM",
    # Row 11:
    "WCCCSSCWWCHHHHDHDDDH",
    # Row 12:
    "CCCSWCCWCCHHHCCCCHHM",
    # Row 13:
    "WSSWCCWCWCCCHCCCCHHC",
    # Row 14:
    "SWCCWCCWWCSCMHCFCHCC",
    # Row 15:
    "CCWWCWCWWCSCCFHCHFWC",
    # Row 16:
    "FWCCWCCCFCSCCCFCCWWS",
    # Row 17:
    "FCCWCWCCFCWCCCCWWSCW",
    # Row 18:
    "WCCFCWCFCCWCWCWWSCCC",
    # Row 19:
    "CCCFCCCFWCHWCWWCCCHC",
    # Row 20:
    "CCFFCCFCCCMWWSCCHFCC",
    # Row 21:
    "CWFFCCWCWCMMWSWCSCFM",
    # Row 22:
    "CHFFCCCWCHMMCSSWWCHF",
    # Row 23:
    "WFHFCCWCHHMCCSCWCCFH",
]

# Hexes lying north of the Tragoth River (e001/e002 Royal Guard zone, r212 Staff, e044 Pledge)
NORTH_OF_TRAGOTH = {
    "0101", "0201", "0301", "0401", "0501", "0601", "0701", "0801",
    "0901", "1001", "1101", "1201", "1301", "1401", "1501", "1601",
    "1701", "1801", "1901", "2001",
    "0102", "0202", "0302", "0402",
    "1402", "1502", "1602", "1702", "1802", "1902", "2002",
}

# Named locations & structures (per rules PDF + map scans)
STRUCTURES: dict[str, dict] = {
    # Towns
    "0101": {"structures": ["town"], "name": "Ogon", "north_town": True},
    "1501": {"structures": ["town"], "name": "Weshor", "north_town": True},
    "1004": {"structures": ["town"], "name": "Cumry"},
    "0109": {"structures": ["town"], "name": "Angleae"},
    "1009": {"structures": ["town"], "name": "Cawther"},
    "0216": {"structures": ["town"], "name": "Galden"},
    "0817": {"structures": ["town"], "name": "Erwyn"},
    "0719": {"structures": ["town"], "name": "Brigud"},
    "0420": {"structures": ["town"], "name": "Halowich"},
    "0422": {"structures": ["town"], "name": "Lower Drogat"},
    "1516": {"structures": ["town"], "name": "Tulith"},
    "1720": {"structures": ["town"], "name": "Lullwyn"},
    # Castles (exact hexes confirmed by r211)
    "1212": {"structures": ["castle"], "name": "Huldra Castle", "lord": "huldra"},
    "0323": {"structures": ["castle"], "name": "Drogat Castle", "lord": "drogat"},
    "1923": {"structures": ["castle"], "name": "Aeravir Castle", "lord": "aeravir"},
    # Temples
    "1806": {"structures": ["temple"], "name": "Temple of Zhor"},
    "1309": {"structures": ["temple"], "name": "Donay's Temple"},
    "0511": {"structures": ["temple"], "name": "Branwyn's Temple"},
    "0922": {"structures": ["temple"], "name": "Sulwyth Temple"},
    "2018": {"structures": ["temple"], "name": "Temple of Duffyd"},
    # Ruins (0801 confirmed by e001)
    "0801": {"structures": ["ruins"], "name": "Ruins of Jakor's Keep"},
    "0207": {"structures": ["ruins"], "name": "Dead Plains Ruins"},
    "2009": {"structures": ["ruins"], "name": "Ruins of Pelgar"},
    # Desert Oases (visible palm-pool markers in Kabir Desert & Dead Plains)
    "0206": {"has_oasis": True},
    "1409": {"has_oasis": True},
    "1607": {"has_oasis": True},
    "1709": {"has_oasis": True},
    # Key quest hexes
    "1611": {"region": "Wredwrock Badlands", "quest_note": "True heir of Huldra (e144)"},
}

# River edges: (hex_a, hex_b, river_name, downstream_bank_order_note)
# Note: Rivers run BETWEEN hex pairs (edges).
RIVER_EDGES = [
    # Tragoth River (flows East -> West across north edge)
    ("1401", "1402", "Tragoth"),
    ("1301", "1402", "Tragoth"),
    ("1301", "1302", "Tragoth"),
    ("1201", "1302", "Tragoth"),
    ("1201", "1202", "Tragoth"),
    ("1101", "1102", "Tragoth"),
    ("1001", "1102", "Tragoth"),
    ("0902", "1002", "Tragoth"),
    ("0802", "0902", "Tragoth"),
    ("0702", "0802", "Tragoth"),
    ("0601", "0702", "Tragoth"),
    ("0502", "0602", "Tragoth"),
    ("0402", "0502", "Tragoth"),
    ("0302", "0402", "Tragoth"),
    ("0202", "0302", "Tragoth"),
    ("0102", "0202", "Tragoth"),
    # Nesser River (flows North -> South down center, then Greater Nesser SE)
    ("1302", "1303", "Nesser"),
    ("1202", "1303", "Nesser"),
    ("1103", "1203", "Nesser"),
    ("1003", "1103", "Nesser"),
    ("1004", "1104", "Nesser"),
    ("1005", "1105", "Nesser"),
    ("0906", "1006", "Nesser"),
    ("0807", "0907", "Nesser"),
    ("0707", "0807", "Nesser"),
    ("0708", "0808", "Nesser"),
    ("0609", "0709", "Nesser"),
    ("0610", "0710", "Nesser"),
    ("0510", "0610", "Nesser"),
    ("0411", "0511", "Nesser"),
    ("0312", "0412", "Nesser"),
    ("0213", "0313", "Nesser"),
    ("0113", "0213", "Nesser"),
    # Main central Nesser channel into marsh/south
    ("0810", "0910", "Nesser"),
    ("0811", "0911", "Nesser"),
    ("0812", "0912", "Nesser"),
    ("0912", "1012", "Nesser"),
    ("0913", "1013", "Nesser"),
    ("0914", "1014", "Nesser"),
    ("0915", "1015", "Nesser"),
    ("0916", "1016", "Nesser"),
    ("1017", "1117", "Nesser"),
    ("1017", "1118", "Nesser"),
    ("1018", "1118", "Nesser"),
    ("1119", "1219", "Nesser"),
    ("1120", "1220", "Nesser"),
    ("1221", "1321", "Greater Nesser"),
    ("1321", "1421", "Greater Nesser"),
    ("1322", "1422", "Greater Nesser"),
    ("1423", "1523", "Greater Nesser"),
    # Dienstal Branch (marsh -> Nesser, flowing W/SW)
    ("1417", "1418", "Dienstal Branch"),
    ("1318", "1418", "Dienstal Branch"),
    ("1318", "1319", "Dienstal Branch"),
    ("1219", "1319", "Dienstal Branch"),
    # Largos River (SE marsh -> NE off map)
    ("1814", "1914", "Largos"),
    ("1715", "1815", "Largos"),
    ("1616", "1716", "Largos"),
]

# Road edges (pairs of connected adjacent hexes). Bridge exists where road crosses river!
ROAD_EDGES = [
    # Angleae -> Dead Plains
    ("0109", "0209"), ("0209", "0208"), ("0208", "0207"),
    # Cawther -> Huldra -> Tulith -> Lullwyn -> Aeravir
    ("1009", "1010"), ("1010", "1011"), ("1011", "1112"), ("1112", "1212"),
    ("1212", "1313"), ("1313", "1314"), ("1314", "1415"), ("1415", "1516"),
    ("1516", "1416"), ("1416", "1317"), ("1317", "1318"), ("1318", "1319"),  # Bridge across Dienstal!
    ("1319", "1420"), ("1420", "1520"), ("1520", "1620"), ("1620", "1720"),
    ("1720", "1821"), ("1821", "1922"), ("1922", "1923"),
    # Lullwyn -> Temple of Duffyd -> South Pass / North Pass
    ("1720", "1819"), ("1819", "1919"), ("1919", "2018"),
    ("2018", "2017"), ("1912", "1911"), ("1911", "1910"),
    ("1906", "1905"), ("1905", "2004"),
    # Tulith -> Northeast toward badlands/desert
    ("1516", "1615"), ("1615", "1714"), ("1714", "1813"),
    # Galden -> Halowich -> Lower Drogat -> Drogat Castle
    ("0216", "0317"), ("0317", "0318"), ("0318", "0319"), ("0319", "0420"),
    ("0420", "0421"), ("0421", "0422"), ("0422", "0323"),
    # Halowich -> Brigud -> Erwyn -> South toward Sulwyth
    ("0420", "0520"), ("0520", "0620"), ("0620", "0719"),
    ("0719", "0718"), ("0718", "0817"),
    ("0719", "0820"), ("0820", "0821"), ("0821", "0922"),
]


def _neighbors(hex_id: str) -> set[str]:
    q = int(hex_id[:2]) - 1
    row = int(hex_id[2:]) - 1
    dirs = (
        [(0, -1), (1, -1), (1, 0), (0, 1), (-1, 0), (-1, -1)]
        if q % 2 == 0
        else [(0, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
    )
    out = set()
    for dq, dr in dirs:
        nq, nrow = q + dq, row + dr
        if 0 <= nq < 20 and 0 <= nrow < 23:
            out.add(f"{nq + 1:02d}{nrow + 1:02d}")
    return out


def _edge_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    assert len(TERRAIN_ROWS) == 23, f"Expected 23 rows, got {len(TERRAIN_ROWS)}"

    hexes: dict[str, dict] = {}
    for r_idx, row_str in enumerate(TERRAIN_ROWS, start=1):
        assert len(row_str) == 20, f"Row {r_idx:02d} has len {len(row_str)}, expected 20"
        for c_idx, ch in enumerate(row_str, start=1):
            hid = f"{c_idx:02d}{r_idx:02d}"
            meta = STRUCTURES.get(hid, {})
            hexes[hid] = {
                "id": hid,
                "col": c_idx,
                "row": r_idx,
                "terrain": TERRAIN_MAP[ch],
                "structures": list(meta.get("structures", [])),
                "name": meta.get("name"),
                "lord": meta.get("lord"),
                "has_oasis": bool(meta.get("has_oasis", False)),
                "is_north_of_tragoth": hid in NORTH_OF_TRAGOTH,
                "is_partial": c_idx in (1, 20) or r_idx in (1, 23),
                "region": meta.get("region"),
            }

    # Filter/keep only true adjacent edges so map topology is strictly valid
    river_map: dict[tuple[str, str], dict] = {}
    for a, b, rname in RIVER_EDGES:
        if b in _neighbors(a):
            key = _edge_key(a, b)
            river_map[key] = {"a": key[0], "b": key[1], "type": "river", "name": rname, "has_bridge": False}

    road_list: list[dict] = []
    seen_roads: set[tuple[str, str]] = set()
    for a, b in ROAD_EDGES:
        if b in _neighbors(a):
            key = _edge_key(a, b)
            if key in seen_roads:
                continue
            seen_roads.add(key)
            if key in river_map:
                river_map[key]["has_bridge"] = True
            road_list.append({"a": key[0], "b": key[1], "type": "road"})

    map_hexes_payload = {
        "schema_version": 1,
        "width": 20,
        "height": 23,
        "offset_system": "odd_q_0_indexed_even_q_1_indexed",
        "digitization_status": "initial_pass_verify_with_bp_map_editor",
        "hexes": hexes,
    }
    map_edges_payload = {
        "schema_version": 1,
        "digitization_status": "initial_pass_verify_with_bp_map_editor",
        "rivers": list(river_map.values()),
        "roads": road_list,
    }

    (DATA_DIR / "map_hexes.json").write_text(json.dumps(map_hexes_payload, indent=2) + "\n", encoding="utf-8")
    (DATA_DIR / "map_edges.json").write_text(json.dumps(map_edges_payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(hexes)} hexes, {len(river_map)} river edges, {len(road_list)} road edges.")


if __name__ == "__main__":
    main()
