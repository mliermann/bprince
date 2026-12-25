"""Unit tests for combat table bounds, serious wounding, special creatures, and items."""

from __future__ import annotations

import unittest

from barbarian_prince.engine.combat import (
    _apply_damage_to_char,
    _strike_party_at_enemy,
    lookup_combat_wounds,
    start_combat,
    step_combat,
)
from barbarian_prince.engine.data_loader import load_game_data
from barbarian_prince.engine.dice import DiceRoller
from barbarian_prince.engine.economy import grant_item
from barbarian_prince.engine.state import Character, EnemyUnit, GameState


class _FixedRoller(DiceRoller):
    """Deterministic roller returning queued die faces for exact rule verification."""

    def __init__(self, faces: list[int]) -> None:
        super().__init__(seed=1)
        self._queue = list(faces)

    def roll(self, count: int = 1, sides: int = 6, modifier: int = 0, reason: str = "", note: str | None = None):
        dice = [self._queue.pop(0) if self._queue else 3 for _ in range(count)]
        from barbarian_prince.engine.dice import RollRecord
        return RollRecord(
            formula=f"{count}d{sides}" + (f"{modifier:+d}" if modifier else ""),
            dice=dice,
            modifier=modifier,
            total=sum(dice) + modifier,
            reason=reason,
            note=note,
        )


def _fresh_state(faces: list[int] | None = None) -> GameState:
    st = GameState(current_hex="0101", wit_and_wiles=4)
    st.rng = _FixedRoller(faces or [])
    st.party.append(
        Character(id="prince", name="Cal Arath", combat_skill=8, max_endurance=9, is_prince=True)
    )
    return st


class TestCombatRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()

    def test_combat_table_exact_and_clamped_bounds(self) -> None:
        """Decision #2: >20 -> 6 wounds; <-1 -> 0 wounds; exact -1 -> 1 wound."""
        self.assertEqual(lookup_combat_wounds(self.data, -5, clamp_bounds=True), 0)
        self.assertEqual(lookup_combat_wounds(self.data, -2, clamp_bounds=True), 0)
        self.assertEqual(lookup_combat_wounds(self.data, -1, clamp_bounds=True), 1)
        self.assertEqual(lookup_combat_wounds(self.data, 20, clamp_bounds=True), 6)
        self.assertEqual(lookup_combat_wounds(self.data, 28, clamp_bounds=True), 6)
        self.assertEqual(lookup_combat_wounds(self.data, 28, clamp_bounds=False), 0)

    def test_serious_wound_ceil_rounding(self) -> None:
        """Decision #3: ceil(endurance / 2) -> Prince END 9 seriously wounded at 5 wounds."""
        p = Character(id="prince", name="Cal Arath", combat_skill=8, max_endurance=9, is_prince=True)
        p.normal_wounds = 4
        self.assertFalse(p.is_seriously_wounded(ceil_rounding=True))
        self.assertTrue(p.is_seriously_wounded(ceil_rounding=False))
        p.normal_wounds = 5
        self.assertTrue(p.is_seriously_wounded(ceil_rounding=True))

    def test_spectre_immune_to_normal_but_vulnerable_to_magic_sword(self) -> None:
        st = _fresh_state(faces=[6, 6, 5, 6])  # 2d6+2=14 (hit), then 2d6+3=14 (hit, avoids exact r220c miss at 15)
        spec = EnemyUnit(id="e1", name="Spectre", combat_skill=6, max_endurance=6, is_spectre=True)
        start_combat(st, self.data, "e034", [spec], rule_id="r304")

        _strike_party_at_enemy(st, self.data, st.prince, spec)
        self.assertEqual(spec.total_wounds, 0, "Spectre must ignore mundane weapon wounds")

        grant_item(st, "e186")  # Magic Sword (+1 CS, deals poison/magic damage)
        _strike_party_at_enemy(st, self.data, st.prince, spec)
        self.assertGreater(spec.total_wounds, 0, "Magic Sword must harm Spectre")

    def test_troll_regenerates_end_of_round(self) -> None:
        st = _fresh_state(faces=[4, 4, 2, 2])
        troll = EnemyUnit(id="t1", name="Troll", combat_skill=6, max_endurance=9, is_troll=True, normal_wounds=3)
        start_combat(st, self.data, "e057", [troll], rule_id="r304")
        # Force miss by giving prince 0 hits? Simpler: set roll low for party
        st.rng = _FixedRoller([1, 1, 1, 1])
        step_combat(st, self.data, "fight_round")
        self.assertEqual(troll.normal_wounds, 2, "Alive Troll must regenerate 1 normal wound per round")

    def test_resistance_ring_blocks_and_melts(self) -> None:
        st = _fresh_state(faces=[3, 4])  # 2d6=7 <=8 -> blocks all
        grant_item(st, "e191")
        _apply_damage_to_char(st, st.prince, normal=4)
        self.assertEqual(st.prince.normal_wounds, 0)
        self.assertTrue(st.prince.has_item("e191"))

        st.rng = _FixedRoller([6, 6])  # 2d6=12 -> melts (+1 extra wound)
        _apply_damage_to_char(st, st.prince, normal=2)
        self.assertEqual(st.prince.normal_wounds, 3)
        self.assertFalse(st.prince.has_item("e191"))

    def test_nerve_gas_bomb_during_party_surprise(self) -> None:
        st = _fresh_state(faces=[1, 2])  # Both <= 4 -> killed by gas
        grant_item(st, "e190")
        g1 = EnemyUnit(id="g1", name="Goblin 1", combat_skill=5, max_endurance=5)
        g2 = EnemyUnit(id="g2", name="Goblin 2", combat_skill=5, max_endurance=5)
        start_combat(st, self.data, "e013", [g1, g2], rule_id="r300")
        res = step_combat(st, self.data, "nerve_gas")
        self.assertEqual(res, "finished")
        self.assertIsNone(st.combat)
        self.assertFalse(st.prince.has_item("e190"))

    def test_enemy_rout_on_kill_and_roll_6(self) -> None:
        # Prince strikes enemy 1 (6+6 hits hard), rout roll = 6
        st = _fresh_state(faces=[6, 6, 6])
        b1 = EnemyUnit(id="b1", name="Bandit 1", combat_skill=4, max_endurance=4)
        b2 = EnemyUnit(id="b2", name="Bandit 2", combat_skill=4, max_endurance=4)
        start_combat(st, self.data, "e005", [b1, b2], rule_id="r304")
        res = step_combat(st, self.data, "fight_round")
        self.assertEqual(res, "finished")
        self.assertIsNone(st.combat)

    def test_prince_unconscious_followers_desert(self) -> None:
        st = _fresh_state(faces=[2])  # r221b roll 2 <=3 -> desert
        st.gold = 40.0
        st.party.append(Character(id="m1", name="Merc", combat_skill=5, max_endurance=5))
        _apply_damage_to_char(st, st.prince, normal=8)  # 8/9 -> unconscious
        self.assertTrue(st.prince.is_unconscious)
        self.assertEqual(st.gold, 0.0)
        self.assertEqual(len(st.party), 1)

    def test_prince_unconscious_true_love_stays(self) -> None:
        st = _fresh_state(faces=[1])  # desert roll
        st.party.append(Character(id="tl", name="Lover", combat_skill=4, max_endurance=5, is_true_love=True))
        _apply_damage_to_char(st, st.prince, normal=8)
        self.assertEqual(len(st.party), 2)

    def test_shield_of_light_reduces_enemy_cs_and_can_break(self) -> None:
        st = _fresh_state(faces=[6, 6, 6])
        en = EnemyUnit(id="e1", name="Ogre", combat_skill=4, max_endurance=4)
        grant_item(st, "e193")
        start_combat(st, self.data, "e005", [en], rule_id="r304")
        step_combat(st, self.data, "fight_round")
        # After wear roll == 6, Shield of Light shatters
        self.assertFalse(st.prince.has_item("e193"))


if __name__ == "__main__":
    unittest.main()
