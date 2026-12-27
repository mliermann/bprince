"""Deterministic, headless rule transitions."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from .board import TOWER, Coord, Direction
from .state import ChallengeStat, GameState, PendingChallenge, Transition


def legal_moves(state: GameState, knight_id: str | None = None) -> tuple[Coord, ...]:
    knight = _knight(state, knight_id)
    if state.outcome is not None:
        return ()
    origin_tile = state.board.tiles[knight.position]
    destinations = tuple(
        neighbor
        for direction in Direction
        if origin_tile.oriented_paths & direction
        and (neighbor := state.board.neighbor(knight.position, direction)) is not None
        and (
            not state.board.tiles[neighbor].revealed
            or state.board.connected(knight.position, neighbor)
        )
    )
    pending = state.pending_challenge
    if pending is None:
        return destinations
    if pending.knight_id == knight.id:
        return ()
    return tuple(destination for destination in destinations if destination != pending.location)


def move(state: GameState, destination: Coord) -> Transition:
    knight = state.active_knight
    if state.outcome is not None:
        raise ValueError("The game has ended.")
    if state.pending_challenge is not None:
        if state.pending_challenge.knight_id == knight.id:
            raise ValueError("A tied challenge must be resumed before movement.")
        if destination == state.pending_challenge.location:
            raise ValueError("A tied challenge blocks passage through its area.")
    if destination not in state.board.tiles:
        raise ValueError(f"Unknown board coordinate: {destination}.")

    source = knight.position
    target_tile = state.board.tiles[destination]
    if not state.board.connected(source, destination):
        event = {
            "type": "movement_blocked",
            "knight_id": knight.id,
            "from": source,
            "to": destination,
            "reason": "paths_do_not_connect",
        }
        return _transition(state, state, event)

    tiles = dict(state.board.tiles)
    if not target_tile.revealed:
        tiles[destination] = replace(target_tile, revealed=True)
    knights = list(state.knights)
    knights[state.active_index] = replace(knight, position=destination)
    updated = replace(
        state,
        board=replace(state.board, tiles=tiles),
        knights=tuple(knights),
        phase="encounter",
    )
    event = {
        "type": "moved",
        "knight_id": knight.id,
        "from": source,
        "to": destination,
        "revealed_tile_id": target_tile.id if not target_tile.revealed else None,
    }
    return _transition(state, updated, event)


def challenge(
    state: GameState,
    denizen_id: str,
    knight_roll: int,
    denizen_roll: int,
    *,
    knight_stat: ChallengeStat = ChallengeStat.STRENGTH,
    knight_modifier: int = 0,
    denizen_modifier: int = 0,
) -> Transition:
    """Resolve a challenge from already-recorded d6 values.

    Supplying rolls keeps randomness outside this pure transition so callers can
    inject a seeded rules RNG and replay exact decisions.
    """
    if state.outcome is not None:
        raise ValueError("The game has ended.")
    if not 1 <= knight_roll <= 6 or not 1 <= denizen_roll <= 6:
        raise ValueError("Challenge rolls must be on a six-sided die.")

    knight = state.active_knight
    if state.pending_challenge is not None and (
        state.pending_challenge.knight_id != knight.id
        or state.pending_challenge.denizen_id != denizen_id
    ):
        raise ValueError("Only the pending challenge may be resumed by its Knight.")
    if state.pending_challenge is not None and (
        state.pending_challenge.knight_stat != knight_stat
        or state.pending_challenge.knight_modifier != knight_modifier
        or state.pending_challenge.denizen_modifier != denizen_modifier
    ):
        raise ValueError("A tied challenge must retain its original modifiers and stat.")
    if knight.position == TOWER:
        raise ValueError("A Knight in the Tower cannot challenge.")
    stat_value = (
        knight.strength + knight.prowess
        if knight_stat == ChallengeStat.BOTH
        else {
            ChallengeStat.STRENGTH: knight.strength,
            ChallengeStat.PROWESS: knight.prowess,
        }[knight_stat]
    )
    knight_total = knight_roll + stat_value + knight_modifier
    denizen_total = denizen_roll + denizen_modifier

    if knight_total == denizen_total:
        pending = PendingChallenge(
            knight_id=knight.id,
            denizen_id=denizen_id,
            location=knight.position,
            knight_stat=knight_stat,
            knight_modifier=knight_modifier,
            denizen_modifier=denizen_modifier,
            tie_count=(state.pending_challenge.tie_count + 1 if state.pending_challenge else 1),
        )
        updated = replace(state, pending_challenge=pending, phase="challenge")
        event = {
            "type": "challenge_tied",
            "knight_id": knight.id,
            "denizen_id": denizen_id,
            "knight_total": knight_total,
            "denizen_total": denizen_total,
        }
    elif knight_total > denizen_total:
        updated = replace(state, pending_challenge=None, phase="encounter")
        event = {
            "type": "challenge_won",
            "knight_id": knight.id,
            "denizen_id": denizen_id,
            "knight_total": knight_total,
            "denizen_total": denizen_total,
        }
    else:
        knights = list(state.knights)
        knights[state.active_index] = replace(knight, position=TOWER)
        updated = replace(
            state,
            knights=tuple(knights),
            pending_challenge=None,
            phase="imprisoned",
        )
        event = {
            "type": "challenge_lost",
            "knight_id": knight.id,
            "denizen_id": denizen_id,
            "knight_total": knight_total,
            "denizen_total": denizen_total,
            "destination": TOWER,
        }
    return _transition(state, updated, event)


def end_turn(state: GameState) -> Transition:
    if state.outcome is not None:
        raise ValueError("The game has ended.")
    next_index = (state.active_index + 1) % len(state.knights)
    updated = replace(
        state,
        active_index=next_index,
        turn=state.turn + 1,
        phase="challenge" if state.pending_challenge else "movement",
    )
    event = {
        "type": "turn_ended",
        "knight_id": state.active_knight.id,
        "next_knight_id": updated.knights[next_index].id,
        "turn": updated.turn,
    }
    return _transition(state, updated, event)


def resume_challenge(
    state: GameState,
    knight_roll: int,
    denizen_roll: int,
) -> Transition:
    if state.pending_challenge is None:
        raise ValueError("There is no tied challenge to resume.")
    if state.pending_challenge.knight_id != state.active_knight.id:
        raise ValueError("Only the Knight involved in the tie may resume it.")
    return challenge(
        state,
        state.pending_challenge.denizen_id,
        knight_roll,
        denizen_roll,
        knight_stat=state.pending_challenge.knight_stat,
        knight_modifier=state.pending_challenge.knight_modifier,
        denizen_modifier=state.pending_challenge.denizen_modifier,
    )


def _knight(state: GameState, knight_id: str | None):
    if knight_id is None:
        return state.active_knight
    for knight in state.knights:
        if knight.id == knight_id:
            return knight
    raise ValueError(f"Unknown Knight id: {knight_id}.")


def _transition(state: GameState, updated: GameState, event: dict[str, Any]) -> Transition:
    recorded = replace(updated, log=(*state.log, event))
    return Transition(state=recorded, events=(event,))
