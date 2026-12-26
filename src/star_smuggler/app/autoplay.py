"""Heuristic optimized autoplay bot and benchmark runner for Star Smuggler."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from ..engine.config import DifficultyConfig
from ..engine.data_loader import GameData, load_game_data
from ..engine.engine import GameEngine
from ..engine.state import GameState, Prompt

STRATEGY_OPTIMIZED = "heuristic_v1"
STRATEGY_RANDOM = "random_baseline"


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

    if strategy == STRATEGY_RANDOM:
        r = rng or random.Random(state.seed + state.day * 31 + state.hours_left)
        return r.choice(enabled).id

    ids = {o.id for o in enabled}

    # --- Node selection menus ---
    if prompt.kind == "node_select":
        if prompt.title.startswith("Select Hyperjump"):
            # Prefer high wealth systems or single-jump hops when HC is tight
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
            # Prefer Space Station / City / Deep Space when ready to jump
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

    # --- Combat ---
    if prompt.kind == "combat":
        if state.duke.current_endurance <= 3 and "combat:escape" in ids:
            return "combat:escape"
        if "combat:shoot" in ids:
            return "combat:shoot"
        return enabled[0].id

    # --- Trade ---
    if prompt.kind == "trade" and state.active_trade is not None:
        off = state.active_trade
        base = int(data.equipment_meta(off.item_id)["base_price"])
        have = state.ship.hypercharges if off.item_id == "hc" else state.ship.total_cargo_items(off.item_id)
        # Sell cargo when offered good margin or cash low (never below 75% of base unless desperate)
        sell_all = next((o.id for o in enabled if o.id.startswith("trade:sell:") and o.id != "trade:sell:1"), None)
        if sell_all and off.item_id != "hc" and (off.sell_price >= base or state.money_on_hand < 450):
            return sell_all
        if "trade:sell:1" in ids and off.item_id != "hc" and have > 0 and (off.sell_price >= base or state.money_on_hand < 450):
            return "trade:sell:1"
        # Buy hypercharges when below 4
        if off.item_id == "hc" and state.ship.hypercharges < 4 and "trade:buy:1" in ids and state.money_on_hand >= off.buy_price + 350 and off.buy_price <= 550:
            return "trade:buy:1"
        # Buy illegal goods into secret hold when cash allows & price is good
        if off.illegal and "trade:buy_secret:1" in ids and state.money_on_hand >= off.buy_price + 500 and off.buy_price <= base * 0.85 and have < 2:
            return "trade:buy_secret:1"
        # Buy bargain trade goods (limit stock to avoid churning)
        if "trade:buy:1" in ids and off.item_id != "hc" and off.buy_price <= base * 0.85 and state.money_on_hand >= off.buy_price + 600 and have < 3:
            return "trade:buy:1"
        return "trade:done"

    # --- Event / Jail choices ---
    if prompt.kind == "choice":
        if "jail:attempt" in ids:
            return "jail:attempt"
        if "ev_continue" in ids:
            return "ev_continue"
        # Prefer paying small bribe if carrying contraband or wanted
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

    # --- Daily Action Menu ---
    if "action:medical" in ids and state.duke.wounds >= 2:
        return "action:medical"

    # Pay off loan immediately if we can clear it!
    pay_opt = next((o.id for o in enabled if o.id.startswith("action:pay_loan:")), None)
    if pay_opt:
        pay_amt = int(pay_opt.split(":")[2])
        if pay_amt >= state.loan_principal or state.money_on_hand >= 6_000:
            return pay_opt

    # Rest/repair if wounded or drive broken
    if state.ship.drive_broken and state.ship.total_cargo_items("ru") > 0 and "action:rrr" in ids:
        return "action:rrr"
    if state.duke.wounds >= 5 and "action:rrr" in ids:
        return "action:rrr"

    # Always make contacts while on surface/station to generate trades & cash
    if "action:contact" in ids and state.hours_left >= 2:
        return "action:contact"

    # Move off orbit / jump when ready
    node = data.node_meta(state.current_node)
    if node.level == "system" and "action:menu_jump" in ids and state.ship.hypercharges >= 3 and (state.is_wanted_here or state.day % 3 == 0):
        return "action:menu_jump"
    if "action:menu_move" in ids and state.hours_left >= 1:
        return "action:menu_move"
    return "action:rrr"


def run_benchmark(
    games: int = 25,
    strategy: str = STRATEGY_OPTIMIZED,
    base_seed: int = 1000,
    max_days: int = 80,
    max_steps: int = 1200,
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
