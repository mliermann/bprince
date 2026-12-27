"""Seeded session adapter shared by the desktop client and headless bots."""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from typing import Any

from .board import (
    COLUMNS,
    EARTHLY_GATE,
    ENCHANTED_GATE,
    ROWS,
    TOWER,
    Board,
    Direction,
    Tile,
    transport_destination,
)
from .catalog import CARD_CATALOG, DENIZENS_AND_SPELLS, KNIGHTS, CardDefinition, CardKind
from .rules import challenge, end_turn, legal_moves, move, resume_challenge
from .state import ChallengeStat, GameState, Knight

ALL_PATHS = Direction.NORTH | Direction.EAST | Direction.SOUTH | Direction.WEST
SPECIAL_AREAS = {"castle", "cave", "chapel", "fountain", "island", "palace", "sacred-grove"}


@dataclass(frozen=True)
class Seat:
    knight_id: str
    policy_profile: str
    human: bool = False


def prototype_board(seed: int = 0) -> Board:
    """Build a playable development layout pending source-verified tile masks."""
    rng = random.Random(seed)
    tiles: dict[tuple[int, int], Tile] = {}
    enchanted_half = [
        (row, column)
        for row in range(ROWS)
        for column in range(COLUMNS)
        if row < 4 or (row == 4 and column < 2)
    ]
    earthly_half = [
        (row, column)
        for row in range(ROWS)
        for column in range(COLUMNS)
        if row > 4 or (row == 4 and column > 2)
    ]
    enchanted_half.remove(ENCHANTED_GATE)
    earthly_half.remove(EARTHLY_GATE)
    rng.shuffle(enchanted_half)
    rng.shuffle(earthly_half)
    special_ids = {
        **dict(zip(("island", "palace", "sacred-grove"), enchanted_half, strict=False)),
        **dict(zip(("chapel", "cave", "castle", "fountain"), earthly_half, strict=False)),
    }
    ids_by_coord = {coord: tile_id for tile_id, coord in special_ids.items()}

    for row in range(ROWS):
        for column in range(COLUMNS):
            coord = row, column
            if coord == ENCHANTED_GATE:
                tiles[coord] = Tile("enchanted-gate", Direction.SOUTH, True, True)
            elif coord == TOWER:
                tiles[coord] = Tile("tower", Direction.NORTH | Direction.SOUTH, True, True)
            elif coord == EARTHLY_GATE:
                tiles[coord] = Tile("earthly-gate", Direction.NORTH, True, True)
            else:
                tile_id = ids_by_coord.get(coord, f"wood-{row}-{column}")
                tiles[coord] = Tile(
                    tile_id,
                    ALL_PATHS,
                    rotatable=tile_id.startswith("wood-"),
                )
    return Board(tiles)


