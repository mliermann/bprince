"""Unit tests for procedural WAV sound effects, cue classification, and recent_events UI state."""

from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path

from barbarian_prince.app.save_manager import PlayerProfile, SaveManager
from barbarian_prince.engine.engine import GameEngine
from barbarian_prince.engine.state import GameState, LogEntry
from barbarian_prince.ui.audio import DEFAULT_SOUNDS_DIR, SOUND_NAMES, SoundManager, classify_step_sound


class TestProceduralAudio(unittest.TestCase):
    def test_all_wav_files_exist_and_are_valid_pcm(self) -> None:
        for name in SOUND_NAMES:
            path = DEFAULT_SOUNDS_DIR / f"{name}.wav"
            self.assertTrue(path.exists(), f"Missing generated sound: {path}")
            with wave.open(str(path), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertEqual(wf.getframerate(), 22050)
                self.assertGreater(wf.getnframes(), 500)

    def test_sound_manager_degrades_gracefully_without_audio_backend(self) -> None:
        sm = SoundManager(enabled=True)
        # In headless container without Arcade, play() must return False without raising.
        self.assertFalse(sm.play("ui_click"))
        self.assertFalse(sm.toggle())
        self.assertTrue(sm.toggle())

    def test_classify_step_sound_priority(self) -> None:
        self.assertEqual(
            classify_step_sound([], "action", "ended", "0101", "0101", "victory", 0, 500, 0, 0),
            "victory",
        )
        self.assertEqual(
            classify_step_sound([], "combat", "ended", "0101", "0101", "defeat", 0, 0, 0, 9),
            "defeat",
        )
        self.assertEqual(
            classify_step_sound([], "travel", "combat", "0101", "0102", None, 10, 10, 0, 0),
            "combat_start",
        )
        self.assertEqual(
            classify_step_sound([], "combat", "combat", "0101", "0101", None, 10, 10, 0, 2),
            "warning",
        )
        hit_log = [LogEntry(day=1, message="Bandit takes 2 wound(s).", category="combat")]
        self.assertEqual(
            classify_step_sound(hit_log, "combat", "combat", "0101", "0101", None, 10, 10, 0, 0),
            "sword_hit",
        )
        self.assertEqual(
            classify_step_sound([], "action", "event", "0101", "0101", None, 10, 25, 0, 0),
            "coin_gain",
        )
        self.assertEqual(
            classify_step_sound([], "travel", "travel", "0101", "0102", None, 10, 10, 0, 0),
            "footstep",
        )
        ev_log = [LogEntry(day=1, message="Heavy rains begin.", ref_id="e079", category="event")]
        self.assertEqual(
            classify_step_sound(ev_log, "action", "action", "0101", "0101", None, 10, 10, 0, 0),
            "event_alert",
        )
        dice_log = [LogEntry(day=1, message="Roll 1d6 = 3", category="dice")]
        self.assertEqual(
            classify_step_sound(dice_log, "action", "action", "0101", "0101", None, 10, 10, 0, 0),
            "dice_roll",
        )


class TestRecentEventsAndProfileSfx(unittest.TestCase):
    def test_recent_events_captured_and_serialized(self) -> None:
        engine = GameEngine()
        st = engine.new_game(seed=12)
        self.assertTrue(st.recent_events, "new_game should populate opening recent_events")
        res = engine.apply(st, {"type": "action", "action_id": "rest"})
        self.assertTrue(res.new_logs)
        self.assertEqual(len(st.recent_events), min(16, len(res.new_logs)))

        raw = json.dumps(st.to_dict())
        restored = GameState.from_dict(json.loads(raw))
        self.assertEqual(
            [e.message for e in restored.recent_events],
            [e.message for e in st.recent_events],
        )

    def test_profile_sfx_enabled_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sm = SaveManager(save_dir=Path(tmp))
            sm.save_profile(PlayerProfile(last_wit=4, next_wit=3, wins=1, losses=0, sfx_enabled=False))
            loaded = sm.load_profile()
            self.assertFalse(loaded.sfx_enabled)


if __name__ == "__main__":
    unittest.main()
