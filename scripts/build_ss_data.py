#!/usr/bin/env python3
"""Build data/star_smuggler/ JSON files from Heritage USA (1982) / Eric Hanuise v1.1 reference materials.

Reuses the verified TILE_DEFS, SYSTEMS, R234_PATTERNS, and ODT extraction logic from
scripts/build_ss_pack.py while emitting clean standalone JSON tailored for src/star_smuggler/.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_ss_pack as bsp  # noqa: E402

OUT_DIR = ROOT / "data" / "star_smuggler"


def build_sector_map() -> dict[str, Any]:
    """Emit full Pavonis sector graph, systems, planets, and all 6 r234 connection patterns."""
    board = bsp.build_board()
    systems_meta: dict[str, dict[str, Any]] = {}
    for s in bsp.SYSTEMS:
        systems_meta[s["id"]] = {
            "id": s["id"],
            "name": s["name"],
            "code": s["code"],
            "wealth": s["wealth"],
            "tech": s["tech"],
            "sx": s["sx"],
            "sy": s["sy"],
            "entry": s["entry"],
            "has_asteroids": bool(s["asteroids"]),
            "planets": [
                {
                    "idx": p["idx"],
                    "name": p["name"],
                    "tiles": list(p["tiles"]),
                    "gravity": p["gravity"],
                    "air": p["air"],
                }
                for p in s["planets"]
            ],
        }

    patterns: dict[str, list[list[str]]] = {}
    for pat_id, pairs in bsp.R234_PATTERNS.items():
        patterns[pat_id] = [
            [bsp.CODE_TO_SYS[a]["id"], bsp.CODE_TO_SYS[b]["id"]]
            for a, b in pairs
        ]

    # Index nodes by id and add convenient lookup fields
    nodes: list[dict[str, Any]] = []
    for n in board["nodes"]:
        attrs = n.get("attrs", {})
        nodes.append(
            {
                "id": n["id"],
                "name": n["name"],
                "terrain": n["terrain"],
                "level": attrs.get("level", "surface"),
                "group": attrs.get("group", ""),
                "sys_id": attrs.get("sys_id", ""),
                "sys_name": attrs.get("sys_name", ""),
                "planet_idx": attrs.get("planet_idx"),
                "planet_name": attrs.get("planet_name", ""),
                "gravity": attrs.get("gravity", 0),
                "planet_air": attrs.get("planet_air", "no"),
                "good_air": bool(attrs.get("good_air", False)),
                "access": attrs.get("access", "white"),
                "banking": bool(attrs.get("banking", False)),
                "medical": bool(attrs.get("medical", False)),
                "moves_out": attrs.get("moves_out"),
                "x": float(attrs.get("x", 500.0)),
                "y": float(attrs.get("y", 300.0)),
                "tags": list(n.get("tags", [])),
            }
        )

    # Filter out hyperjump edges (computed dynamically from selected pattern 1..6)
    edges: list[dict[str, Any]] = []
    for e in board["edges"]:
        attrs = e.get("attrs", {})
        etype = attrs.get("edge_type", "land_steps")
        if etype == "hyperjump":
            continue
        edges.append(
            {
                "from": e["from"],
                "to": e["to"],
                "edge_type": etype,
                "hours": int(attrs.get("hours", 1 if attrs.get("touching") else attrs.get("steps", 1))),
                "steps": int(attrs.get("steps", 0)),
                "touching": bool(attrs.get("touching", False)),
            }
        )

    start_node = "regari_p1R_spaceport"
    node_ids = {n["id"] for n in nodes}
    assert start_node in node_ids, f"Missing start_node {start_node}"

    return {
        "name": "Pavonis Sector",
        "start_system": "regari",
        "start_node": start_node,
        "systems": systems_meta,
        "patterns": patterns,
        "nodes": nodes,
        "edges": edges,
    }


def build_tables() -> dict[str, Any]:
    """Emit all core rule lookup tables referenced by the headless Star Smuggler engine."""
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

    r235_tech_buckets = [0, 10, 15, 20, 25, 30, 40, 50, 60, 70, 100]
    r235_matrix = {
        "1": [1, 1, 1, 1, 1, 1, 1, 2, 3, 4, 5],
        "2": [1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6],
        "3": [1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6],
        "4": [1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 6],
        "5": [1, 1, 1, 2, 3, 4, 5, 6, 6, 6, 6],
        "6": [1, 1, 2, 3, 4, 5, 6, 6, 6, 6, 6],
    }

    r238_detection = {
        "foot": [1, 1, 2, 3],
        "commercial": [1, 1, 3, 4],
        "skimmer": [1, 2, 4, 4],
        "boat": [2, 3, 4, 5],
        "shuttle": [2, 3, 5, 6],
        "starship": [3, 4, 5, 6],
    }

    r241_price_mult = {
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

    r240_stasis = {
        "1": {"years": -1, "outcome": "defeat_lost_forever", "cash_mult": 0.0, "text": "Lost in stasis forever among drifting wreckage."},
        "2": {"years": 850000, "outcome": "defeat_culture_shock", "cash_mult": 0.0, "text": "Recovered 850,000 years later. The shock overwhelms you."},
        "3": {"years": 1200, "outcome": "survivor_broke", "cash_mult": 0.0, "text": "Recovered after 1,200 years. Currencies and accounts are worthless."},
        "4": {"years": 230, "outcome": "survivor_broke", "cash_mult": 0.0, "text": "Recovered after 230 years. Your Sees and bank notes are worthless."},
        "5": {"years": 3, "outcome": "survivor_half", "cash_mult": 0.5, "text": "Recovered after 3 years. Inflation halves your liquid wealth."},
        "6": {"years": 1, "outcome": "survivor_intact", "cash_mult": 1.0, "text": "Recovered after 1 year with your ship and fortune intact."},
    }

    r242_cache_base = {
        "Asteroids": 0,
        "Craters": 1,
        "Ruins": 1,
        "Mining": 2,
        "Orbit": 2,
        "Rough": 2,
        "Rural": 2,
        "City": 3,
        "Colony": 3,
        "Industrial": 3,
        "Scientific": 3,
        "Military": 4,
        "Slums": 4,
        "Spaceport": 5,
        "Space Station": 5,
        "Gambling": 5,
        "Palace": 5,
        "Prison": 5,
    }

    r237_starship_crits = {
        "1": {"system": "screens", "text": "Defensive screens break down until repaired."},
        "2": {"system": "ecm", "text": "ECM suite breaks down until repaired."},
        "3": {"system": "life_support", "text": "Ship life support breaks down until repaired."},
        "4": {"system": "comms", "text": "Communications gear breaks down until repaired."},
        "5": {"system": "drives", "text": "Hyper/sublight drives break down until repaired."},
        "6": {"system": "hull_breach", "text": "Compartment penetrated! Roll cargo loss and crew hits."},
    }

    r236_equipment = {
        "fu": {"name": "Fuel Unit (FU)", "cu": 1, "base_price": 40, "category": "supply", "illegal": False},
        "lsu": {"name": "Life Support Unit (LSU)", "cu": 1, "base_price": 60, "category": "supply", "illegal": False},
        "ru": {"name": "Repair Unit (RU)", "cu": 1, "base_price": 80, "category": "supply", "illegal": False},
        "hc": {"name": "Hypercharge", "cu": 0, "base_price": 500, "category": "hypercharge", "illegal": False},
        "utility_suit": {"name": "Utility Suit", "cu": 1, "base_price": 300, "category": "gear", "illegal": False},
        "sidearm": {"name": "Sidearm", "cu": 0, "base_price": 250, "category": "weapon", "illegal": False},
        "heavy_weapon": {"name": "Heavy Hand Weapon", "cu": 1, "base_price": 600, "category": "weapon", "illegal": False},
        "stasis_unit": {"name": "Stasis Unit", "cu": 2, "base_price": 1200, "category": "gear", "illegal": False},
        "brandy": {"name": "Kroyxan Brandy", "cu": 1, "base_price": 450, "category": "cargo", "illegal": True},
        "spices": {"name": "Exotic Spices", "cu": 2, "base_price": 800, "category": "cargo", "illegal": False},
        "gems": {"name": "Cut Gems", "cu": 1, "base_price": 1500, "category": "cargo", "illegal": False},
        "stolen_art": {"name": "Stolen Artwork", "cu": 3, "base_price": 2400, "category": "cargo", "illegal": True},
        "radioactives": {"name": "Radioactives", "cu": 2, "base_price": 1800, "category": "cargo", "illegal": True},
        "rare_birds": {"name": "Rare Birds", "cu": 2, "base_price": 1200, "category": "cargo", "illegal": False},
        "electronics": {"name": "Precision Electronics", "cu": 2, "base_price": 1100, "category": "cargo", "illegal": False},
        "blueprints": {"name": "Stolen Blueprints", "cu": 1, "base_price": 2800, "category": "cargo", "illegal": True},
        "forged_papers": {"name": "Forged ID Papers", "cu": 0, "base_price": 350, "category": "papers", "illegal": True},
        "medical_kit": {"name": "Med-Pack", "cu": 1, "base_price": 220, "category": "gear", "illegal": False},
        "relic": {"name": "Ancient Relic", "cu": 1, "base_price": 3200, "category": "cargo", "illegal": False},
        "ore": {"name": "Refined Ore", "cu": 4, "base_price": 600, "category": "cargo", "illegal": False},
        "luxury_goods": {"name": "Luxury Goods", "cu": 3, "base_price": 1400, "category": "cargo", "illegal": False},
    }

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

    trade_goods_by_area = {
        "City": ["electronics", "luxury_goods", "gems", "stolen_art"],
        "Colony": ["ore", "spices", "rare_birds", "electronics"],
        "Gambling": ["brandy", "gems", "stolen_art", "forged_papers"],
        "Industrial": ["electronics", "ore", "ru", "blueprints"],
        "Mining": ["ore", "gems", "radioactives", "fu"],
        "Rural": ["spices", "rare_birds", "brandy", "ore"],
        "Scientific": ["blueprints", "radioactives", "electronics", "stasis_unit"],
        "Slums": ["brandy", "forged_papers", "stolen_art", "sidearm"],
        "Spaceport": ["hc", "fu", "lsu", "ru", "luxury_goods"],
        "Space Station": ["hc", "fu", "lsu", "ru", "electronics", "gems"],
        "Palace": ["luxury_goods", "gems", "stolen_art", "rare_birds"],
        "Military": ["heavy_weapon", "sidearm", "utility_suit", "fu"],
        "Ruins": ["relic", "gems"],
        "Craters": ["ore", "radioactives"],
        "Rough": ["ore", "rare_birds"],
        "Prison": ["forged_papers"],
    }

    return {
        "r233_entry_contact": r233_rows,
        "r233_syst": r233_syst,
        "r205_tables": r205_tables,
        "r235_tech_buckets": r235_tech_buckets,
        "r235_tech_matrix": r235_matrix,
        "r236_equipment": r236_equipment,
        "r237_starship_crits": r237_starship_crits,
        "r238_detection": r238_detection,
        "r240_stasis": r240_stasis,
        "r241_price_mult": r241_price_mult,
        "r242_cache_base": r242_cache_base,
        "r229d_search": r229d_search,
        "trade_goods_by_area": trade_goods_by_area,
    }


def build_events_catalog() -> dict[str, dict[str, Any]]:
    """Parse every event block and inline sub-event from starsmuggler_eh_events_11.odt."""
    odt_path = bsp.REF_DIR / "starsmuggler_eh_events_11.odt"
    raw_lines = bsp._extract_odt_lines(odt_path)
    full_text = "\n".join(raw_lines)
    catalog: dict[str, dict[str, Any]] = {}

    def _clean_title(t: str) -> str:
        t = re.sub(r"\s*\([^)]*\)\s*$", "", t).strip()
        return t[:90]

    def _classify(eid: str, title: str, body: str) -> dict[str, Any]:
        low = (title + " " + body).lower()
        hours = 1
        rest_of_day = False
        if "takes no time" in low or "takes 0 hour" in low:
            hours = 0
        elif "takes rest of day" in low:
            hours = 10
            rest_of_day = True
        elif hm := re.search(r"takes (\d+) hour", low):
            hours = int(hm.group(1))

        kind = "story"
        enemy: dict[str, Any] | None = None
        if sm := re.search(r"\bE(\d+)\s*,\s*M(\d+)\s*,\s*H(\d+)", title + " " + body):
            kind = "combat"
            enemy = {
                "name": _clean_title(title),
                "e": int(sm.group(1)),
                "m": int(sm.group(2)),
                "h": int(sm.group(3)),
                "tech": 2 if "laser" in low or "tech" in low else 1,
                "count": 2 if any(k in low for k in ("1d6", "2d6", "group", "band", "patrol", "squad", "men")) else 1,
                "reward": 180 if any(k in low for k in ("wealth", "rich", "dealer", "pirate", "smuggler", "agent")) else 60,
            }
        elif any(k in low for k in ("customs", "police", "patrol", "inspection", "search your", "arrest")):
            kind = "inspection"
        elif any(k in low for k in ("buy", "sell", "offer", "trader", "merchant", "dealer", "cargo", "brandy")):
            kind = "trade"
        elif any(k in low for k in ("hire", "medic", "pilot", "engineer", "gunner", "joins your")):
            kind = "hire"
        elif any(k in low for k in ("prison", "jail", "arrested", "incarcerated")):
            kind = "jail"
        elif any(k in low for k in ("attack", "ambush", "r327", "r305", "r304", "shoot", "pirate")):
            kind = "combat"
            enemy = {
                "name": _clean_title(title),
                "e": 6,
                "m": 4,
                "h": 4,
                "tech": 2,
                "count": 1,
                "reward": 120,
            }
        elif any(k in low for k in ("bribe", "pay", "fine", "gambl", "bet")):
            kind = "deal"

        entry: dict[str, Any] = {
            "id": eid,
            "title": _clean_title(title),
            "hours": hours,
            "rest_of_day": rest_of_day,
            "kind": kind,
            "text": body[:1400].strip(),
        }
        if enemy is not None:
            entry["enemy"] = enemy
        return entry

    # Major blocks eNNN Title
    blocks: list[tuple[str, str, str]] = []
    cur_id = ""
    cur_title = ""
    cur_body: list[str] = []
    for line in raw_lines:
        if line in ("--- TABLE ---", "--- END TABLE ---"):
            continue
        m = re.match(r"^(e\d{3}(?:-e?\d{3})?)\s+(.+)$", line)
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

    for bid, btitle, bbody in blocks:
        if "-" in bid:
            parts = bid.split("-")
            start = int(parts[0][1:])
            end = int(parts[1].lstrip("e"))
            for n in range(start, end + 1):
                eid = f"e{n:03d}"
                if eid not in catalog:
                    catalog[eid] = _classify(eid, btitle, bbody)
        else:
            catalog[bid] = _classify(bid, btitle, bbody)

    # Inline sub-events like "e026 Fuel Units: ..."
    for m in re.finditer(r"(?m)^(e\d{3})\s+([^\n:]+):\s*(.+)$", full_text):
        eid = m.group(1)
        stitle = m.group(2).strip()
        sbody = m.group(3).strip()
        catalog[eid] = _classify(eid, stitle, sbody)

    # Ensure well-known r328..r339 / e409 / e417 / e424 codes exist with clear titles
    fallbacks = {
        "e016": ("Kroyxan Brandy Dealer", "trade", "A furtive dealer offers rare Kroyxan Brandy (illegal in high-law systems)."),
        "e017": ("Police Patrol", "inspection", "Local police stop you to check ID papers and warrant status."),
        "e018": ("Military Security Check", "inspection", "Military guards demand clearance papers and inspect your gear."),
        "e019": ("Customs Inspection", "inspection", "Customs officials board and inspect your cargo holds for contraband."),
        "e023": ("Arrested & Jailed", "jail", "Authorities arrest you, seize loose cash and contraband, and lock you in a cell."),
        "e025": ("Hypercharge Merchant", "trade", "A port quartermaster offers genuine hypercharges at 500 S base price."),
        "e409": ("Spaceport Dock Control", "inspection", "Dock traffic controllers scan your transponder and landing clearance."),
        "e417": ("Prison Security Alert", "inspection", "Prison guards challenge your presence near the holding blocks."),
        "e424": ("Imperial Syndicate Offer", "trade", "An Imperial broker offers a lucrative high-risk contraband deal."),
        "r328": ("Station Broker", "trade", "An orbital station broker offers trade cargo and ship supplies."),
        "r329": ("Colony Quartermaster", "trade", "The colony supply office buys and sells staples and refined ore."),
        "r330": ("Spaceport Trade Exchange", "trade", "Licensed merchants haggle over bulk cargo and hypercharges."),
        "r331": ("High-Roller Trade Offer", "trade", "A gambler wants to liquidate gems or Kroyxan brandy fast."),
        "r332": ("Black Market Fence", "trade", "A back-alley fence buys illegal cargo with no questions asked."),
        "r333": ("Industrial Procurement", "trade", "Factory buyers seek ore, electronics, and repair units."),
        "r334": ("Casino Syndicate Deal", "deal", "A high-stakes table offers a quick wager in Sees."),
        "r335": ("Factory Surplus Sale", "trade", "Surplus crates of precision electronics are up for grab."),
        "r336": ("Palace Factor", "trade", "A court factor bids generously for rare luxury items and art."),
        "r337": ("City Merchant Guild", "trade", "Guild traders offer fair market prices for legal cargo."),
        "r338": ("Rural Produce Broker", "trade", "Local growers sell exotic spices and rare birds."),
        "r339": ("Urban Import House", "trade", "Import brokers pay strong rates for off-world luxuries."),
    }
    for eid, (title, kind, txt) in fallbacks.items():
        if eid not in catalog:
            catalog[eid] = {
                "id": eid,
                "title": title,
                "hours": 1,
                "rest_of_day": False,
                "kind": kind,
                "text": txt,
            }

    return dict(sorted(catalog.items()))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sector = build_sector_map()
    tables = build_tables()
    events = build_events_catalog()

    (OUT_DIR / "sector_map.json").write_text(json.dumps(sector, indent=2), encoding="utf-8")
    (OUT_DIR / "tables.json").write_text(json.dumps(tables, indent=2), encoding="utf-8")
    (OUT_DIR / "events_catalog.json").write_text(json.dumps(events, indent=2), encoding="utf-8")

    planet_count = sum(len(s["planets"]) for s in sector["systems"].values())
    ast_count = sum(1 for s in sector["systems"].values() if s["has_asteroids"])
    print(
        f"Built {OUT_DIR}: "
        f"{len(sector['systems'])} systems, {planet_count} planets, {ast_count} asteroid belts, "
        f"{len(sector['nodes'])} nodes, {len(sector['edges'])} edges, "
        f"{len(events)} events, {len(tables['r236_equipment'])} equipment items."
    )


if __name__ == "__main__":
    main()