class MysticWoodSession:
    """Playable prototype session with deterministic dice, card order, and bot turns.

    The board layout and encounter choices are explicitly provisional. The session
    reuses the tested headless movement/challenge transitions and reviewed card facts.
    """

    def __init__(
        self,
        seats: tuple[Seat, ...],
        *,
        seed: int = 0,
        board: Board | None = None,
    ) -> None:
        if not 2 <= len(seats) <= 4:
            raise ValueError("Mystic Wood requires 2 to 4 seats.")
        if len({seat.knight_id for seat in seats}) != len(seats):
            raise ValueError("Each seat must select a different Knight.")
        for seat in seats:
            if seat.knight_id not in {knight.id for knight in KNIGHTS}:
                raise ValueError(f"Unknown Knight: {seat.knight_id}.")
        self.seed = seed
        self.rng = random.Random(seed)
        self.seats = seats
        knight_defs = {knight.id: knight for knight in KNIGHTS}
        self.state = GameState(
            board=board or prototype_board(seed),
            knights=tuple(
                Knight(
                    id=seat.knight_id,
                    name=knight_defs[seat.knight_id].name,
                    quest=knight_defs[seat.knight_id].quest or "",
                    position=EARTHLY_GATE,
                    strength=knight_defs[seat.knight_id].strength,
                    prowess=knight_defs[seat.knight_id].prowess,
                )
                for seat in seats
            ),
        )
        self.draw_pile = [card.id for card in DENIZENS_AND_SPELLS]
        self.rng.shuffle(self.draw_pile)
        self.discovered_cards: dict[tuple[int, int], list[str]] = {}
        self.encountered: set[tuple[str, str]] = set()
        self.pending_card_id: str | None = None
        self.last_event: str = "The Knights set out from the Earthly Gate."

    def move_active(self, destination: tuple[int, int]) -> None:
        before = self.state
        transition = move(before, destination)
        self.state = transition.state
        event = transition.events[0]
        if event["type"] != "moved":
            self.last_event = "The paths do not connect."
            return
        self.last_event = f"{self.state.active_knight.name} enters area {destination}."
        if event["revealed_tile_id"] is not None:
            self._discover(destination)
        self._resolve_area(destination)

    def finish_turn(self) -> None:
        if self.state.outcome is not None:
            return
        transition = end_turn(self.state)
        self.state = transition.state
        self.last_event = f"{self.state.active_knight.name}'s turn."

    def resume_active_challenge(self) -> None:
        if self.state.pending_challenge is None:
            raise ValueError("There is no tied challenge to resume.")
        if self.state.pending_challenge.knight_id != self.state.active_knight.id:
            raise ValueError("The active Knight does not own the pending challenge.")
        transition = resume_challenge(self.state, self.rng.randint(1, 6), self.rng.randint(1, 6))
        self.state = transition.state
        self._apply_challenge_result(transition.events[0])
        self.finish_turn()

    def advance_bot(self) -> bool:
        """Take one legal bot action and finish its turn; return whether work occurred."""
        if self.state.outcome is not None or self.seats[self.state.active_index].human:
            return False
        seat = self.seats[self.state.active_index]
        knight = self.state.active_knight
        if self.state.pending_challenge and self.state.pending_challenge.knight_id == knight.id:
            transition = resume_challenge(self.state, self.rng.randint(1, 6), self.rng.randint(1, 6))
            self.state = transition.state
            self._apply_challenge_result(transition.events[0])
            self.finish_turn()
            return True
        destinations = legal_moves(self.state)
        if not destinations:
            self.finish_turn()
            return True
        from ..bots.policies import LegalOption, Observation, policy_for

        options = tuple(
            LegalOption(
                id=f"{row},{column}",
                kind="move",
                progress=_goal_progress(knight, (row, column)),
                reveals_unknown=not self.state.board.tiles[(row, column)].revealed,
                resource_value=(
                    1.0
                    if self.state.board.tiles[(row, column)].revealed
                    and self.state.board.tiles[(row, column)].id in SPECIAL_AREAS
                    else 0.0
                ),
            )
            for row, column in destinations
        )
        policy = policy_for(seat.policy_profile, self.seed + self.state.turn * 31 + self.state.active_index)
        option = policy.choose(Observation(knight.id, legal_options=options))
        destination = tuple(map(int, option.id.split(",")))
        self.move_active(destination)
        self.finish_turn()
        return True

    def _discover(self, coord: tuple[int, int]) -> None:
        if not self.draw_pile:
            self.last_event += " The small-card deck is exhausted."
            return
        tile_id = self.state.board.tiles[coord].id
        if tile_id in {"tower", "earthly-gate", "enchanted-gate", "fountain"}:
            return
        draw_count = 2 if tile_id == "palace" else 1
        drawn = []
        for _ in range(min(draw_count, len(self.draw_pile))):
            card_id = self.draw_pile.pop()
            self.discovered_cards.setdefault(coord, []).append(card_id)
            drawn.append(card_id)
        names = ", ".join(CARD_CATALOG[card_id].name for card_id in drawn)
        self.last_event += f" Discovered: {names}."

    def _resolve_area(self, coord: tuple[int, int]) -> None:
        for card_id in tuple(self.discovered_cards.get(coord, ())):
            key = (self.state.active_knight.id, card_id)
            if key in self.encountered:
                continue
            self.encountered.add(key)
            self._resolve_card(coord, card_id)
            if self.state.pending_challenge is not None or self.state.phase == "imprisoned":
                break

    def _resolve_card(self, coord: tuple[int, int], card_id: str) -> None:
        card = CARD_CATALOG[card_id]
        if card.kind == CardKind.SPELL:
            self.last_event = f"{card.name} is revealed; its board-wide effect is not yet simulated."
            return
        if card.kind == CardKind.CHALLENGE:
            self._challenge_card(coord, card)
            return
        self._approach_card(coord, card)

    def _challenge_card(self, coord: tuple[int, int], card: CardDefinition) -> None:
        if self.state.pending_challenge is not None:
            return
        if self.state.active_knight.position == TOWER:
            return
        stat = (
            ChallengeStat.BOTH
            if card.strength and card.prowess
            else ChallengeStat.STRENGTH
            if card.strength
            else ChallengeStat.PROWESS
        )
        transition = challenge(
            self.state,
            card.id,
            self.rng.randint(1, 6),
            self.rng.randint(1, 6),
            knight_stat=stat,
            denizen_modifier=card.strength + card.prowess,
        )
        self.state = transition.state
        self.pending_card_id = card.id if self.state.pending_challenge else None
        self._apply_challenge_result(transition.events[0], coord, card)

    def _apply_challenge_result(
        self,
        event: dict[str, Any],
        coord: tuple[int, int] | None = None,
        card: CardDefinition | None = None,
    ) -> None:
        if card is None and self.pending_card_id:
            card = CARD_CATALOG[self.pending_card_id]
        if event["type"] == "challenge_won" and card:
            area = coord or self.state.active_knight.position
            if card.id in self.discovered_cards.get(area, []):
                self.discovered_cards[area].remove(card.id)
            if card.id == "dragon" and self.state.active_knight.id != "george":
                destination = _other_gate(area)
                self.discovered_cards.setdefault(destination, []).append(card.id)
            elif card.id == "dragon":
                self._replace_active_knight(replace(self.state.active_knight, rescued_dragon=True))
            else:
                self._grant_reward(card)
            self.pending_card_id = None
            self.last_event = f"{self.state.active_knight.name} defeats {card.name}."
        elif event["type"] == "challenge_lost" and card:
            self.last_event = f"{self.state.active_knight.name} loses to {card.name} and is sent to the Tower."
            self.pending_card_id = None
        elif event["type"] == "challenge_tied" and card:
            self.pending_card_id = card.id
            self.last_event = f"The challenge with {card.name} is tied; combat continues next turn."

    def _grant_reward(self, card: CardDefinition) -> None:
        reward = card.reward
        knight = self.state.active_knight
        if not reward:
            return
        if reward.endswith("-slayer"):
            updated = replace(knight, prowess=knight.prowess + 1)
        elif reward in {"lance", "holy-grail"}:
            updated = replace(knight, items=(*knight.items, reward))
        elif reward in {"horse", "princess", "prince", "child", "damsel"}:
            updated = replace(knight, companions=(*knight.companions, reward))
        else:
            updated = knight
        self._replace_active_knight(updated)

    def _approach_card(self, coord: tuple[int, int], card: CardDefinition) -> None:
        knight = self.state.active_knight
        die = self.rng.randint(1, 6)
        if card.approach_rule and card.approach_rule.startswith("prowess-total-"):
            total = die + knight.prowess
            if card.id == "prince":
                outcome = "attacks" if 2 <= total <= 7 else "befriends"
            elif card.id == "princess":
                outcome = "transport_gate" if 2 <= total <= 8 else "befriends"
            else:
                outcome = "transport_self" if 2 <= total <= 8 else "take"
        elif card.approach_rule == "always-befriends":
            outcome = "befriends"
        elif card.outcomes:
            outcome = card.outcomes[die - 1]
        elif card.approach_rule == "rescue-obligation":
            outcome = "obligation"
        elif card.approach_rule == "reveals-armour":
            outcome = "armour"
        elif card.approach_rule == "prayer":
            outcome = "prayer"
        elif card.approach_rule == "horse":
            outcome = "runs"
        else:
            outcome = "remains"
        if outcome == "befriends" and card.id == "sage":
            self._replace_active_knight(replace(knight, prowess=knight.prowess + card.prowess))
            self.discovered_cards.get(coord, []).remove(card.id)
        elif outcome == "befriends":
            self._replace_active_knight(replace(knight, companions=(*knight.companions, card.id)))
            self.discovered_cards.get(coord, []).remove(card.id)
        elif outcome == "obligation":
            self._replace_active_knight(replace(knight, obligations=(*knight.obligations, card.id)))
            self.discovered_cards.get(coord, []).remove(card.id)
        elif outcome in {"shield", "wand", "key", "potion", "golden_bough", "armour"}:
            self._replace_active_knight(replace(knight, items=(*knight.items, outcome)))
            self.discovered_cards.get(coord, []).remove(card.id)
        elif outcome == "take":
            self._replace_active_knight(replace(knight, items=(*knight.items, card.id)))
            self.discovered_cards.get(coord, []).remove(card.id)
        elif outcome == "transport_self":
            self.discovered_cards.get(coord, []).remove(card.id)
            destination = transport_destination(coord)
            self.discovered_cards.setdefault(destination, []).append(card.id)
        elif outcome == "transport_gate":
            other_gate = _other_gate(coord)
            self.discovered_cards.get(coord, []).remove(card.id)
            self.discovered_cards.setdefault(other_gate, []).append(card.id)
        elif outcome == "attacks":
            self._challenge_card(coord, card)
        self.last_event = f"{knight.name} approaches {card.name}: {outcome}."

    def _replace_active_knight(self, knight: Knight) -> None:
        knights = list(self.state.knights)
        knights[self.state.active_index] = knight
        self.state = replace(self.state, knights=tuple(knights))


def _goal_progress(knight: Knight, destination: tuple[int, int]) -> float:
    target = {
        "cave": (5, 1),
        "dragon": (3, 2),
        "grail": (0, 2),
        "prince": (0, 2),
        "princess": (0, 2),
    }.get(knight.quest, ENCHANTED_GATE)
    old_distance = abs(knight.position[0] - target[0]) + abs(knight.position[1] - target[1])
    new_distance = abs(destination[0] - target[0]) + abs(destination[1] - target[1])
    return float(old_distance - new_distance)


def _other_gate(coord: tuple[int, int]) -> tuple[int, int]:
    in_enchanted_wood = coord[0] < 4 or (coord[0] == 4 and coord[1] < 2)
    return EARTHLY_GATE if in_enchanted_wood else ENCHANTED_GATE
