"""Headless Star Smuggler engine package (zero Arcade/GUI dependencies)."""

from .config import DifficultyConfig
from .data_loader import GameData, load_game_data
from .dice import DiceRoller, RollRecord
from .engine import GameEngine
from .state import GameState, Prompt, PromptOption, StepResult
from .victory import build_campaign_summary, next_campaign_cunning

__all__ = [
    "DifficultyConfig",
    "DiceRoller",
    "GameData",
    "GameEngine",
    "GameState",
    "Prompt",
    "PromptOption",
    "RollRecord",
    "StepResult",
    "build_campaign_summary",
    "load_game_data",
    "next_campaign_cunning",
]
