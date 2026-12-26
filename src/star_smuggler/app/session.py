"""High-level GameSession facade managing undo, autosave, Ironman, and human vs bot stats."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..engine.config import DifficultyConfig
from ..engine.data_loader import GameData, load_game_data
from ..engine.engine import GameEngine
from ..engine.state import GameState, Prompt, StepResult
from .autoplay import STRATEGY_OPTIMIZED
from .save_manager import PlayerProfile, SaveManager


@dataclass
class GameSession:
    data: GameData = field(default_factory=load_game_data)
    engine: GameEngine = field(init=False)
    saves: SaveManager = field(default_factory=SaveManager)
    profile: PlayerProfile = field(init=False)
    state: GameState | None = None
    prompt: Prompt | None = None
    undo_stack: list[GameState] = field(default_factory=list)
    max_undo: int = 30
    is_bot_run: bool = False
    outcome_recorded: bool = False

    def __post_init__(self) -> None:
        self.engine = GameEngine(self.data)
        self.profile = self.saves.load_profile()

    def start_new(
        self,
        seed: int = 1982,
        config: DifficultyConfig | None = None,
        is_bot_run: bool = False,
    ) -> StepResult:
        cfg = config or DifficultyConfig()
        if not is_bot_run and cfg.starting_cunning is None and self.profile.carryover_cunning is not None:
            cfg.starting_cunning = self.profile.carryover_cunning
        self.is_bot_run = is_bot_run
        self.outcome_recorded = False
        self.undo_stack.clear()
        res = self.engine.new_game(seed=seed, config=cfg)
        self.state = res.state
        self.prompt = res.prompt
        if not is_bot_run:
            self.saves.save_game(self.state, "autosave")
        return res

    def apply(self, action_id: str) -> StepResult:
        if self.state is None:
            raise RuntimeError("No active campaign in GameSession.")
        if self.state.config.allow_undo and not self.state.config.ironman and not self.is_bot_run:
            self.undo_stack.append(self.state.clone())
            if len(self.undo_stack) > self.max_undo:
                self.undo_stack.pop(0)

        res = self.engine.apply(self.state, action_id)
        self.state = res.state
        self.prompt = res.prompt

        if self.state.outcome is not None and not self.outcome_recorded:
            self.outcome_recorded = True
            if not self.is_bot_run:
                self.profile.record_outcome(self.state)
                self.saves.save_profile(self.profile)
                if self.state.config.ironman:
                    self.saves.delete_slot("autosave")
            else:
                self._record_bot_run(self.state)
        elif res.day_advanced and not self.is_bot_run:
            self.saves.save_game(self.state, "autosave")
        return res

    def _record_bot_run(self, state: GameState) -> None:
        all_stats = self.saves.load_bot_stats()
        strat = STRATEGY_OPTIMIZED
        bucket = all_stats.setdefault("strategies", {}).setdefault(
            strat,
            {"games": 0, "victories": 0, "defeats": 0, "avg_days": 0.0, "best_wealth": 0},
        )
        prev_n = int(bucket["games"])
        bucket["games"] = prev_n + 1
        if state.outcome == "victory":
            bucket["victories"] = int(bucket["victories"]) + 1
        else:
            bucket["defeats"] = int(bucket["defeats"]) + 1
        bucket["avg_days"] = round(((float(bucket["avg_days"]) * prev_n) + state.day) / (prev_n + 1), 1)
        bucket["best_wealth"] = max(int(bucket["best_wealth"]), state.total_wealth)
        self.saves.save_bot_stats(all_stats)

    def can_undo(self) -> bool:
        return bool(
            self.state
            and self.undo_stack
            and self.state.config.allow_undo
            and not self.state.config.ironman
        )

    def undo(self) -> Prompt | None:
        if not self.can_undo():
            return None
        self.state = self.undo_stack.pop()
        self.prompt = self.state.pending_prompt or self.engine.build_prompt(self.state)
        return self.prompt

    def save_slot(self, slot: str = "slot1") -> bool:
        if self.state is None or self.state.config.ironman:
            return False
        self.saves.save_game(self.state, slot)
        return True

    def load_slot(self, slot: str = "autosave") -> bool:
        loaded = self.saves.load_game(slot)
        if loaded is None:
            return False
        self.state = loaded
        self.prompt = loaded.pending_prompt or self.engine.build_prompt(loaded)
        self.undo_stack.clear()
        self.is_bot_run = False
        self.outcome_recorded = loaded.outcome is not None
        return True
