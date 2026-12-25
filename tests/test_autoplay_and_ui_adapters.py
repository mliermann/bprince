"""Unit tests for boardengine autoplay, BotStats persistence, and UI layout adapters."""

from __future__ import annotations

import unittest
from pathlib import Path

from boardengine import BotStats, run_benchmark
from boardengine.ui.layout_model import discover_packs, format_hud_tracks
from boardengine.ui.adapters import create_board_adapter


class TestAutoplayAndUIAdapters(unittest.TestCase):

    def test_discover_packs(self) -> None:
        packs = discover_packs()
        ids = {p.id for p in packs}
        self.assertIn("ashen_road", ids)
        self.assertIn("barbarian_prince", ids)
        self.assertIn("star_smuggler", ids)

    def test_autoplay_benchmark_ashen_road(self) -> None:
        stats = run_benchmark(Path("packs/ashen_road"), num_games=3, start_seed=10)
        self.assertEqual(stats.games_played, 3)
        self.assertIsInstance(stats.win_rate, float)

    def test_bot_stats_serialization(self) -> None:
        bs = BotStats(game_id="test_game", ruleset_hash="abc123hash")
        bs.record_run(seed=1, status="victory", turns=15, reason="win.beacon")
        d = bs.to_dict()
        self.assertEqual(d["wins"], 1)
        restored = BotStats.from_dict(d)
        self.assertEqual(restored.wins, 1)
        self.assertEqual(restored.ruleset_hash, "abc123hash")

    def test_ui_adapters_and_hud(self) -> None:
        from boardengine import load_pack, GenericEngine
        pack = load_pack("packs/ashen_road")
        engine = GenericEngine(pack)
        res = engine.new_game(seed=1)
        tracks = format_hud_tracks(pack, res.snapshot)
        self.assertTrue(len(tracks) > 0)
        adapter = create_board_adapter(pack)
        self.assertIsNotNone(adapter)


if __name__ == "__main__":
    unittest.main()
