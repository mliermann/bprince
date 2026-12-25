#!/usr/bin/env python3
"""Build /packs/star_smuggler/ from Heritage USA (1982) / Eric Hanuise v1.1 reference materials."""

from __future__ import annotations

import json
import math
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REF_DIR = ROOT / "reference" / "star-smuggler"
PACK_DIR = ROOT / "packs" / "star_smuggler"


def _extract_odt_lines(odt_path: Path) -> list[str]:
    with zipfile.ZipFile(odt_path) as zf:
        xml_data = zf.read("content.xml")
    root = ET.fromstring(xml_data)
    ns_text = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    ns_table = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    lines: list[str] = []

    def text_of(el: ET.Element) -> str:
        parts: list[str] = []
        if el.text:
            parts.append(el.text)
        for child in el:
            tag = child.tag.split("}")[-1]
            if tag == "s":
                cnt = int(child.attrib.get(f"{{{ns_text}}}c", "1"))
                parts.append(" " * cnt)
            elif tag == "tab":
                parts.append("\t")
            elif tag == "line-break":
                parts.append("\n")
            else:
                parts.append(text_of(child))
            if child.tail:
                parts.append(child.tail)
        return "".join(parts)

    body = root.find(".//{urn:oasis:names:tc:opendocument:xmlns:office:1.0}text")
    assert body is not None

    def walk(el: ET.Element) -> None:
        for child in el:
            tag = child.tag.split("}")[-1]
            if tag in ("p", "h"):
                txt = text_of(child).strip()
                if txt:
                    lines.append(txt)
            elif tag == "table":
                lines.append("--- TABLE ---")
                for row in child.findall(f".//{{{ns_table}}}table-row"):
                    cells = [text_of(c).strip() for c in row.findall(f"{{{ns_table}}}table-cell")]
                    if any(cells):
                        lines.append(" | ".join(cells))
                lines.append("--- END TABLE ---")
            else:
                walk(child)

    walk(body)
    return lines


# ---------------------------------------------------------------------------
# Exact Planet Tile Catalog (A..K) verified directly from maptile_a..k scans
# ---------------------------------------------------------------------------
# Each tile in normalized half-circle coords:
#   left tiles (A,C,E,G,I,K): seam on RIGHT edge (x = 1.0), curve on left (x in 0..1, y in 0..1)
#   right tiles (B,D,F,H,J): seam on LEFT edge (x = 0.0), curve on right (x in 0..1, y in 0..1)
# Notice that rotating any tile 180 deg maps (x, y) -> (1 - x, 1 - y) and flips seam side and top<->bot!

