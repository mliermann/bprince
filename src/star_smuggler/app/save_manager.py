"""Atomic JSON saves, PlayerProfile (Cunning carryover), and separate BotStats persistence."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..engine.state import GameState
from ..engine.victory import next_campaign_cunning


def _default_save_dir() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "star_smuggler"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass
class SaveSlotMeta:
    slot: str
    exists: bool
    day: int = 0
    week: int = 0
    system: str = ""
    cash: int = 0
    loan_principal: int = 0
    saved_at: str = ""
    ironman: bool = False


@dataclass
class PlayerProfile:
    campaigns_played: int = 0
    victories: int = 0
    defeats: int = 0
    carryover_cunning: int | None = None
    best_wealth: int = 0
    sfx_enabled: bool = True

    def record_outcome(self, state: GameState) -> None:
        self.campaigns_played += 1
        if state.outcome == "victory":
            self.victories += 1
            self.best_wealth = max(self.best_wealth, state.total_wealth)
        elif state.outcome == "defeat":
            self.defeats += 1
        if state.outcome in ("victory", "defeat"):
            self.carryover_cunning = next_campaign_cunning(state.cunning, state.outcome)

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaigns_played": self.campaigns_played,
            "victories": self.victories,
            "defeats": self.defeats,
            "carryover_cunning": self.carryover_cunning,
            "best_wealth": self.best_wealth,
            "sfx_enabled": self.sfx_enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlayerProfile:
        return cls(
            campaigns_played=int(data.get("campaigns_played", 0)),
            victories=int(data.get("victories", 0)),
            defeats=int(data.get("defeats", 0)),
            carryover_cunning=(
                int(data["carryover_cunning"])
                if data.get("carryover_cunning") is not None
                else None
            ),
            best_wealth=int(data.get("best_wealth", 0)),
            sfx_enabled=bool(data.get("sfx_enabled", True)),
        )


@dataclass
class SaveManager:
    base_dir: Path = field(default_factory=_default_save_dir)

    def __post_init__(self) -> None:
        self.base_dir = Path(self.base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _slot_path(self, slot: str) -> Path:
        safe = slot.replace("/", "_").replace("..", "_")
        return self.base_dir / f"save_{safe}.json"

    @property
    def profile_path(self) -> Path:
        return self.base_dir / "profile.json"

    @property
    def bot_stats_path(self) -> Path:
        return self.base_dir / "bot_stats.json"

    def save_game(self, state: GameState, slot: str = "autosave") -> Path:
        path = self._slot_path(slot)
        payload = {
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "slot": slot,
            "state": state.to_dict(),
        }
        _atomic_write_json(path, payload)
        return path

    def load_game(self, slot: str = "autosave") -> GameState | None:
        path = self._slot_path(slot)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return GameState.from_dict(raw["state"])
        except Exception:
            return None

    def delete_slot(self, slot: str) -> None:
        path = self._slot_path(slot)
        if path.exists():
            path.unlink()

    def list_slots(self) -> list[SaveSlotMeta]:
        slots = ("autosave", "slot1", "slot2", "slot3")
        out: list[SaveSlotMeta] = []
        for s in slots:
            path = self._slot_path(s)
            if not path.exists():
                out.append(SaveSlotMeta(slot=s, exists=False))
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                st = raw.get("state", {})
                day = int(st.get("day", 1))
                out.append(
                    SaveSlotMeta(
                        slot=s,
                        exists=True,
                        day=day,
                        week=((day - 1) // 10) + 1,
                        system=str(st.get("current_system", "")),
                        cash=int(st.get("money_on_hand", 0)),
                        loan_principal=int(st.get("loan_principal", 0)),
                        saved_at=str(raw.get("saved_at", "")),
                        ironman=bool(st.get("config", {}).get("ironman", False)),
                    )
                )
            except Exception:
                out.append(SaveSlotMeta(slot=s, exists=False))
        return out

    def load_profile(self) -> PlayerProfile:
        if not self.profile_path.exists():
            return PlayerProfile()
        try:
            return PlayerProfile.from_dict(json.loads(self.profile_path.read_text(encoding="utf-8")))
        except Exception:
            return PlayerProfile()

    def save_profile(self, profile: PlayerProfile) -> None:
        _atomic_write_json(self.profile_path, profile.to_dict())

    def load_bot_stats(self) -> dict[str, Any]:
        if not self.bot_stats_path.exists():
            return {"strategies": {}}
        try:
            return json.loads(self.bot_stats_path.read_text(encoding="utf-8"))
        except Exception:
            return {"strategies": {}}

    def save_bot_stats(self, stats_dict: dict[str, Any]) -> None:
        _atomic_write_json(self.bot_stats_path, stats_dict)
