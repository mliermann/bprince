from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

from mystic_wood.bots import HeuristicPolicy, LegalOption, Observation, PolicyProfile
from mystic_wood.bots.runner import run_batch, run_game
from mystic_wood.engine.board import (
    Board,
    Direction,
    Tile,
    map_number_coordinates,
    transport_destination,
)
from mystic_wood.engine.catalog import CARD_CATALOG, DENIZENS_AND_SPELLS, KNIGHTS
from mystic_wood.engine.rules import challenge, end_turn, legal_moves, move, resume_challenge
from mystic_wood.engine.session import MysticWoodSession, Seat, prototype_board
from mystic_wood.engine.state import ChallengeStat, GameState, Knight


def _board(*, target_paths: Direction = Direction.SOUTH) -> Board:
    tiles: dict[tuple[int, int], Tile] = {}
    for row in range(9):
        for column in range(5):
            coord = row, column
            if coord == (0, 2):
                tiles[coord] = Tile("enchanted-gate", Direction.SOUTH, True, True)
            elif coord == (4, 2):
                tiles[coord] = Tile("tower", Direction.NORTH | Direction.SOUTH, True, True)
            elif coord == (8, 2):
                tiles[coord] = Tile("earthly-gate", Direction.NORTH, True, True)
            else:
                paths = target_paths if coord == (7, 2) else Direction.NORTH | Direction.SOUTH
                tiles[coord] = Tile(f"tile-{row}-{column}", paths)
    return Board(tiles)


def _state(*, target_paths: Direction = Direction.SOUTH) -> GameState:
    knight = Knight(
        id="guyon",
        name="Guyon",
        quest="cave",
        position=(8, 2),
        strength=2,
        prowess=2,
    )
    return GameState(board=_board(target_paths=target_paths), knights=(knight,))


