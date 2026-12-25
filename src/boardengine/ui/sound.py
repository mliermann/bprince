"""Fault-tolerant procedural sound manager for boardengine UI (Arcade 3.x)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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


class SoundManager:
    """Lazy-loading Arcade sound player with mute toggle and safe fallback."""

    def __init__(self, enabled: bool = True, volume: float = 0.45, sounds_dir: Path | None = None) -> None:
        self.enabled = enabled
        self.volume = max(0.0, min(1.0, volume))
        self.sounds_dir = sounds_dir or (Path(__file__).resolve().parents[3] / "assets" / "sounds")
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
        cue_name = name.removeprefix("sfx:")
        if not self._ensure_loaded():
            return False
        sound = self._sounds.get(cue_name)
        if sound is not None:
            try:
                import arcade
                arcade.play_sound(sound, volume=self.volume * volume_scale)
                return True
            except Exception:
                return False
        return False
