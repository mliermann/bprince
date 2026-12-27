"""Seeded headless autoplay for repeatable rules and policy experiments."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random

from ..engine.catalog import KNIGHTS
from ..engine.session import MysticWoodSession, Seat
from ..engine.state import GameState
from .policies import PolicyProfile


@dataclass(frozen=True)
class GameResult:
    seed: int
    players: int
    turns: int
    explored_areas: int
    cards_remaining: int
    outcome: str
    final_state: GameState

    def summary(self) -> dict[str, int | str]:
        return {
            "seed": self.seed,
            "players": self.players,
            "turns": self.turns,
            "explored_areas": self.explored_areas,
            "cards_remaining": self.cards_remaining,
            "outcome": self.outcome,
        }


def run_game(
    *,
    seed: int = 0,
    players: int = 2,
    profile: str = PolicyProfile.QUEST.value,
    max_turns: int = 250,
) -> GameResult:
    """Run one all-bot prototype game, stopping at victory or the explicit turn cap."""
    if players < 2 or players > 4:
        raise ValueError("Mystic Wood supports 2 to 4 players.")
    if max_turns < 1:
        raise ValueError("max_turns must be positive.")
    selected_profile = PolicyProfile(profile).value
    rng = Random(seed)
    selected_knights = rng.sample(KNIGHTS, players)
    seats = tuple(Seat(knight.id, selected_profile) for knight in selected_knights)
    game = MysticWoodSession(seats, seed=seed)

    while game.state.turn <= max_turns and game.state.outcome is None:
        if not game.advance_bot():
            break

    outcome = game.state.outcome or "turn_limit"
    return GameResult(
        seed=seed,
        players=players,
        turns=min(game.state.turn - 1, max_turns),
        explored_areas=sum(tile.revealed for tile in game.state.board.tiles.values()),
        cards_remaining=len(game.draw_pile),
        outcome=outcome,
        final_state=game.state,
    )


def run_batch(
    *,
    games: int,
    first_seed: int = 0,
    players: int = 2,
    profile: str = PolicyProfile.QUEST.value,
    max_turns: int = 250,
) -> tuple[GameResult, ...]:
    if games < 1:
        raise ValueError("games must be positive.")
    return tuple(
        run_game(seed=first_seed + index, players=players, profile=profile, max_turns=max_turns)
        for index in range(games)
    )
