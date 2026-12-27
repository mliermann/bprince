"""Automated Barbarian Prince player with heuristic optimization and random baseline.

All decisions are pure functions of (GameState, GameData) returning engine command dicts.
Documented in docs/AUTOPLAY_STRATEGY.md.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from ..engine.data_loader import GameData
from ..engine.economy import party_load_summary
from ..engine.engine import GameEngine
from ..engine.hexgrid import hex_distance
from ..engine.state import GameState
from ..engine.travel import has_guide_for_hex
from ..engine.upkeep import food_requirement
from .save_manager import BotStats

STRATEGY_OPTIMIZED = "heuristic_v2"
STRATEGY_RANDOM = "random_baseline"
STRATEGY_DEADLINE = "heuristic_v3_deadline"
STRATEGY_EXPLORE_RECRUIT = "heuristic_v4_explore_recruit"

_MAJOR_CASTLES = frozenset({"1212", "0323", "1923"})
_START_HEX_NAMES = {
    "Ogon": "0101",
    "Weshor": "1501",
    "Briga": "0801",
    "Halfling": "0202",
}


@dataclass
class AutoplayConfig:
    strategy: str = STRATEGY_OPTIMIZED
    step_delay_sec: float = 0.45
    max_steps_per_game: int = 800


def _enabled_ids(state: GameState) -> list[str]:
    if not state.pending_prompt:
        return []
    return [o.id for o in state.pending_prompt.options if o.enabled]


def _party_combat_power(state: GameState) -> int:
    return sum(c.effective_cs + max(0, c.current_endurance - 2) for c in state.party if not c.is_dead and not c.is_unconscious)


def _enemy_combat_power(state: GameState) -> int:
    if not state.combat:
        return 0
    return sum(e.effective_cs + max(0, e.max_endurance - e.total_wounds - 2) for e in state.combat.enemies if not e.is_dead and not e.is_unconscious)


def _has_magic_for_spectre(state: GameState) -> bool:
    return (
        state.has_any_item("e186")
        or state.has_magic_user()
        or state.has_cleric()
        or any(c.poison_weapon_active for c in state.party if not c.is_dead)
    )


def _is_holding_win_condition(state: GameState) -> bool:
    return (
        state.true_heir_in_party
        or state.has_any_item("e194")
        or state.has_any_item("staff_of_command")
        or (state.god_pledge_deadline_day is not None and state.day <= state.god_pledge_deadline_day)
    )


def _recent_hex_history(state: GameState) -> tuple[Counter[str], dict[str, int], int, Counter[str]]:
    """Derive per-hex dwell totals, last visit days, and current stay action counts purely from GameState."""
    hex_total_days: Counter[str] = Counter()
    last_day_in_hex: dict[str, int] = {}
    running_hex: str | None = None
    day_hex: dict[int, str] = {}
    day_acts: defaultdict[int, set[str]] = defaultdict(set)

    for lg in state.log:
        d = lg.day
        msg = lg.message
        if lg.ref_id == "e001":
            for nm, hid in _START_HEX_NAMES.items():
                if nm in msg:
                    running_hex = hid
                    break
        if "->" in msg and ("Traveled by road " in msg or "Traveled " in msg):
            dest = msg.split("->", 1)[1].strip().split()[0].rstrip(".")
            if len(dest) == 4 and dest.isdigit():
                running_hex = dest
        if running_hex is not None and d not in day_hex:
            day_hex[d] = running_hex
        if lg.ref_id in ("r208", "r209", "r210", "r211", "r212", "r222"):
            day_acts[d].add(lg.ref_id)

    if state.day not in day_hex:
        day_hex[state.day] = state.current_hex

    for d, h in day_hex.items():
        hex_total_days[h] += 1
        last_day_in_hex[h] = d

    stay_days = 0
    stay_refs: Counter[str] = Counter()
    for d in range(state.day, 0, -1):
        h = day_hex.get(d, state.current_hex if d == state.day else None)
        if h != state.current_hex:
            break
        stay_days += 1
        for ref in day_acts.get(d, ()):
            stay_refs[ref] += 1

    return hex_total_days, last_day_in_hex, stay_days, stay_refs


def _explored_hexes(state: GameState, data: GameData) -> set[str]:
    explored: set[str] = set()
    for entry in state.log:
        if entry.ref_id == "e001":
            for name, hex_id in _START_HEX_NAMES.items():
                if name in entry.message:
                    explored.add(hex_id)
                    break
        if entry.ref_id not in ("r204", "r204c") or "->" not in entry.message:
            continue
        origin_text, destination_text = entry.message.split("->", 1)
        origin = origin_text.rsplit(" ", 1)[-1]
        destination = destination_text.split()[0].rstrip(".")
        if origin in data.hex_map.hexes:
            explored.add(origin)
        if destination in data.hex_map.hexes:
            explored.add(destination)
    explored.add(state.current_hex)
    return explored


def _exploration_goal_hexes(state: GameState, data: GameData) -> list[str]:
    if (
        _is_holding_win_condition(state)
        or state.has_any_item("trollskin")
        or state.has_any_item("rocs_beak")
    ):
        return []

    cur_info = data.hex_map.get(state.current_hex)
    cur_mem = state.hex_memory.get(state.current_hex)
    if (
        cur_info.is_temple
        and cur_mem
        and cur_mem.offering_bonus_tomorrow > 0
        and not cur_mem.temple_impure
    ):
        return [state.current_hex]

    explored = _explored_hexes(state, data)
    unexplored = [
        hex_id
        for hex_id, info in data.hex_map.hexes.items()
        if not info.is_north_of_tragoth
        and hex_id not in explored
        and not (state.hex_memory.get(hex_id) and state.hex_memory[hex_id].banned_hex)
    ]
    recruitment_sites = [
        hex_id
        for hex_id in unexplored
        if data.hex_map.get(hex_id).is_town or data.hex_map.get(hex_id).is_castle
    ]
    if recruitment_sites:
        return recruitment_sites
    return [hex_id for hex_id in unexplored if data.hex_map.get(hex_id).is_ruins]


def _strategic_goal_hexes(
    state: GameState,
    data: GameData,
    hex_total_days: Counter[str] | None = None,
    last_day_in_hex: dict[str, int] | None = None,
) -> list[str]:
    """Return prioritized destination hexes based on current victory route, cooldowns, and inventory."""
    if hex_total_days is None or last_day_in_hex is None:
        hex_total_days, last_day_in_hex, _, _ = _recent_hex_history(state)

    # Immediate alternate victories
    if state.true_heir_in_party:
        return ["1212"]  # Huldra Castle (e144)
    if state.has_any_item("e194"):
        return ["0101", "1501"]  # Ogon / Weshor (Royal Helm)
    if state.has_any_item("staff_of_command") or (
        state.god_pledge_deadline_day is not None and state.day <= state.god_pledge_deadline_day
    ):
        return [hid for hid, info in data.hex_map.hexes.items() if info.is_north_of_tragoth]

    # Sell high-value trophies at nearest settlement
    if state.has_any_item("trollskin") or state.has_any_item("rocs_beak"):
        return [hid for hid, info in data.hex_map.hexes.items() if info.is_settlement]

    # Exploit active offering bonus if standing at an unimpure temple
    cur_mem = state.hex_memory.get(state.current_hex)
    if cur_mem and cur_mem.offering_bonus_tomorrow > 0 and data.hex_map.get(state.current_hex).is_temple and not cur_mem.temple_impure:
        return [state.current_hex]

    # Default wealth & alternate-victory route: rotate across productive southern castles, temples, ruins, towns
    targets: list[str] = []
    prince_healthy = state.prince.current_endurance >= 6
    prefer_gold_sites = state.gold >= 180 or state.day >= 38
    for hid, info in data.hex_map.hexes.items():
        if info.is_north_of_tragoth:
            continue
        mem = state.hex_memory.get(hid)
        if mem and mem.banned_hex:
            continue
        if hid in state.caches:
            targets.append(hid)
            continue
        if hid == state.current_hex:
            continue  # Never treat current hex as destination goal
        gap = state.day - last_day_in_hex.get(hid, -999)
        visits = hex_total_days.get(hid, 0)
        is_major_castle = hid in _MAJOR_CASTLES or info.is_castle
        cooldown = 5 if is_major_castle else 8
        visit_cap = 18 if is_major_castle else 10
        if gap < cooldown or visits >= visit_cap:
            continue
        if info.is_castle and not (mem and mem.audience_banned) and state.day >= (mem.audience_cooldown_day if mem else 0):
            targets.append(hid)
        elif info.is_temple and not (mem and mem.temple_impure) and not prefer_gold_sites:
            targets.append(hid)
        elif info.is_ruins and prince_healthy:
            targets.append(hid)
        elif info.is_town and not (mem and mem.audience_banned) and state.day >= (mem.audience_cooldown_day if mem else 0):
            targets.append(hid)

    if targets:
        return targets
    fallback = [
        hid
        for hid, info in data.hex_map.hexes.items()
        if not info.is_north_of_tragoth and hid != state.current_hex and (state.day - last_day_in_hex.get(hid, -999) >= 3)
    ]
    return fallback or [hid for hid, info in data.hex_map.hexes.items() if not info.is_north_of_tragoth and hid != state.current_hex]


def _score_hex(
    state: GameState,
    data: GameData,
    dest_hex: str,
    hex_total_days: Counter[str] | None = None,
    last_day_in_hex: dict[str, int] | None = None,
    strategic_goals: list[str] | None = None,
    explored_hexes: set[str] | None = None,
) -> float:
    if hex_total_days is None or last_day_in_hex is None:
        hex_total_days, last_day_in_hex, _, _ = _recent_hex_history(state)

    info = data.hex_map.get(dest_hex)
    mem = state.hex_memory.get(dest_hex)
    cur_info = data.hex_map.get(state.current_hex)
    prince_end = state.prince.current_endurance
    party_food_need, _mount_need = food_requirement(state, data)

    goals = strategic_goals
    if goals is None:
        goals = _strategic_goal_hexes(state, data, hex_total_days, last_day_in_hex)
    min_dist = min((hex_distance(dest_hex, g) for g in goals), default=0)
    score = -min_dist * 4.0

    holding_win_item = _is_holding_win_condition(state)

    # Strong incentive to cross south out of Tragoth patrol zone unless finishing a win
    if not holding_win_item:
        if info.is_north_of_tragoth:
            score -= 22.0
        elif cur_info.is_north_of_tragoth:
            score += 14.0

    # Novelty bonus & anti-lingering decay for over-visited or recently visited hexes
    visits = hex_total_days.get(dest_hex, 0)
    gap = state.day - last_day_in_hex.get(dest_hex, -999)
    is_major_castle = dest_hex in _MAJOR_CASTLES or info.is_castle
    if visits == 0 and not info.is_north_of_tragoth and (info.is_settlement or info.is_ruins):
        score += 6.0
    if explored_hexes is not None and dest_hex not in explored_hexes and not info.is_north_of_tragoth:
        score += 3.0
    if gap < 6:
        score -= (6 - gap) * 3.0
    if visits >= 8 and not is_major_castle:
        score -= min(15.0, (visits - 7) * 2.0)

    # Direct hex bonuses
    if dest_hex in goals:
        score += 16.0
    if is_major_castle and not (mem and mem.banned_hex) and not (mem and mem.audience_banned):
        score += 10.0  # Huldra / Drogat / Aeravir yield Noble Allies & royal audiences
    elif info.is_settlement and not (mem and mem.banned_hex) and gap >= 6:
        score += 4.5
        if not (mem and mem.audience_banned) and state.day >= (mem.audience_cooldown_day if mem else 0):
            score += 4.5
    if info.is_temple and not (mem and mem.temple_impure) and gap >= 6:
        score += 5.0 if state.gold >= 10 else 1.5
    if info.is_ruins and prince_end >= 6 and not state.has_any_item("e194") and gap >= 6:
        score += 6.5
    if dest_hex in state.caches:
        score += 18.0

    # Road / terrain safety & lost-risk weighting
    on_road = data.hex_map.has_road(state.current_hex, dest_hex)
    if on_road:
        score += 6.5  # never lost on road, lower event risk
    guided = (state.travel_mode == "airborne") or (has_guide_for_hex(state, dest_hex) is not None)
    if info.terrain == "farmland":
        score += 2.5
    elif info.terrain == "countryside":
        score += 1.5
    elif info.terrain == "forest":
        score += 0.2
    elif info.terrain == "hills":
        score -= 0.8
    elif info.terrain == "mountains":
        score -= 4.0 if (on_road or guided) else 6.5
    elif info.terrain == "swamp":
        score -= 5.0 if (on_road or guided) else 9.0  # r205 lost on 5+ (83.3%) without road/guide
    elif info.terrain == "desert":
        if not info.has_oasis:
            score -= 8.0 if state.food < party_food_need * 4 else 3.5

    # Penalize banned hexes & trivial ping-pong backtracking
    if mem and mem.banned_hex:
        score -= 15.0
    if dest_hex == state.prev_hex and dest_hex not in goals:
        score -= 10.0

    return score


def _exploration_recruitment_target(state: GameState) -> int:
    if state.day >= state.max_days - 15:
        return 1

    daily_wages = sum(c.daily_wage for c in state.party if not c.is_dead and not c.is_prince)
    target = 2
    if state.gold >= max(35.0, (daily_wages + 3.0) * 3):
        target = 3
    if state.gold >= max(80.0, (daily_wages + 6.0) * 5):
        target = 4
    return target


def _can_recruit(
    state: GameState,
    data: GameData,
    enabled: list[str],
    stay_days: int,
    stay_refs: Counter[str],
    target_party: int,
) -> bool:
    hire_limit = 1 if state.gold < 20 else 2
    if "hire" not in enabled or stay_refs["r210"] >= hire_limit:
        return False

    info = data.hex_map.get(state.current_hex)
    max_stay = 6 if state.current_hex in _MAJOR_CASTLES or info.is_castle else 4
    living_count = sum(1 for character in state.party if not character.is_dead)
    return stay_days < max_stay and living_count < target_party


def _choose_action(
    state: GameState,
    data: GameData,
    enabled: list[str],
    stay_days: int | None = None,
    stay_refs: Counter[str] | None = None,
    exploration_focus: bool = False,
) -> str:
    if stay_days is None or stay_refs is None:
        _, _, stay_days, stay_refs = _recent_hex_history(state)

    cur_info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    prince_end = state.prince.current_endurance
    max_end = state.prince.effective_endurance
    used_load, max_load = party_load_summary(state)
    p_need, m_need = food_requirement(state, data)
    daily_need = max(1, p_need + m_need)

    # 1. Immediate win & free high-value sales
    if "depose_huldra" in enabled:
        return "depose_huldra"
    if "sell_trollskin" in enabled:
        return "sell_trollskin"
    if "sell_rocs_beak" in enabled:
        return "sell_rocs_beak"

    # 2. Free settlement preparation (buy food up to target buffer without overloading)
    target_food = max(6, daily_need * 3)
    if (
        "buy_food" in enabled
        and state.food < target_food
        and used_load + 5 <= max_load
        and state.gold >= 5
    ):
        return "buy_food"

    if not exploration_focus and "buy_clothes" in enabled and state.gold >= 15 and not mem.audience_banned:
        return "buy_clothes"

    # 3. Urgent healing (don't camp indefinitely in town over minor scratches)
    if "rest" in enabled and state.prince.normal_wounds > 0:
        if cur_info.is_settlement and prince_end <= max_end - 3 and stay_days <= 4:
            return "rest"
        if not cur_info.is_settlement and prince_end <= 4:
            return "rest"

    # 4. Immediate victory sprint if carrying winning relic / pledge
    if _is_holding_win_condition(state):
        for mode in ("travel:airborne", "travel:mounted", "travel:foot", "travel:raft"):
            if mode in enabled:
                return mode

    # 5. Cache recovery if standing on one
    if "search_cache" in enabled:
        return "search_cache"

    if exploration_focus:
        if mem.offering_bonus_tomorrow > 0 and cur_info.is_temple and not mem.temple_impure:
            if "offering_rich" in enabled:
                return "offering_rich"
            if "offering" in enabled:
                return "offering"
        if _can_recruit(
            state,
            data,
            enabled,
            stay_days,
            stay_refs,
            _exploration_recruitment_target(state),
        ):
            return "hire"

    # 6. Escape north of Tragoth patrols early
    if cur_info.is_north_of_tragoth:
        for mode in ("travel:airborne", "travel:mounted", "travel:foot"):
            if mode in enabled:
                return mode

    # 7. Temple offerings: cash in stacked bonuses first, then speculative offerings (capped at 2 per stay)
    if mem.offering_bonus_tomorrow > 0 and cur_info.is_temple and not mem.temple_impure:
        if "offering_rich" in enabled:
            return "offering_rich"
        if "offering" in enabled:
            return "offering"

    if exploration_focus:
        if "offering_rich" in enabled and 18 <= state.gold < 380 and state.day < 55 and stay_refs["r212"] < 1:
            return "offering_rich"
        if "offering" in enabled and 5 <= state.gold < 18 and state.day < 50 and stay_refs["r212"] < 1:
            return "offering"

        is_castle = state.current_hex in _MAJOR_CASTLES or cur_info.is_castle
        if "audience" in enabled and is_castle and prince_end >= 5 and stay_refs["r211"] < 1:
            return "audience"
        if "search_ruins" in enabled and prince_end >= 6 and stay_refs["r208"] < 1:
            return "search_ruins"

        for mode in ("travel:airborne", "travel:mounted", "travel:foot", "travel:raft"):
            if mode in enabled:
                return mode
        return enabled[0]

    if stay_refs["r212"] < 2:
        if "offering_rich" in enabled and 18 <= state.gold < 380 and state.day < 55:
            return "offering_rich"
        if "offering" in enabled and 5 <= state.gold < 18 and state.day < 50:
            return "offering"

    # 8. Capped local stay actions: avoid spending weeks looping in Cumry/towns/ruins
    is_castle = state.current_hex in _MAJOR_CASTLES or cur_info.is_castle
    max_stay = 6 if is_castle else 4
    if stay_days < max_stay:
        living_count = sum(1 for c in state.party if not c.is_dead)
        target_party = 3 if state.gold >= 45 else 2
        if "hire" in enabled and living_count < target_party and state.gold >= 20 and stay_refs["r210"] < 2:
            return "hire"

        # Castles yield royal allies/gold (cap 3 tries/stay); ordinary towns/temples cap at 2
        aud_cap = 3 if is_castle else 2
        if "audience" in enabled and prince_end >= 5 and stay_refs["r211"] < aud_cap:
            return "audience"

        if "search_ruins" in enabled and prince_end >= 6 and stay_refs["r208"] < 3:
            return "search_ruins"

        # Seek News strictly capped per stay and restricted to low-gold (<40 gp) cutpurse safety
        news_cap = 1 if (mem.news_bonus and mem.cheap_lodging) else 2
        if "news" in enabled and state.gold < 40 and state.day < 55 and stay_refs["r209"] < news_cap:
            return "news"

    # 9. Otherwise travel using fastest available mode toward next high-EV target
    for mode in ("travel:airborne", "travel:mounted", "travel:foot", "travel:raft"):
        if mode in enabled:
            return mode

    return enabled[0]


def _choose_hex(
    state: GameState,
    data: GameData,
    allowed: list[str],
    can_stop: bool,
    hex_total_days: Counter[str] | None = None,
    last_day_in_hex: dict[str, int] | None = None,
    explore_unvisited: bool = False,
) -> dict[str, Any]:
    if not allowed:
        return {"type": "stop_travel"}
    if hex_total_days is None or last_day_in_hex is None:
        hex_total_days, last_day_in_hex, _, _ = _recent_hex_history(state)

    exploration_goals = _exploration_goal_hexes(state, data) if explore_unvisited else []
    strategic_goals = exploration_goals or None
    cur_info = data.hex_map.get(state.current_hex)
    cur_mem = state.hex_memory.get(state.current_hex)
    is_exploring = (
        explore_unvisited
        and not _is_holding_win_condition(state)
        and not state.has_any_item("trollskin")
        and not state.has_any_item("rocs_beak")
        and not (cur_info.is_temple and cur_mem and cur_mem.offering_bonus_tomorrow > 0)
    )
    explored_hexes = _explored_hexes(state, data) if is_exploring else None

    def score(hex_id: str) -> float:
        return _score_hex(
            state,
            data,
            hex_id,
            hex_total_days,
            last_day_in_hex,
            strategic_goals=strategic_goals,
            explored_hexes=explored_hexes,
        )

    # Never invoke stop_travel before moving at least 1 hex today
    effective_can_stop = can_stop and state.moved_today

    holding_win_item = _is_holding_win_condition(state)
    gap = state.day - last_day_in_hex.get(state.current_hex, -999)

    # Stop mid-travel if we landed on an unvisited/cooled-down settlement/ruins worth working
    if effective_can_stop and not holding_win_item and not cur_info.is_north_of_tragoth and gap >= 5:
        if cur_info.is_settlement and not (cur_mem and cur_mem.banned_hex):
            if not (cur_mem and cur_mem.audience_banned) and state.day >= (cur_mem.audience_cooldown_day if cur_mem else 0):
                return {"type": "stop_travel"}
        if state.current_hex in state.caches:
            return {"type": "stop_travel"}
        if cur_info.is_ruins and state.prince.current_endurance >= 6:
            return {"type": "stop_travel"}

    best = max(allowed, key=score)
    # Avoid voluntarily stepping backward off a fresh high-value tile when mid-travel stopping is allowed
    if (
        effective_can_stop
        and not holding_win_item
        and score(best) < score(state.current_hex) - 8.0
    ):
        return {"type": "stop_travel"}
    return {"type": "move_hex", "hex_id": best}


def _choose_deadline_action(
    state: GameState,
    data: GameData,
    enabled: list[str],
    stay_days: int,
    stay_refs: Counter[str],
) -> str:
    crisis_start_day = max(1, state.max_days - 20)
    in_crisis = (
        state.day >= crisis_start_day
        and state.gold < 250
        and not _is_holding_win_condition(state)
    )
    if not in_crisis:
        return _choose_action(state, data, enabled, stay_days, stay_refs)

    if "search_ruins" in enabled and state.prince.current_endurance >= 5 and stay_refs["r208"] < 3:
        return "search_ruins"
    if (
        "offering_rich" in enabled
        and 18 <= state.gold < 380
        and state.day < state.max_days - 2
        and stay_refs["r212"] < 2
    ):
        return "offering_rich"
    if (
        "offering" in enabled
        and 5 <= state.gold < 18
        and state.day < state.max_days - 2
        and stay_refs["r212"] < 2
    ):
        return "offering"

    if "rest" in enabled and state.prince.current_endurance > 3:
        non_rest_options = [option for option in enabled if option != "rest"]
        if non_rest_options:
            return _choose_action(state, data, non_rest_options, stay_days, stay_refs)
    return _choose_action(state, data, enabled, stay_days, stay_refs)


def _choose_event_choice(state: GameState, enabled: list[str]) -> str:
    ref = state.pending_prompt.ref_id if state.pending_prompt else ""
    prince_end = state.prince.current_endurance
    wit = state.effective_wit(for_negotiation=True)
    party_pow = _party_combat_power(state)

    if ref == "e002":  # Mercenary Royal Guardsmen
        if "bribe" in enabled and state.gold >= 30 and prince_end <= 6:
            return "bribe"
        if "negotiate" in enabled:
            return "negotiate"
        if "evade" in enabled:
            return "evade"
    if ref == "e008":  # Halfling
        if "talk" in enabled and wit >= 5 and state.day < 50:
            return "talk"
        if "pass" in enabled:
            return "pass"
    if ref == "e009":  # Farm
        if "friendly" in enabled:
            return "friendly"
        if "raid" in enabled and state.food == 0 and state.gold < 3:
            return "raid"
        if "detour" in enabled:
            return "detour"
    if ref == "e028":  # Cave Tombs
        return "enter" if ("enter" in enabled and prince_end >= 7) else ("avoid" if "avoid" in enabled else enabled[0])
    if ref == "e034":  # Spectre
        if _has_magic_for_spectre(state) and "fight" in enabled and prince_end >= 6:
            return "fight"
        if "retreat" in enabled:
            return "retreat"
    if ref == "e046":  # Gateway (abandons party!)
        return "leave" if "leave" in enabled else enabled[0]
    if ref in ("e148", "e153"):  # Audience bribe for +10 roll
        if "pay" in enabled and state.gold >= 20:
            return "pay"
        if "refuse" in enabled:
            return "refuse"

    # Generic encounter priority order based on health, wit, and party strength
    if "use_charm" in enabled:
        return "use_charm"
    if prince_end <= 5 or party_pow < 11:
        order = ("pass", "avoid", "retreat", "evade", "leave", "friendly", "negotiate", "talk", "fight", "attack")
    elif wit >= 4:
        order = ("pass", "friendly", "talk", "negotiate", "avoid", "evade", "retreat", "leave", "fight", "attack")
    else:
        order = ("pass", "friendly", "evade", "avoid", "talk", "negotiate", "retreat", "fight", "attack")

    for pref in order:
        if pref in enabled:
            return pref
    return enabled[0]


def _choose_combat(state: GameState, enabled: list[str]) -> str:
    cb = state.combat
    if cb is None:
        return enabled[0]
    alive_enemies = [e for e in cb.enemies if not e.is_dead and not e.is_unconscious]
    prince_end = state.prince.current_endurance
    enemy_pow = _enemy_combat_power(state)
    party_pow = _party_combat_power(state)

    # Against Spectre with no magic/poison, escape immediately
    if any(e.is_spectre for e in alive_enemies) and not _has_magic_for_spectre(state):
        if "escape" in enabled:
            return "escape"

    # Nerve Gas Bomb against multiple foes or tough bosses
    if "nerve_gas" in enabled and (len(alive_enemies) >= 2 or enemy_pow >= 12):
        return "nerve_gas"

    # Hydra's Teeth when outnumbered or facing heavy opposition
    if "hydras_teeth" in enabled and (enemy_pow >= party_pow * 0.85 or prince_end <= 6):
        return "hydras_teeth"

    # Escape when survival is threatened
    if "escape" in enabled:
        if prince_end <= 3 and enemy_pow >= 4:
            return "escape"
        if prince_end <= 5 and enemy_pow > party_pow * 1.35:
            return "escape"
        if len(alive_enemies) >= 4 and len(state.party) == 1:
            return "escape"

    if "surrender" in enabled and prince_end <= 2 and "escape" not in enabled:
        return "surrender"

    return "fight_round" if "fight_round" in enabled else enabled[0]


def _choose_upkeep(state: GameState, data: GameData, enabled: list[str]) -> str:
    p_need, m_need = food_requirement(state, data)
    total_need = p_need + m_need
    prince = state.prince

    if "use_cure_poison" in enabled and prince.poison_wounds > 0:
        return "use_cure_poison"
    if "use_healing_potion" in enabled and (prince.current_endurance <= 4 or prince.normal_wounds >= 4):
        return "use_healing_potion"

    # Prefer hunting in safe wilderness when healthy to conserve gold and food stores,
    # but avoid r215c farmland hunting (5=Mob e017, 6=Constabulary e050 -> 33% risk!) if fed.
    cur_info = data.hex_map.get(state.current_hex)
    if "hunt_and_eat" in enabled and prince.current_endurance >= 5:
        if cur_info.terrain == "farmland" and state.food >= total_need:
            pass
        elif state.food < total_need * 2 or cur_info.terrain in ("countryside", "forest"):
            return "hunt_and_eat"

    if "buy_meal_and_lodge" in enabled and state.gold >= total_need + 4:
        return "buy_meal_and_lodge"

    if "eat_stores" in enabled and state.food >= total_need:
        return "eat_stores"
    if "hunt_and_eat" in enabled:
        return "hunt_and_eat"
    if "buy_meal_and_lodge" in enabled and state.gold >= total_need + 1:
        return "buy_meal_and_lodge"
    return "eat_stores" if "eat_stores" in enabled else enabled[0]


def choose_next_command(
    state: GameState,
    data: GameData,
    strategy: str = STRATEGY_OPTIMIZED,
    rng: random.Random | None = None,
) -> dict[str, Any] | None:
    """Select the next engine command dict for the active prompt."""
    prompt = state.pending_prompt
    if prompt is None or prompt.kind == "end_game" or state.outcome is not None:
        return None

    enabled = _enabled_ids(state)
    if not enabled and prompt.kind != "hex_select":
        return None

    if strategy == STRATEGY_RANDOM:
        r = rng or random.Random()
        if prompt.kind == "action":
            non_free = [oid for oid in enabled if oid not in ("buy_food", "buy_clothes")]
            return {"type": "action", "action_id": r.choice(non_free or enabled)}
        if prompt.kind == "hex_select":
            if prompt.allowed_hexes and r.random() < 0.85:
                return {"type": "move_hex", "hex_id": r.choice(prompt.allowed_hexes)}
            return {"type": "stop_travel"}
        if prompt.kind == "choice":
            return {"type": "event_choice", "choice_id": r.choice(enabled)}
        if prompt.kind == "combat":
            return {"type": "combat", "choice_id": r.choice(enabled)}
        if prompt.kind == "upkeep":
            return {"type": "upkeep", "choice_id": r.choice(enabled)}
        return None

    # Optimized heuristic policy
    hex_total_days, last_day_in_hex, stay_days, stay_refs = _recent_hex_history(state)
    if prompt.kind == "action":
        if strategy == STRATEGY_DEADLINE:
            action = _choose_deadline_action(state, data, enabled, stay_days, stay_refs)
        else:
            action = _choose_action(
                state,
                data,
                enabled,
                stay_days,
                stay_refs,
                exploration_focus=(strategy == STRATEGY_EXPLORE_RECRUIT),
            )
        return {"type": "action", "action_id": action}
    if prompt.kind == "hex_select":
        return _choose_hex(
            state,
            data,
            prompt.allowed_hexes,
            can_stop=("stop" in enabled),
            hex_total_days=hex_total_days,
            last_day_in_hex=last_day_in_hex,
            explore_unvisited=(strategy == STRATEGY_EXPLORE_RECRUIT),
        )
    if prompt.kind == "choice":
        return {"type": "event_choice", "choice_id": _choose_event_choice(state, enabled)}
    if prompt.kind == "combat":
        return {"type": "combat", "choice_id": _choose_combat(state, enabled)}
    if prompt.kind == "upkeep":
        return {"type": "upkeep", "choice_id": _choose_upkeep(state, data, enabled)}
    return None


def run_benchmark(
    num_games: int = 200,
    start_seed: int = 1,
    strategy: str = STRATEGY_OPTIMIZED,
    stats: BotStats | None = None,
    max_steps: int = 800,
) -> BotStats:
    """Run headless seeded campaigns and accumulate BotStats."""
    engine = GameEngine()
    out = stats or BotStats(strategy_version=strategy)
    for i in range(num_games):
        seed = start_seed + i
        state = engine.new_game(seed=seed)
        py_rng = random.Random(seed * 7919)
        steps = 0
        while state.outcome is None and steps < max_steps:
            cmd = choose_next_command(state, engine.data, strategy=strategy, rng=py_rng)
            if cmd is None:
                break
            engine.apply(state, cmd)
            steps += 1
        outcome = state.outcome or "defeat"
        reason = state.outcome_reason or f"stopped_at_step_{steps}"
        out.record_run(
            seed=seed,
            outcome=outcome,
            days=state.day,
            final_gold=state.gold,
            final_hex=state.current_hex,
            reason=reason,
            strategy=strategy,
        )
    return out
