"""Difficulty and campaign configuration options for Star Smuggler."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class DifficultyConfig:
    """Campaign settings matching Heritage USA (1982) optional rules."""

    connection_pattern: str = "1"  # "1".."6" or "random"
    starting_loan: int = 120_000   # Standard Antelope loan (120,000 S); lower for Novice
    starting_cash: int = 1_500     # Starting working capital (Sees)
    interest_per_week: int = 300   # r203e: 300 S interest every 10-day week
    default_grace_days: int = 30   # r203e: three 10-day weeks before repossession
    starting_cunning: int | None = None  # None -> roll 1d6; int -> carryover (0..6)
    allow_undo: bool = True
    ironman: bool = False
    novice_mode: bool = False

    def effective_loan(self) -> int:
        if self.novice_mode and self.starting_loan == 120_000:
            return 25_000
        return max(1_000, int(self.starting_loan))

    def effective_interest(self) -> int:
        if self.novice_mode and self.interest_per_week == 300:
            return 150
        return max(0, int(self.interest_per_week))

    def effective_cash(self) -> int:
        if self.novice_mode and self.starting_cash == 1_500:
            return 3_500
        return max(0, int(self.starting_cash))

    def to_dict(self) -> dict[str, Any]:
        return {
            "connection_pattern": self.connection_pattern,
            "starting_loan": self.starting_loan,
            "starting_cash": self.starting_cash,
            "interest_per_week": self.interest_per_week,
            "default_grace_days": self.default_grace_days,
            "starting_cunning": self.starting_cunning,
            "allow_undo": self.allow_undo,
            "ironman": self.ironman,
            "novice_mode": self.novice_mode,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DifficultyConfig:
        return cls(
            connection_pattern=str(data.get("connection_pattern", "1")),
            starting_loan=int(data.get("starting_loan", 120_000)),
            starting_cash=int(data.get("starting_cash", 1_500)),
            interest_per_week=int(data.get("interest_per_week", 300)),
            default_grace_days=int(data.get("default_grace_days", 30)),
            starting_cunning=(
                int(data["starting_cunning"])
                if data.get("starting_cunning") is not None
                else None
            ),
            allow_undo=bool(data.get("allow_undo", True)),
            ironman=bool(data.get("ironman", False)),
            novice_mode=bool(data.get("novice_mode", False)),
        )
