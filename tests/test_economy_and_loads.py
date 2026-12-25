"""Unit tests for r206 load math, r226 treasure table, r214 caches, and looter shares."""

from __future__ import annotations

import unittest

from barbarian_prince.engine.data_loader import load_game_data
from barbarian_prince.engine.dice import DiceRoller
from barbarian_prince.engine.economy import (
    grant_item,
    party_load_summary,
    place_cache,
    recover_cache,
    roll_treasure,
)
from barbarian_prince.engine.state import Character, GameState, Mount


class _SeqRoller(DiceRoller):
    def __init__(self, faces: list[int]) -> None:
        super().__init__(seed=1)
        self._q = list(faces)

    def roll(self, count: int = 1, sides: int = 6, modifier: int = 0, reason: str = "", note: str | None = None):
        dice = [self._q.pop(0) if self._q else 3 for _ in range(count)]
        from barbarian_prince.engine.dice import RollRecord
        return RollRecord(
            formula=f"{count}d{sides}" + (f"{modifier:+d}" if modifier else ""),
            dice=dice,
            modifier=modifier,
            total=sum(dice) + modifier,
            reason=reason,
            note=note,
        )


def _state() -> GameState:
    st = GameState(current_hex="0505", wit_and_wiles=4)
    st.party.append(Character(id="prince", name="Cal Arath", combat_skill=8, max_endurance=9, is_prince=True))
    return st


class TestEconomyAndLoads(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()

    def test_load_capacity_and_weights(self) -> None:
        st = _state()
        self.assertEqual(party_load_summary(st), (0, 10))
        st.food = 8
        st.gold = 100.0  # ceil(100/100) = 1
        grant_item(st, "e190")  # load 1 per ITEM_LOADS
        used, cap = party_load_summary(st)
        self.assertEqual((used, cap), (10, 10))

        # Add a horse (+30 capacity, -20 rider = +10 net)
        m = Mount(id="m1", kind="horse")
        st.mounts.append(m)
        st.prince.mount_id = m.id
        used, cap = party_load_summary(st)
        self.assertEqual((used, cap), (10, 20))

    def test_cache_place_and_recover(self) -> None:
        st = _state()
        st.rng = _SeqRoller([2])  # r214 roll 2 <= 4 recovers cache
        st.gold = 50.0
        grant_item(st, "e180")
        place_cache(st, gold=30.0, item_ids=["e180"])
        self.assertEqual(st.gold, 20.0)
        self.assertFalse(st.prince.has_item("e180"))
        self.assertIn("0505", st.caches)

        recover_cache(st)
        self.assertEqual(st.gold, 50.0)
        self.assertTrue(st.prince.has_item("e180"))
        self.assertNotIn("0505", st.caches)

    def test_treasure_table_and_looter_share(self) -> None:
        st = _state()
        st.party.append(Character(id="l1", name="Looter", combat_skill=5, max_endurance=5, is_looter=True))
        st.rng = _SeqRoller([6, 6, 6])  # high roll on wealth code 100
        gained, _items = roll_treasure(st, self.data, 100, reason="test chest")
        self.assertGreater(gained, 0)
        looter = st.party[1]
        self.assertGreater(looter.personal_gold, 0)
        self.assertAlmostEqual(st.gold + looter.personal_gold, gained, places=2)

    def test_wealth_code_2_starting_purse_bounds(self) -> None:
        seen = set()
        for f in range(1, 7):
            st = _state()
            st.rng = _SeqRoller([f])
            gained, _ = roll_treasure(st, self.data, 2, reason="start")
            seen.add(gained)
        self.assertTrue(all(0 <= x <= 10 for x in seen))


if __name__ == "__main__":
    unittest.main()
