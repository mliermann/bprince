"""Application layer for Star Smuggler (saves, session facade, autoplay bot)."""

from .autoplay import STRATEGY_OPTIMIZED, STRATEGY_RANDOM, BotStats, choose_bot_action, run_benchmark
from .save_manager import PlayerProfile, SaveManager, SaveSlotMeta
from .session import GameSession

__all__ = [
    "BotStats",
    "GameSession",
    "PlayerProfile",
    "STRATEGY_OPTIMIZED",
    "STRATEGY_RANDOM",
    "SaveManager",
    "SaveSlotMeta",
    "choose_bot_action",
    "run_benchmark",
]
