#!/usr/bin/env python3
"""Deterministic builder for the packs/barbarian_prince boardengine game pack."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PACK = ROOT / "packs" / "barbarian_prince"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_board() -> dict[str, Any]:
    hexes_raw = json.loads((DATA / "map_hexes.json").read_text(encoding="utf-8"))
    edges_raw = json.loads((DATA / "map_edges.json").read_text(encoding="utf-8"))

    nodes: list[dict[str, Any]] = []
    for hid, h in sorted(hexes_raw["hexes"].items()):
        structs = list(h.get("structures", []))
        tags = [h["terrain"], *structs]
        if h.get("has_oasis"):
            tags.append("oasis")
        if h.get("is_north_of_tragoth"):
            tags.append("north_of_tragoth")
        if h.get("is_partial"):
            tags.append("partial")
        if hid in ("0101", "1501"):
            tags.append("royal_city")
        if hid == "1212":
            tags.append("huldra_castle")
        if any(s in ("town", "castle", "temple") for s in structs):
            tags.append("settlement")
        if h.get("region"):
            tags.append(f"region:{h['region']}")
        nodes.append(
            {
                "id": hid,
                "terrain": h["terrain"],
                "name": h.get("name") or f"Hex {hid}",
                "tags": sorted(set(tags)),
                "attrs": {
                    "col": h["col"],
                    "row": h["row"],
                    "structures": structs,
                    "lord": h.get("lord"),
                    "has_oasis": bool(h.get("has_oasis")),
                    "is_north_of_tragoth": bool(h.get("is_north_of_tragoth")),
                    "is_partial": bool(h.get("is_partial")),
                },
            }
        )

    edge_map: dict[tuple[str, str], dict[str, Any]] = {}
    for rv in edges_raw.get("rivers", []):
        a, b = sorted((str(rv["a"]), str(rv["b"])))
        attrs = edge_map.setdefault((a, b), {"river": False, "road": False, "bridge": False})
        attrs["river"] = True
        if rv.get("has_bridge"):
            attrs["bridge"] = True
        if rv.get("name"):
            attrs["river_name"] = rv["name"]

    for rd in edges_raw.get("roads", []):
        a, b = sorted((str(rd["a"]), str(rd["b"])))
        attrs = edge_map.setdefault((a, b), {"river": False, "road": False, "bridge": False})
        attrs["road"] = True

    edges: list[dict[str, Any]] = []
    for (a, b), attrs in sorted(edge_map.items()):
        kind = "road" if attrs["road"] else ("bridge" if attrs["bridge"] else "river")
        edges.append({"from": a, "to": b, "kind": kind, "bidirectional": True, "attrs": attrs})

    return {
        "kind": "hex_flat_odd_q",
        "cols": int(hexes_raw.get("width", 20)),
        "rows": int(hexes_raw.get("height", 23)),
        "nodes": nodes,
        "edges": edges,
    }


def build_tables() -> tuple[dict[str, Any], dict[str, str]]:
    travel_raw = json.loads((DATA / "travel_tables.json").read_text(encoding="utf-8"))
    action_raw = json.loads((DATA / "action_tables.json").read_text(encoding="utf-8"))
    combat_raw = json.loads((DATA / "combat_table.json").read_text(encoding="utf-8"))
    treasure_raw = json.loads((DATA / "treasure_table.json").read_text(encoding="utf-8"))
    events_raw = json.loads((DATA / "events_catalog.json").read_text(encoding="utf-8"))["events"]

    tables: dict[str, Any] = {}
    locales: dict[str, str] = {}

    # Combat wounds table r220c: exact integer rows -1..20 with clamp bounds policy
    # Ensure contiguous range lookup keys (-1..20)
    wounds = combat_raw["wounds_by_total"]
    combat_entries: dict[str, Any] = {
        "..-1": {"1..6": 0},
        "0..1": {"1..6": 0},
    }
    for k, v in sorted(wounds.items(), key=lambda kv: int(kv[0])):
        combat_entries[str(k)] = {"1..6": int(v)}
    # Make standard full 2d6-modified-to-wounds table for integer lookup -2..25
    combat_1d: dict[str, int] = {"..-2": 0}
    sorted_pts = sorted((int(k), int(v)) for k, v in wounds.items())
    for idx in range(-1, 22):
        # Nearest <= pt if gaps exist
        val = 0
        for pt, w in sorted_pts:
            if pt <= idx:
                val = w
        combat_1d[str(idx)] = val
    tables["r220c_wounds"] = {
        "id": "r220c_wounds",
        "kind": "range",
        "bounds_policy": "clamp",
        "entries": combat_1d,
    }
    # Legacy matrix2d view too for validation tests
    tables["r220c_combat"] = {
        "id": "r220c_combat",
        "kind": "matrix_2d",
        "bounds_policy": "clamp",
        "entries": {str(k): {"1..6": v} for k, v in combat_1d.items()},
    }

    tables["r207_travel"] = {
        "id": "r207_travel",
        "kind": "exact",
        "entries": travel_raw["r207"],
    }
    tables["r230_raft"] = {
        "id": "r230_raft",
        "kind": "exact",
        "bounds_policy": "clamp",
        "entries": travel_raw["r230_raft_events"],
    }
    # Flat indexed travel ref sub-tables r231..r281 -> entries[f"{r}_{d6}"] = ref
    trefs: dict[str, str] = {}
    for ref_id, row in travel_raw["travel_refs"].items():
        if isinstance(row, list):
            for idx, target in enumerate(row, start=1):
                trefs[f"{ref_id}_{idx}"] = str(target)
    # Handle r281 airborne bonus fallback cleanly
    for idx, target in enumerate(["e112", "e113", "e114", "e115", "e116", "e117"], start=1):
        trefs.setdefault(f"r281_{idx}", target)
    tables["travel_refs"] = {"id": "travel_refs", "kind": "exact", "entries": trefs}

    tables["r208_ruins"] = {"id": "r208_ruins", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r208_ruins"]}
    tables["r209_news"] = {"id": "r209_news", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r209_news"]}
    tables["r210_hire"] = {"id": "r210_hire", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r210_hire"]}
    tables["r212_offering"] = {
        "id": "r212_offering",
        "kind": "exact",
        "bounds_policy": "clamp",
        "entries": {k.replace("14+", "14"): v for k, v in action_raw["r212_offering"].items()},
    }
    tables["r211_audience"] = {
        "id": "r211_audience",
        "kind": "exact",
        "entries": {
            f"{kind}_{roll_k.replace('11+', '11')}": row
            for kind, rows in action_raw["r211_audience"].items()
            for roll_k, row in rows.items()
        },
    }
    tables["r227_trap_locks"] = {"id": "r227_trap_locks", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r227_trap_locks"]}
    tables["r330_battle_ref"] = {"id": "r330_battle_ref", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r330_battle_ref"]}
    tables["r341_conversation"] = {"id": "r341_conversation", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r341_conversation"]}
    tables["r342_inquiry"] = {"id": "r342_inquiry", "kind": "exact", "bounds_policy": "clamp", "entries": action_raw["r342_inquiry"]}

    # Wealth code lookup: "<code>_<roll>" -> row string (e.g. "9+C")
    w_entries: dict[str, str] = {}
    for wcode, rolls in treasure_raw["wealth_codes"].items():
        for idx, val in enumerate(rolls, start=1):
            w_entries[f"{wcode}_{idx}"] = str(val)
    tables["r226_wealth"] = {"id": "r226_wealth", "kind": "exact", "entries": w_entries}

    p_entries: dict[str, str] = {}
    for line_id, items in treasure_raw["possession_lines"].items():
        for idx, item_id in enumerate(items, start=1):
            p_entries[f"{line_id}_{idx}"] = str(item_id)
    tables["e195_possession"] = {"id": "e195_possession", "kind": "exact", "entries": p_entries}

    # Errata map (mutable via strict_print overlay!)
    tables["errata_refs"] = {
        "id": "errata_refs",
        "kind": "exact",
        "entries": {
            "e226": "e126",
            "e250": "e150",
            "r229": "r228",
            "r119": "r319",
            "e341": "r341",
            "_": "",
        },
    }

    # Structured enemy defaults + matrix encounters + flavor outcomes for all 182 events
    event_meta: dict[str, Any] = {}
    for eid, ev in sorted(events_raw.items()):
        title = ev.get("title") or eid.upper()
        body = ev.get("text") or title
        locales[f"ev.{eid}.title"] = f"{eid} — {title}"
        locales[f"ev.{eid}.body"] = body
        meta: dict[str, Any] = {
            "id": eid,
            "title": title,
            "category": ev.get("category", "event"),
        }
        if "matrix" in ev:
            meta["matrix"] = ev["matrix"]
            meta["mounted_evade_bonus"] = int(ev.get("mounted_evade_bonus", 0))
        if "unit" in ev:
            meta["unit"] = ev["unit"]
        event_meta[eid] = meta

    # Default unit stats for recurring encounter events without explicit matrix unit block
    default_units = {
        "e017": {"name": "Angry Mob", "cs": 4, "end": 4, "wealth": 1, "count": "1d6"},
        "e032": {"name": "Goblin Raiders", "cs": 3, "end": 4, "wealth": 2, "count": "1d6"},
        "e033": {"name": "Mountain Giant", "cs": 7, "end": 12, "wealth": 50, "count": "1"},
        "e034": {"name": "Spectre", "cs": 7, "end": 7, "wealth": 60, "count": "1", "is_spectre": True},
        "e036": {"name": "Orc Patrollers", "cs": 4, "end": 5, "wealth": 4, "count": "1d6"},
        "e047": {"name": "Undead Guardians", "cs": 5, "end": 6, "wealth": 15, "count": "1d3"},
        "e050": {"name": "Town Constabulary", "cs": 5, "end": 6, "wealth": 7, "count": "1d3"},
        "e051": {"name": "River Pirates", "cs": 5, "end": 5, "wealth": 10, "count": "1d3"},
        "e052": {"name": "Cave Goblins", "cs": 3, "end": 4, "wealth": 2, "count": "1d6"},
        "e057": {"name": "Wild Boar", "cs": 4, "end": 5, "wealth": 0, "count": "1"},
        "e058": {"name": "Hill Troll", "cs": 6, "end": 9, "wealth": 25, "count": "1", "is_troll": True},
        "e074": {"name": "Wolf Pack", "cs": 4, "end": 4, "wealth": 0, "count": "1d6"},
        "e075": {"name": "Mountain Lion", "cs": 5, "end": 5, "wealth": 0, "count": "1"},
        "e076": {"name": "Swamp Beast", "cs": 6, "end": 8, "wealth": 0, "count": "1"},
        "e083": {"name": "Sand Wurm", "cs": 7, "end": 10, "wealth": 21, "count": "1"},
        "e098": {"name": "Great Dragon", "cs": 9, "end": 15, "wealth": 110, "count": "1", "dragon": True},
        "e099": {"name": "Giant Roc", "cs": 8, "end": 12, "wealth": 30, "count": "1", "roc": True},
        "e100": {"name": "Griffon", "cs": 7, "end": 8, "wealth": 12, "count": "1"},
        "e101": {"name": "Harpy Flock", "cs": 4, "end": 5, "wealth": 5, "count": "1d3"},
        "e112": {"name": "Air Patrol", "cs": 5, "end": 5, "wealth": 10, "count": "1d3"},
        "e118": {"name": "Wizard Guard", "cs": 6, "end": 7, "wealth": 30, "count": "1"},
    }
    for eid, u in default_units.items():
        if eid in event_meta and "unit" not in event_meta[eid]:
            event_meta[eid]["unit"] = u

    # Instant structured effects for flavor/treasure/ruin/location events
    event_effects: dict[str, dict[str, Any]] = {
        "e010": {"gold": 4, "food": 2, "log": "Kind peasant shelter yields 4 gold and 2 food."},
        "e011": {"food": 3, "log": "Friendly herders share 3 food rations."},
        "e012": {"log": "Abandoned shrine; nothing remains."},
        "e013": {"food": 2, "log": "Orchard yields 2 fresh food."},
        "e025": {"gold": 12, "log": "Grateful merchant pays 12 gold bounty."},
        "e026": {"gold": 15, "log": "Secret cache yields 15 gold."},
        "e027": {"wealth": 15, "log": "Found hidden coins worth wealth code 15."},
        "e030": {"wealth": 25, "log": "Grave goods recovered (wealth code 25)."},
        "e031": {"wealth": 30, "possession": "A", "log": "Ancient coffer discovered (wealth 30 + relic)."},
        "e037": {"wealth": 50, "possession": "B", "log": "Buried war-chest unearthed!"},
        "e038": {"wealth": 60, "possession": "C", "log": "Royal Vault Shard discovered!"},
        "e039": {"gold": 25, "food": 4, "log": "Smuggler stash raided (+25 gp, +4 food)."},
        "e040": {"possession": "B", "log": "Magic relic recovered from rubble."},
        "e041": {"gold": 20, "log": "Secret patron rewards you 20 gold."},
        "e042": {"heal": 3, "log": "Sacred alcove restores 3 wounds."},
        "e043": {"heal": 2, "log": "Hermit tends your wounds (+2 END)."},
        "e044": {"pledge": True, "log": "You swear a sacred 30-day crusade oath! Reach North of Tragoth to rally the realm."},
        "e045": {"gold": 10, "log": "Noble Ally gifts 10 gold."},
        "e049": {"wounds": 1, "log": "Rockfall bruises your party (1 wound)."},
        "e055": {"wounds": 2, "log": "Poisonous bog gas inflicts 2 wounds."},
        "e056": {"gold": -5, "log": "Bribed corrupt border officials (-5 gold)."},
        "e064": {"wealth": 12, "log": "Mapped nearby ruins and recovered 12 wealth."},
        "e065": {"hidden_town": True, "gold": 15, "food": 4, "log": "Discovered hidden sanctuary town (+15 gp, +4 food)."},
        "e066": {"temple_bonus": 1, "log": "Discovered hidden temple (+1 future Offerings bonus)."},
        "e068": {"gold": 10, "log": "Travelled safely along mountain trail."},
        "e069": {"food": 2, "log": "Hidden valley fruit & water (+2 food)."},
        "e070": {"food": 5, "gold": 8, "log": "Welcomed in friendly halfling settlement (+5 food, +8 gp)."},
        "e077": {"wounds": 2, "log": "Sudden landslide strikes (2 wounds)."},
        "e078": {"food": -2, "log": "Storm spoils 2 food rations."},
        "e079": {"log": "Heavy rains slow your march across sodden trails."},
        "e080": {"wounds": 1, "log": "Heat exhaustion takes 1 wound."},
        "e082": {"food": -1, "log": "Lost 1 food ration crossing flash flood."},
        "e084": {"wounds": 2, "log": "Quicksand trap drains strength (2 wounds)."},
        "e085": {"wounds": 2, "log": "Avalanche batters the expedition (2 wounds)."},
        "e091": {"log": "Rapids jostle the raft safely downstream."},
        "e092": {"log": "Floodwaters recede slowly around camp."},
        "e093": {"gold": -10, "log": "River toll demands 10 gold."},
        "e094": {"food": -2, "log": "Waterlogged pack loses 2 food."},
        "e095": {"wounds": 1, "log": "River snakes strike (1 wound)."},
        "e097": {"gold": 8, "log": "Flotsam yields 8 gold."},
        "e102": {"wounds": 2, "log": "Gale turbulence shakes airborne riders (2 wounds)."},
        "e103": {"possession": "e183", "log": "Encounter Pegasus Herd; tame a winged steed!"},
        "e104": {"possession": "e183", "log": "Swift Golden Pegasus joins your flight!"},
        "e105": {"log": "Clear tailwind speeds airborne scouting."},
        "e106": {"wounds": 1, "log": "Hailstorm bruises mounts (1 wound)."},
        "e107": {"log": "Storm forces safe forced landing in clearings below."},
        "e113": {"gold": 15, "log": "Spotted abandoned cliff nest (+15 gp)."},
        "e114": {"possession": "e184", "log": "Discovered Wind Chimes in cloud shrine!"},
        "e116": {"gold": 20, "log": "Ancient watchtower cache yields 20 gold."},
        "e117": {"heal": 2, "log": "Mountain monk shares restorative herbs (+2 END)."},
        "e120": {"wealth": 10, "log": "Salvaged sunken toll-chest."},
        "e122": {"log": "Forded shallow stretch of the river."},
        "e123": {"food": 2, "log": "Caught fresh salmon (+2 food)."},
        "e124": {"log": "Ferryman waves you safely across."},
        "e125": {"gold": 12, "log": "Salvaged merchant barge (+12 gp)."},
        "e126": {"food": 3, "log": "River anglers gift 3 food."},
        "e127": {"gold": 6, "log": "Shallow ford reveals dropped coin pouch (+6 gp)."},
        "e128": {"gold": 15, "log": "River merchants pay fair trade profit (+15 gp)."},
        "e129": {"gold": 20, "food": 2, "log": "Caravan trade clears +20 gold and +2 food."},
        "e131": {"wealth": 15, "log": "Crypt alcoves yield wealth code 15."},
        "e132": {"possession": "A", "log": "Recovered arcane vial from collapsed chamber."},
        "e133": {"wounds": 2, "wealth": 21, "log": "Triggered ancient dart trap (2 wounds), but looted wealth 21."},
        "e134": {"gold": 18, "log": "Uncovered mosaic vault (+18 gp)."},
        "e135": {"log": "Empty dust-choked ruin halls."},
        "e136": {"possession": "B", "log": "Recovered gilded chest with special relic!"},
        "e137": {"wealth": 30, "log": "Deep catacombs yield wealth code 30."},
        "e138": {"trap": True, "wealth": 25, "log": "Trapped reliquary in the ruins!"},
        "e139": {"possession": "e180", "gold": 12, "log": "Alchemist ruins yield a Healing Potion and 12 gold."},
        "e140": {"wealth": 50, "log": "Secret Royal Cache uncovered (wealth 50)!"},
        "e141": {"possession": "e186", "log": "Discovered the fabled Magic Sword!"},
        "e142": {"possession": "e194", "log": "Unearthed the lost Royal Helm!"},
        "e143": {"secret": "e143", "gold": 20, "log": "Learned ancient passcodes (+20 gp ransom intelligence)."},
        "e144": {"heir": True, "log": "Discovered secret whereabouts of the True Heir — rally & march to Huldra Castle (1212)!"},
        "e145": {"possession": "e194", "log": "Secret map leads directly to the Royal Helm!"},
        "e146": {"gold": 40, "log": "Secret rebel treasury cache claimed (+40 gp)."},
        "e147": {"wealth": 30, "log": "Solved temple riddle for buried treasure (wealth 30)!"},
        "e149": {"gold": 25, "log": "Noble patron awards 25 gold stipend."},
        "e150": {"temple_bonus": 2, "log": "Blessed by temple elders (+2 Offerings bonus)."},
        "e151": {"gold": 35, "follower": {"name": "Knight Retainer", "cs": 6, "end": 6}, "log": "Lord grants 35 gold and assigns a Knight Retainer!"},
        "e152": {"heir": True, "log": "You rescue the True Heir! Return to Huldra Castle (1212) or strike at once!"},
        "e154": {"gold": 50, "log": "Rescued the Mayor's Kidnapped Daughter (+50 gp reward)!"},
        "e155": {"gold": 30, "temple_bonus": 2, "log": "High Priest grants 30 gold crusade gift and blessing!"},
        "e156": {"gold": 30, "log": "Audience succeeds; lord contributes 30 gold to your cause."},
        "e157": {"possession": "e188", "log": "Armory Master bestows the Shield of Light!"},
        "e158": {"wounds": 2, "ban_audience": True, "log": "Hostile guards eject you (2 wounds, audience banned here)."},
        "e159": {"gold": -10, "temple_bonus": 1, "log": "Ritual purification costs 10 gold, restoring temple standing."},
        "e160": {"gold": 25, "log": "Noblewoman secretly slips 25 gold to aid your claim."},
        "e161": {"gold": 15, "log": "Council awards 15 gold travel warrant."},
        "e162": {"wealth": 30, "log": "Secret ledger unlocks merchant credit (wealth 30)."},
        "e163": {"gold": 15, "log": "Fair bazaar trade nets 15 gold."},
        "e164": {"possession": "e185", "log": "Elven craftsman gifts a Ring of Resistance!"},
        "e165": {"heal": 4, "food": 4, "log": "Elven Sanctuary heals party (+4 END) and supplies +4 food."},
        "e166": {"gold": 40, "follower": {"name": "Elven Warden", "cs": 6, "end": 5}, "log": "Elven Fortress pledges 40 gold and an Elven Warden!"},
    }
    tables["event_meta"] = {"id": "event_meta", "kind": "exact", "entries": event_meta}
    tables["event_effects"] = {"id": "event_effects", "kind": "exact", "entries": event_effects}

    # Localized UI copy
    locales.update({
        "bp.welcome": "Prince Cal Arath begins his 70-day quest to reclaim the Northlands throne.",
        "bp.msg": "{text}",
        "bp.action.title": "Day {day} (Week {week}, Day {wday}) — {hex_name}",
        "bp.action.body": "Gold: {gold} gp | Food: {food} ({used_load}/{max_load} load) | END: {end}/{max_end} | Wit: {wit}\nLocation: {loc} ({terrain}) — Choose your daily action:",
        "bp.opt.travel_foot": "Travel on Foot (1 hex)",
        "bp.opt.travel_mounted": "Travel Mounted (up to 2 hexes)",
        "bp.opt.travel_airborne": "Travel Airborne (up to {fly_max} hexes)",
        "bp.opt.travel_raft": "Travel by Raft (along river)",
        "bp.opt.rest": "Rest & Tend Wounds (r222)",
        "bp.opt.news": "Seek News & Rumors (r209)",
        "bp.opt.hire": "Seek Followers to Hire (r210)",
        "bp.opt.audience": "Seek Audience with Lord/Council (r211)",
        "bp.opt.offering": "Make Temple Offerings (r212)",
        "bp.opt.offering_rich": "Make Rich Offerings (+2 bonus, -10 gp)",
        "bp.opt.search_ruins": "Search Nearby Ruins (r208)",
        "bp.opt.search_cache": "Recover Hidden Cache",
        "bp.opt.buy_food": "Buy Food Rations (1 gp each, free)",
        "bp.opt.buy_clothes": "Buy Fine Clothes (+1 Audience, 15 gp, free)",
        "bp.opt.sell_trollskin": "Sell Trollskin Trophy (+70 gp, free)",
        "bp.opt.sell_rocs_beak": "Sell Roc's Beak Trophy (+50 gp, free)",
        "bp.opt.depose_huldra": "Depose Usurper at Huldra Castle with True Heir (VICTORY!)",
        "bp.move.title": "Select Destination Hex (Step {step}/{max_steps})",
        "bp.move.body": "Choose an adjacent hex from {loc} (roads prevent getting lost; rivers require crossing).",
        "bp.move.continue.title": "Continue Travel? ({steps_left} steps remaining)",
        "bp.move.continue.body": "Currently in {hex_name} ({terrain}). Continue marching or stop here to camp/act?",
        "bp.move.continue.go": "Continue Travel",
        "bp.move.continue.stop": "Stop Travel Here",
        "bp.river.title": "River Crossing ({a} -> {b})",
        "bp.river.body": "An unbridged river blocks your path. Attempt a perilous crossing or turn back?",
        "bp.river.cross": "Ford Across River (r205d)",
        "bp.river.back": "Turn Back to {a}",
        "bp.upkeep.title": "Evening Camp & Upkeep (Day {day})",
        "bp.upkeep.body": "Food needed tonight: {need} (Desert waterless doubles need!). Stores: {food}, Gold: {gold} gp.",
        "bp.upkeep.eat": "Eat From Party Food Stores (-{need} food)",
        "bp.upkeep.hunt": "Hunt & Forage (r215a — may meet locals/predators)",
        "bp.upkeep.lodge": "Buy Meal & Inn Lodging (-{cost} gp, safe heal)",
        "bp.upkeep.starve": "Go Hungry Tonight (+1 starvation day)",
        "bp.upkeep.heal_pot": "Drink Healing Potion (full END recovery)",
        "bp.upkeep.cure_poison": "Drink Cure Poison Vial (clear poison wounds)",
        "bp.buy_food.title": "Purchase Food Rations",
        "bp.buy_food.body": "Each ration costs 1 gp and weighs 1 load. Max affordable/carriable: {max_amt}.",
        "bp.combat.title": "Combat Round {round} — {enemy_names}",
        "bp.combat.body": "Party Power: ~{party_pow} | Enemy Count: {enemy_count} (Prince END: {end}/{max_end}, Wounds: {wounds})",
        "bp.combat.fight": "Fight Combat Round",
        "bp.combat.nerve_gas": "Throw Nerve Gas Bomb (-enemy END)",
        "bp.combat.hydras_teeth": "Cast Hydra's Teeth (summon warriors)",
        "bp.combat.escape": "Break Off & Escape (r218)",
        "bp.combat.surrender": "Surrender (e024 — risk enslavement)",
        "bp.matrix.body": "{desc}\n\nHow do you respond to {unit_name}?",
        "bp.opt.talk": "Parley / Talk",
        "bp.opt.evade": "Evade / Slip Past",
        "bp.opt.fight": "Attack / Stand & Fight",
        "bp.opt.bribe": "Offer Bribe (gold)",
        "bp.opt.negotiate": "Negotiate Terms (Wit check)",
        "bp.opt.pass": "Keep Quiet & Let Pass",
        "bp.opt.use_charm": "Use Charm / Magic Influence",
        "bp.e002.title": "e002 — Royal Patrol North of Tragoth",
        "bp.e002.body": "{desc}",
        "bp.e008.title": "e008 — Halfling Caravan",
        "bp.e008.body": "{desc}",
        "bp.e009.title": "e009 — Countryside Farmstead",
        "bp.e009.body": "{desc}",
        "bp.e028.title": "e028 — Ancient Cave Tombs",
        "bp.e028.body": "{desc}",
        "bp.e034.title": "e034 — Spectre of the Inner Tomb",
        "bp.e034.body": "{desc}",
        "bp.e046.title": "e046 — Gateway to Darkness",
        "bp.e046.body": "{desc}",
        "bp.e068a.title": "e068a — Wizard's High Tower",
        "bp.e068a.body": "{desc}",
        "bp.e148.title": "{title}",
        "bp.e148.body": "{desc}\n\nPay 20 gold for +10 on your Audience roll?",
        "bp.opt.pay_bribe": "Pay 20 gold (+10 Audience roll)",
        "bp.opt.refuse": "Refuse Bribe",
        "bp.opt.friendly": "Approach Peacefully",
        "bp.opt.raid": "Raid Stores (risky)",
        "bp.opt.detour": "Detour Around",
        "bp.opt.enter": "Explore Deeper",
        "bp.opt.avoid": "Leave Well Alone",
        "bp.opt.retreat": "Retreat Immediately",
        "bp.opt.leave": "Turn Back & Leave (Recommended)",
        "bp.opt.cross_gate": "Step Through Alone (loses party!)",
        "bp.log.roll_msg": "{text}",
        "bp.win.gold": "Victory! Cal Arath amassed {gold} gold in the Northlands — mercenaries and nobles rally to reclaim the throne!",
        "bp.win.helm": "Victory! Cal Arath brought the Royal Helm to {city} and claimed his birthright!",
        "bp.win.staff": "Victory! Bearing the Staff of Command across the Tragoth River, all bannermen kneel before the true king!",
        "bp.win.pledge": "Victory! Fulfilling the sacred Crusade Pledge north of the Tragoth wins the Northlands crown!",
        "bp.win.heir": "Victory! At Huldra Castle, the True Heir deposes the usurper and crowns Cal Arath!",
        "bp.loss.dead": "Defeat — Prince Cal Arath fell to his wounds on Day {day}.",
        "bp.loss.timeout": "Defeat — Day 70 passed before the Northlands throne could be reclaimed.",
    })
    return tables, locales


def build_archetypes_and_state() -> dict[str, Any]:
    return {
        "zones": [
            {"id": "party", "kind": "pool", "visibility": "public"},
            {"id": "items", "kind": "inventory", "visibility": "public"},
            {"id": "enemies", "kind": "pool", "visibility": "public"},
            {"id": "stash", "kind": "pool", "visibility": "public"},
            {"id": "limbo", "kind": "limbo", "visibility": "hidden"},
        ],
        "globals": {
            "gold": {"$decimal": "0"},
            "food": 0,
            "wit": 4,
            "prev_hex": "0101",
            "prince_id": "",
            "day": 1,
            "week": 1,
            "wday": 1,
            "max_days": 70,
            "strict_print": False,
            "starting_wit_override": 0,
            "visited": {},
            "audience_banned": {},
            "audience_cooldown": {},
            "banned_hex": {},
            "impure_temple": {},
            "offering_bonus": {},
            "cheaper_lodging": {},
            "news_hire_bonus": {},
            "caches": {},
            "quest_flags": {
                "fine_clothes": False,
                "true_heir": False,
                "plague_wounds": 0,
                "pledge_deadline": 999,
                "slavery": False,
                "mindless": False,
                "rains": False,
                "escaped_from": "",
            },
        },
        "archetypes": {
            "prince": {
                "stats": {
                    "cs": 8,
                    "max_end": 9,
                    "normal_wounds": 0,
                    "poison_wounds": 0,
                    "end": 9,
                    "starvation_days": 0,
                    "mounts": 0,
                    "winged_mounts": 0,
                    "load_used": 0,
                },
                "tags": ["hero", "party_member", "leader"],
                "data": {"name": "Prince Cal Arath", "subtitle": "CS 8 | END 9"},
            },
            "follower": {
                "stats": {
                    "cs": 3,
                    "max_end": 4,
                    "normal_wounds": 0,
                    "poison_wounds": 0,
                    "end": 4,
                    "wage": {"$decimal": "0"},
                    "mounted": 0,
                    "wing_capable": 0,
                },
                "tags": ["party_member", "follower"],
                "data": {"name": "Follower", "guide": False, "true_love": False},
            },
            "enemy": {
                "stats": {
                    "cs": 5,
                    "max_end": 5,
                    "wounds": 0,
                    "end": 5,
                    "wealth": 4,
                },
                "tags": ["enemy", "hostile"],
                "data": {"name": "Foe"},
            },
            "item_relic": {
                "stats": {"load": 0, "charges": 1, "value": 0},
                "tags": ["item"],
                "data": {"name": "Special Possession", "item_id": ""},
            },
            "e185": {
                "stats": {"load": 0, "charges": 3},
                "tags": ["item", "magic", "e185"],
                "data": {"name": "Ring of Resistance", "item_id": "e185"},
                "hooks": [
                    {
                        "id": "ring_absorb",
                        "on": "before_prince_wound",
                        "priority": 10,
                        "once_per_event": False,
                        "when": "self.zone_id == 'items' and self.stats.charges > 0 and event.magic_or_fire",
                        "do": [
                            {"set": {"target": "event.cancelled", "value": True}},
                            {"add": {"target": "self.stats.charges", "value": -1}},
                            {"log": {"category": "event", "key": "ev.e185.title"}},
                        ],
                    }
                ],
            },
        },
    }


def build_ui_layout() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "board": {
            "renderer": "hex_flat_odd_q",
            "terrain_colors": {
                "farmland": [210, 192, 118],
                "countryside": [168, 196, 122],
                "forest": [68, 114, 72],
                "hills": [156, 142, 108],
                "mountains": [122, 122, 134],
                "swamp": [92, 128, 112],
                "desert": [219, 198, 142],
            },
            "structure_badges": {
                "town": "T",
                "castle": "C",
                "temple": "+",
                "ruins": "R",
                "oasis": "O",
            },
            "edge_styles": {
                "river": {"color": [58, 130, 195], "width": 5},
                "bridge": {"color": [215, 175, 95], "width": 4},
                "road": {"color": [120, 86, 56], "width": 3},
            },
            "actor_entity": "prince",
            "actor_global": "prince_id",
            "goal_tags": ["royal_city", "huldra_castle", "north_of_tragoth"],
        },
        "hud": {
            "tracks": [
                {"label": "Time", "expr": "'Week ' + str(globals.week) + ' Day ' + str(globals.wday) + ' (' + str(globals.day) + '/70)'"},
                {"label": "Gold", "expr": "format_num(seat.resources.gold) + ' / 500 gp'"},
                {"label": "Food", "expr": "str(globals.food) + ' (' + str(find_by_id(globals.prince_id).stats.load_used) + ' ld)'"},
                {"label": "Prince", "expr": "'CS ' + str(find_by_id(globals.prince_id).stats.cs) + ' | END ' + str(find_by_id(globals.prince_id).stats.end) + '/' + str(find_by_id(globals.prince_id).stats.max_end) + ' | Wit ' + str(globals.wit)"},
                {"label": "Location", "expr": "str(find_by_id(globals.prince_id).location_id) + ' (' + str(node(find_by_id(globals.prince_id).location_id).name) + ')'"},
            ],
            "roster_zones": ["party", "items", "enemies"],
        },
        "autoplay": {
            "goal_tags": ["settlement", "temple", "ruins"],
            "avoid_tags": ["north_of_tragoth"],
            "prefer_choices": [
                "depose_huldra", "sell_trollskin", "sell_rocs_beak",
                "search_cache", "use_charm", "pass", "avoid", "retreat",
                "leave", "evade", "friendly", "talk", "negotiate",
                "offering_rich", "audience", "search_ruins", "buy_food",
                "travel:airborne", "travel:mounted", "travel:foot",
                "eat_stores", "buy_meal_and_lodge", "hunt_and_eat",
                "nerve_gas", "hydras_teeth", "fight_round",
            ],
            "avoid_choices": ["cross_gate", "raid", "surrender"],
            "stop_choice": "stop",
        },
    }


def main() -> None:
    PACK.mkdir(parents=True, exist_ok=True)
    lic_dst = PACK / "licenses" / "DWARFSTAR_AGREEMENT.txt"
    lic_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "docs" / "DWARFSTAR_AGREEMENT.txt", lic_dst)

    tables, locales = build_tables()
    _write_json(PACK / "boards" / "northlands.json", build_board())
    _write_json(PACK / "entities" / "archetypes.json", build_archetypes_and_state())
    _write_json(PACK / "tables" / "rules_tables.json", tables)
    _write_json(PACK / "locales" / "en.json", locales)
    _write_json(PACK / "ui" / "layout.json", build_ui_layout())

    _write_json(
        PACK / "overlays" / "strict_print.patch.json",
        {
            "id": "strict_print",
            "title": "1981 Strict Print Rules (No Community Errata)",
            "description": "Disables community errata remappings and clamps strict print table references.",
            "patches": [
                {"op": "replace", "path": "/globals/strict_print", "value": True},
                {"op": "replace", "path": "/tables/errata_refs/entries/e226", "value": "e226"},
                {"op": "replace", "path": "/tables/errata_refs/entries/e250", "value": "e250"},
                {"op": "replace", "path": "/tables/errata_refs/entries/r229", "value": "r229"},
            ],
        },
    )
    _write_json(
        PACK / "overlays" / "veteran_wit.patch.json",
        {
            "id": "veteran_wit",
            "title": "Veteran Challenge (Fixed Wit & Wiles 2)",
            "description": "Forces starting Wit & Wiles to minimum (2) per replay challenge rules.",
            "patches": [
                {"op": "replace", "path": "/globals/starting_wit_override", "value": 2},
            ],
        },
    )

    _write_json(
        PACK / "tests" / "golden_scenarios.json",
        [
            {
                "name": "start_campaign_prompts_daily_action",
                "seed": 1,
                "commands": [],
                "expect_outcome": None,
            },
            {
                "name": "strict_print_overlay_sets_flag",
                "seed": 3,
                "overlays": ["strict_print"],
                "commands": [],
                "expect_globals": {"strict_print": True},
            },
        ],
    )

    _write_json(
        PACK / "manifest.json",
        {
            "id": "barbarian_prince",
            "title": "Barbarian Prince",
            "version": "1.0.0",
            "engine_version": ">=0.1.0",
            "entry_phase": "setup",
            "gas_budget": 30000,
            "seats": {"min": 1, "max": 1, "default_names": ["Cal Arath"]},
            "allow_undo_default": True,
            "license": {
                "file": "licenses/DWARFSTAR_AGREEMENT.txt",
                "display_required": True,
                "summary": "Heritage USA / Reaper Miniatures Dwarfstar Distribution Agreement (April 21, 2003). Free non-commercial distribution only.",
            },
            "files": {
                "board": "boards/northlands.json",
                "entities": ["entities/archetypes.json"],
                "tables": ["tables/rules_tables.json"],
                "rules": [
                    "rules/main.bdgl",
                    "rules/travel.bdgl",
                    "rules/actions.bdgl",
                    "rules/combat.bdgl",
                    "rules/events.bdgl",
                ],
                "locales": ["locales/en.json"],
                "overlays": [
                    "overlays/strict_print.patch.json",
                    "overlays/veteran_wit.patch.json",
                ],
                "ui_layout": "ui/layout.json",
                "tests": ["tests/golden_scenarios.json"],
            },
        },
    )
    print("Generated Barbarian Prince static pack assets cleanly.")


if __name__ == "__main__":
    main()
