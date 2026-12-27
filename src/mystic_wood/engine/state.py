"""Headless game state and transition records."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .board import Board, Coord


class ChallengeStat(StrEnum):
    STRENGTH = "strength"
    PROWESS = "prowess"
    BOTH = "both"


@dataclass(frozen=True)
class Knight:
    id: str
    name: str
    quest: str
    position: Coord
    strength: int
    prowess: int
    items: tuple[str, ...] = ()
    companions: tuple[str, ...] = ()
    obligations: tuple[str, ...] = ()
    full_turns_in_cave: int = 0
    rescued_dragon: bool = False


@dataclass(frozen=True)
class PendingChallenge:
    knight_id: str
    denizen_id: str
    location: Coord
    knight_stat: ChallengeStat = ChallengeStat.STRENGTH
    knight_modifier: int = 0
    denizen_modifier: int = 0
    tie_count: int = 0
    deferred_denizen_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class GameState:
    board: Board
    knights: tuple[Knight, ...]
    active_index: int = 0
    turn: int = 1
    phase: str = "movement"
    pending_challenge: PendingChallenge | None = None
    outcome: str | None = None
    winner_id: str | None = None
    log: tuple[dict[str, Any], ...] = ()

    @property
    def active_knight(self) -> Knight:
        return self.knights[self.active_index]


@dataclass(frozen=True)
class Transition:
    state: GameState
    events: tuple[dict[str, Any], ...]

