"""Heuristic autoplay bots (heuristic_v2 'Daring Smuggler', heuristic_v1, random_baseline) and benchmark runner."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from ..engine.config import DifficultyConfig
from ..engine.data_loader import GameData, load_game_data
from ..engine.engine import GameEngine
from ..engine.state import GameState, Prompt

STRATEGY_OPTIMIZED = "heuristic_v2"
STRATEGY_V1 = "heuristic_v1"
STRATEGY_RANDOM = "random_baseline"

_SUPPLY_ITEMS = frozenset({"hc", "fu", "lsu", "ru", "utility_suit", "sidearm", "heavy_weapon", "stasis_unit", "medical_kit", "forged_papers"})
_SMUGGLER_HOTSPOTS_RICH = frozenset({"Palace", "City", "Slums", "Ruins", "Scientific"})
_SMUGGLER_HOTSPOTS_SUPPLY = frozenset({"Rural", "Slums", "Ruins", "Industrial", "City", "Colony", "Scientific", "Mining"})


@dataclass
class BotStats:
    strategy: str
    games: int = 0
    victories: int = 0
    defeats: int = 0
    timeouts: int = 0
    total_days: int = 0
    total_jumps: int = 0
    total_trades: int = 0
    best_wealth: int = 0
    min_loan_left: int = 120_000
    failure_reasons: dict[str, int] = field(default_factory=dict)

    @property
    def win_rate(self) -> float:
        return (self.victories / self.games) if self.games else 0.0

    @property
    def avg_days(self) -> float:
        return (self.total_days / self.games) if self.games else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "games": self.games,
            "victories": self.victories,
            "defeats": self.defeats,
            "timeouts": self.timeouts,
            "win_rate": round(self.win_rate, 3),
            "avg_days": round(self.avg_days, 1),
            "avg_jumps": round(self.total_jumps / self.games, 1) if self.games else 0.0,
            "avg_trades": round(self.total_trades / self.games, 1) if self.games else 0.0,
            "best_wealth": self.best_wealth,
            "min_loan_left": self.min_loan_left,
            "failure_reasons": dict(self.failure_reasons),
        }


def _cargo_profile(state: GameState, data: GameData) -> tuple[int, int, int]:
    """Return (trade_cargo_count, trade_cargo_base_value, exposed_illegal_count)."""
    count = 0
    value = 0
    exposed_illegal = 0
    for bucket, is_secret in ((state.ship.cargo, False), (state.ship.secret_holds, True)):
        for item_id, qty in bucket.items():
            if qty <= 0 or item_id in _SUPPLY_ITEMS:
                continue
            meta = data.equipment_meta(item_id)
            count += qty
            value += int(meta.get("base_price", 100)) * qty
            if not is_secret and meta.get("illegal"):
                exposed_illegal += qty
    return count, value, exposed_illegal


def _matching_buyer_terrains(state: GameState, data: GameData) -> set[str]:
    """Return surface/station terrain types that buy cargo Duke currently carries."""
    by_area = data.tables.get("trade_goods_by_area", {})
    held = {
        k
        for bucket in (state.ship.cargo, state.ship.secret_holds)
        for k, qty in bucket.items()
        if qty > 0 and k not in _SUPPLY_ITEMS
    }
    terrains: set[str] = set()
    for area, goods in by_area.items():
        if held & set(goods):
            terrains.add(area)
    return terrains


def _system_has_buyer(sys_id: str, buyer_terrains: set[str], data: GameData) -> bool:
    if not buyer_terrains:
        return False
    for n in data.nodes.values():
        if n.sys_id == sys_id and n.terrain in buyer_terrains:
            return True
    return False


def _exploration_profile(state: GameState, data: GameData) -> dict[str, Any]:
    """Summarize node visits, recent backtracks, visited systems, and wager cadence from state.log."""
    node_visits: dict[str, int] = {}
    recent_visits: dict[str, int] = {}
    recent_travel_seq: list[str] = []
    visited_sys_names: set[str] = {data.system_meta("regari").name}
    last_jump_day = 1
    career_wagers = 0
    recent_wagers_3d = 0
    last_wager_lost_day = -100

    for entry in state.log:
        if entry.category == "travel" and entry.message.startswith("Traveled to "):
            # Format: "Traveled to {dst.name} ({hrs}h by {mode})."
            idx = entry.message.rfind(" (")
            if idx > 12:
                name = entry.message[12:idx]
                node_visits[name] = node_visits.get(name, 0) + 1
                if state.day - entry.day <= 5:
                    recent_visits[name] = recent_visits.get(name, 0) + 1
                recent_travel_seq.append(name)
        elif entry.category == "hyperjump" and " to " in entry.message:
            sys_part = entry.message.rsplit(" to ", 1)[1].rstrip("!")
            visited_sys_names.add(sys_part)
            last_jump_day = max(last_jump_day, entry.day)
        elif "the wager" in entry.message:
            career_wagers += 1
            if state.day - entry.day <= 3:
                recent_wagers_3d += 1
            if "Lost the wager" in entry.message:
                last_wager_lost_day = max(last_wager_lost_day, entry.day)

    visited_sys_ids = {sid for sid, sm in data.systems.items() if sm.name in visited_sys_names}
    visited_sys_ids.add(state.current_system)
    prev_node_name = recent_travel_seq[-2] if len(recent_travel_seq) >= 2 else None
    recent_window_names = set(recent_travel_seq[-4:])
    return {
        "node_visits": node_visits,
        "recent_visits": recent_visits,
        "prev_node_name": prev_node_name,
        "recent_window_names": recent_window_names,
        "visited_systems": visited_sys_ids,
        "days_in_system": max(0, state.day - last_jump_day),
        "career_wagers": career_wagers,
        "recent_wagers_3d": recent_wagers_3d,
        "last_wager_lost_day": last_wager_lost_day,
    }


def _ship_distances(state: GameState, data: GameData) -> dict[str, int]:
    """Return unweighted shortest-path hop counts to state.ship_location within current system."""
    dist: dict[str, int] = {state.ship_location: 0}
    q = [state.ship_location]
    head = 0
    while head < len(q):
        cur = q[head]
        head += 1
        d = dist[cur] + 1
        for edge in data.adjacency.get(cur, ()):
            if edge.dst not in dist and data.node_meta(edge.dst).sys_id == state.current_system:
                dist[edge.dst] = d
                q.append(edge.dst)
    return dist


def _wants_to_jump(state: GameState, data: GameData, days_in_system: int = 0) -> bool:
    if state.ship.drive_broken or state.ship.hypercharges < 1:
        return False
    wealth = data.system_meta(state.current_system).wealth
    cargo_cnt, cargo_val, _ = _cargo_profile(state, data)
    buyers = _matching_buyer_terrains(state, data)
    can_sell_here = _system_has_buyer(state.current_system, buyers, data)
    node = data.node_meta(state.current_node)
    min_hc = 3 if (state.money_on_hand >= 600 and days_in_system < 12 and node.terrain != "Deep Space") else 2

    if state.is_wanted_here:
        return True
    if state.ship.hypercharges < 2:
        return False  # Never jump into a blind dead-end with only 1 HC unless wanted!
    if node.terrain == "Deep Space" and state.ship.hypercharges >= 2:
        return True
    if state.ship.hypercharges < min_hc:
        return False
    if cargo_cnt >= 1 and not can_sell_here:
        return True
    if cargo_cnt == 0 and wealth >= 50:
        return True
    if wealth < 50 and (cargo_cnt >= 2 or cargo_val >= 800):
        return True
    if days_in_system >= 10:
        return True
    if wealth <= 15 and state.ship.hypercharges >= 3 and state.day >= 4 and (cargo_cnt >= 1 or state.money_on_hand >= 900):
        return True
    return False


def _choose_v1(
    state: GameState,
    prompt: Prompt,
    data: GameData,
) -> str:
    """Legacy v1 policy preserved for empirical benchmarking comparison."""
    enabled = [o for o in prompt.options if o.enabled]
    ids = {o.id for o in enabled}

    if prompt.kind == "node_select":
        if prompt.title.startswith("Select Hyperjump"):
            jump_opts = [o for o in enabled if o.id.startswith("jump:")]
            if jump_opts:
                def score_jump(opt: Any) -> float:
                    sid = str(opt.metadata.get("sys_id", ""))
                    cost = int(opt.metadata.get("cost", 5))
                    wealth = data.system_meta(sid).wealth if sid in data.systems else 0
                    return (wealth * 1.2) - (cost * 18.0) - (50.0 if sid in state.wanted_systems else 0.0)
                return max(jump_opts, key=score_jump).id
            return "action:cancel_menu"
        move_opts = [o for o in enabled if o.id.startswith("move:")]
        if move_opts:
            def score_move(opt: Any) -> float:
                nid = str(opt.metadata.get("node_id", ""))
                n = data.node_meta(nid)
                sc = 0.0
                if state.duke.wounds >= 4 and n.medical:
                    sc += 40.0
                if n.terrain in ("City", "Space Station", "Gambling", "Palace"):
                    sc += 18.0
                if n.terrain == "Deep Space" and state.ship.hypercharges >= 3:
                    sc += 22.0
                if n.banking and state.money_on_hand >= 3000:
                    sc += 10.0
                if nid == state.current_node:
                    sc -= 50.0
                return sc
            return max(move_opts, key=score_move).id
        return "action:cancel_menu"

    if prompt.kind == "combat":
        if state.duke.current_endurance <= 3 and "combat:escape" in ids:
            return "combat:escape"
        if "combat:shoot" in ids:
            return "combat:shoot"
        return enabled[0].id

    if prompt.kind == "trade" and state.active_trade is not None:
        off = state.active_trade
        base = int(data.equipment_meta(off.item_id)["base_price"])
        have = state.ship.hypercharges if off.item_id == "hc" else state.ship.total_cargo_items(off.item_id)
        sell_all = next((o.id for o in enabled if o.id.startswith("trade:sell:") and o.id != "trade:sell:1"), None)
        if sell_all and off.item_id != "hc" and (off.sell_price >= base or state.money_on_hand < 450):
            return sell_all
        if "trade:sell:1" in ids and off.item_id != "hc" and have > 0 and (off.sell_price >= base or state.money_on_hand < 450):
            return "trade:sell:1"
        if off.item_id == "hc" and state.ship.hypercharges < 4 and "trade:buy:1" in ids and state.money_on_hand >= off.buy_price + 350 and off.buy_price <= 550:
            return "trade:buy:1"
        if off.illegal and "trade:buy_secret:1" in ids and state.money_on_hand >= off.buy_price + 500 and off.buy_price <= base * 0.85 and have < 2:
            return "trade:buy_secret:1"
        if "trade:buy:1" in ids and off.item_id != "hc" and off.buy_price <= base * 0.85 and state.money_on_hand >= off.buy_price + 600 and have < 3:
            return "trade:buy:1"
        return "trade:done"

    if prompt.kind == "choice":
        if "jail:attempt" in ids:
            return "jail:attempt"
        if "ev_continue" in ids:
            return "ev_continue"
        bribe = next((o.id for o in enabled if o.id.startswith("ev_bribe:")), None)
        if bribe and (state.is_wanted_here or any(data.equipment_meta(k).get("illegal") for k in state.ship.cargo)):
            return bribe
        comply = next((o.id for o in enabled if o.id.startswith("ev_comply:")), None)
        if comply:
            return comply
        hire = next((o.id for o in enabled if o.id.startswith("ev_hire:")), None)
        if hire and state.money_on_hand >= 2500 and len(state.crew) < 3:
            return hire
        skip = next((o.id for o in enabled if o.id.startswith("ev_skip:")), None)
        if skip:
            return skip
        return enabled[0].id

    if "action:medical" in ids and state.duke.wounds >= 2:
        return "action:medical"
    pay_opt = next((o.id for o in enabled if o.id.startswith("action:pay_loan:")), None)
    if pay_opt:
        pay_amt = int(pay_opt.split(":")[2])
        if pay_amt >= state.loan_principal or state.money_on_hand >= 6_000:
            return pay_opt
    if state.ship.drive_broken and state.ship.total_cargo_items("ru") > 0 and "action:rrr" in ids:
        return "action:rrr"
    if state.duke.wounds >= 5 and "action:rrr" in ids:
        return "action:rrr"
    if "action:contact" in ids and state.hours_left >= 2:
        return "action:contact"
    node = data.node_meta(state.current_node)
    if node.level == "system" and "action:menu_jump" in ids and state.ship.hypercharges >= 3 and (state.is_wanted_here or state.day % 3 == 0):
        return "action:menu_jump"
    if "action:menu_move" in ids and state.hours_left >= 1:
        return "action:menu_move"
    return "action:rrr"


def _choose_v2(
    state: GameState,
    prompt: Prompt,
    data: GameData,
    rng: random.Random,
) -> str:
    """'Daring Smuggler' v2 policy: explores sectors/locations, limits gambling loops, and chases smuggling wins."""
    enabled = [o for o in prompt.options if o.enabled]
    ids = {o.id for o in enabled}
    wealth = data.system_meta(state.current_system).wealth
    cargo_cnt, cargo_val, exposed_illegal = _cargo_profile(state, data)
    buyer_terrains = _matching_buyer_terrains(state, data)
    exp = _exploration_profile(state, data)
    wants_jump = _wants_to_jump(state, data, days_in_system=exp["days_in_system"])
    on_ship = state.current_node == state.ship_location
    need_hc = state.ship.hypercharges <= 2 and not wants_jump
    need_ru = (bool(state.ship.broken_systems) or state.ship.hull_hits > 0) and state.ship.total_cargo_items("ru") == 0
    has_spaceport = any(n.sys_id == state.current_system and n.terrain == "Spaceport" for n in data.nodes.values())
    node = data.node_meta(state.current_node)
    ship_dists = _ship_distances(state, data) if not on_ship else {}
    cur_ship_dist = ship_dists.get(state.current_node, 99)
    must_reclaim_ship = (not on_ship) and not (state.ship.drive_broken and need_ru) and (
        wants_jump
        or node.level == "system"
        or state.is_wanted_here
        or state.hours_left <= 3
        or cur_ship_dist >= 3
        or exp["days_in_system"] >= 8
    )
    gambling_cooldown = (
        not state.loan_in_default
        and (
            exp["career_wagers"] >= 8
            or exp["recent_wagers_3d"] > 0
            or (state.day - exp["last_wager_lost_day"]) < 4
        )
    )
    today_activity = sum(
        1 for e in state.log if e.day == state.day and e.category in ("contact", "trade", "combat", "event")
    )

    # --- Node selection menus ---
    if prompt.kind == "node_select":
        if prompt.title.startswith("Select Hyperjump"):
            jump_opts = [o for o in enabled if o.id.startswith("jump:")]
            if jump_opts:
                visited_sys = exp["visited_systems"]

                def score_jump(opt: Any) -> float:
                    sid = str(opt.metadata.get("sys_id", ""))
                    cost = int(opt.metadata.get("cost", 5))
                    hops = int(opt.metadata.get("hops", 1))
                    tw = data.system_meta(sid).wealth if sid in data.systems else 0
                    tt = data.system_meta(sid).tech if sid in data.systems else 0
                    sc = 0.0
                    if cargo_cnt >= 1:
                        sc += tw * 2.3 - cost * 11.0
                        if _system_has_buyer(sid, buyer_terrains, data):
                            sc += 80.0
                    elif wealth >= 50:
                        sc += (65.0 - tw) * 1.4 + tt * 0.45 - (hops * 16.0)
                    else:
                        sc += tw * 1.2 + tt * 0.4 - (hops * 15.0)
                    if sid not in visited_sys:
                        sc += 65.0  # Strongly reward charting unexplored star systems!
                    if sid in state.wanted_systems:
                        sc -= 160.0
                    if state.bank_accounts.get(sid, 0) >= 1_500 and (state.total_wealth >= state.loan_principal or state.money_on_hand < 1_000):
                        sc += 95.0
                    if cost >= state.ship.hypercharges and not state.is_wanted_here:
                        sc -= 220.0  # Always preserve >= 1 HC reserve unless fleeing!
                    return sc + rng.uniform(-7.0, 7.0)
                return max(jump_opts, key=score_jump).id
            return "action:cancel_menu"

        move_opts = [o for o in enabled if o.id.startswith("move:")]
        if move_opts:
            node_visits: dict[str, int] = exp["node_visits"]
            recent_visits: dict[str, int] = exp["recent_visits"]
            prev_node_name: str | None = exp["prev_node_name"]
            recent_window_names: set[str] = exp["recent_window_names"]

            def score_move(opt: Any) -> float:
                nid = str(opt.metadata.get("node_id", ""))
                hrs = int(opt.metadata.get("hours", 1))
                dst = data.node_meta(nid)
                sc = 0.0
                if not on_ship:
                    dst_ship_dist = ship_dists.get(nid, 99)
                    if nid == state.ship_location:
                        sc += 185.0 if must_reclaim_ship else 42.0
                    elif dst_ship_dist < cur_ship_dist:
                        sc += 135.0 if must_reclaim_ship else 25.0
                    elif dst.terrain in ("Orbit", "Deep Space"):
                        sc -= 140.0  # Never shuttle away into orbit without the starship!
                if state.duke.wounds >= 3 and dst.medical and state.money_on_hand >= 40:
                    sc += 85.0
                if need_ru and dst.terrain in ("Spaceport", "Industrial", "Mining", "Space Station"):
                    sc += 130.0 if dst.level == "surface" else (140.0 if not has_spaceport else 85.0)
                if need_hc and not state.is_wanted_here and state.money_on_hand >= 500:
                    if dst.terrain == "Spaceport":
                        sc += 160.0
                    elif dst.terrain == "Space Station":
                        sc += 185.0 if not has_spaceport else 42.0
                    elif not has_spaceport and node.level == "surface" and dst.terrain == "Orbit" and on_ship:
                        sc += 95.0
                if wants_jump and on_ship and not state.ship.drive_broken:
                    if node.level == "surface" and dst.terrain in ("Orbit", "Space Station"):
                        sc += 105.0 if dst.terrain == "Orbit" else 35.0
                    elif node.level == "system" and dst.terrain == "Deep Space" and hrs <= state.hours_left:
                        sc += 135.0
                    elif node.level == "system" and dst.terrain == "Orbit":
                        sc += 50.0
                elif not must_reclaim_ship:
                    if node.level == "system" and dst.level == "surface":
                        sc += 90.0
                    if dst.level == "system" and dst.terrain == "Space Station" and not (need_hc and not has_spaceport):
                        sc -= 35.0
                    if dst.terrain in buyer_terrains:
                        sc += 48.0
                    hotspots = _SMUGGLER_HOTSPOTS_RICH if wealth >= 50 else _SMUGGLER_HOTSPOTS_SUPPLY
                    if dst.terrain in hotspots:
                        sc += 18.0
                    if dst.terrain in ("Ruins", "Palace", "Scientific", "City"):
                        sc += 10.0
                    if dst.terrain == "Gambling":
                        sc -= 45.0 if gambling_cooldown else 4.0
                    if dst.banking and state.total_bank > 0 and state.total_wealth >= state.loan_principal and state.current_bank_balance > 0:
                        sc += 120.0
                    elif dst.banking and state.money_on_hand >= 4_500 and state.total_bank < 5_000 and state.papers_type == "real":
                        sc += 18.0
                    if (exposed_illegal > 0 or state.is_wanted_here) and dst.terrain in ("Military", "Prison"):
                        sc -= 45.0

                    # Strong novelty & anti-looping terms: sweep the full map instead of 2-node loops!
                    visits = node_visits.get(dst.name, 0)
                    rec_v = recent_visits.get(dst.name, 0)
                    if visits == 0 and dst.terrain not in ("Prison", "Orbit", "Deep Space", "Asteroids"):
                        sc += 65.0
                    else:
                        sc -= (rec_v * 20.0) + (min(8, visits) * 6.0)
                    if dst.terrain == "Asteroids":
                        sc -= 25.0
                    if dst.name == prev_node_name:
                        sc -= 80.0
                    elif dst.name in recent_window_names:
                        sc -= 26.0

                tapped = state.consecutive_contact_days.get(nid, 0)
                sc -= tapped * 12.0
                if nid == state.current_node:
                    sc -= 70.0
                return sc + rng.uniform(-5.0, 5.0)
            return max(move_opts, key=score_move).id
        return "action:cancel_menu"

    # --- Combat ---
    if prompt.kind == "combat":
        cb = state.combat
        active_cnt = len(cb.active_enemies) if cb else 1
        if cb and cb.is_space_combat and "combat:escape" in ids:
            if state.ship.hull_hits >= 2 or (state.ship.hull_hits >= 1 and active_cnt >= 2) or active_cnt >= 3:
                return "combat:escape"
        if state.duke.current_endurance <= 2 and "combat:escape" in ids:
            return "combat:escape"
        if state.duke.current_endurance <= 4 and active_cnt >= 2 and "combat:escape" in ids:
            return "combat:escape"
        if cb and cb.active_enemies and not cb.is_space_combat and "combat:brawl" in ids:
            tgt = cb.active_enemies[0]
            if (tgt.current_endurance <= 3 and state.duke.hand_to_hand >= state.duke.marksmanship) or (
                state.duke.current_endurance >= 7 and rng.random() < 0.35
            ):
                return "combat:brawl"
        if "combat:shoot" in ids:
            return "combat:shoot"
        return enabled[0].id

    # --- Trade ---
    if prompt.kind == "trade" and state.active_trade is not None:
        off = state.active_trade
        base = int(data.equipment_meta(off.item_id)["base_price"])
        have = state.ship.hypercharges if off.item_id == "hc" else state.ship.total_cargo_items(off.item_id)
        is_supply = off.item_id in _SUPPLY_ITEMS

        good_market = (not is_supply or have >= 4) and (
            off.sell_price >= base * 1.15
            or (wealth >= 45 and off.sell_price >= base * 0.90)
            or (off.item_id == "spices" and off.sell_price >= base * 0.85)
        )
        urgent_cash = (not is_supply) and state.money_on_hand < 450 and off.sell_price >= base * 0.75
        should_sell = (off.item_id != "hc") and have > 0 and (good_market or urgent_cash)
        if should_sell:
            sell_all = next((o.id for o in enabled if o.id.startswith("trade:sell:") and o.id != "trade:sell:1"), None)
            if sell_all:
                return sell_all
            if "trade:sell:1" in ids:
                return "trade:sell:1"

        if off.item_id == "hc" and "trade:buy:1" in ids:
            target_hc = 6 if state.money_on_hand >= 2_500 else 5
            if state.ship.hypercharges < target_hc and off.buy_price <= 620 and state.money_on_hand >= off.buy_price + 200:
                return "trade:buy:1"

        if off.item_id == "ru" and "trade:buy:1" in ids:
            target_ru = 3 if (state.ship.broken_systems or state.ship.hull_hits > 0) else 2
            max_ru_price = 320 if (state.ship.broken_systems or state.ship.hull_hits > 0) else 190
            if have < target_ru and off.buy_price <= max_ru_price and state.money_on_hand >= off.buy_price + 150:
                return "trade:buy:1"

        if off.item_id == "lsu" and "trade:buy:1" in ids and have < 2 and off.buy_price <= 220 and state.money_on_hand >= off.buy_price + 150:
            return "trade:buy:1"

        if off.item_id == "forged_papers" and state.papers_type == "none" and "trade:buy:1" in ids and state.money_on_hand >= off.buy_price + 200:
            return "trade:buy:1"

        if not is_supply and have < 4:
            secret_used = sum(state.ship.secret_holds.values())
            if off.illegal and "trade:buy_secret:1" in ids and secret_used < state.ship.max_secret_cu:
                max_sec = 1.15 if wealth < 50 else 0.85
                if off.buy_price <= base * max_sec and state.money_on_hand >= off.buy_price + 300:
                    return "trade:buy_secret:1"
            if off.illegal and "trade:buy:1" in ids and exposed_illegal < 2 and (len(state.crew) >= 2 or secret_used >= 1):
                if off.buy_price <= base * 0.92 and state.money_on_hand >= off.buy_price + 500:
                    return "trade:buy:1"
            max_legal = 1.05 if wealth < 50 else 0.78
            if not off.illegal and "trade:buy:1" in ids and off.buy_price <= base * max_legal and state.money_on_hand >= off.buy_price + 350:
                return "trade:buy:1"
        return "trade:done"

    # --- Event / Jail choices ---
    if prompt.kind == "choice":
        if "jail:attempt" in ids:
            if state.jail_days >= 4 and "jail:stasis" in ids:
                return "jail:stasis"
            return "jail:attempt"
        if "ev_continue" in ids:
            return "ev_continue"

        wager = next((o.id for o in enabled if o.id.startswith("ev_wager:")), None)
        if wager:
            bet = int(wager.split(":")[2])
            gamble_ok = (
                state.loan_in_default
                or (
                    exp["career_wagers"] < 8
                    and exp["recent_wagers_3d"] == 0
                    and (state.day - exp["last_wager_lost_day"]) >= 4
                    and state.money_on_hand >= (bet * 2) + 500
                )
            )
            if gamble_ok:
                return wager
            skip = next((o.id for o in enabled if o.id.startswith("ev_skip:")), None)
            if skip:
                return skip

        hire = next((o.id for o in enabled if o.id.startswith("ev_hire:")), None)
        if hire and len(state.crew) < 4 and state.money_on_hand >= 700:
            return hire

        bribe = next((o.id for o in enabled if o.id.startswith("ev_bribe:")), None)
        fight = next((o.id for o in enabled if o.id.startswith("ev_fight:")), None)
        comply = next((o.id for o in enabled if o.id.startswith("ev_comply:")), None)
        hot = state.is_wanted_here or exposed_illegal > 0 or state.papers_type == "forged"
        if hot:
            if fight and state.duke.current_endurance >= 7 and (len(state.crew) >= 2 or exposed_illegal >= 2) and rng.random() < 0.40:
                return fight
            if bribe:
                return bribe
            if fight and state.duke.current_endurance >= 6:
                return fight
        elif wealth <= 40:
            if bribe and state.money_on_hand >= 600 and rng.random() < 0.25:
                return bribe
            if fight and state.duke.current_endurance >= 8 and rng.random() < 0.15:
                return fight
        if comply:
            return comply
        skip = next((o.id for o in enabled if o.id.startswith("ev_skip:")), None)
        if skip:
            return skip
        return enabled[0].id

    # --- Daily Action Menu ---
    if "action:medical" in ids and state.duke.wounds >= 2 and state.money_on_hand >= 35:
        return "action:medical"

    if (
        "action:recover_cache" in ids
        and state.money_on_hand < 4_500
        and any(c.node_id == state.current_node and c.day_placed < state.day for c in state.caches)
    ):
        return "action:recover_cache"

    if "action:withdraw_all" in ids and state.papers_type == "real":
        if (
            (state.money_on_hand + state.current_bank_balance >= state.loan_principal)
            or state.money_on_hand < 1_000
            or (state.total_wealth >= state.loan_principal and state.current_bank_balance > 0)
            or state.loan_in_default
        ):
            return "action:withdraw_all"

    pay_opt = next((o.id for o in enabled if o.id.startswith("action:pay_loan:")), None)
    if pay_opt:
        pay_amt = int(pay_opt.split(":")[2])
        if pay_amt >= state.loan_principal:
            return pay_opt
        if state.money_on_hand >= 6_500 and state.current_bank_balance >= 1_500 and state.total_wealth < state.loan_principal:
            return pay_opt

    deposited_today = any(e.day == state.day and e.category == "bank" for e in state.log[-10:])
    if (
        "action:deposit_half" in ids
        and not state.loan_in_default
        and not deposited_today
        and state.money_on_hand >= 5_500
        and state.total_bank < 4_500
        and state.total_wealth < state.loan_principal
        and state.papers_type == "real"
    ):
        return "action:deposit_half"

    cache_factor = int(data.tables.get("r242_cache_base", {}).get(node.terrain, 5))
    if (
        "action:cache_500" in ids
        and node.level == "surface"
        and cache_factor <= 2
        and len(state.caches) == 0
        and state.money_on_hand >= 5_500
        and state.total_wealth < state.loan_principal
        and state.day <= 70
    ):
        return "action:cache_500"

    if (state.ship.drive_broken or state.ship.hull_hits >= 1 or bool(state.ship.broken_systems)) and state.ship.total_cargo_items("ru") > 0 and "action:rrr" in ids:
        return "action:rrr"
    if state.duke.wounds >= 6 and "action:rrr" in ids:
        return "action:rrr"

    # Execute Hyperjump when at Deep Space (risk 0) or desperate hot-jump from Orbit/Station
    if on_ship and node.level == "system" and "action:menu_jump" in ids and wants_jump:
        hot_jump_ok = (
            node.terrain in ("Orbit", "Space Station")
            and state.ship.hull_hits == 0
            and (
                state.is_wanted_here
                or (state.loan_in_default and state.loan_default_days_left <= 6)
            )
        )
        if node.terrain == "Deep Space" or hot_jump_ok:
            return "action:menu_jump"

    # If in Orbit on ship wanting a clean Deep Space departure with < 4h left today, rest until morning
    if wants_jump and on_ship and node.terrain == "Orbit" and state.hours_left < 4 and not state.is_wanted_here:
        return "action:rrr"

    # Contact immediately at refueling/repair/buyer hubs or un-contacted districts before fleeing
    hc_hub_ok = node.terrain in ("Spaceport", "Space Station") if has_spaceport else node.terrain == "Space Station"
    ru_hub_ok = node.terrain in ("Spaceport", "Industrial", "Mining", "Space Station")
    urgent_medical = state.duke.wounds >= 4 and not node.medical and state.money_on_hand >= 60
    must_leave_for_ship = (not on_ship) and (node.level == "system" or wants_jump or state.hours_left <= 3)
    can_contact_now = (
        "action:contact" in ids
        and state.hours_left >= 2
        and not urgent_medical
        and not must_leave_for_ship
        and (
            (need_hc and hc_hub_ok and state.money_on_hand >= 500)
            or (need_ru and ru_hub_ok and state.money_on_hand >= 200)
            or (cargo_cnt >= 1 and node.terrain in buyer_terrains)
            or (
                not (wants_jump and on_ship)
                and not (need_hc and not hc_hub_ok and state.money_on_hand >= 500 and not state.is_wanted_here)
                and not (need_ru and not ru_hub_ok and state.money_on_hand >= 200)
                and node.terrain not in ("Orbit", "Deep Space", "Asteroids")
                and not (node.terrain == "Gambling" and gambling_cooldown)
            )
        )
    )
    if can_contact_now:
        return "action:contact"

    # Navigate urgently toward parked ship, jump point, repairs, medical, HC, buyer hubs, or fresh districts
    should_move = (
        must_reclaim_ship
        or (wants_jump and on_ship and (node.level == "system" or state.hours_left >= 5))
        or (node.level == "system" and not (need_hc and node.terrain == "Space Station"))
        or (need_ru and not ru_hub_ok)
        or urgent_medical
        or (need_hc and not state.is_wanted_here and not hc_hub_ok and state.money_on_hand >= 500)
        or (bool(buyer_terrains) and wealth >= 40 and node.terrain not in buyer_terrains and today_activity >= 1)
        or (node.terrain in ("Rough", "Craters", "Asteroids", "Orbit", "Gambling") and today_activity >= 1)
        or (today_activity >= 2)
    )
    if "action:menu_move" in ids and should_move and state.hours_left >= 2:
        return "action:menu_move"

    if "action:contact" in ids and state.hours_left >= 2:
        return "action:contact"

    if "action:menu_move" in ids and state.hours_left >= 1:
        return "action:menu_move"
    return "action:rrr"


def choose_bot_action(
    state: GameState,
    prompt: Prompt,
    data: GameData,
    strategy: str = STRATEGY_OPTIMIZED,
    rng: random.Random | None = None,
) -> str:
    enabled = [o for o in prompt.options if o.enabled]
    if not enabled:
        return "action:rrr"
    if len(enabled) == 1:
        return enabled[0].id

    r = rng or random.Random(state.seed * 131 + state.day * 31 + state.hours_left)
    if strategy == STRATEGY_RANDOM:
        return r.choice(enabled).id
    if strategy == STRATEGY_V1:
        return _choose_v1(state, prompt, data)
    return _choose_v2(state, prompt, data, r)


def run_benchmark(
    games: int = 25,
    strategy: str = STRATEGY_OPTIMIZED,
    base_seed: int = 1000,
    max_days: int = 80,
    max_steps: int = 2400,
    config: DifficultyConfig | None = None,
    data: GameData | None = None,
) -> BotStats:
    gdata = data or load_game_data()
    engine = GameEngine(gdata)
    stats = BotStats(strategy=strategy)

    for i in range(games):
        seed = base_seed + i
        cfg = DifficultyConfig.from_dict(config.to_dict()) if config else DifficultyConfig()
        res = engine.new_game(seed=seed, config=cfg)
        state = res.state
        prompt = res.prompt
        rng = random.Random(seed * 997)
        steps = 0
        while state.outcome is None and state.day <= max_days and steps < max_steps:
            act = choose_bot_action(state, prompt, gdata, strategy=strategy, rng=rng)
            res = engine.apply(state, act)
            state = res.state
            prompt = res.prompt
            steps += 1

        stats.games += 1
        stats.total_days += state.day
        stats.total_jumps += state.total_jumps
        stats.total_trades += state.total_trades
        stats.best_wealth = max(stats.best_wealth, state.total_wealth)
        stats.min_loan_left = min(stats.min_loan_left, state.loan_principal)
        if state.outcome == "victory":
            stats.victories += 1
        elif state.outcome == "defeat":
            stats.defeats += 1
            reason = state.short_outcome or "Defeat"
            stats.failure_reasons[reason] = stats.failure_reasons.get(reason, 0) + 1
        else:
            stats.timeouts += 1
    return stats
