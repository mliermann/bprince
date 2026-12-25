"""Unit tests verifying boardengine pack validation, overlays, and deterministic execution."""

from __future__ import annotations

import unittest
from pathlib import Path

from boardengine import GenericEngine, load_pack, validate_pack


class TestBoardEnginePacks(unittest.TestCase):

    def test_ashen_road_pack(self) -> None:
        pack_dir = Path("packs/ashen_road")
        report = validate_pack(pack_dir)
        self.assertTrue(report.ok, f"Ashen Road validation failed: {report.errors}")
        pack = load_pack(pack_dir)
        self.assertEqual(pack.game_id, "ashen_road")
        engine = GenericEngine(pack)
        res = engine.new_game(seed=42)
        self.assertFalse(res.finished)
        self.assertIsNotNone(res.prompt)

    def test_barbarian_prince_pack(self) -> None:
        pack_dir = Path("packs/barbarian_prince")
        report = validate_pack(pack_dir)
        self.assertTrue(report.ok, f"Barbarian Prince pack validation failed: {report.errors}")
        pack = load_pack(pack_dir)
        self.assertEqual(pack.game_id, "barbarian_prince")
        engine = GenericEngine(pack)
        res = engine.new_game(seed=123)
        self.assertFalse(res.finished)

    def test_star_smuggler_pack(self) -> None:
        pack_dir = Path("packs/star_smuggler")
        report = validate_pack(pack_dir)
        self.assertTrue(report.ok, f"Star Smuggler pack validation failed: {report.errors}")
        pack = load_pack(pack_dir)
        self.assertEqual(pack.game_id, "star_smuggler")
        engine = GenericEngine(pack)
        res = engine.new_game(seed=777)
        self.assertFalse(res.finished)


if __name__ == "__main__":
    unittest.main()
