"""Generic data- and .bdgl-driven board game engine (ADR-011)."""

from .bdgl import compile_bdgl
from .engine import GenericEngine, GenericSession
from .pack import CompiledPack, ValidationReport, load_pack, validate_pack
from .state import Entity, Frame, LogEvent, Outcome, Prompt, SeatState, StepResult, ViewSnapshot, WorldState, Zone
from .types import ENGINE_VERSION

__all__ = [
    "ENGINE_VERSION",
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
    "compile_bdgl",
    "load_pack",
    "validate_pack",
]
