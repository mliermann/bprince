"""Fault-tolerant SFX manager for Star Smuggler reusing assets/sounds/*.wav."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..engine.state import LogEntry

DEFAULT_SOUNDS_DIR = Path(__file__).resolve().parents[3] / "assets" / "sounds"


def classify_step_sound(
    new_logs: list[LogEntry],
    prev_phase: str | None,
    next_phase: str | None,
    prev_node: str | None,
    next_node: str | None,
    outcome: str | None,
    prev_cash: int,
    next_cash: int,
    prev_wounds: int,
    next_wounds: int,
) -> str | None:
    """Pure, Arcade-independent helper choosing the best SFX cue for a state transition."""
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
    if "hyperjump" in cats:
        return "event_alert"
    if "combat" in cats:
        if "hits" in joined or "incapacitated" in joined or "victory" in joined:
            return "sword_hit"
        return "sword_miss"
    if next_cash > prev_cash:
        return "coin_gain"
    if prev_node and next_node and prev_node != next_node:
        return "footstep"
    if "rrr" in cats or "heals" in joined:
        return "camp_rest"
    if "event" in cats or "jail" in cats or "stasis" in cats:
        return "event_alert"
    if "dice" in cats:
        return "dice_roll"
    return "ui_click"


class SoundManager:
    """Lazy-loading Arcade sound player with mute toggle and safe headless fallback."""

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
            import arcade  # noqa: PLC0415

            for wav in self.sounds_dir.glob("*.wav"):
                self._sounds[wav.stem] = arcade.load_sound(str(wav))
            self._available = bool(self._sounds)
        except Exception:
            self._available = False
        return self._available

    def play(self, cue: str | None) -> None:
        if not self.enabled or not cue:
            return
        if not self._ensure_loaded():
            return
        snd = self._sounds.get(cue)
        if snd is None:
            return
        try:
            import arcade  # noqa: PLC0415

            arcade.play_sound(snd, volume=self.volume)
        except Exception:
            pass

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled
