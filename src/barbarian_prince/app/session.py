"""High-level GameSession facade bridging GameEngine, SaveManager, and Undo history."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..engine.engine import GameEngine, StepResult
from ..engine.errata import DifficultyConfig, ErrataConfig
from ..engine.state import GameState
from .save_manager import BotStats, PlayerProfile, SaveManager


class GameSession:
    """Manages active game state, autosaves, replay logging, profile W&W, bot stats, and optional undo."""

    def __init__(self, save_dir: Path | None = None) -> None:
        self.engine = GameEngine()
        self.saves = SaveManager(save_dir=save_dir)
        self.profile: PlayerProfile = self.saves.load_profile()
        self.bot_stats: BotStats = self.saves.load_bot_stats()
        self.state: GameState | None = None
        self.active_seed: int = 1981
        self.autoplay_mode: bool = False
        self.autoplay_strategy: str = "heuristic_v2"
        self._undo_stack: list[dict[str, Any]] = []
        self._outcome_recorded = False

    def new_game(
        self,
        seed: int = 1981,
        errata: ErrataConfig | None = None,
        difficulty: DifficultyConfig | None = None,
        autoplay: bool = False,
        strategy: str = "heuristic_v2",
    ) -> GameState:
        diff = difficulty or DifficultyConfig()
        carry = self.profile.next_wit if (diff.use_carryover_wit and not autoplay) else None
        self.active_seed = seed
        self.autoplay_mode = autoplay
        self.autoplay_strategy = strategy
        self.state = self.engine.new_game(
            seed=seed,
            errata=errata or ErrataConfig(),
            difficulty=diff,
            carryover_wit=carry,
        )
        self._undo_stack.clear()
        self._outcome_recorded = False
        self.saves.reset_replay(seed)
        self.saves.save_autosave(self.state)
        return self.state

    def load_slot(self, slot: str) -> GameState | None:
        loaded = self.saves.load_slot(slot)
        if loaded is not None:
            # Ensure prompt is rebuilt cleanly from engine state
            self.engine._pump_state(loaded)
            self.state = loaded
            self._undo_stack.clear()
            self._outcome_recorded = loaded.outcome is not None
        return loaded

    def save_manual(self, slot_num: int = 1) -> Path | None:
        if self.state is None:
            return None
        return self.saves.save_manual(self.state, slot_num)

    def can_undo(self) -> bool:
        return (
            self.state is not None
            and self.state.difficulty.allow_undo
            and not self.state.difficulty.ironman
            and len(self._undo_stack) > 0
        )

    def undo(self) -> bool:
        if not self.can_undo():
            return False
        snap = self._undo_stack.pop()
        restored = GameState.from_dict(snap)
        self.engine._pump_state(restored)
        self.state = restored
        self.state.add_log("Undid last action (Undo enabled in difficulty settings).", category="info")
        return True

    def submit(self, command: dict[str, Any]) -> StepResult:
        if self.state is None:
            raise RuntimeError("No active game session")
        if self.state.difficulty.allow_undo and not self.state.difficulty.ironman:
            self._undo_stack.append(self.state.to_dict())
            if len(self._undo_stack) > 15:
                self._undo_stack = self._undo_stack[-15:]

        self.saves.append_replay(command, self.state.day)
        result = self.engine.apply(self.state, command)

        if result.day_advanced and result.state.outcome is None:
            self.saves.save_autosave(result.state)

        if result.state.outcome is not None and not self._outcome_recorded:
            self._outcome_recorded = True
            if self.autoplay_mode:
                self.bot_stats.record_run(
                    seed=self.active_seed,
                    outcome=result.state.outcome,
                    days=result.state.day,
                    final_gold=result.state.gold,
                    final_hex=result.state.current_hex,
                    reason=result.state.outcome_reason or "",
                    strategy=self.autoplay_strategy,
                )
                self.saves.save_bot_stats(self.bot_stats)
            else:
                self.profile.record_outcome(result.state.outcome, result.state.wit_and_wiles)
                self.saves.save_profile(self.profile)
            if result.state.difficulty.ironman:
                self.saves.delete_ironman()

        return result