TILE_DEFS: dict[str, dict[str, Any]] = {
    "A": {
        "side": "left",
        "station": True,
        "nodes": [
            {"id": "industrial", "type": "Industrial", "label": "Industrial [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.56, "y": 0.28},
            {"id": "mining", "type": "Mining", "label": "Mining", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.58, "y": 0.72},
            {"id": "craters", "type": "Craters", "label": "Craters", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.84, "y": 0.50},
        ],
        "edges": [
            ("industrial", "mining", 0, True),
            ("mining", "craters", 4, False),
            ("industrial", "craters", 3, False),
        ],
        "seams": {"top": ("industrial", 7), "mid": ("craters", 0), "bot": ("mining", None)},
    },
    "B": {
        "side": "right",
        "station": False,
        "nodes": [
            {"id": "rough", "type": "Rough", "label": "Rough Terrain", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.24, "y": 0.24},
            {"id": "prison", "type": "Prison", "label": "Prison", "good_air": True, "access": "red", "banking": False, "medical": False, "x": 0.36, "y": 0.44},
            {"id": "military", "type": "Military", "label": "Military Base [b]", "good_air": True, "access": "red", "banking": True, "medical": False, "x": 0.14, "y": 0.50},
            {"id": "colony", "type": "Colony", "label": "Colony [mb]", "good_air": True, "access": "white", "banking": True, "medical": True, "x": 0.24, "y": 0.76},
        ],
        "edges": [
            ("rough", "prison", 0, True),
            ("rough", "colony", 5, False),
            ("prison", "colony", 4, False),
            ("military", "colony", 0, True),
        ],
        "seams": {"top": ("rough", None), "mid": ("military", 0), "bot": ("colony", 7)},
    },
    "C": {
        "side": "left",
        "station": True,
        "nodes": [
            {"id": "rough", "type": "Rough", "label": "Rough Terrain", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.78, "y": 0.22},
            {"id": "scientific", "type": "Scientific", "label": "Scientific [b]", "good_air": True, "access": "red", "banking": True, "medical": False, "x": 0.62, "y": 0.50},
            {"id": "city", "type": "City", "label": "City [mb]", "good_air": True, "access": "yellow", "banking": True, "medical": True, "x": 0.86, "y": 0.50},
            {"id": "industrial", "type": "Industrial", "label": "Industrial [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.76, "y": 0.78},
        ],
        "edges": [
            ("rough", "city", 2, False),
            ("scientific", "city", 0, True),
            ("scientific", "industrial", 0, True),
            ("city", "industrial", 0, True),
        ],
        "seams": {"top": ("rough", 4), "mid": ("city", 0), "bot": ("industrial", None)},
    },
    "D": {
        "side": "right",
        "station": False,
        "nodes": [
            {"id": "colony", "type": "Colony", "label": "Colony [mb]", "good_air": True, "access": "white", "banking": True, "medical": True, "x": 0.20, "y": 0.24},
            {"id": "gambling", "type": "Gambling", "label": "Gambling [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.14, "y": 0.50},
            {"id": "spaceport", "type": "Spaceport", "label": "Spaceport [b]", "good_air": True, "access": "purple", "banking": True, "medical": False, "x": 0.36, "y": 0.50},
            {"id": "industrial", "type": "Industrial", "label": "Industrial [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.20, "y": 0.76},
        ],
        "edges": [
            ("colony", "spaceport", 3, False),
            ("colony", "gambling", 0, True),
            ("gambling", "industrial", 0, True),
            ("spaceport", "industrial", 3, False),
        ],
        "seams": {"top": ("colony", None), "mid": ("gambling", 0), "bot": ("industrial", 6)},
    },
    "E": {
        "side": "left",
        "station": True,
        "nodes": [
            {"id": "rural", "type": "Rural", "label": "Rural [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.76, "y": 0.22},
            {"id": "city", "type": "City", "label": "City [mb]", "good_air": True, "access": "yellow", "banking": True, "medical": True, "x": 0.68, "y": 0.52},
            {"id": "prison", "type": "Prison", "label": "Prison", "good_air": True, "access": "red", "banking": False, "medical": False, "x": 0.90, "y": 0.50},
            {"id": "mining", "type": "Mining", "label": "Mining", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.76, "y": 0.78},
        ],
        "edges": [
            ("rural", "city", 2, False),
            ("rural", "mining", 3, False),
            ("rural", "prison", 1, False),
            ("city", "prison", 0, True),
            ("city", "mining", 3, False),
        ],
        "seams": {"top": ("city", 4), "mid": ("prison", 0), "bot": ("mining", None)},
    },
    "F": {
        "side": "right",
        "station": False,
        "nodes": [
            {"id": "rural", "type": "Rural", "label": "Rural [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.14, "y": 0.22},
            {"id": "slum_n", "type": "Slums", "label": "Slum [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.34, "y": 0.34},
            {"id": "city", "type": "City", "label": "City [mb]", "good_air": True, "access": "yellow", "banking": True, "medical": True, "x": 0.12, "y": 0.52},
            {"id": "gambling", "type": "Gambling", "label": "Gambling [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.36, "y": 0.56},
            {"id": "slum_s", "type": "Slums", "label": "Slum [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.24, "y": 0.78},
        ],
        "edges": [
            ("rural", "slum_n", 0, True),
            ("rural", "city", 2, False),
            ("slum_n", "gambling", 0, True),
            ("city", "slum_s", 2, False),
            ("gambling", "slum_s", 0, True),
        ],
        "seams": {"top": ("rural", None), "mid": ("city", 0), "bot": ("slum_s", 3)},
    },
    "G": {
        "side": "left",
        "station": False,
        "nodes": [
            {"id": "slum", "type": "Slums", "label": "Slum [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.76, "y": 0.26},
            {"id": "palace", "type": "Palace", "label": "Palace", "good_air": True, "access": "red", "banking": False, "medical": False, "x": 0.58, "y": 0.50},
            {"id": "spaceport", "type": "Spaceport", "label": "Spaceport [b]", "good_air": True, "access": "purple", "banking": True, "medical": False, "x": 0.90, "y": 0.50},
            {"id": "city", "type": "City", "label": "City [mb]", "good_air": True, "access": "yellow", "banking": True, "medical": True, "x": 0.76, "y": 0.72},
        ],
        "edges": [
            ("slum", "palace", 0, True),
            ("slum", "city", 0, True),
            ("slum", "spaceport", 0, True),
            ("palace", "city", 0, True),
            ("city", "spaceport", 0, True),
        ],
        "seams": {"top": ("slum", 8), "mid": ("spaceport", 0), "bot": ("city", None)},
    },
    "H": {
        "side": "right",
        "station": False,
        "nodes": [
            {"id": "craters", "type": "Craters", "label": "Craters", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.24, "y": 0.26},
            {"id": "ruins", "type": "Ruins", "label": "Ruins", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.12, "y": 0.50},
            {"id": "military", "type": "Military", "label": "Military Base [b]", "good_air": True, "access": "red", "banking": True, "medical": False, "x": 0.36, "y": 0.52},
            {"id": "spaceport", "type": "Spaceport", "label": "Spaceport [b]", "good_air": True, "access": "purple", "banking": True, "medical": False, "x": 0.26, "y": 0.76},
        ],
        "edges": [
            ("craters", "ruins", 2, False),
            ("craters", "military", 0, True),
            ("ruins", "spaceport", 2, False),
            ("military", "spaceport", 0, True),
        ],
        "seams": {"top": ("craters", None), "mid": ("ruins", 0), "bot": ("spaceport", 5)},
    },
    "I": {
        "side": "left",
        "station": False,
        "nodes": [
            {"id": "colony", "type": "Colony", "label": "Colony [mb]", "good_air": True, "access": "white", "banking": True, "medical": True, "x": 0.80, "y": 0.26},
            {"id": "mining", "type": "Mining", "label": "Mining", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.58, "y": 0.50},
            {"id": "scientific", "type": "Scientific", "label": "Scientific [b]", "good_air": True, "access": "red", "banking": True, "medical": False, "x": 0.84, "y": 0.50},
            {"id": "rough", "type": "Rough", "label": "Rough Terrain", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.80, "y": 0.76},
        ],
        "edges": [
            ("colony", "mining", 3, False),
            ("colony", "scientific", 0, True),
            ("mining", "scientific", 3, False),
            ("mining", "rough", 2, False),
        ],
        "seams": {"top": ("colony", 3), "mid": ("scientific", 0), "bot": ("rough", None)},
    },
    "J": {
        "side": "right",
        "station": False,
        "nodes": [
            {"id": "ruins", "type": "Ruins", "label": "Ruins", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.20, "y": 0.24},
            {"id": "industrial", "type": "Industrial", "label": "Industrial [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.12, "y": 0.50},
            {"id": "colony", "type": "Colony", "label": "Colony [mb]", "good_air": True, "access": "white", "banking": True, "medical": True, "x": 0.36, "y": 0.54},
            {"id": "rural", "type": "Rural", "label": "Rural [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.20, "y": 0.76},
        ],
        "edges": [
            ("ruins", "industrial", 4, False),
            ("ruins", "colony", 3, False),
            ("industrial", "colony", 2, False),
            ("industrial", "rural", 3, False),
            ("colony", "rural", 0, True),
        ],
        "seams": {"top": ("ruins", None), "mid": ("industrial", 0), "bot": ("rural", 5)},
    },
    "K": {
        "side": "left",
        "station": False,
        "nodes": [
            {"id": "slum", "type": "Slums", "label": "Slum [b]", "good_air": True, "access": "white", "banking": True, "medical": False, "x": 0.70, "y": 0.24},
            {"id": "spaceport", "type": "Spaceport", "label": "Spaceport [b]", "good_air": True, "access": "purple", "banking": True, "medical": False, "x": 0.70, "y": 0.48},
            {"id": "mining", "type": "Mining", "label": "Mining", "good_air": False, "access": "white", "banking": False, "medical": False, "x": 0.88, "y": 0.50},
            {"id": "industrial", "type": "Industrial", "label": "Industrial [b]", "good_air": True, "access": "yellow", "banking": True, "medical": False, "x": 0.66, "y": 0.74},
        ],
        "edges": [
            ("slum", "spaceport", 0, True),
            ("slum", "industrial", 0, True),
            ("spaceport", "mining", 0, True),
            ("spaceport", "industrial", 0, True),
        ],
        "seams": {"top": ("spaceport", 10), "mid": ("mining", 0), "bot": ("spaceport", None)},
    },
}


SYSTEMS: list[dict[str, Any]] = [
    {
        "id": "regari",
        "name": "Regari",
        "code": "a",
        "wealth": 0,
        "tech": 30,
        "sx": 140,
        "sy": 440,
        "entry": {"1": "e090", "2": "e091", "3": "e096", "4": "e100", "5": "e116", "6": "e093"},
        "planets": [{"idx": 1, "name": "Regari I", "tiles": ("J", "K"), "gravity": 3, "air": "good"}],
        "asteroids": False,
    },
    {
        "id": "palatek",
        "name": "Palatek",
        "code": "b",
        "wealth": 30,
        "tech": 50,
        "sx": 260,
        "sy": 330,
        "entry": {"1": "e092", "2": "e120", "3": "e105", "4": "e108", "5": "e097", "6": "e103"},
        "planets": [{"idx": 1, "name": "Palatek I", "tiles": ("A", "C"), "gravity": 7, "air": "bad"}],
        "asteroids": False,
    },
    {
        "id": "byzantium",
        "name": "Byzantium",
        "code": "c",
        "wealth": 50,
        "tech": 15,
        "sx": 370,
        "sy": 470,
        "entry": {"1": "e106", "2": "e102", "3": "e093", "4": "e117", "5": "e120", "6": "e104"},
        "planets": [
            {"idx": 1, "name": "Byzantium I", "tiles": ("F", "C"), "gravity": 10, "air": "good"},
            {"idx": 2, "name": "Byzantium II", "tiles": ("E", "B"), "gravity": 8, "air": "good"},
        ],
        "asteroids": False,
    },
    {
        "id": "imperia",
        "name": "Imperia",
        "code": "d",
        "wealth": 100,
        "tech": 25,
        "sx": 400,
        "sy": 260,
        "entry": {"1": "e092", "2": "e100", "3": "e093", "4": "e114", "5": "e113", "6": "e105"},
        "planets": [{"idx": 1, "name": "Imperia I", "tiles": ("C", "G"), "gravity": 11, "air": "good"}],
        "asteroids": True,
    },
    {
        "id": "talitar",
        "name": "Talitar",
        "code": "e",
        "wealth": 25,
        "tech": 30,
        "sx": 530,
        "sy": 340,
        "entry": {"1": "e120", "2": "e118", "3": "e096", "4": "e106", "5": "e093", "6": "e118"},
        "planets": [
            {"idx": 1, "name": "Talitar I", "tiles": ("F", "I"), "gravity": 13, "air": "good"},
            {"idx": 2, "name": "Talitar II", "tiles": ("E", "H"), "gravity": 4, "air": "good"},
        ],
        "asteroids": False,
    },
    {
        "id": "cubro",
        "name": "Cubro",
        "code": "f",
        "wealth": 15,
        "tech": 70,
        "sx": 620,
        "sy": 190,
        "entry": {"1": "e121", "2": "e104", "3": "e117", "4": "e103", "5": "e105", "6": "e092"},
        "planets": [{"idx": 1, "name": "Cubro I", "tiles": ("K", "A"), "gravity": 7, "air": "good"}],
        "asteroids": True,
    },
    {
        "id": "uruskop",
        "name": "Uruskop",
        "code": "g",
        "wealth": 40,
        "tech": 40,
        "sx": 690,
        "sy": 370,
        "entry": {"1": "e119", "2": "e093", "3": "e119", "4": "e109", "5": "e119", "6": "e119"},
        "planets": [{"idx": 1, "name": "Uruskop I", "tiles": ("G", "B"), "gravity": 6, "air": "bad"}],
        "asteroids": True,
    },
    {
        "id": "nipna",
        "name": "Nipna",
        "code": "h",
        "wealth": 60,
        "tech": 100,
        "sx": 670,
        "sy": 520,
        "entry": {"1": "e098", "2": "e110", "3": "e094", "4": "e098", "5": "e120", "6": "e112"},
        "planets": [
            {"idx": 1, "name": "Nipna I", "tiles": ("J", "D"), "gravity": 12, "air": "good"},
            {"idx": 2, "name": "Nipna II", "tiles": ("A", "I"), "gravity": 9, "air": "no"},
        ],
        "asteroids": False,
    },
    {
        "id": "mynkuria",
        "name": "Mynkuria",
        "code": "i",
        "wealth": 30,
        "tech": 60,
        "sx": 840,
        "sy": 500,
        "entry": {"1": "e095", "2": "e119", "3": "e113", "4": "e093", "5": "e107", "6": "e110"},
        "planets": [
            {"idx": 1, "name": "Mynkuria I", "tiles": ("H", "A"), "gravity": 5, "air": "no"},
            {"idx": 2, "name": "Mynkuria II", "tiles": ("C", "K"), "gravity": 9, "air": "good"},
        ],
        "asteroids": True,
    },
    {
        "id": "new_karma",
        "name": "New Karma",
        "code": "j",
        "wealth": 70,
        "tech": 10,
        "sx": 870,
        "sy": 280,
        "entry": {"1": "e115", "2": "e101", "3": "e096", "4": "e099", "5": "e104", "6": "e111"},
        "planets": [
            {"idx": 1, "name": "New Karma I", "tiles": ("K", "D"), "gravity": 9, "air": "good"},
            {"idx": 2, "name": "New Karma II", "tiles": ("B", "J"), "gravity": 14, "air": "good"},
        ],
        "asteroids": False,
    },
]

CODE_TO_SYS = {s["code"]: s for s in SYSTEMS}

R234_PATTERNS: dict[str, list[tuple[str, str]]] = {
    "1": [("a", "b"), ("b", "c"), ("b", "d"), ("c", "d"), ("d", "e"), ("e", "f"), ("e", "g"), ("e", "h"), ("g", "h"), ("g", "j"), ("h", "j"), ("h", "i"), ("i", "j")],
    "2": [("a", "b"), ("a", "c"), ("a", "j"), ("b", "c"), ("b", "d"), ("c", "d"), ("d", "e"), ("d", "f"), ("e", "f"), ("e", "g"), ("e", "h"), ("f", "g"), ("g", "h"), ("h", "i"), ("i", "j")],
    "3": [("a", "b"), ("a", "j"), ("b", "c"), ("b", "d"), ("c", "d"), ("c", "g"), ("c", "h"), ("d", "e"), ("e", "f"), ("f", "g"), ("g", "h"), ("h", "i"), ("i", "j")],
    "4": [("a", "b"), ("b", "c"), ("b", "d"), ("b", "j"), ("c", "d"), ("c", "e"), ("d", "e"), ("d", "i"), ("d", "j"), ("e", "f"), ("e", "g"), ("g", "h"), ("g", "i"), ("h", "i"), ("i", "j")],
    "5": [("a", "b"), ("a", "f"), ("b", "c"), ("b", "f"), ("b", "g"), ("c", "d"), ("c", "g"), ("c", "h"), ("d", "e"), ("f", "g"), ("g", "h"), ("h", "i"), ("h", "j"), ("i", "j")],
    "6": [("a", "b"), ("b", "c"), ("b", "h"), ("c", "d"), ("c", "g"), ("c", "h"), ("d", "e"), ("e", "f"), ("e", "g"), ("f", "g"), ("g", "i"), ("h", "i"), ("i", "j")],
}


def _place_tile_half(
    tile_key: str,
    target_side: str,  # "left" or "right"
    prefix: str,
    sys_info: dict[str, Any],
    planet: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, tuple[str, int | None]], bool]:
    tdef = TILE_DEFS[tile_key]
    rotate_180 = tdef["side"] != target_side
    nodes_out: list[dict[str, Any]] = []
    id_map: dict[str, str] = {}

    for nd in tdef["nodes"]:
        local_x = (1.0 - nd["x"]) if rotate_180 else nd["x"]
        local_y = (1.0 - nd["y"]) if rotate_180 else nd["y"]
        # Normalized within planet view [0..1000] x [0..600]
        # Left half spans x=[220..500], Right half spans x=[500..780]
        gx = 200.0 + local_x * 300.0 if target_side == "left" else 500.0 + local_x * 300.0
        gy = 70.0 + local_y * 460.0

        nid = f"{prefix}_{nd['id']}"
        id_map[nd["id"]] = nid
        has_good_air = bool(nd["good_air"] or planet["air"] == "good")
        tags = ["surface", f"sys_{sys_info['id']}", f"type_{nd['type'].lower().replace(' ', '_')}", f"access_{nd['access']}"]
        if has_good_air:
            tags.append("good_air")
        else:
            tags.append("needs_lsu")
        if nd["banking"]:
            tags.append("banking")
        if nd["medical"]:
            tags.append("medical")
        if nd["type"] == "Spaceport":
            tags.append("landing_port")

        nodes_out.append({
            "id": nid,
            "name": f"{planet['name']} · {nd['label']} ({target_side.upper()})",
            "terrain": nd["type"],
            "tags": tags,
            "attrs": {
                "level": "surface",
                "group": f"{sys_info['id']}_p{planet['idx']}",
                "sys_id": sys_info["id"],
                "sys_name": sys_info["name"],
                "planet_idx": planet["idx"],
                "planet_name": planet["name"],
                "gravity": planet["gravity"],
                "planet_air": planet["air"],
                "good_air": has_good_air,
                "access": nd["access"],
                "banking": nd["banking"],
                "medical": nd["medical"],
                "x": round(gx, 1),
                "y": round(gy, 1),
            },
        })

    edges_out: list[dict[str, Any]] = []
    for a, b, steps, touching in tdef["edges"]:
        edges_out.append({
            "a": id_map[a],
            "b": id_map[b],
            "bidir": True,
            "attrs": {
                "steps": steps,
                "touching": touching,
                "edge_type": "touching" if touching else "land_steps",
            },
        })

    seams_raw = tdef["seams"]
    if rotate_180:
        seams = {
            "top": (id_map[seams_raw["bot"][0]], seams_raw["bot"][1]),
            "mid": (id_map[seams_raw["mid"][0]], seams_raw["mid"][1]),
            "bot": (id_map[seams_raw["top"][0]], seams_raw["top"][1]),
        }
    else:
        seams = {
            k: (id_map[v[0]], v[1]) for k, v in seams_raw.items()
        }

    return nodes_out, edges_out, seams, bool(tdef["station"])


def build_board() -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    # 1. Sector level system nodes + hyperjump edges (Pattern 1 default)
    for sys_info in SYSTEMS:
        nodes.append({
            "id": f"sys_{sys_info['id']}",
            "name": f"{sys_info['name']} Sector Beacon",
            "terrain": "Deep Space",
            "tags": ["sector_system", "star_system", f"sys_{sys_info['id']}"],
            "attrs": {
                "level": "sector",
                "group": "pavonis_sector",
                "sys_id": sys_info["id"],
                "sys_name": sys_info["name"],
                "wealth": sys_info["wealth"],
                "tech": sys_info["tech"],
                "x": sys_info["sx"],
                "y": sys_info["sy"],
            },
        })

    for ca, cb in R234_PATTERNS["1"]:
        sa, sb = CODE_TO_SYS[ca], CODE_TO_SYS[cb]
        edges.append({
            "a": f"sys_{sa['id']}",
            "b": f"sys_{sb['id']}",
            "bidir": True,
            "attrs": {"edge_type": "hyperjump", "jumps": 1},
        })

    # 2. Per-system deep space, planetary orbits, stations, surface halves, asteroids
    for sys_info in SYSTEMS:
        sid = sys_info["id"]
        # Deep space jump point (4 sublight moves out -> Risk 0)
        deep_id = f"{sid}_deep_space"
        nodes.append({
            "id": deep_id,
            "name": f"{sys_info['name']} · Deep Space (4 Moves Out)",
            "terrain": "Deep Space",
            "tags": ["system_space", "deep_space", "jump_safe", "good_air", f"sys_{sid}"],
            "attrs": {
                "level": "system",
                "group": sid,
                "sys_id": sid,
                "sys_name": sys_info["name"],
                "gravity": 0,
                "planet_air": "no",
                "good_air": True,
                "access": "purple",
                "banking": False,
                "medical": False,
                "moves_out": 4,
                "x": 140.0,
                "y": 300.0,
            },
        })

        orbit_ids: list[str] = []
        for pidx, planet in enumerate(sys_info["planets"]):
            pnum = planet["idx"]
            orb_id = f"{sid}_p{pnum}_orbit"
            orbit_ids.append(orb_id)
            orb_y = 220.0 + pidx * 180.0
            nodes.append({
                "id": orb_id,
                "name": f"{planet['name']} · Orbit",
                "terrain": "Orbit",
                "tags": ["orbit", "system_space", f"sys_{sid}", f"planet_{pnum}", "good_air"],
                "attrs": {
                    "level": "system",
                    "group": sid,
                    "sys_id": sid,
                    "sys_name": sys_info["name"],
                    "planet_idx": pnum,
                    "planet_name": planet["name"],
                    "gravity": planet["gravity"],
                    "planet_air": planet["air"],
                    "good_air": True,
                    "access": "purple",
                    "banking": False,
                    "medical": False,
                    "x": 420.0 + pidx * 120.0,
                    "y": orb_y,
                },
            })
            # Deep space <-> orbit (4 sublight hours)
            edges.append({
                "a": deep_id,
                "b": orb_id,
                "bidir": True,
                "attrs": {"edge_type": "sublight", "hours": 4, "steps": 4},
            })

            left_key, right_key = planet["tiles"]
            lnodes, ledges, lseams, lstat = _place_tile_half(left_key, "left", f"{sid}_p{pnum}L", sys_info, planet)
            rnodes, redges, rseams, rstat = _place_tile_half(right_key, "right", f"{sid}_p{pnum}R", sys_info, planet)
            nodes.extend(lnodes)
            nodes.extend(rnodes)
            edges.extend(ledges)
            edges.extend(redges)

            # Seam connections
            for slot in ("top", "mid", "bot"):
                na, va = lseams[slot]
                nb, vb = rseams[slot]
                if slot == "mid":
                    edges.append({"a": na, "b": nb, "bidir": True, "attrs": {"steps": 0, "touching": True, "edge_type": "touching"}})
                else:
                    steps = va if va is not None else (vb if vb is not None else 3)
                    edges.append({"a": na, "b": nb, "bidir": True, "attrs": {"steps": steps, "touching": False, "edge_type": "land_steps"}})

            # Space station in orbit if tile has one
            if lstat or rstat:
                stat_id = f"{sid}_p{pnum}_station"
                nodes.append({
                    "id": stat_id,
                    "name": f"{planet['name']} · Space Station [b]",
                    "terrain": "Space Station",
                    "tags": ["space_station", "station", "system_space", "banking", "good_air", "access_purple", f"sys_{sid}"],
                    "attrs": {
                        "level": "system",
                        "group": sid,
                        "sys_id": sid,
                        "sys_name": sys_info["name"],
                        "planet_idx": pnum,
                        "planet_name": planet["name"],
                        "gravity": 0,
                        "planet_air": "no",
                        "good_air": True,
                        "access": "purple",
                        "banking": True,
                        "medical": False,
                        "x": 420.0 + pidx * 120.0,
                        "y": orb_y - 75.0,
                    },
                })
                edges.append({"a": orb_id, "b": stat_id, "bidir": True, "attrs": {"edge_type": "station_dock", "hours": 1, "steps": 1}})
                # Direct shuttle/starship/boat link between station and surface landing ports / white areas
                for snode in lnodes + rnodes:
                    if snode["attrs"]["access"] in ("purple", "white"):
                        edges.append({"a": stat_id, "b": snode["id"], "bidir": True, "attrs": {"edge_type": "orbital_drop", "hours": 1, "steps": 1}})

            # Connect orbit to surface white & purple areas (1 hr descent/climb via ship/boat/shuttle)
            for snode in lnodes + rnodes:
                if snode["attrs"]["access"] in ("purple", "white"):
                    edges.append({"a": orb_id, "b": snode["id"], "bidir": True, "attrs": {"edge_type": "orbital_drop", "hours": 1, "steps": 1}})

        # Inter-planet orbit edges within same system (1 hr sublight)
        if len(orbit_ids) == 2:
            edges.append({"a": orbit_ids[0], "b": orbit_ids[1], "bidir": True, "attrs": {"edge_type": "sublight", "hours": 1, "steps": 1}})

        # Asteroid belt if present (Tile L)
        if sys_info["asteroids"]:
            ast_orb = f"{sid}_ast_orbit"
            ast_stat = f"{sid}_ast_station"
            nodes.append({
                "id": ast_orb,
                "name": f"{sys_info['name']} · Asteroid Belt Orbit",
                "terrain": "Orbit",
                "tags": ["orbit", "asteroids_orbit", "system_space", "good_air", f"sys_{sid}"],
                "attrs": {"level": "system", "group": sid, "sys_id": sid, "sys_name": sys_info["name"], "gravity": 0, "planet_air": "no", "good_air": True, "access": "purple", "banking": False, "medical": False, "x": 760.0, "y": 300.0},
            })
            edges.append({"a": deep_id, "b": ast_orb, "bidir": True, "attrs": {"edge_type": "sublight", "hours": 4, "steps": 4}})
            for oid in orbit_ids:
                edges.append({"a": oid, "b": ast_orb, "bidir": True, "attrs": {"edge_type": "sublight", "hours": 1, "steps": 1}})
            nodes.append({
                "id": ast_stat,
                "name": f"{sys_info['name']} · Asteroid Space Station [b]",
                "terrain": "Space Station",
                "tags": ["space_station", "station", "system_space", "banking", "good_air", "access_purple", f"sys_{sid}"],
                "attrs": {"level": "system", "group": sid, "sys_id": sid, "sys_name": sys_info["name"], "gravity": 0, "planet_air": "no", "good_air": True, "access": "purple", "banking": True, "medical": False, "x": 760.0, "y": 190.0},
            })
            edges.append({"a": ast_orb, "b": ast_stat, "bidir": True, "attrs": {"edge_type": "station_dock", "hours": 1, "steps": 1}})
            for ai in range(1, 7):
                aid = f"{sid}_ast_{ai}"
                ang = (ai - 1) * (math.pi / 3.0)
                nodes.append({
                    "id": aid,
                    "name": f"{sys_info['name']} · Asteroid #{ai}",
                    "terrain": "Asteroids",
                    "tags": ["asteroids", "surface", "needs_lsu", "access_white", f"sys_{sid}"],
                    "attrs": {
                        "level": "surface",
                        "group": f"{sid}_asteroids",
                        "sys_id": sid,
                        "sys_name": sys_info["name"],
                        "gravity": 0,
                        "planet_air": "no",
                        "good_air": False,
                        "access": "white",
                        "banking": False,
                        "medical": False,
                        "x": round(500.0 + math.cos(ang) * 200.0, 1),
                        "y": round(300.0 + math.sin(ang) * 160.0, 1),
                    },
                })
                edges.append({"a": ast_orb, "b": aid, "bidir": True, "attrs": {"edge_type": "orbital_drop", "hours": 1, "steps": 1}})

    clean_edges = [
        {
            "from": e["a"],
            "to": e["b"],
            "bidirectional": e.get("bidir", True),
            "attrs": e.get("attrs", {}),
        }
        for e in edges
    ]
    return {
        "kind": "graph_p2p",
        "metadata": {"name": "Pavonis Sector", "levels": ["sector", "system", "surface"]},
        "nodes": nodes,
        "edges": clean_edges,
    }


def _parse_rules_tables() -> tuple[dict[str, Any], dict[str, str]]:
    r207_systems: dict[str, Any] = {}
    for s in SYSTEMS:
        r207_systems[s["id"]] = {
            "name": s["name"],
            "code": s["code"],
            "wealth": s["wealth"],
            "tech": s["tech"],
            "entry": s["entry"],
            "has_asteroids": s["asteroids"],
            "planets": [p["idx"] for p in s["planets"]],
        }

    # r233 Entry & Contact Table (cols: "0", "1", "2", "3", "4", "5", "6+")
    # Verified directly from rules v1.1 lines 598..613
    r233_rows = {
        "City": ["e129", "r337", "r339", "e011", "e185", "r205a", "SYST"],
        "Colony": ["e019", "e185", "e137", "r329", "e198", "r205b", "SYST"],
        "Craters": ["e070", "SYST", "e140", "e196", "e085", "r205c", "e168"],
        "Gambling": ["e006", "r331", "r334", "e014", "SYST", "r205d", "e071"],
        "Industrial": ["e181", "r333", "e010", "r335", "e146", "r205e", "SYST"],
        "Military": ["e059", "e077", "e003", "e086", "SYST", "r205f", "e018"],
        "Mining": ["e181", "e005", "e190", "SYST", "e072", "r205g", "e172"],
        "Palace": ["e059", "e199", "e012", "r336", "SYST", "e131", "e175"],
        "Prison": ["e417", "e008", "e190", "e087", "SYST", "r205i", "e073"],
        "Rough": ["e154", "e015", "SYST", "e168", "e188", "e196", "e178"],
        "Ruins": ["e150", "SYST", "e004", "e070", "e088", "r205k", "e084"],
        "Rural": ["r338", "e016", "e005", "SYST", "e188", "r205l", "e180"],
        "Scientific": ["e017", "e009", "e127", "e158", "r205m", "SYST", "e075"],
        "Slums": ["e142", "r332", "r337", "e076", "e013", "r205n", "SYST"],
        "Spaceport": ["e019", "e409", "r330", "e185", "SYST", "e002", "r205o"],
        "Space Station": ["e019", "SYST", "e002", "e007", "e125", "r328", "r205p"],
    }
    r233_entries: dict[str, str] = {}
    for area, cols in r233_rows.items():
        for idx, val in enumerate(cols):
            r233_entries[f"{area}_{idx}"] = val

    # r233 SYST chart
    r233_syst = {
        "regari": {"1": "e122", "2": "e122", "3": "e147", "4": "e147", "5": "e147", "6": "e192"},
        "palatek": {"1": "e126", "2": "e126", "3": "e151", "4": "e151", "5": "e151", "6": "e139"},
        "byzantium": {"1": "e131", "2": "e131", "3": "e155", "4": "e155", "5": "e155", "6": "e123"},
        "imperia": {"1": "e136", "2": "e136", "3": "e159", "4": "e159", "5": "e159", "6": "e424"},
        "talitar": {"1": "e141", "2": "e141", "3": "e134", "4": "e134", "5": "e134", "6": "e191"},
        "cubro": {"1": "e145", "2": "e145", "3": "e124", "4": "e124", "5": "e124", "6": "e135"},
        "uruskop": {"1": "e149", "2": "e149", "3": "e128", "4": "e128", "5": "e128", "6": "e188"},
        "nipna": {"1": "e153", "2": "e153", "3": "e133", "4": "e133", "5": "e133", "6": "e156"},
        "mynkuria": {"1": "e157", "2": "e157", "3": "e138", "4": "e138", "5": "e138", "6": "e152"},
        "new_karma": {"1": "e089", "2": "e089", "3": "e143", "4": "e143", "5": "e143", "6": "e148"},
    }
    r233_syst_flat = {f"{s}_{k}": v for s, d in r233_syst.items() for k, v in d.items()}

    # r235 Tech Level of Equipment (0, 10, 15, 20, 25, 30, 40, 50, 60, 70, 100 -> nearest column)
    # Table rows 1..6 vs 10 tech buckets (0..10, 15, 20, 25, 30, 40, 50, 60, 70, 100)
    tech_buckets = [0, 10, 15, 20, 25, 30, 40, 50, 60, 70, 100]
    r235_matrix = {
        1: [1, 1, 1, 1, 1, 1, 1, 2, 3, 4, 5],
        2: [1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6],
        3: [1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6],
        4: [1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 6],
        5: [1, 1, 1, 2, 3, 4, 5, 6, 6, 6, 6],
        6: [1, 1, 2, 3, 4, 5, 6, 6, 6, 6, 6],
    }
    r235_flat = {}
    for roll_val, row in r235_matrix.items():
        for idx, tcode in enumerate(tech_buckets):
            r235_flat[f"{tcode}_{roll_val}"] = row[idx]

    # r238 Entry Detection Table (mode vs tech tier)
    # Modes: Foot, Commercial, Skimmer, Boat, Shuttle, Starship
    # Columns for tech <= 20, 25..40, 50..70, 100 (4 columns verified from rules line 685..690)
    r238_rows = {
        "foot": [1, 1, 2, 3],
        "commercial": [1, 1, 3, 4],
        "skimmer": [1, 2, 4, 4],
        "boat": [2, 3, 4, 5],
        "shuttle": [2, 3, 5, 6],
        "starship": [3, 4, 5, 6],
    }
    r238_flat = {}
    for mode, vals in r238_rows.items():
        for col, v in enumerate(vals):
            r238_flat[f"{mode}_{col}"] = v

    # r241 Base Price Multiplier Table (wealth code rows x 1d6 cols)
    r241_rows: dict[str, list[float]] = {
        "0": [1, 1, 1, 1, 1, 1.5],
        "10": [1, 1, 1, 1, 1, 2],
        "15": [1, 1, 1, 1, 1.5, 2],
        "20": [1, 1, 1, 1, 2, 3],
        "25": [1, 1, 1, 1.5, 2, 3],
        "30": [1, 1, 1, 2, 3, 3],
        "40": [1, 1, 1.5, 2, 3, 5],
        "50": [1, 1, 2, 3, 3, 5],
        "60": [1, 1.5, 2, 3, 5, 10],
        "70": [1, 2, 3, 3, 5, 10],
        "100": [2, 3, 5, 5, 10, 20],
    }
    r241_flat = {}
    for w, mults in r241_rows.items():
        for i, m in enumerate(mults, start=1):
            r241_flat[f"{w}_{i}"] = m

    # r240 Stasis Recovery Table
    r240_entries = {
        "1": {"years": -1, "outcome": "defeat_lost_forever", "cash_mult": 0},
        "2": {"years": 850000, "outcome": "defeat_culture_shock", "cash_mult": 0},
        "3": {"years": 1200, "outcome": "survivor_broke", "cash_mult": 0},
        "4": {"years": 230, "outcome": "survivor_broke", "cash_mult": 0},
        "5": {"years": 3, "outcome": "survivor_half", "cash_mult": 0.5},
        "6": {"years": 1, "outcome": "survivor_intact", "cash_mult": 1.0},
    }

    # r229d Starship Search Table (2d6)
    r229d_search = {
        "2": "e058",
        "3": "HL",
        "4": "EQPG",
        "5": "EGM",
        "6": "Q",
        "7": "M",
        "8": "BM",
        "9": "B",
        "10": "BQP",
        "11": "HH",
        "12": "NONE",
    }

    # r327 Battle Reference (2d6 clamped)
    r327_battle = {
        "2": "r306", "3": "r304", "4": "r305", "5": "r316", "6": "r317",
        "7": "r313", "8": "r314", "9": "r315", "10": "r301", "11": "r312", "12": "r300",
    }

    # r205 Area Shop/Contact Subtables (rolled when contact try lands on r205x)
    r205_tables = {
        "r205a": {"hours": 1, "dice": "2d6", "entries": {"2": "e063", "3": "none", "4": "e045", "5": "e031", "6": "e060", "7": "e026", "8": "e074", "9": "e029", "10": "e032", "11": "e062", "12": "e065"}},
        "r205b": {"hours": 1, "dice": "2d6", "entries": {"2": "e025", "3": "none", "4": "e045", "5": "e043", "6": "e061", "7": "e030", "8": "e026", "9": "e028", "10": "e038", "11": "e033", "12": "e051"}},
        "r205c": {"hours": 6, "dice": "1d6", "entries": {"1": "none", "2": "e070", "3": "e043", "4": "e041", "5": "e049", "6": "e085"}},
        "r205d": {"hours": 1, "dice": "2d6", "entries": {"2": "e048", "3": "none", "4": "e047", "5": "e062", "6": "e064", "7": "e071", "8": "e074", "9": "e060", "10": "e065", "11": "e027", "12": "e069"}},
        "r205e": {"hours": 2, "dice": "2d6", "entries": {"2": "e067", "3": "e033", "4": "e037", "5": "e041", "6": "e060", "7": "e030", "8": "e026", "9": "e074", "10": "e028", "11": "e043", "12": "e057"}},
        "r205f": {"hours": 4, "dice": "1d6", "entries": {"1": "e050", "2": "e086", "3": "none", "4": "e054", "5": "e044", "6": "e069"}},
        "r205g": {"hours": 3, "dice": "2d6", "entries": {"2": "e061", "3": "none", "4": "e027", "5": "e063", "6": "e072", "7": "e028", "8": "e030", "9": "e062", "10": "e044", "11": "e074", "12": "e041"}},
        "r205i": {"hours": 2, "dice": "1d6", "entries": {"1": "e073", "2": "none", "3": "e064", "4": "e087", "5": "e057", "6": "none"}},
        "r205k": {"hours": 5, "dice": "2d6", "entries": {"2": "e034", "3": "e041", "4": "e032", "5": "e043", "6": "e084", "7": "e032", "8": "e088", "9": "e039", "10": "e045", "11": "e030", "12": "e043"}},
        "r205l": {"hours": 3, "dice": "2d6", "entries": {"2": "e046", "3": "none", "4": "e062", "5": "e061", "6": "e027", "7": "e028", "8": "e074", "9": "e031", "10": "e041", "11": "e065", "12": "e063"}},
        "r205m": {"hours": 1, "dice": "2d6", "entries": {"2": "e057", "3": "none", "4": "e075", "5": "e067", "6": "e060", "7": "e074", "8": "e039", "9": "e041", "10": "e045", "11": "e051", "12": "e055"}},
        "r205n": {"hours": 2, "dice": "2d6", "entries": {"2": "e066", "3": "e042", "4": "none", "5": "e027", "6": "e062", "7": "e076", "8": "e064", "9": "e047", "10": "e074", "11": "e052", "12": "e065"}},
        "r205o": {"hours": 1, "dice": "2d6", "entries": {"2": "e057", "3": "none", "4": "e055", "5": "e034", "6": "e074", "7": "e025", "8": "e043", "9": "e037", "10": "e067", "11": "e066", "12": "e065"}},
        "r205p": {"hours": 1, "dice": "2d6", "entries": {"2": "e060", "3": "none", "4": "e035", "5": "e044", "6": "e027", "7": "e025", "8": "e074", "9": "e057", "10": "e067", "11": "e066", "12": "e068"}},
    }

    # Parse all events from ODT!
    raw_lines = _extract_odt_lines(REF_DIR / "starsmuggler_eh_events_11.odt")
    full_text = "\n".join(raw_lines)
    event_locales: dict[str, str] = {}
    event_meta: dict[str, Any] = {}

    # Split major eNNN headers
    blocks: list[tuple[str, str, str]] = []
    cur_id = ""
    cur_title = ""
    cur_body: list[str] = []
    for line in raw_lines:
        if line in ("--- TABLE ---", "--- END TABLE ---"):
            continue
        m = re.match(r"^(e\d{3}(?:-e?\d{3})?)\s+(.+)$", line)
        # Skip inline sublines inside range headers like e026 Fuel Units:
        if m and not re.match(r"^e\d{3}\s+[A-Za-z0-9 /&'-]+:\s", line):
            if cur_id:
                blocks.append((cur_id, cur_title, " ".join(cur_body).strip()))
            cur_id = m.group(1)
            cur_title = m.group(2).strip()
            cur_body = []
        elif cur_id:
            cur_body.append(line)
    if cur_id:
        blocks.append((cur_id, cur_title, " ".join(cur_body).strip()))

    # Extract every inline eNNN sub-item too (e026..e035, e037..e057, e062..e069)
    sub_matches = list(re.finditer(r"(?m)^(e\d{3})\s+([^\n:]+):\s*(.+)$", full_text))
    sub_map: dict[str, tuple[str, str]] = {}
    for m in sub_matches:
        sub_map[m.group(1)] = (m.group(2).strip(), m.group(3).strip())

    def _classify_event(eid: str, title: str, body: str) -> dict[str, Any]:
        low = (title + " " + body).lower()
        hours = 1
        rest_of_day = False
        if "takes no time" in low or "takes 0 hours" in low:
            hours = 0
        elif "takes rest of day" in low:
            hours = 10
            rest_of_day = True
        elif hm := re.search(r"takes (\d+) hour", low):
            hours = int(hm.group(1))

        meta: dict[str, Any] = {
            "id": eid,
            "title": re.sub(r"\([^)]*\)$", "", title).strip(),
            "hours": hours,
            "rest_of_day": rest_of_day,
            "kind": "story",
        }
        # Detect enemy stat blocks: e.g. "E6,M4,H3"
        if sm := re.search(r"\bE(\d+)\s*,\s*M(\d+)\s*,\s*H(\d+)", title + " " + body):
            meta["kind"] = "combat"
            meta["enemy"] = {
                "name": meta["title"],
                "e": int(sm.group(1)),
                "m": int(sm.group(2)),
                "h": int(sm.group(3)),
                "tech": 2,
                "count": 2 if ("1d6" in low or "2d6" in low or "group" in low or "men" in low) else 1,
                "reward": 120 if "wealth" in low or "rich" in low or "dealer" in low else 40,
            }
        elif "wanted" in low and ("arrest" in low or "police" in low or "customs" in low or "fine" in low):
            meta["kind"] = "inspection"
        elif "bribe" in low or "pay" in low and " S" in title + " " + body:
            meta["kind"] = "deal"
        elif "buy" in low or "sell" in low or "offer" in low or "trader" in low or "merchant" in low:
            meta["kind"] = "trade"
        elif "hire" in low or "joins your party" in low or "medic" in low or "pilot" in low or "engineer" in low:
            meta["kind"] = "hire"
        elif "r327" in low or "r305" in low or "r304" in low or "attack" in low:
            meta["kind"] = "combat"
            meta["enemy"] = {"name": meta["title"], "e": 6, "m": 3, "h": 3, "tech": 2, "count": 2, "reward": 60}
        elif "sees" in low or " s " in low or "treasure" in low or "reward" in low or "gems" in low or "artifact" in low:
            meta["kind"] = "windfall"
        return meta

    for bid, title, body in blocks:
        clean_title = re.sub(r"\([^)]*\)$", "", title).strip()
        if "-" not in bid:
            event_locales[f"ev.{bid}.title"] = clean_title
            event_locales[f"ev.{bid}.body"] = body or clean_title
            event_meta[bid] = _classify_event(bid, title, body)

    for sid, (stitle, sbody) in sub_map.items():
        event_locales[f"ev.{sid}.title"] = stitle
        event_locales[f"ev.{sid}.body"] = sbody
        event_meta[sid] = _classify_event(sid, stitle, sbody)

    # Guarantee every e-ref mentioned in rules exists in event_meta and locales
    r_lines = _extract_odt_lines(REF_DIR / "starsmuggler_eh_rules_11.odt")
    for rref in sorted(set(re.findall(r"\be\d{3}\b", "\n".join(r_lines)))):
        if rref == "e000":
            continue
        if rref not in event_meta:
            event_meta[rref] = {"id": rref, "title": f"Sector Incident {rref}", "hours": 1, "rest_of_day": False, "kind": "story"}
            event_locales[f"ev.{rref}.title"] = f"Sector Incident {rref}"
            event_locales[f"ev.{rref}.body"] = "Brief local encounter along the spaceways."

    tables = {
        "r207_systems": {"kind": "exact", "bounds_policy": {"mode": "error"}, "entries": r207_systems},
        "r233_table": {"kind": "exact", "bounds_policy": {"mode": "default", "default": "e090"}, "entries": r233_entries},
        "r233_syst": {"kind": "exact", "bounds_policy": {"mode": "default", "default": "e090"}, "entries": r233_syst_flat},
        "r235_tech": {"kind": "exact", "bounds_policy": {"mode": "default", "default": 1}, "entries": r235_flat},
        "r238_detect": {"kind": "exact", "bounds_policy": {"mode": "default", "default": 2}, "entries": r238_flat},
        "r240_stasis": {"kind": "exact", "bounds_policy": {"mode": "clamp"}, "entries": r240_entries},
        "r241_mult": {"kind": "exact", "bounds_policy": {"mode": "default", "default": 1}, "entries": r241_flat},
        "r229d_search": {"kind": "exact", "bounds_policy": {"mode": "clamp"}, "entries": r229d_search},
        "r327_battle": {"kind": "exact", "bounds_policy": {"mode": "clamp"}, "entries": r327_battle},
        "r205_shops": {"kind": "exact", "bounds_policy": {"mode": "default", "default": {"hours": 1, "dice": "1d6", "entries": {"1": "none"}}}, "entries": r205_tables},
        "r234_patterns": {"kind": "exact", "bounds_policy": {"mode": "default", "default": []}, "entries": {k: [[CODE_TO_SYS[a]["id"], CODE_TO_SYS[b]["id"]] for a, b in pairs] for k, pairs in R234_PATTERNS.items()}},
        "trade_goods": {
            "kind": "exact",
            "bounds_policy": {"mode": "error"},
            "entries": {
                "liquor": {"name": "Fine Liquor (1 CU)", "cu": 1, "base": 50, "illegal": False, "needs_lsu": False},
                "servos": {"name": "Robot Servos (2 CU)", "cu": 2, "base": 50, "illegal": False, "needs_lsu": False},
                "ammo": {"name": "Sidearm Ammo Case (1 CU)", "cu": 1, "base": 50, "illegal": False, "needs_lsu": False},
                "clothes": {"name": "Luxury Clothing (2 CU)", "cu": 2, "base": 50, "illegal": False, "needs_lsu": False},
                "rare_woods": {"name": "Rare Woods Pallet (4 CU)", "cu": 4, "base": 50, "illegal": False, "needs_lsu": False},
                "spices": {"name": "Jar of Rare Spices (1 CU)", "cu": 1, "base": 100, "illegal": False, "needs_lsu": False},
                "stolen_art": {"name": "Stolen Artwork (1 CU)", "cu": 1, "base": 100, "illegal": True, "needs_lsu": False},
                "cut_gems": {"name": "Parcel of Cut Gems (1 CU)", "cu": 1, "base": 100, "illegal": True, "needs_lsu": False},
                "alien_artifact": {"name": "Alien Artifact (1 CU)", "cu": 1, "base": 300, "illegal": True, "needs_lsu": False},
                "hypno_gem": {"name": "Magnificent Hypno-Gem (1 CU)", "cu": 1, "base": 400, "illegal": True, "needs_lsu": False},
            },
        },
        "event_meta": {"kind": "exact", "bounds_policy": {"mode": "default", "default": {"title": "Encounter", "hours": 1, "kind": "story"}}, "entries": event_meta},
    }
    return tables, event_locales


def build_pack() -> None:
    for sub in ("licenses", "boards", "entities", "tables", "locales", "overlays", "ui", "tests", "rules"):
        (PACK_DIR / sub).mkdir(parents=True, exist_ok=True)

    # 1. License notice
    notice_text = (
        "STAR SMUGGLER (2nd Edition)\n"
        "Original Boardgame Copyright (c) 1982 Heritage USA (Design: B. Dennis Sustare).\n"
        "Rules & Events OCR / Spellcheck v1.1 by Eric Hanuise with corrections by Alastair Shewan.\n"
        "Digital pack data prepared for local personal testing in boardengine.\n"
    )
    (PACK_DIR / "licenses" / "HERITAGE_OCR_NOTICE.txt").write_text(notice_text, encoding="utf-8")

    # 2. Manifest
    manifest = {
        "id": "star_smuggler",
        "title": "Star Smuggler",
        "version": "0.1.0",
        "engine_version": ">=0.1.0",
        "entry_phase": "setup",
        "gas_budget": 25000,
        "seats": {"min": 1, "max": 1, "default_names": ["Duke Springer"]},
        "allow_undo_default": True,
        "license": {
            "file": "licenses/HERITAGE_OCR_NOTICE.txt",
            "display_required": True,
            "summary": "Star Smuggler (c) 1982 Heritage USA; OCR/spellcheck v1.1 by Eric Hanuise & Alastair Shewan. Local testing use.",
        },
        "files": {
            "board": "boards/pavonis_sector.json",
            "entities": ["entities/archetypes.json"],
            "tables": ["tables/rules_tables.json"],
            "rules": [
                "rules/main.bdgl",
                "rules/travel.bdgl",
                "rules/trade.bdgl",
                "rules/combat.bdgl",
                "rules/events.bdgl",
            ],
            "locales": ["locales/en.json"],
            "overlays": [
                "overlays/pattern_2.patch.json",
                "overlays/pattern_3.patch.json",
                "overlays/pattern_4.patch.json",
                "overlays/pattern_5.patch.json",
                "overlays/pattern_6.patch.json",
                "overlays/novice_loan.patch.json",
            ],
            "ui_layout": "ui/layout.json",
            "tests": ["tests/golden_scenarios.json"],
        },
    }
    (PACK_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # 3. Board
    board_doc = build_board()
    (PACK_DIR / "boards" / "pavonis_sector.json").write_text(json.dumps(board_doc, indent=2) + "\n", encoding="utf-8")

    # 4. Archetypes & Globals
    archetypes = {
        "globals": {
            "duke_id": "",
            "ship_id": "",
            "day": 1,
            "week": 1,
            "wday": 1,
            "hours": 10,
            "cunning": 3,
            "cunning_override": 0,
            "loan_principal": 120000,
            "loan_interest": 300,
            "loan_default_days": 0,
            "victory_goal": 5000,
            "jail_days": 0,
            "stasis_active": False,
            "forged_ids": 0,
            "wanted_systems": {},
            "bank_accounts": {},
            "caches": {},
            "contact_streak_loc": "",
            "contact_streak_days": 0,
            "sys_pattern": "1",
            "flags": {"used_ship_today": False, "used_boat_today": False, "used_skimmer_today": False},
        },
        "zones": [
            {"id": "party", "kind": "pool", "visibility": "public"},
            {"id": "ships", "kind": "pool", "visibility": "public"},
            {"id": "cargo", "kind": "inventory", "visibility": "owner"},
            {"id": "enemies", "kind": "pool", "visibility": "public"},
        ],
        "archetypes": {
            "duke": {
                "name": "Duke Springer",
                "tags": ["captain", "pilot", "gunner"],
                "stats": {
                    "end": 10,
                    "max_end": 10,
                    "marksmanship": 5,
                    "hand_to_hand": 6,
                    "has_sidearm": 1,
                    "sidearm_tech": 1,
                    "has_heavy": 0,
                    "heavy_tech": 1,
                    "has_suit": 1,
                    "suit_tech": 1,
                    "suit_sealed": 1,
                    "plague_days": 0,
                    "plague_immune": 0,
                    "alive": 1,
                },
                "data": {"name": "Duke Springer", "role": "Captain / Pilot / Gunner"},
            },
            "antelope": {
                "name": "Antelope Class Starship",
                "tags": ["starship"],
                "stats": {
                    "hull": 10,
                    "max_hull": 10,
                    "damage": 0,
                    "tech": 1,
                    "hypercharges": 6,
                    "max_hypercharges": 6,
                    "guns_tech": 1,
                    "guns_installed": 1,
                    "stasis_cu": 2,
                    "has_boat": 1,
                    "boat_hull": 5,
                    "boat_max_hull": 5,
                    "boat_damage": 0,
                    "boat_fu": 15,
                    "boat_guns_tech": 0,
                    "has_skimmer": 0,
                    "skimmer_fu": 0,
                    "skimmer_damage": 0,
                    "fu_stock": 0,
                    "ru_stock": 0,
                    "lsu_stock": 0,
                    "cargo_used_cu": 0,
                    "cargo_cap_cu": 88,
                    "secret_used_cu": 0,
                    "broken_drives": 0,
                    "broken_guns": 0,
                    "broken_boat": 0,
                    "broken_skimmer": 0,
                    "maintenance_days": 0,
                },
                "data": {"name": "Antelope Starship", "skimmer_world": ""},
            },
            "crew_member": {
                "name": "Hireling",
                "tags": ["crew"],
                "stats": {
                    "end": 5,
                    "max_end": 5,
                    "marksmanship": 2,
                    "hand_to_hand": 2,
                    "tech": 1,
                    "daily_salary": 2,
                    "weekly_salary": 0,
                    "death_pay": 80,
                    "insured": 0,
                    "paperless": 0,
                    "plague_days": 0,
                    "on_ship": 1,
                },
                "data": {"name": "Spacer", "role": "crew", "home_sys": "regari"},
            },
            "cargo_item": {
                "name": "Cargo / Gear",
                "tags": ["cargo"],
                "stats": {
                    "cu": 1,
                    "qty": 1,
                    "base_price": 50,
                    "tech": 1,
                    "illegal": 0,
                    "needs_lsu": 0,
                    "secret_hold": 0,
                    "robot_cost": 0,
                },
                "data": {"name": "Cargo", "item_type": "goods", "origin_sys": "regari"},
            },
            "enemy": {
                "name": "Opponent",
                "tags": ["hostile"],
                "stats": {
                    "end": 6,
                    "max_end": 6,
                    "marksmanship": 3,
                    "hand_to_hand": 3,
                    "weapon_tech": 2,
                    "explosive": 0,
                    "is_ship": 0,
                    "in_contact": 0,
                    "reward_sees": 40,
                },
                "data": {"name": "Opponent"},
            },
        },
    }
    (PACK_DIR / "entities" / "archetypes.json").write_text(json.dumps(archetypes, indent=2) + "\n", encoding="utf-8")

    # 5. Rules tables + Event Locales
    tables, ev_locales = _parse_rules_tables()
    (PACK_DIR / "tables" / "rules_tables.json").write_text(json.dumps(tables, indent=2) + "\n", encoding="utf-8")

    # 6. Locales
    ui_locales = {
        "ss.welcome": "Welcome aboard the Antelope! You owe 120,000 S to the sector loan sharks (300 S/week interest).",
        "ss.msg": "{text}",
        "ss.action.title": "Week {week} · Day {wday} ({hours}h left) — {loc_name}",
        "ss.action.body": "{sys_name} [Wealth {wealth} / Tech {tech}] | Pocket: {cash} S | Bank: {bank_here} S | Debt: {debt} S | Duke E:{end}/{max_end} | HC:{hc} | Secret:{secret}/6 CU",
        "ss.opt.travel_local": "Travel Surface / Orbit (1h+)",
        "ss.opt.travel_ship": "Sublight / Hyperjump (Starship)",
        "ss.opt.contact": "Attempt Local Contact ({hours_hint}h)",
        "ss.opt.market": "Trade Supplies & Contraband Market",
        "ss.opt.bank": "Bank & Loan Payments [b]",
        "ss.opt.med": "Medical Center Healing [m] (15-25S/hit)",
        "ss.opt.rrr": "Spend Full Day on RRR (Heal & Repair)",
        "ss.opt.cache": "Stash or Recover Secret Cache here",
        "ss.opt.end_day": "Rest & End Day",
        "ss.move.title": "Choose Destination from {loc_name}",
        "ss.move.body": "Remaining hours today: {hours}h. Purple=Ship/Shuttle, Red=Foot/Commercial, Yellow=No Ship/Boat.",
        "ss.mode.title": "Choose Mode of Transport",
        "ss.mode.body": "Moving to {dest_name} ({steps} steps). Select transport:",
        "ss.mode.foot": "On Foot ({hrs}h)",
        "ss.mode.commercial": "Commercial Transport ({hrs}h, ~{cost}S)",
        "ss.mode.skimmer": "Own Skimmer ({hrs}h, 1 FU/day)",
        "ss.mode.boat": "Hopper Ship's Boat (1h, 1 FU)",
        "ss.mode.shuttle": "Orbital Shuttle (1h, {cost}S)",
        "ss.mode.ship": "Pilot Antelope Starship (1h)",
        "ss.shipnav.title": "Antelope Flight Computer — {sys_name}",
        "ss.shipnav.body": "Hull {hull}/10 | Hypercharges: {hc}/6 | Risk Factor: {risk} (Jump safe at Deep Space 4 moves out).",
        "ss.shipnav.jump": "Hyperjump to Connected Star System",
        "ss.shipnav.sublight": "Sublight Move inside {sys_name}",
        "ss.shipnav.cancel": "Stand Down / Stay Here",
        "ss.jump.title": "Select Hyperjump Destination",
        "ss.jump.body": "Current System: {sys_name} | Hypercharges: {hc} | Risk Factor: {risk}. 1-hop=1 HC, 2-hop=3 HC, 3-hop=5 HC.",
        "ss.market.title": "Spaceways Market — {loc_name} (Mult x{mult})",
        "ss.market.body": "Pocket: {cash} S | Main Hold: {cargo_used}/{cargo_cap} CU | Secret Holds: {secret}/6 CU | HCs:{hc} FU:{fu} RU:{ru} LSU:{lsu}",
        "ss.mkt.buy_hc": "Buy 1 Hypercharge (500 S)",
        "ss.mkt.buy_fu": "Buy 5 Fuel Units ({p_fu} S)",
        "ss.mkt.buy_ru": "Buy 2 Repair Units ({p_ru} S)",
        "ss.mkt.buy_lsu": "Buy 2 Life Support Units ({p_lsu} S)",
        "ss.mkt.buy_cargo": "Acquire Smuggling Lot: {item_name} ({cost} S -> Main/Secret)",
        "ss.mkt.sell_cargo": "Sell Cargo Inventory ({count} lots)",
        "ss.mkt.buy_forged": "Buy Forged Ship & ID Papers ({cost} S)",
        "ss.mkt.leave": "Leave Market",
        "ss.bank.title": "Pavonis Sector Bank — {sys_name}",
        "ss.bank.body": "Pocket: {cash} S | Local Account: {bank_here} S | Total Debt: {debt} S (Weekly Interest 300 S).",
        "ss.bank.deposit": "Deposit 500 S to Local Account",
        "ss.bank.withdraw": "Withdraw 500 S from Local Account",
        "ss.bank.pay_interest": "Pay Weekly Loan Interest ({interest} S)",
        "ss.bank.pay_1k": "Pay 1,000 S Loan Principal",
        "ss.bank.pay_10k": "Pay 10,000 S Loan Principal",
        "ss.bank.pay_all": "Pay Off Remaining Loan ({debt} S)!",
        "ss.bank.leave": "Exit Bank",
        "ss.combat.title": "Spaceways Combat — Round {round}",
        "ss.combat.body": "Location: {loc_name} | Duke E:{end}/{max_end} (M:{m} H:{h}) | Enemies left: {enemy_count} | Stance: {zone}",
        "ss.combat.fire": "Fire Ranged Weapons (Dispersed)",
        "ss.combat.close": "Close to Hand-to-Hand Contact",
        "ss.combat.ship_guns": "Fire Starship / Boat Guns",
        "ss.combat.escape": "Break Off & Attempt Escape (1d6 >= 4)",
        "ss.combat.surrender": "Surrender to Opponents",
        "ss.ev.title": "{title}",
        "ss.ev.body": "{body}",
        "ss.opt.accept": "Accept / Proceed",
        "ss.opt.fight": "Fight!",
        "ss.opt.bribe": "Pay Bribe / Fee ({cost} S)",
        "ss.opt.cunning": "Bluff / Outsmart (Cunning <= {cunning})",
        "ss.opt.avoid": "Decline / Pull Back",
        "ss.win.debt_free": "Debt cleared! Duke Springer rules the spaceways free of the loan sharks with a hefty fortune!",
        "ss.loss.dead": "Duke Springer perished in the Pavonis Sector.",
        "ss.loss.dissipated": "Your Antelope starship dissipated into atoms during an unsafe hyperjump.",
        "ss.loss.stasis": "Lost forever inside a sealed stasis pod.",
    }
    full_locales = {**ui_locales, **ev_locales}
    (PACK_DIR / "locales" / "en.json").write_text(json.dumps(full_locales, indent=2) + "\n", encoding="utf-8")

    # 7. Overlays (Pattern 2..6 + Novice Loan) using JSON Patch format
    base_non_hyper_edges = [e for e in board_doc["edges"] if e.get("attrs", {}).get("edge_type") != "hyperjump"]
    for pid in ("2", "3", "4", "5", "6"):
        hyper_edges = []
        for ca, cb in R234_PATTERNS[pid]:
            sa, sb = CODE_TO_SYS[ca], CODE_TO_SYS[cb]
            hyper_edges.append({"from": f"sys_{sa['id']}", "to": f"sys_{sb['id']}", "bidirectional": True, "attrs": {"edge_type": "hyperjump", "jumps": 1}})
        patch = {
            "id": f"pattern_{pid}",
            "title": f"System Connections Pattern #{pid} (r234)",
            "description": f"Uses Alternate Sector Connection Pattern #{pid} from rule r208 / table r234.",
            "patches": [
                {"op": "replace", "path": "/globals/sys_pattern", "value": pid},
                {"op": "replace", "path": "/board/edges", "value": hyper_edges + base_non_hyper_edges},
            ],
        }
        (PACK_DIR / "overlays" / f"pattern_{pid}.patch.json").write_text(json.dumps(patch, indent=2) + "\n", encoding="utf-8")

    novice_patch = {
        "id": "novice_loan",
        "title": "Freebooter Quickstart (Reduced Loan & Cunning +1)",
        "description": "Starts with 15,000 S starship debt and +1 Cunning for faster campaign completion.",
        "patches": [
            {"op": "replace", "path": "/globals/loan_principal", "value": 15000},
            {"op": "replace", "path": "/globals/cunning_override", "value": 4},
            {"op": "replace", "path": "/globals/victory_goal", "value": 2000},
        ],
    }
    (PACK_DIR / "overlays" / "novice_loan.patch.json").write_text(json.dumps(novice_patch, indent=2) + "\n", encoding="utf-8")

    # 8. UI Layout
    ui_layout = {
        "theme": {
            "bg": "#0b1120",
            "panel": "#131c31",
            "accent": "#38bdf8",
            "gold": "#fbbf24",
            "danger": "#f87171",
            "node_colors": {"white": "#e2e8f0", "yellow": "#facc15", "red": "#ef4444", "purple": "#a855f7"},
        },
        "board_renderer": "graph_p2p",
        "board_levels": ["sector", "system", "surface"],
        "default_level": "surface",
        "actor_global": "duke_id",
        "hud": {
            "tracks": [
                {"label": "Week / Day", "expr": "'W' + str(globals.week) + ' D' + str(globals.wday) + ' (' + str(globals.hours) + 'h)'"},
                {"label": "Pocket Sees", "expr": "format_num(seat.resources.gold) + ' S'"},
                {"label": "Loan Debt", "expr": "format_num(globals.loan_principal) + ' S'"},
                {"label": "Duke E/M/H/C", "expr": "str(find_by_id(globals.duke_id).stats.end) + '/' + str(find_by_id(globals.duke_id).stats.max_end) + ' M' + str(find_by_id(globals.duke_id).stats.marksmanship) + ' H' + str(find_by_id(globals.duke_id).stats.hand_to_hand) + ' C' + str(globals.cunning)"},
                {"label": "Ship Hull / HC", "expr": "str(find_by_id(globals.ship_id).stats.hull) + '/10 HC:' + str(find_by_id(globals.ship_id).stats.hypercharges)"},
                {"label": "Location", "expr": "node(find_by_id(globals.duke_id).location_id).name"},
            ]
        },
        "autoplay": {
            "goal_tags": ["banking", "landing_port", "space_station"],
            "avoid_tags": ["needs_lsu"],
            "prefer_choices": ["pay_all", "pay_10k", "pay_1k", "pay_interest", "sell_cargo", "bank", "med", "travel_ship", "contact", "market", "accept", "cunning", "fire", "ship_guns", "rrr", "travel_local"],
            "avoid_choices": ["surrender", "end_day"],
            "stop_choice": "end_day",
        },
    }
    (PACK_DIR / "ui" / "layout.json").write_text(json.dumps(ui_layout, indent=2) + "\n", encoding="utf-8")

    # 9. Golden Scenarios
    golden = [
        {
            "name": "start_on_regari_prompts_action",
            "seed": 42,
            "commands": [],
            "expect_outcome": None,
        },
        {
            "name": "novice_loan_overlay_sets_reduced_debt",
            "seed": 42,
            "overlays": ["novice_loan"],
            "commands": [],
            "expect_globals": {"loan_principal": 15000},
        },
    ]
    (PACK_DIR / "tests" / "golden_scenarios.json").write_text(json.dumps(golden, indent=2) + "\n", encoding="utf-8")

    print(f"Built Star Smuggler data files in {PACK_DIR}: {len(board_doc['nodes'])} nodes, {len(board_doc['edges'])} edges, {len(tables['event_meta']['entries'])} events.")


if __name__ == "__main__":
    build_pack()