class MysticWoodHeadlessTests(unittest.TestCase):
    def test_failed_hidden_entry_keeps_knight_and_tile_unchanged(self) -> None:
        state = _state(target_paths=Direction.EAST)

        self.assertIn((7, 2), legal_moves(state))
        transition = move(state, (7, 2))

        self.assertEqual(transition.state.active_knight.position, (8, 2))
        self.assertFalse(transition.state.board.tiles[(7, 2)].revealed)
        self.assertEqual(transition.events[0]["type"], "movement_blocked")

    def test_revealed_disconnected_area_is_not_a_legal_destination(self) -> None:
        state = _state(target_paths=Direction.EAST)
        tiles = dict(state.board.tiles)
        tiles[(7, 2)] = replace(tiles[(7, 2)], revealed=True)
        state = replace(state, board=replace(state.board, tiles=tiles))

        self.assertNotIn((7, 2), legal_moves(state))

    def test_connected_hidden_entry_reveals_and_moves_atomically(self) -> None:
        state = _state()

        transition = move(state, (7, 2))

        self.assertEqual(transition.state.active_knight.position, (7, 2))
        self.assertTrue(transition.state.board.tiles[(7, 2)].revealed)
        self.assertEqual(transition.events[0]["type"], "moved")

    def test_tied_challenge_persists_and_blocks_movement_until_resume(self) -> None:
        tied = challenge(_state(), "wild-boar", 2, 4)
        self.assertIsNotNone(tied.state.pending_challenge)
        self.assertEqual(legal_moves(tied.state), ())

        next_turn = end_turn(tied.state)
        self.assertEqual(next_turn.state.pending_challenge, tied.state.pending_challenge)
        resumed = resume_challenge(next_turn.state, 6, 1)
        self.assertIsNone(resumed.state.pending_challenge)
        self.assertEqual(resumed.events[0]["type"], "challenge_won")

    def test_challenge_uses_only_the_selected_knight_stat(self) -> None:
        state = _state()
        knight = state.active_knight
        state = GameState(
            board=state.board,
            knights=(replace(knight, prowess=4),),
        )

        strength = challenge(state, "test-denizen", 1, 4, knight_stat=ChallengeStat.STRENGTH)
        prowess = challenge(state, "test-denizen", 1, 4, knight_stat=ChallengeStat.PROWESS)

        self.assertEqual(strength.events[0]["type"], "challenge_lost")
        self.assertEqual(prowess.events[0]["type"], "challenge_won")

    def test_combined_challenge_uses_both_knight_stats(self) -> None:
        state = _state()

        combined = challenge(
            state,
            "saracen",
            2,
            1,
            knight_stat=ChallengeStat.BOTH,
            denizen_modifier=4,
        )

        self.assertEqual(combined.events[0]["type"], "challenge_won")
        self.assertEqual(combined.events[0]["knight_total"], 6)
        self.assertEqual(combined.events[0]["denizen_total"], 5)

    def test_transport_pairs_are_reciprocal_and_unique(self) -> None:
        coordinates = map_number_coordinates()
        self.assertEqual(len(coordinates), 21)
        self.assertTrue(all(len(pair) == 2 for pair in coordinates.values()))
        for pair in coordinates.values():
            self.assertEqual(transport_destination(pair[0]), pair[1])
            self.assertEqual(transport_destination(pair[1]), pair[0])

    def test_rotation_changes_only_the_path_orientation(self) -> None:
        tile = Tile("arrow", Direction.NORTH | Direction.EAST, rotatable=True)
        rotated = tile.rotate_180()
        self.assertEqual(rotated.oriented_paths, Direction.SOUTH | Direction.WEST)
        with self.assertRaises(ValueError):
            Tile("fixed", Direction.NORTH, fixed=True, rotatable=True).rotate_180()

    def test_reviewed_small_card_catalog_contains_all_faces(self) -> None:
        self.assertEqual(len(KNIGHTS), 5)
        self.assertEqual(len(DENIZENS_AND_SPELLS), 32)
        self.assertEqual(len(CARD_CATALOG), 37)
        self.assertEqual(CARD_CATALOG["witch"].outcomes[2:4], ("remains", "remains"))

    def test_prototype_board_is_seeded_and_has_all_coordinates(self) -> None:
        first = prototype_board(42)
        second = prototype_board(42)

        self.assertEqual(first.tiles, second.tiles)
        self.assertEqual(len(first.tiles), 45)
        self.assertEqual(first.tiles[(0, 2)].id, "enchanted-gate")
        self.assertEqual(first.tiles[(4, 2)].id, "tower")
        self.assertEqual(first.tiles[(8, 2)].id, "earthly-gate")

    def test_headless_bot_game_is_seeded_and_obeys_turn_cap(self) -> None:
        first = run_game(seed=123, players=3, profile="seeker", max_turns=18)
        second = run_game(seed=123, players=3, profile="seeker", max_turns=18)

        self.assertEqual(first.summary(), second.summary())
        self.assertEqual(first.outcome, "turn_limit")
        self.assertLessEqual(first.turns, 18)
        self.assertGreater(first.explored_areas, 0)

    def test_headless_batch_runs_multiple_seeds_and_four_seats(self) -> None:
        results = run_batch(games=3, first_seed=42, players=4, profile="seeker", max_turns=30)

        self.assertEqual([result.seed for result in results], [42, 43, 44])
        self.assertTrue(all(result.turns <= 30 for result in results))

    def test_human_seats_do_not_advance_as_bots(self) -> None:
        game = MysticWoodSession((Seat("roland", "quest", human=True), Seat("guyon", "quest")))

        self.assertFalse(game.advance_bot())
        self.assertEqual(game.state.turn, 1)

    def test_princess_transports_to_the_other_gate_without_moving_knight(self) -> None:
        game = MysticWoodSession((Seat("roland", "quest"), Seat("guyon", "quest")), seed=3)
        game.state = replace(
            game.state,
            knights=(replace(game.state.active_knight, position=(3, 3)), *game.state.knights[1:]),
        )
        game.discovered_cards[(2, 2)] = ["princess"]

        with patch.object(game.rng, "randint", return_value=1):
            game._approach_card((2, 2), CARD_CATALOG["princess"])

        self.assertEqual(game.state.active_knight.position, (3, 3))
        self.assertEqual(game.discovered_cards[(8, 2)], ["princess"])
        self.assertNotIn("princess", game.discovered_cards[(2, 2)])

    def test_sage_approach_grants_prowess_and_removes_card(self) -> None:
        game = MysticWoodSession((Seat("roland", "quest"), Seat("guyon", "quest")), seed=4)
        game.discovered_cards[(2, 2)] = ["sage"]
        starting_prowess = game.state.active_knight.prowess

        with patch.object(game.rng, "randint", return_value=1):
            game._approach_card((2, 2), CARD_CATALOG["sage"])

        self.assertEqual(game.state.active_knight.prowess, starting_prowess + 2)
        self.assertNotIn("sage", game.state.active_knight.companions)
        self.assertEqual(game.discovered_cards[(2, 2)], [])

    def test_heuristic_profiles_select_only_legal_options(self) -> None:
        explore = LegalOption("explore", "move", reveals_unknown=True)
        progress = LegalOption("progress", "move", progress=1.0)
        safe = LegalOption("safe", "move", risk=0.0)
        risky = LegalOption("risky", "challenge", risk=1.0, expected_win_probability=0.2)

        seeker = HeuristicPolicy(PolicyProfile.SEEKER)
        quest = HeuristicPolicy(PolicyProfile.QUEST)
        careful = HeuristicPolicy(PolicyProfile.CAUTIOUS)
        self.assertIs(seeker.choose(Observation("guyon", legal_options=(explore, progress))), explore)
        self.assertIs(quest.choose(Observation("guyon", legal_options=(explore, progress))), progress)
        self.assertIs(careful.choose(Observation("guyon", legal_options=(safe, risky))), safe)


if __name__ == "__main__":
    unittest.main()
