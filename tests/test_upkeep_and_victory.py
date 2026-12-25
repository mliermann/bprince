"""Unit tests for upkeep rules, desert water, end-of-day 500gp victory, alternate victories, and carryover W&W."""

from __future__ import annotations

import unittest

from barbarian_prince.engine.data_loader import load_game_data
from barbarian_prince.engine.dice import DiceRoller
from barbarian_prince.engine.economy import grant_item
from barbarian_prince.engine.engine import GameEngine
from barbarian_prince.engine.state import Character, DeferredEvent, GameState
from barbarian_prince.engine.upkeep import apply_upkeep_choice, food_requirement
from barbarian_prince.engine.victory import (
    check_end_of_day_outcome,
    check_location_victory,
    next_campaign_wit,
)


class _FixedRoller(DiceRoller):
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


def _state(hex_id: str = "0505") -> GameState:
    st = GameState(current_hex=hex_id, wit_and_wiles=4)
    st.party.append(Character(id="prince", name="Cal Arath", combat_skill=8, max_endurance=9, is_prince=True))
    return st


class TestUpkeepAndVictory(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()
        cls.engine = GameEngine(cls.data)

    def test_desert_doubles_food_requirement(self) -> None:
        desert_hex = next(
            hid for hid, info in self.data.hex_map.hexes.items()
            if info.terrain == "desert" and not info.has_oasis
        )
        plain_hex = next(hid for hid, info in self.data.hex_map.hexes.items() if info.terrain == "farmland")
        st = _state(plain_hex)
        st.party.append(Character(id="c1", name="Guide", combat_skill=4, max_endurance=5))
        self.assertEqual(food_requirement(st, self.data), (2, 0))
        st.current_hex = desert_hex
        self.assertEqual(food_requirement(st, self.data), (4, 0))

    def test_500_gold_victory_only_at_end_of_day(self) -> None:
        """Decision #1: 500gp checked ONLY at end of day, NOT mid-day."""
        st = _state("0505")
        st.gold = 500.0
        self.assertFalse(check_location_victory(st, self.data))
        self.assertIsNone(st.outcome)
        self.assertTrue(check_end_of_day_outcome(st, self.data))
        self.assertEqual(st.outcome, "victory")

    def test_royal_helm_victory_at_ogon_or_weshor(self) -> None:
        ogon = next(
            hid for hid, info in self.data.hex_map.hexes.items()
            if "ogon" in (info.name or "").lower() or "weshor" in (info.name or "").lower()
        )
        st = _state(ogon)
        grant_item(st, "e194")
        self.assertTrue(check_location_victory(st, self.data))
        self.assertEqual(st.outcome, "victory")

    def test_staff_of_command_victory_north_of_tragoth(self) -> None:
        north_hex = next(hid for hid, info in self.data.hex_map.hexes.items() if info.is_north_of_tragoth)
        st = _state(north_hex)
        grant_item(st, "staff_of_command")
        self.assertTrue(check_location_victory(st, self.data))
        self.assertEqual(st.outcome, "victory")

    def test_day_70_defeat(self) -> None:
        st = _state("0505")
        st.day = 70
        st.gold = 10.0
        self.assertTrue(check_end_of_day_outcome(st, self.data))
        self.assertEqual(st.outcome, "defeat")

    def test_carryover_wit_progression(self) -> None:
        """Decision #7: win -> W&W -1 (min 2), loss -> W&W +1 (max 6)."""
        self.assertEqual(next_campaign_wit(4, "victory"), 3)
        self.assertEqual(next_campaign_wit(2, "victory"), 2)
        self.assertEqual(next_campaign_wit(4, "defeat"), 5)
        self.assertEqual(next_campaign_wit(6, "defeat"), 6)

    def test_post_meal_combat_advances_day_without_second_action(self) -> None:
        """Regression test for post_upkeep_pending: post_meal Wolves must advance to Day 2 after combat."""
        st = self.engine.new_game(seed=42)
        st.current_hex = "0505"
        st.food = 10
        st.phase = "upkeep"
        st.deferred_queue.append(DeferredEvent(when="post_meal", event_id="e075_now"))

        # Submit upkeep -> should trigger post_meal event e075_now (combat)
        res = self.engine.apply(st, {"type": "upkeep", "choice_id": "eat_stores"})
        self.assertEqual(st.day, 1)
        self.assertIsNotNone(st.combat)
        self.assertTrue(st.post_upkeep_pending)

        # Fight until combat resolves (give Prince huge roll advantage via CS)
        st.prince.combat_skill = 20
        guard = 0
        while st.combat is not None and guard < 20:
            res = self.engine.apply(st, {"type": "combat", "choice_id": "fight_round"})
            guard += 1

        self.assertIsNone(st.combat)
        self.assertEqual(st.day, 2, "Day must advance to 2 after post_meal combat, not grant a second Day 1 action")
        self.assertFalse(st.post_upkeep_pending)

    def test_starvation_increases_counter_when_not_eating(self) -> None:
        st = _state("0505")
        st.food = 0
        apply_upkeep_choice(st, self.data, "starve")
        self.assertEqual(st.prince.starvation_days, 1)


if __name__ == "__main__":
    unittest.main()
