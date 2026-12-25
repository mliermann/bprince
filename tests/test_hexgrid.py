"""Unit tests for odd-q hex math, river/bridge/road edges, and map topology."""

from __future__ import annotations

import unittest

from barbarian_prince.engine.data_loader import load_game_data
from barbarian_prince.engine.hexgrid import (
    format_hex_id,
    hex_center_pixel,
    hex_distance,
    parse_hex_id,
    pixel_to_hex,
)


class TestHexGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()
        cls.hm = cls.data.hex_map

    def test_total_hex_count_and_bounds(self) -> None:
        self.assertEqual(len(self.hm.hexes), 460)
        self.assertIn("0101", self.hm.hexes)
        self.assertIn("2023", self.hm.hexes)
        self.assertNotIn("0001", self.hm.hexes)
        self.assertNotIn("2101", self.hm.hexes)

    def test_r205d_virtual_bank_proof(self) -> None:
        """Rules p.5 (r205d): crossing east from 1017 to 1118 leaves 1016, 1117, 1118 adjacent."""
        nbrs_1017 = {nh for _, nh in self.hm.neighbors("1017")}
        self.assertTrue({"1016", "1117", "1118"}.issubset(nbrs_1017), f"1017 neighbors={nbrs_1017}")
        self.assertEqual(self.hm.neighbor_in_direction("1017", 3), "1118")
        self.assertEqual(self.hm.neighbor_in_direction("1017", 2), "1117")
        self.assertEqual(self.hm.neighbor_in_direction("1017", 1), "1016")

    def test_parse_format_roundtrip(self) -> None:
        for col in (1, 2, 10, 19, 20):
            for row in (1, 2, 12, 23):
                hid = format_hex_id(col, row)
                c, r = parse_hex_id(hid)
                self.assertEqual((c, r), (col, row))

    def test_pixel_roundtrip(self) -> None:
        for hid in ("0101", "0201", "1017", "1118", "1318", "2023"):
            x, y = hex_center_pixel(hid, radius=34.0)
            got = pixel_to_hex(x, y, radius=34.0)
            self.assertEqual(got, hid, f"roundtrip failed for {hid}: got {got}")

    def test_hex_distance_symmetry_and_adjacency(self) -> None:
        self.assertEqual(hex_distance("1017", "1017"), 0)
        for _, nb in self.hm.neighbors("1017"):
            self.assertEqual(hex_distance("1017", nb), 1)
            self.assertEqual(hex_distance(nb, "1017"), 1)
        self.assertGreaterEqual(hex_distance("0101", "2023"), 20)

    def test_river_bridge_and_edges(self) -> None:
        self.assertTrue(self.hm.is_across_bridge("1318", "1319"))
        for a, b in list(self.hm.rivers.keys())[:5]:
            self.assertIsNotNone(self.hm.river_between(a, b))
            self.assertIsNotNone(self.hm.river_between(b, a))
        for a, b in list(self.hm.roads)[:5]:
            self.assertTrue(self.hm.has_road(a, b))
            self.assertTrue(self.hm.has_road(b, a))

    def test_nearest_settlement_exists(self) -> None:
        res = self.hm.nearest_settlement("0101", max_dist=5)
        self.assertIsNotNone(res)
        info, dist = res
        self.assertTrue(info.is_settlement)
        self.assertLessEqual(dist, 5)


if __name__ == "__main__":
    unittest.main()
