"""Headless GameEngine state machine coordinating the complete 70-day Barbarian Prince loop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .actions import (
    build_daily_action_options,
    perform_audience,
    perform_hire,
    perform_news,
    perform_offering,
    perform_rest,
    perform_search_cache,
    _roll_ruins_search,
)
from .combat import build_combat_prompt, step_combat
from .data_loader import GameData, load_game_data
from .economy import roll_treasure
from .errata import DifficultyConfig, ErrataConfig
from .events.handlers import handle_event_choice, trigger_event
from .hexgrid import DIR_LABELS
from .state import Character, GameState, Prompt, PromptOption
from .travel import available_travel_modes, execute_travel_step, legal_move_hexes, random_escape_hex
from .upkeep import apply_upkeep_choice, build_upkeep_prompt
from .victory import check_end_of_day_outcome, check_location_victory, check_prince_death, trigger_defeat, trigger_victory


@dataclass
class StepResult:
    state: GameState
    prompt: Prompt | None
    day_advanced: bool = False
    new_logs: list[Any] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.new_logs is None:
            self.new_logs = []


class GameEngine:
    """Pure, Arcade-independent rules engine."""

    def __init__(self, data: GameData | None = None) -> None:
        self.data = data or load_game_data()

    def new_game(
        self,
        seed: int = 1981,
        errata: ErrataConfig | None = None,
        difficulty: DifficultyConfig | None = None,
        carryover_wit: int | None = None,
    ) -> GameState:
        err = errata or ErrataConfig()
        diff = difficulty or DifficultyConfig()
        state = GameState(errata=err, difficulty=diff)
        from .dice import DiceRoller
        state.rng = DiceRoller(seed=seed)

        # Determine starting Wit & Wiles (r202 + Decision #7 carryover/override)
        if diff.manual_wit_override is not None:
            wit = max(2, min(6, int(diff.manual_wit_override)))
            state.add_log(f"Starting Wit & Wiles set manually to {wit}.", ref_id="r202")
        elif diff.use_carryover_wit and carryover_wit is not None:
            wit = max(2, min(6, int(carryover_wit)))
            state.add_log(f"Starting Wit & Wiles carried over from profile: {wit}.", ref_id="r202")
        else:
            r = state.add_roll(state.rng.d6(reason="r202 Wit & Wiles (1 counts as 2)"))
            wit = max(2, r.total)
        state.wit_and_wiles = wit

        # Create Prince Cal Arath (r202)
        prince = Character(
            id="prince",
            name="Cal Arath",
            combat_skill=8,
            max_endurance=9,
            wealth_code=2,
            is_prince=True,
        )
        state.party.append(prince)

        # Starting hex per e001
        start_roll = state.add_roll(state.rng.d6(reason="e001 starting border hex"))
        start_hex = {1: "0101", 2: "0701", 3: "0801", 4: "1301", 5: "1501", 6: "1801"}[start_roll.total]
        state.current_hex = start_hex
        state.add_log(f"The adventure begins at {self.data.hex_map.get(start_hex).name or start_hex}!", ref_id="e001", category="event")

        # Starting gold (wealth code 2 on r226)
        roll_treasure(state, self.data, 2, reason="e001 starting purse")
        # Small traveling ration so Day 1 is fair and readable
        state.food = 0
        self._prepare_day_start(state)
        state.recent_events = list(state.log[-8:])
        return state

    def _prepare_day_start(self, state: GameState) -> None:
        if state.outcome is not None:
            return
        state.moved_today = False
        state.rested_today = False
        state.can_hunt_today = True
        state.hiding_today = False
        state.air_max_moves = 3
        state.travel_mode = None
        state.remaining_moves = 0
        state.post_upkeep_pending = False
        state.after_action_checked = False

        # e079 Continuing rains check
        if state.rains_continuing:
            if state.add_roll(state.rng.d6(reason="e079 rains continue (4+)")).total < 4:
                state.rains_continuing = False
                state.add_log("The heavy rains clear at dawn!", ref_id="e079")

        # e092 Flood check
        if state.flooded_hex:
            if state.add_roll(state.rng.d6(reason="e092 flood subsides (5+)")).total >= 5:
                state.flooded_hex = None
                state.add_log("Floodwaters subside; you may travel again!", ref_id="e092")

        # e009 Raided farm mob check
        mem = state.memory(state.current_hex)
        if mem.raided_farm_day == state.day - 1:
            if state.add_roll(state.rng.d6(reason="e009 vengeful mob (5+)")).total >= 5:
                trigger_event(state, self.data, "e017")
                return

        # Override states: Prison (e061-e063), Chaos (e035), Slavery (e024)
        if state.imprisoned_mode:
            self._handle_imprisoned_day(state)
            return
        if state.chaos_days_left > 0:
            state.chaos_days_left -= 1
            d = state.add_roll(state.rng.d6(reason="e035 chaotic wander direction")).total
            nh = self.data.hex_map.neighbor_in_direction(state.current_hex, d)
            if nh:
                state.current_hex = nh
            state.add_log(f"Mindless wandering ({state.chaos_days_left} day(s) left).", ref_id="e035", category="event")
            self._enter_upkeep(state)
            return
        if state.enslaved:
            state.enslaved_days += 1
            d = state.add_roll(state.rng.d6(reason="e024 wizard moves you")).total
            nh = self.data.hex_map.neighbor_in_direction(state.current_hex, d)
            if nh:
                state.current_hex = nh
            if state.enslaved_days % 3 == 0:
                state.prince.normal_wounds += 1
            esc = state.add_roll(state.rng.d6(reason="e024 slave escape (6)")).total
            if esc == 6:
                state.enslaved = False
                random_escape_hex(state, self.data)
            elif esc == 1:
                state.prince.normal_wounds += 1
            if check_prince_death(state, allow_resurrection=False):
                return
            self._enter_upkeep(state)
            return

        state.phase = "action"
        state.pending_prompt = self._build_action_prompt(state)

    def _handle_imprisoned_day(self, state: GameState) -> None:
        mode = state.imprisoned_mode
        if mode == "e061":
            r = state.add_roll(state.rng.d6(reason="e061 Marked for Death (1=esc, 6=exec)"))
            if r.total == 1:
                state.imprisoned_mode = None
                random_escape_hex(state, self.data)
            elif r.total == 6:
                trigger_defeat(state, "Executed by the headsman (e061).", ref_id="e061")
                return
        elif mode == "e062":
            state.dungeon_days += 1
            if state.dungeon_days % 7 == 0:
                state.prince.poison_wounds += 1
            if state.add_roll(state.rng.d2d6(reason="e062 dungeon escape (2-3)")).total in (2, 3):
                state.imprisoned_mode = None
                random_escape_hex(state, self.data)
        elif mode == "e063":
            if state.add_roll(state.rng.d6(reason="e063 prison escape (1)")).total == 1:
                state.imprisoned_mode = None
                random_escape_hex(state, self.data)
        if state.outcome is None:
            self._enter_upkeep(state)

    def _build_action_prompt(self, state: GameState) -> Prompt:
        info = self.data.hex_map.get(state.current_hex)
        opts = build_daily_action_options(state, self.data)
        title = f"Day {state.day} (Wk {state.week}, D{state.day_of_week}) — {info.name or state.current_hex}"
        extra = f"Terrain: {info.terrain.title()}" + (" • North of Tragoth" if info.is_north_of_tragoth else "")
        if state.flooded_hex:
            extra += " • FLOODED (no travel)"
            opts = [o for o in opts if not o.id.startswith("travel:")]
        return Prompt(kind="action", title=title, text=extra, ref_id="r203", options=opts)

    def apply(self, state: GameState, command: dict[str, Any]) -> StepResult:
        """Apply a typed command dict to GameState and advance until next Prompt or end."""
        if state.outcome is not None:
            return StepResult(state=state, prompt=None)

        cmd_type = str(command.get("type", ""))
        day_before = state.day
        log_before_len = len(state.log)
        last_log_marker = state.log[-1] if state.log else None

        if cmd_type == "action":
            self._handle_daily_action(state, str(command["action_id"]))
        elif cmd_type == "move_hex":
            self._handle_move_hex(state, str(command["hex_id"]))
        elif cmd_type == "stop_travel":
            state.remaining_moves = 0
        elif cmd_type == "event_choice":
            handle_event_choice(state, self.data, str(command["choice_id"]))
        elif cmd_type == "combat":
            res = step_combat(state, self.data, str(command["choice_id"]))
            if res == "escaped":
                random_escape_hex(state, self.data)
            if res in ("finished", "escaped") and state.combat is None and not state.continuation_stack and state.outcome is None:
                state.phase = "event"
        elif cmd_type == "upkeep":
            farm_ev = apply_upkeep_choice(state, self.data, str(command["choice_id"]))
            if farm_ev:
                state.post_upkeep_pending = True
                trigger_event(state, self.data, farm_ev)
            else:
                self._finish_upkeep_and_advance(state)
        elif cmd_type == "set_matchup":
            if state.combat:
                state.combat.matchups[str(command["char_id"])] = str(command["enemy_id"])
        elif cmd_type == "cache_drop":
            from .economy import place_cache
            place_cache(state, float(command.get("gold", 0)), list(command.get("item_ids", [])))
        elif cmd_type == "toggle_shield":
            if state.combat:
                state.combat.use_shield_of_light = not state.combat.use_shield_of_light

        self._pump_state(state)

        # Capture exact entries emitted by this command even if log ring-buffer trimmed.
        marker_idx: int | None = None
        if last_log_marker is not None:
            for i in range(len(state.log) - 1, -1, -1):
                if state.log[i] is last_log_marker:
                    marker_idx = i
                    break
        new_logs = list(state.log[marker_idx + 1 :]) if marker_idx is not None else list(state.log[log_before_len:])
        state.recent_events = new_logs[-16:]

        return StepResult(
            state=state,
            prompt=state.pending_prompt,
            day_advanced=(state.day != day_before),
            new_logs=new_logs,
        )

    def _handle_daily_action(self, state: GameState, action_id: str) -> None:
        if action_id.startswith("travel:"):
            mode = action_id.split(":", 1)[1]
            valid = dict(available_travel_modes(state, self.data))
            if mode not in valid:
                return
            state.travel_mode = mode
            state.remaining_moves = valid[mode]
            state.phase = "travel"
            allowed = legal_move_hexes(state, self.data, mode)
            state.pending_prompt = Prompt(
                kind="hex_select",
                title=f"Select Destination ({mode.title()} — {state.remaining_moves} step(s))",
                text="Click a highlighted adjacent hex on the map to move.",
                ref_id="r204",
                allowed_hexes=allowed,
                options=[PromptOption(id=h, label=f"Move to {h} ({self.data.hex_map.get(h).terrain.title()})") for h in allowed],
            )
            return

        if action_id == "rest":
            perform_rest(state, self.data)
        elif action_id == "search_cache":
            perform_search_cache(state, self.data)
        elif action_id == "search_ruins":
            _roll_ruins_search(state, self.data)
        elif action_id == "news":
            perform_news(state, self.data)
        elif action_id == "hire":
            perform_hire(state, self.data)
        elif action_id == "audience":
            perform_audience(state, self.data)
        elif action_id == "offering":
            perform_offering(state, self.data, rich=False)
        elif action_id == "offering_rich":
            perform_offering(state, self.data, rich=True)
        elif action_id == "buy_food":
            if state.gold >= 5:
                state.gold -= 5
                state.food += 5
                state.add_log("Bought 5 food stores for 5 gp (r215e).", ref_id="r215e")
            state.phase = "action"
            state.pending_prompt = self._build_action_prompt(state)
            return
        elif action_id == "buy_clothes":
            if state.gold >= 10:
                state.gold -= 10
                state.memory().audience_clothes_required = False
                state.add_log("Bought fine court clothes (10 gp).", ref_id="e149")
            state.phase = "action"
            state.pending_prompt = self._build_action_prompt(state)
            return
        elif action_id == "sell_trollskin":
            if state.prince.remove_item("trollskin"):
                state.gold += 50
                state.add_log("Sold Trollskin for 50 gp!", ref_id="e057")
            return
        elif action_id == "sell_rocs_beak":
            if state.prince.remove_item("rocs_beak"):
                state.gold += 35
                state.add_log("Sold Roc's Beak for 35 gp!", ref_id="e099")
            return
        elif action_id == "depose_huldra" and state.true_heir_in_party:
            trigger_victory(state, "Installed the true heir at Huldra Castle! His army restores your throne!", ref_id="e144")
            return

        if state.phase == "action" and state.combat is None and not state.continuation_stack and state.outcome is None:
            self._after_daily_action(state)

    def _handle_move_hex(self, state: GameState, dest_hex: str) -> None:
        if state.phase != "travel" or state.travel_mode is None:
            return
        allowed = legal_move_hexes(state, self.data, state.travel_mode)
        if dest_hex not in allowed:
            return
        _, ev = execute_travel_step(state, self.data, dest_hex, state.travel_mode)
        state.remaining_moves = max(0, state.remaining_moves - 1)
        if check_location_victory(state, self.data):
            return
        if ev is not None:
            trigger_event(state, self.data, ev)

    def _pump_state(self, state: GameState) -> None:
        """Ensure pending_prompt matches the engine's current phase seamlessly."""
        if state.outcome is not None:
            state.pending_prompt = Prompt(
                kind="end_game",
                title="Victory!" if state.outcome == "victory" else "Defeat",
                text=state.outcome_reason or "",
                options=[],
            )
            return
        if state.combat is not None:
            state.phase = "combat"
            state.pending_prompt = build_combat_prompt(state, self.data)
            return
        if state.continuation_stack:
            state.phase = "event"
            return
        if state.post_upkeep_pending:
            state.post_upkeep_pending = False
            self._finish_upkeep_and_advance(state)
            if state.outcome is not None:
                state.pending_prompt = Prompt(
                    kind="end_game",
                    title="Victory!" if state.outcome == "victory" else "Defeat",
                    text=state.outcome_reason or "",
                    options=[],
                )
                return
            if state.combat is not None:
                state.phase = "combat"
                state.pending_prompt = build_combat_prompt(state, self.data)
                return
            if state.continuation_stack:
                state.phase = "event"
                return
            if state.phase == "upkeep":
                state.pending_prompt = build_upkeep_prompt(state, self.data)
                return
            if state.phase == "action":
                state.pending_prompt = self._build_action_prompt(state)
                return

        if state.phase in ("travel", "event") and state.remaining_moves > 0 and state.travel_mode:
            state.phase = "travel"
            allowed = legal_move_hexes(state, self.data, state.travel_mode)
            if state.moved_today:
                title = f"Continue Travel ({state.remaining_moves} step(s) left)"
                text = "Click a highlighted hex to keep moving, or stop for the day."
                options = [PromptOption(id=h, label=f"Move to {h}") for h in allowed] + [
                    PromptOption(id="stop", label="Stop Travel for Today")
                ]
            else:
                title = f"Select Destination ({state.travel_mode.title()} — {state.remaining_moves} step(s))"
                text = "Click a highlighted adjacent hex on the map to move."
                options = [
                    PromptOption(id=h, label=f"Move to {h} ({self.data.hex_map.get(h).terrain.title()})")
                    for h in allowed
                ]
            state.pending_prompt = Prompt(
                kind="hex_select",
                title=title,
                text=text,
                ref_id="r204",
                allowed_hexes=allowed,
                options=options,
            )
            return

        if state.phase in ("travel", "event"):
            if state.after_action_checked:
                self._enter_upkeep(state)
                return
            self._after_daily_action(state)
            if state.outcome is not None:
                state.pending_prompt = Prompt(
                    kind="end_game",
                    title="Victory!" if state.outcome == "victory" else "Defeat",
                    text=state.outcome_reason or "",
                    options=[],
                )
                return
            if state.combat is not None:
                state.phase = "combat"
                state.pending_prompt = build_combat_prompt(state, self.data)
                return
            if state.continuation_stack:
                state.phase = "event"
                return
        if state.phase == "upkeep":
            state.pending_prompt = build_upkeep_prompt(state, self.data)
            return
        if state.phase == "action":
            state.pending_prompt = self._build_action_prompt(state)

    def _after_daily_action(self, state: GameState) -> None:
        """Run e002 Royal Guardsmen check north of Tragoth, then enter evening upkeep."""
        if check_location_victory(state, self.data):
            return
        if not state.after_action_checked:
            state.after_action_checked = True
            info = self.data.hex_map.get(state.current_hex)
            if info.is_north_of_tragoth:
                mod = -3 + (1 if state.current_hex in ("0101", "1501") else 0)
                r = state.add_roll(state.rng.d6(modifier=mod, reason="e002 Royal Guardsmen check"))
                if r.total >= 1:
                    trigger_event(state, self.data, "e002")
                    if state.combat or state.continuation_stack:
                        return
        self._enter_upkeep(state)

    def _enter_upkeep(self, state: GameState) -> None:
        state.phase = "upkeep"
        state.pending_prompt = build_upkeep_prompt(state, self.data)

    def _finish_upkeep_and_advance(self, state: GameState) -> None:
        # Check deferred post-meal events (e.g., e075 Wolves)
        post_meal = [d for d in state.deferred_queue if d.when == "post_meal"]
        if post_meal:
            ev = post_meal[0]
            state.deferred_queue.remove(ev)
            state.post_upkeep_pending = True
            trigger_event(state, self.data, ev.event_id)
            return

        if check_end_of_day_outcome(state, self.data):
            return

        state.day += 1
        state.add_log(f"--- Day {state.day} (Week {state.week}, Day {state.day_of_week}) ---", category="info")
        self._prepare_day_start(state)
