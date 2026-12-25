"""Generic data- and .bdgl-driven board game engine (ADR-011)."""

from .autoplay import (
    STRATEGY_HEURISTIC,
    STRATEGY_RANDOM,
    AutoplayConfig,
    BotStats,
    choose_next_command,
    run_benchmark,
    run_game,
)
from .bdgl import compile_bdgl
from .engine import GenericEngine, GenericSession
from .pack import CompiledPack, ValidationReport, load_pack, validate_pack
from .state import Entity, Frame, LogEvent, Outcome, Prompt, SeatState, StepResult, ViewSnapshot, WorldState, Zone
from .types import ENGINE_VERSION

__all__ = [
    "ENGINE_VERSION",
    "STRATEGY_HEURISTIC",
    "STRATEGY_RANDOM",
    "AutoplayConfig",
    "BotStats",
    "CompiledPack",
    "Entity",
    "Frame",
    "GenericEngine",
    "GenericSession",
    "LogEvent",
    "Outcome",
    "Prompt",
    "SeatState",
    "StepResult",
    "ValidationReport",
    "ViewSnapshot",
    "WorldState",
    "Zone",
    "choose_next_command",
    "compile_bdgl",
    "load_pack",
    "run_benchmark",
    "run_game",
    "validate_pack",
]
