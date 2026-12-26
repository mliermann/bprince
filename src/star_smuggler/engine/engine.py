"""Headless state machine driving Star Smuggler (Heritage USA 1982 / v1.1)."""

from __future__ import annotations

import json
from typing import Any

from .combat import resolve_combat_round
from .config import DifficultyConfig
from .data_loader import GameData, load_game_data
from .dice import DiceRoller
from .economy import (
    deposit_bank,
    execute_buy,
    execute_sell,
    heal_duke_medical,
    pay_loan_principal,
    place_cache,
    process_weekly_loan,
    recover_caches_here,
    repair_ship,
    withdraw_bank,
)
from .events import (
    lookup_r233,
    resolve_event_choice,
    resolve_stasis_recovery,
    trigger_event,
)
from .sector import (
    check_life_support,
    detection_threshold,
    hyperjump_risk_factor,
    legal_hyperjumps,
    legal_local_moves,
    system_arrival_orbit,
    system_deep_space_node,
)
from .state import (
    Character,
    GameState,
    Prompt,
    PromptOption,
    Starship,
    StepResult,
)
from .victory import check_victory_or_defeat, trigger_defeat


class GameEngine:
    """Pure, deterministic, GUI-free Star Smuggler rules engine."""

    def __init__(self, data: GameData | None = None) -> None:
        self.data = data or load_game_data()

    def _dice_for(self, state: GameState) -> DiceRoller:
        dr = DiceRoller.from_seed(state.seed)
        if state.rng_state_json:
            raw = json.loads(state.rng_state_json)
            # Reconstruct nested tuples expected by random.Random.setstate
            dr.set_state((raw[0], tuple(raw[1]), raw[2]))
        return dr

    def _save_rng(self, state: GameState, dr: DiceRoller) -> None:
        st = dr.get_state()
        state.rng_state_json = json.dumps([st[0], list(st[1]), st[2]])

    def new_game(self, seed: int = 1982, config: DifficultyConfig | None = None) -> StepResult:
        cfg = config or DifficultyConfig()
        dice = DiceRoller.from_seed(seed)

        if cfg.connection_pattern == "random":
            pat_roll = dice.d6("Random sector connection pattern", rule_ref="r208")
            pattern = str(pat_roll.total)
        else:
            pattern = cfg.connection_pattern if cfg.connection_pattern in self.data.patterns else "1"

        if cfg.starting_cunning is not None:
            cunning = max(0, min(6, cfg.starting_cunning))
        else:
            c_rec = dice.d6("Roll Duke Springer's Cunning", rule_ref="r202")
            cunning = c_rec.total

        duke = Character(
            id="duke",
            name="Duke Springer",
            role="captain",
            marksmanship=5,
            hand_to_hand=6,
            max_endurance=10,
            wounds=0,
            weapon="sidearm",
            weapon_tech=1,
            has_suit=True,
            daily_wage=0,
            is_duke=True,
        )
        ship = Starship(
            name="Antelope",
            hull_hits=0,
            max_hull=6,
            hypercharges=4,
            max_hypercharges=6,
            guns_installed=True,
            guns_tech=1,
            cargo={"fu": 4, "lsu": 3, "ru": 2, "spices": 1},
            secret_holds={"brandy": 1},
        )

        start_node = self.data.start_node
        start_sys = self.data.start_system
        state = GameState(
            seed=seed,
            config=cfg,
            connection_pattern=pattern,
            day=1,
            hours_left=10,
            phase="action",
            cunning=cunning,
            current_system=start_sys,
            current_node=start_node,
            travel_mode="starship",
            ship_location=start_node,
            money_on_hand=cfg.effective_cash(),
            bank_accounts={},
            papers_type="real",
            loan_principal=cfg.effective_loan(),
            loan_interest_due=cfg.effective_interest(),
            crew=[duke],
            ship=ship,
        )
        state.add_log(
            f"Campaign started in {self.data.system_meta(start_sys).name} (Pattern {pattern}, Cunning {cunning}, Loan {state.loan_principal:,} S).",
            category="event",
            ref_id="r201b",
        )
        state.last_rolls = list(dice.history)
        self._save_rng(state, dice)
        prompt = self.build_prompt(state)
        state.pending_prompt = prompt
        return StepResult(state=state, prompt=prompt, new_logs=list(state.log), rolls=list(dice.history))

    def build_prompt(self, state: GameState) -> Prompt:
        if state.outcome is not None or state.phase == "ended":
            return Prompt(
                kind="end_game",
                title="VICTORY" if state.outcome == "victory" else "DEFEAT",
                body=state.outcome_reason or "Campaign ended.",
                options=[PromptOption(id="noop", label="Campaign Complete", enabled=False)],
            )

        if state.phase == "event" and state.pending_prompt and state.pending_prompt.kind == "choice":
            return state.pending_prompt

        if state.phase == "combat" and state.combat is not None:
            cb = state.combat
            el = ", ".join(f"{e.name} (END {e.current_endurance}/{e.max_endurance})" for e in cb.active_enemies)
            opts = [
                PromptOption(id="combat:shoot", label="Fire weapon", detail=f"M={state.duke.marksmanship} + tech"),
                PromptOption(id="combat:brawl", label="Hand-to-hand", detail=f"H={state.duke.hand_to_hand}"),
                PromptOption(id="combat:escape", label="Break away & escape", detail="Roll vs Cunning"),
            ]
            if cb.can_surrender:
                opts.append(PromptOption(id="combat:surrender", label="Surrender", detail="Jail or ransom"))
            return Prompt(
                kind="combat",
                title=f"COMBAT · Round {cb.round_num}: {cb.title}",
                body=f"Hostiles: {el}\nDuke END: {state.duke.current_endurance}/{state.duke.max_endurance} | Ship Hull: {state.ship.hull_hits}/{state.ship.max_hull}",
                options=opts,
                rule_ref="r230",
                event_id=cb.source_event,
            )

        if state.phase == "trade" and state.active_trade is not None:
            off = state.active_trade
            have = state.ship.hypercharges if off.item_id == "hc" else state.ship.total_cargo_items(off.item_id)
            tag = " [ILLEGAL]" if off.illegal else ""
            opts = [
                PromptOption(
                    id="trade:buy:1",
                    label=f"Buy 1x {off.item_name} ({off.buy_price:,} S)",
                    detail=f"Cash: {state.money_on_hand:,} S | mult x{off.price_multiplier:g}",
                    enabled=state.money_on_hand >= off.buy_price,
                ),
            ]
            if off.illegal:
                opts.append(
                    PromptOption(
                        id="trade:buy_secret:1",
                        label=f"Buy & conceal 1x ({off.buy_price:,} S)",
                        detail="Store in secret hold bay",
                        enabled=state.money_on_hand >= off.buy_price,
                    )
                )
            if have > 0:
                opts.append(
                    PromptOption(
                        id="trade:sell:1",
                        label=f"Sell 1x {off.item_name} (+{off.sell_price:,} S)",
                        detail=f"You carry {have}x",
                    )
                )
                if have >= 2:
                    opts.append(
                        PromptOption(
                            id=f"trade:sell:{have}",
                            label=f"Sell all {have}x (+{off.sell_price * have:,} S)",
                            detail="Liquidate stack",
                        )
                    )
            opts.append(PromptOption(id="trade:done", label="Finish trading", detail="Return to actions"))
            return Prompt(
                kind="trade",
                title=f"{off.source_event}: {off.title}{tag}",
                body=f"Item: {off.item_name}\nBuy: {off.buy_price:,} S | Sell: {off.sell_price:,} S | Price mult: x{off.price_multiplier:g}",
                options=opts,
                rule_ref="r229a",
                event_id=off.source_event,
            )

        if state.phase == "jail" or state.in_jail:
            return Prompt(
                kind="choice",
                title="IN JAIL (e023)",
                body=f"Day {state.jail_days + 1} in detention on {self.data.system_meta(state.current_system).name}.\nEach day roll 1d6: roll 1 escapes (or pay bail if funds in bank elsewhere).",
                rule_ref="e023",
                event_id="e023",
                options=[
                    PromptOption(id="jail:attempt", label="Attempt escape / Wait a day", detail="Roll 1d6 (1 escapes, ends day)"),
                    PromptOption(id="jail:stasis", label="Slip into emergency stasis", detail="High-risk recovery roll (r240)"),
                ],
            )

        # Standard daily Action Prompt
        node = self.data.node_meta(state.current_node)
        sys_info = self.data.system_meta(state.current_system)
        local_moves = legal_local_moves(state, self.data)
        jumps = legal_hyperjumps(state, self.data)
        risk = hyperjump_risk_factor(state, self.data)

        opts: list[PromptOption] = []
        if state.hours_left >= 1 and node.level != "system" or node.terrain == "Space Station":
            opts.append(
                PromptOption(
                    id="action:contact",
                    label="Make Local Contact (1 hr)",
                    detail=f"Roll r233 on {node.terrain} (+{state.consecutive_contact_days.get(node.id, 0)} day bonus)",
                    enabled=state.hours_left >= 1,
                )
            )
        if local_moves:
            opts.append(
                PromptOption(
                    id="action:menu_move",
                    label=f"Travel / Move ({len(local_moves)} exits)",
                    detail="Sublight, orbital drop, or surface travel",
                )
            )
        if jumps:
            opts.append(
                PromptOption(
                    id="action:menu_jump",
                    label=f"Hyperjump ({len(jumps)} systems)",
                    detail=f"HC {state.ship.hypercharges}/{state.ship.max_hypercharges} | Risk {risk}/6",
                )
            )
        if node.medical and state.duke.wounds > 0:
            opts.append(
                PromptOption(
                    id="action:medical",
                    label="Visit Medical Center",
                    detail=f"Heal wounds (Duke {state.duke.current_endurance}/{state.duke.max_endurance})",
                )
            )
        if node.banking:
            opts.append(
                PromptOption(
                    id="action:deposit_half",
                    label="Deposit 50% Cash at Bank",
                    detail=f"Local balance: {state.current_bank_balance:,} S",
                    enabled=state.money_on_hand >= 100 and not state.is_wanted_here,
                )
            )
            if state.current_bank_balance > 0:
                opts.append(
                    PromptOption(
                        id="action:withdraw_all",
                        label=f"Withdraw Bank ({state.current_bank_balance:,} S)",
                        detail="Requires ID papers (forged checks Cunning)",
                        enabled=not state.is_wanted_here,
                    )
                )
        if state.money_on_hand >= 500 and state.loan_principal > 0:
            pay_amt = min(state.money_on_hand, state.loan_principal)
            opts.append(
                PromptOption(
                    id=f"action:pay_loan:{pay_amt}",
                    label=f"Pay Loan Principal ({pay_amt:,} S)",
                    detail=f"Remaining debt: {state.loan_principal:,} S",
                )
            )
        if state.money_on_hand >= 500:
            opts.append(
                PromptOption(
                    id="action:cache_500",
                    label="Cache 500 S here",
                    detail="Hide money against arrest/raids (r242)",
                )
            )
        if any(c.node_id == state.current_node for c in state.caches):
            opts.append(
                PromptOption(
                    id="action:recover_cache",
                    label="Recover Cache here",
                    detail="Roll 1d6 > cache factor (r242)",
                )
            )
        opts.append(
            PromptOption(
                id="action:rrr",
                label="RRR: Rest, Heal & Repair (End Day)",
                detail="Heals 1 wound & spends RU on ship repairs (r203c)",
            )
        )

        warn = []
        if state.loan_in_default:
            warn.append(f"DEFAULT ({state.loan_default_days_left}d left!)")
        if state.is_wanted_here:
            warn.append("WANTED")
        if state.ship.drive_broken:
            warn.append("DRIVE BROKEN")
        header_extra = f" | {' · '.join(warn)}" if warn else ""
        return Prompt(
            kind="action",
            title=f"{sys_info.name} · {node.terrain}",
            body=(
                f"{node.name}\n"
                f"Week {state.week}, Day {state.day_of_week} · {state.hours_left}h left · "
                f"Wealth {sys_info.wealth} / Tech {sys_info.tech}{header_extra}"
            ),
            options=opts,
            rule_ref="r203",
        )

    def _build_move_menu(self, state: GameState) -> Prompt:
        moves = legal_local_moves(state, self.data)
        opts = [
            PromptOption(
                id=f"move:{dst.id}",
                label=f"{dst.terrain}: {dst.name}",
                detail=f"{hrs}h ({mode}) · access {dst.access}",
                metadata={"node_id": dst.id, "hours": hrs},
            )
            for _edge, dst, hrs, mode in moves
        ]
        opts.append(PromptOption(id="action:cancel_menu", label="Back", detail="Return to actions"))
        return Prompt(
            kind="node_select",
            title="Choose Destination",
            body=f"Hours left today: {state.hours_left}h. Moving may trigger detection (r238).",
            options=opts,
            rule_ref="r212g",
        )

    def _build_jump_menu(self, state: GameState) -> Prompt:
        jumps = legal_hyperjumps(state, self.data)
        risk = hyperjump_risk_factor(state, self.data)
        opts = [
            PromptOption(
                id=f"jump:{sid}:{hops}:{cost}",
                label=f"{self.data.system_meta(sid).name} ({hops}-jump, {cost} HC)",
                detail=f"W:{self.data.system_meta(sid).wealth} T:{self.data.system_meta(sid).tech} · Fail if 1d6 <= {risk}",
                metadata={"sys_id": sid, "hops": hops, "cost": cost},
            )
            for sid, hops, cost in jumps
        ]
        opts.append(PromptOption(id="action:cancel_menu", label="Back", detail="Return to actions"))
        return Prompt(
            kind="node_select",
            title="Select Hyperjump Target (r212b)",
            body=f"Hypercharges: {state.ship.hypercharges}/{state.ship.max_hypercharges} | Current Risk Factor: {risk} (fly 4 moves out to Deep Space for Risk 0!)",
            options=opts,
            rule_ref="r212c",
        )

    def _advance_day(self, state: GameState, dice: DiceRoller, did_rrr: bool = False) -> None:
        """Close current day: life support, breakdown (r218), RRR healing/repair, weekly loan (r203e)."""
        # Life support check (r213)
        _ok, lsu_msg = check_life_support(state, self.data)
        if lsu_msg:
            state.add_log(lsu_msg, category="rrr", ref_id="r213")

        # Crew daily wages (if cash available)
        wages = sum(c.daily_wage for c in state.crew if not c.is_duke)
        if wages > 0:
            paid = min(state.money_on_hand, wages)
            state.money_on_hand -= paid

        if did_rrr:
            if state.duke.wounds > 0:
                state.duke.wounds -= 1
                state.add_log(f"RRR: Duke heals 1 wound (END {state.duke.current_endurance}/{state.duke.max_endurance}).", category="rrr", ref_id="r231")
            if state.ship.hull_hits > 0 or state.ship.broken_systems:
                ok, rmsg = repair_ship(state, amount_ru=1)
                if ok:
                    state.add_log(f"RRR: {rmsg}", category="rrr", ref_id="r219")

        # Breakdown check on used starship (r218)
        if state.used_ship_today and not state.ship.drive_broken:
            brec = dice.d6("End-of-day ship breakdown check", rule_ref="r218")
            if brec.total == 1 and state.ship.hull_hits > 0:
                state.ship.broken_systems.append("drives")
                state.add_log("End-of-day breakdown (r218): Ship drives went offline! Repair with RU.", category="rrr", ref_id="r218")

        # End of 10-day week loan interest check (r203e)
        if state.day_of_week == 10 and state.loan_principal > 0:
            _paid, lmsg = process_weekly_loan(state, self.data)
            state.add_log(lmsg, category="loan", ref_id="r203e")

        if state.loan_in_default and state.loan_principal > 0:
            state.loan_default_days_left = max(0, state.loan_default_days_left - 1)

        # Advance calendar
        state.day += 1
        state.hours_left = 10
        state.used_ship_today = False
        state.used_weapons_today = False
        check_victory_or_defeat(state, self.data)

    def apply(self, state: GameState, action_id: str) -> StepResult:
        """Apply one player/bot action and return updated StepResult."""
        if state.outcome is not None:
            return StepResult(state=state, prompt=self.build_prompt(state))

        dice = self._dice_for(state)
        roll_start = len(dice.history)
        log_start = len(state.log)
        prev_day = state.day
        override_prompt: Prompt | None = None

        if action_id == "action:menu_move":
            override_prompt = self._build_move_menu(state)

        elif action_id == "action:menu_jump":
            override_prompt = self._build_jump_menu(state)

        elif action_id == "action:cancel_menu":
            state.phase = "action"

        elif action_id.startswith("move:"):
            dst_id = action_id.split(":", 1)[1]
            moves = {dst.id: (edge, dst, hrs, mode) for edge, dst, hrs, mode in legal_local_moves(state, self.data)}
            if dst_id in moves:
                _edge, dst, hrs, mode = moves[dst_id]
                old_node = state.current_node
                state.current_node = dst.id
                state.hours_left = max(0, state.hours_left - hrs)
                if mode == "starship" and old_node == state.ship_location:
                    state.ship_location = dst.id
                    state.used_ship_today = True
                state.travel_mode = mode
                state.add_log(f"Traveled to {dst.name} ({hrs}h by {mode}).", category="travel", ref_id="r212g")

                # Entry detection check (r238) on non-space nodes
                if dst.level == "surface" or dst.terrain == "Space Station":
                    thresh = detection_threshold(self.data, state.current_system, mode, dst)
                    drec = dice.d6(f"Entry detection in {dst.terrain} (<= {thresh})", rule_ref="r238")
                    if drec.total <= thresh:
                        ecode, _ = lookup_r233(state, self.data, dice, dst.terrain, is_entry=True)
                        override_prompt = trigger_event(state, self.data, dice, ecode, context="entry")

        elif action_id.startswith("jump:"):
            parts = action_id.split(":")
            dest_sys = parts[1]
            hops = int(parts[2])
            cost = int(parts[3])
            if state.ship.hypercharges >= cost and not state.ship.drive_broken:
                risk = hyperjump_risk_factor(state, self.data)
                state.ship.hypercharges -= cost
                state.used_ship_today = True
                state.total_jumps += 1
                if risk > 0:
                    rrec = dice.d6(f"Hyperjump risk check ({hops}-jump, risk {risk})", rule_ref="r212c")
                    if rrec.total <= risk:
                        if rrec.total == 1 and risk >= 4:
                            state.add_log(f"HYPERDRIVE FAILURE (roll {rrec.total} <= {risk})! Antelope dissipates!", category="hyperjump", ref_id="r212d")
                            trigger_defeat(state, "The Antelope dissipated during a risky hyperdrive jump!", data=self.data, ref_id="r212d")
                        else:
                            state.ship.hull_hits += 1
                            state.add_log(f"Rough hyperjump (roll {rrec.total} <= {risk})! Hull suffers 1 hit.", category="hyperjump", ref_id="r212d")
                if state.outcome is None:
                    state.current_system = dest_sys
                    arr = system_arrival_orbit(self.data, dest_sys) if state.hours_left >= 2 else system_deep_space_node(self.data, dest_sys)
                    state.current_node = arr
                    state.ship_location = arr
                    state.last_contact_node = None
                    sys_name = self.data.system_meta(dest_sys).name
                    state.add_log(f"Hyperjumped ({hops}-jump, -{cost} HC) to {sys_name}!", category="hyperjump", ref_id="r212b")
                    check_victory_or_defeat(state, self.data)

        elif action_id == "action:contact":
            if state.hours_left >= 1:
                state.hours_left -= 1
                node = self.data.node_meta(state.current_node)
                ecode, _ = lookup_r233(state, self.data, dice, node.terrain, is_entry=False)
                # Increment consecutive contact day bonus on this node
                if state.last_contact_node != state.current_node:
                    state.consecutive_contact_days[state.current_node] = state.consecutive_contact_days.get(state.current_node, 0) + 1
                    state.last_contact_node = state.current_node
                override_prompt = trigger_event(state, self.data, dice, ecode, context="contact")

        elif action_id == "action:medical":
            _ok, msg = heal_duke_medical(state, self.data)
            state.add_log(msg, category="rrr", ref_id="r231c")

        elif action_id == "action:deposit_half":
            _ok, msg = deposit_bank(state, self.data, state.money_on_hand // 2)
            state.add_log(msg, category="bank", ref_id="r232a")

        elif action_id == "action:withdraw_all":
            _ok, msg = withdraw_bank(state, self.data, dice, state.current_bank_balance)
            state.add_log(msg, category="bank", ref_id="r232a")

        elif action_id.startswith("action:pay_loan:"):
            amt = int(action_id.split(":")[2])
            _ok, msg = pay_loan_principal(state, amt)
            state.add_log(msg, category="loan", ref_id="r203f")
            check_victory_or_defeat(state, self.data)

        elif action_id == "action:cache_500":
            _ok, msg = place_cache(state, self.data, 500)
            state.add_log(msg, category="bank", ref_id="r242")

        elif action_id == "action:recover_cache":
            for msg in recover_caches_here(state, self.data, dice):
                state.add_log(msg, category="bank", ref_id="r242")

        elif action_id == "action:rrr":
            self._advance_day(state, dice, did_rrr=True)

        elif action_id.startswith("combat:"):
            cact = action_id.split(":", 1)[1]
            _ended, msgs = resolve_combat_round(state, self.data, dice, cact)
            for m in msgs:
                state.add_log(m, category="combat", ref_id="r230")
            check_victory_or_defeat(state, self.data)

        elif action_id.startswith("trade:"):
            off = state.active_trade
            if action_id == "trade:done" or off is None:
                state.active_trade = None
                state.phase = "action"
            elif action_id.startswith("trade:buy_secret:"):
                qty = int(action_id.split(":")[2])
                _ok, msg = execute_buy(state, self.data, off, qty=qty, secret=True)
                state.add_log(msg, category="trade", ref_id=off.source_event)
            elif action_id.startswith("trade:buy:"):
                qty = int(action_id.split(":")[2])
                _ok, msg = execute_buy(state, self.data, off, qty=qty, secret=False)
                state.add_log(msg, category="trade", ref_id=off.source_event)
            elif action_id.startswith("trade:sell:"):
                qty = int(action_id.split(":")[2])
                _ok, msg = execute_sell(state, off, qty=qty)
                state.add_log(msg, category="trade", ref_id=off.source_event)

        elif action_id == "jail:attempt":
            state.jail_days += 1
            node = self.data.node_meta(state.current_node)
            mod = -1 if node.terrain in ("City", "Colony") else 0
            jrec = dice.d6("Jail escape attempt (1 escapes)", modifier=mod, rule_ref="e023")
            if jrec.total <= 1:
                state.in_jail = False
                state.phase = "action"
                state.add_log(f"Escaped from jail on day {state.jail_days}! (roll {jrec.total}).", category="jail", ref_id="e023")
            else:
                state.add_log(f"Still behind bars (roll {jrec.total}).", category="jail", ref_id="e023")
            self._advance_day(state, dice, did_rrr=False)

        elif action_id == "jail:stasis":
            state.in_jail = False
            state.phase = "action"
            resolve_stasis_recovery(state, self.data, dice)

        elif action_id.startswith("ev_"):
            resolve_event_choice(state, self.data, dice, action_id)
            check_victory_or_defeat(state, self.data)

        # Auto-advance day if hours exhausted during normal action/contact
        if state.outcome is None and state.phase == "action" and state.hours_left <= 0:
            self._advance_day(state, dice, did_rrr=False)

        new_rolls = dice.history[roll_start:]
        if new_rolls:
            state.last_rolls = list(new_rolls[-6:])
        self._save_rng(state, dice)

        prompt = override_prompt if override_prompt is not None else self.build_prompt(state)
        state.pending_prompt = prompt
        new_logs = state.log[log_start:]
        return StepResult(
            state=state,
            prompt=prompt,
            new_logs=new_logs,
            rolls=new_rolls,
            day_advanced=(state.day > prev_day),
        )
