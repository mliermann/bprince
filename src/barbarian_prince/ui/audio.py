"""Fault-tolerant procedural SFX manager for Barbarian Prince (Arcade 3.x).

Loads original CC0-equivalent synthesized WAV files from assets/sounds/.
Gracefully degrades to a silent no-op if audio hardware or Arcade audio backend
is unavailable (e.g. headless test environments or containers without OpenAL).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..engine.state import LogEntry

DEFAULT_SOUNDS_DIR = Path(__file__).resolve().parents[3] / "assets" / "sounds"

SOUND_NAMES = (
    "ui_click",
    "page_flip",
    "dice_roll",
    "footstep",
    "event_alert",
    "combat_start",
    "sword_hit",
    "sword_miss",
    "coin_gain",
    "camp_rest",
    "warning",
    "victory",
    "defeat",
    "save",
)


def classify_step_sound(
    new_logs: list[LogEntry],
    prev_phase: str | None,
    next_phase: str | None,
    prev_hex: str | None,
    next_hex: str | None,
    outcome: str | None,
    prev_gold: float,
    next_gold: float,
    prev_wounds: int,
    next_wounds: int,
) -> str | None:
    """Pure, Arcade-independent helper choosing the best single cue for a state step."""
    if outcome == "victory":
        return "victory"
    if outcome == "defeat":
        return "defeat"

    if prev_phase != "combat" and next_phase == "combat":
        return "combat_start"

    if next_wounds > prev_wounds:
        return "warning"

    cats = {e.category for e in new_logs}
    joined = " ".join(e.message.lower() for e in new_logs)

    if "combat" in cats:
        if "takes " in joined or "suffers " in joined or "slays " in joined:
            return "sword_hit"
        if "escape" in joined or "flees" in joined or "ignores" in joined or "rout" in joined:
            return "sword_miss"
        if prev_phase == "combat":
            return "sword_miss"

    if next_gold > prev_gold:
        return "coin_gain"

    if prev_hex and next_hex and prev_hex != next_hex:
        return "footstep"

    if "event" in cats or (prev_phase != "event" and next_phase == "event"):
        return "event_alert"

    if "upkeep" in cats or next_phase == "upkeep" or "rested" in joined or "heals " in joined:
        return "camp_rest"

    if "dice" in cats:
        return "dice_roll"

    return "ui_click"


class SoundManager:
    """Lazy-loading Arcade sound player with mute toggle and safe fallback."""

    def __init__(self, enabled: bool = True, volume: float = 0.45, sounds_dir: Path | None = None) -> None:
        self.enabled = enabled
        self.volume = max(0.0, min(1.0, volume))
        self.sounds_dir = sounds_dir or DEFAULT_SOUNDS_DIR
        self._sounds: dict[str, Any] = {}
        self._available: bool | None = None

    def _ensure_loaded(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            import arcade

            loaded: dict[str, Any] = {}
            for name in SOUND_NAMES:
                path = self.sounds_dir / f"{name}.wav"
                if path.exists():
                    loaded[name] = arcade.load_sound(str(path), streaming=False)
            self._sounds = loaded
            self._available = bool(loaded)
        except Exception:
            self._sounds = {}
            self._available = False
        return self._available

    def play(self, name: str | None, volume_scale: float = 1.0) -> bool:
        if not self.enabled or not name:
            return False
        if not self._ensure_loaded():
            return False
        snd = self._sounds.get(name)
        if snd is None:
            return False
        try:
            import arcade

            arcade.play_sound(snd, volume=max(0.0, min(1.0, self.volume * volume_scale)))
            return True
        except Exception:
            return False

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        if self.enabled:
            self.play("ui_click", volume_scale=0.8)
        return self.enabled

    def play_for_step(
        self,
        new_logs: list[LogEntry],
        prev_phase: str | None,
        next_phase: str | None,
        prev_hex: str | None,
        next_hex: str | None,
        outcome: str | None,
        prev_gold: float,
        next_gold: float,
        prev_wounds: int,
        next_wounds: int,
    ) -> str | None:
        cue = classify_step_sound(
            new_logs=new_logs,
            prev_phase=prev_phase,
            next_phase=next_phase,
            prev_hex=prev_hex,
            next_hex=next_hex,
            outcome=outcome,
            prev_gold=prev_gold,
            next_gold=next_gold,
            prev_wounds=prev_wounds,
            next_wounds=next_wounds,
        )
        self.play(cue)
        return cue
