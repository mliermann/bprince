"""Atomic JSON persistence: 3 manual slots, daily autosave, Ironman, profile W&W carryover, and replay log."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..engine.state import GameState
from ..engine.victory import next_campaign_wit


def default_save_dir() -> Path:
    try:
        from platformdirs import user_data_dir

        return Path(user_data_dir("barbarian_prince", "barbarian_prince")) / "saves"
    except ImportError:
        return Path.home() / ".local" / "share" / "barbarian_prince" / "saves"


@dataclass
class PlayerProfile:
    """Persists campaign history and carryover Wit & Wiles (Decision #7 / r202)."""

    last_wit: int = 4
    next_wit: int | None = None
    wins: int = 0
    losses: int = 0
    sfx_enabled: bool = True

    def record_outcome(self, outcome: str, used_wit: int) -> int:
        self.last_wit = used_wit
        if outcome == "victory":
            self.wins += 1
        elif outcome == "defeat":
            self.losses += 1
        self.next_wit = next_campaign_wit(used_wit, outcome)
        return self.next_wit

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlayerProfile:
        return cls(
            last_wit=int(data.get("last_wit", 4)),
            next_wit=data.get("next_wit"),
            wins=int(data.get("wins", 0)),
            losses=int(data.get("losses", 0)),
            sfx_enabled=bool(data.get("sfx_enabled", True)),
        )


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class SaveManager:
    """Manages manual slots 1-3, daily autosave, Ironman slot, profile, and replay log."""

    MANUAL_SLOTS = (1, 2, 3)

    def __init__(self, save_dir: Path | None = None) -> None:
        self.save_dir = save_dir or default_save_dir()
        self.save_dir.mkdir(parents=True, exist_ok=True)

    def _slot_path(self, slot: str) -> Path:
        return self.save_dir / f"{slot}.json"

    def save_state(self, state: GameState, slot: str) -> Path:
        payload = {
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "slot": slot,
            "summary": {
                "day": state.day,
                "week": state.week,
                "hex": state.current_hex,
                "gold": state.gold,
                "food": state.food,
                "ironman": state.difficulty.ironman,
                "party_size": len(state.party),
            },
            "state": state.to_dict(),
        }
        path = self._slot_path(slot)
        _atomic_write_text(path, json.dumps(payload, indent=2) + "\n")
        return path

    def save_manual(self, state: GameState, slot_num: int) -> Path:
        if state.difficulty.ironman:
            return self.save_state(state, "ironman")
        if slot_num not in self.MANUAL_SLOTS:
            raise ValueError(f"Manual slot must be one of {self.MANUAL_SLOTS}")
        return self.save_state(state, f"slot_{slot_num}")

    def save_autosave(self, state: GameState) -> Path:
        if state.difficulty.ironman:
            return self.save_state(state, "ironman")
        return self.save_state(state, "autosave_day_start")

    def delete_ironman(self) -> None:
        p = self._slot_path("ironman")
        if p.exists():
            p.unlink()

    def load_slot(self, slot: str) -> GameState | None:
        path = self._slot_path(slot)
        if not path.exists():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        return GameState.from_dict(raw["state"])

    def list_slots(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for slot in ["autosave_day_start", "ironman", "slot_1", "slot_2", "slot_3"]:
            path = self._slot_path(slot)
            if path.exists():
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    out.append({"slot": slot, "saved_at": raw.get("saved_at"), "summary": raw.get("summary", {})})
                except (OSError, json.JSONDecodeError):
                    continue
        return out

    def load_profile(self) -> PlayerProfile:
        path = self.save_dir / "profile.json"
        if not path.exists():
            return PlayerProfile()
        try:
            return PlayerProfile.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            return PlayerProfile()

    def save_profile(self, profile: PlayerProfile) -> None:
        _atomic_write_text(self.save_dir / "profile.json", json.dumps(profile.to_dict(), indent=2) + "\n")

    def append_replay(self, command: dict[str, Any], day: int) -> None:
        path = self.save_dir / "replay.jsonl"
        line = json.dumps({"day": day, "command": command}) + "\n"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line)

    def reset_replay(self, seed: int) -> None:
        path = self.save_dir / "replay.jsonl"
        _atomic_write_text(path, json.dumps({"seed": seed, "started_at": datetime.now(timezone.utc).isoformat()}) + "\n")
