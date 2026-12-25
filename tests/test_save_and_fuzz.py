"""Unit tests for SaveManager persistence, Ironman, Undo, and 200+ seeded headless fuzz campaigns."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from barbarian_prince.app.save_manager import PlayerProfile, SaveManager
from barbarian_prince.app.session import GameSession
from barbarian_prince.engine.data_loader import load_game_data
from barbarian_prince.engine.engine import GameEngine
from barbarian_prince.engine.errata import DifficultyConfig
from barbarian_prince.engine.state import GameState


class TestSaveManager(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.sm = SaveManager(save_dir=Path(self._tmp.name))
        self.engine = GameEngine()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_atomic_save_and_load_slots_and_autosave(self) -> None:
        st = self.engine.new_game(seed=101)
        st.gold = 123.5
        self.sm.save_manual(st, 1)
        self.sm.save_autosave(st)

        loaded = self.sm.load_slot("slot_1")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.gold, 123.5)
        self.assertEqual(loaded.current_hex, st.current_hex)

        auto = self.sm.load_slot("autosave_day_start")
        self.assertIsNotNone(auto)
        self.assertEqual(auto.day, st.day)

    def test_profile_carryover_wit(self) -> None:
        prof = PlayerProfile(last_wit=4, next_wit=3, wins=1, losses=0)
        self.sm.save_profile(prof)
        loaded = self.sm.load_profile()
        self.assertEqual(loaded.next_wit, 3)
        self.assertEqual(loaded.wins, 1)

    def test_session_undo_and_ironman_cleanup(self) -> None:
        sess = GameSession(save_dir=Path(self._tmp.name))
        st = sess.new_game(seed=7, difficulty=DifficultyConfig(allow_undo=True))
        start_day = st.day
        start_gold = st.gold
        sess.submit({"type": "action", "action_id": "rest"})
        self.assertTrue(sess.can_undo())
        self.assertTrue(sess.undo())
        self.assertEqual(sess.state.day, start_day)
        self.assertEqual(sess.state.gold, start_gold)

        iron_state = self.engine.new_game(seed=9, difficulty=DifficultyConfig(ironman=True))
        self.sm.save_autosave(iron_state)
        self.assertIsNotNone(self.sm.load_slot("ironman"))
        self.sm.delete_ironman()
        self.assertIsNone(self.sm.load_slot("ironman"))


class TestHeadlessFuzzCampaigns(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()
        cls.engine = GameEngine(cls.data)

    def _pick_command(self, state: GameState, py_rng: random.Random) -> dict | None:
        prompt = state.pending_prompt
        if prompt is None or prompt.kind == "end_game":
            return None
        if prompt.kind == "action":
            enabled = [o.id for o in prompt.options if o.enabled]
            if not enabled:
                return None
            # Prefer travel or other non-free actions to avoid looping on buy_food/buy_clothes
            non_free = [oid for oid in enabled if oid not in ("buy_food", "buy_clothes")]
            pool = non_free if non_free else enabled
            return {"type": "action", "action_id": py_rng.choice(pool)}
        if prompt.kind == "hex_select":
            if prompt.allowed_hexes and py_rng.random() < 0.85:
                return {"type": "move_hex", "hex_id": py_rng.choice(prompt.allowed_hexes)}
            return {"type": "stop_travel"}
        if prompt.kind == "choice":
            enabled = [o.id for o in prompt.options if o.enabled]
            if not enabled:
                return None
            return {"type": "event_choice", "choice_id": py_rng.choice(enabled)}
        if prompt.kind == "combat":
            enabled = [o.id for o in prompt.options if o.enabled]
            if not enabled:
                return {"type": "combat", "choice_id": "fight_round"}
            return {"type": "combat", "choice_id": py_rng.choice(enabled)}
        if prompt.kind == "upkeep":
            enabled = [o.id for o in prompt.options if o.enabled]
            if not enabled:
                return None
            return {"type": "upkeep", "choice_id": py_rng.choice(enabled)}
        return None

    def test_200_seeded_campaigns_no_crash_or_stuck_state(self) -> None:
        completed = 0
        for seed in range(1, 201):
            py_rng = random.Random(seed * 997)
            state = self.engine.new_game(seed=seed)
            steps = 0
            while state.outcome is None and steps < 600:
                cmd = self._pick_command(state, py_rng)
                self.assertIsNotNone(cmd, f"Seed {seed} stuck with prompt={state.pending_prompt} phase={state.phase}")
                self.engine.apply(state, cmd)
                steps += 1
                # Periodic full JSON round-trip sanity check
                if steps == 15:
                    raw = json.dumps(state.to_dict())
                    restored = GameState.from_dict(json.loads(raw))
                    self.assertEqual(restored.day, state.day)
                    self.assertEqual(restored.current_hex, state.current_hex)
            if state.outcome is not None:
                completed += 1
            self.assertLess(steps, 600, f"Seed {seed} exceeded 600 steps (day={state.day}, phase={state.phase}, stack={state.continuation_stack})")
        self.assertEqual(completed, 200)


if __name__ == "__main__":
    unittest.main()
