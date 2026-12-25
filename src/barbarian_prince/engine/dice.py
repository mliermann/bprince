"""Seeded, JSON-serializable dice roller emitting structured roll records."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class RollRecord:
    """Structured record of a single die/dice roll for UI display and replay logs."""

    formula: str
    dice: list[int]
    modifier: int
    total: int
    reason: str
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RollRecord:
        return cls(
            formula=data["formula"],
            dice=list(data["dice"]),
            modifier=int(data["modifier"]),
            total=int(data["total"]),
            reason=data["reason"],
            note=data.get("note"),
        )


class DiceRoller:
    """Wrapper around random.Random whose state can be cleanly serialized to JSON."""

    def __init__(self, seed: int = 1981) -> None:
        self.seed = seed
        self._rng = random.Random(seed)
        self.roll_count = 0
        self.history: list[RollRecord] = []

    def roll(self, count: int = 1, sides: int = 6, modifier: int = 0, reason: str = "", note: str | None = None) -> RollRecord:
        dice = [self._rng.randint(1, sides) for _ in range(count)]
        total = sum(dice) + modifier
        self.roll_count += 1
        mod_str = f"{modifier:+d}" if modifier else ""
        rec = RollRecord(
            formula=f"{count}d{sides}{mod_str}",
            dice=dice,
            modifier=modifier,
            total=total,
            reason=reason,
            note=note,
        )
        self.history.append(rec)
        if len(self.history) > 100:
            self.history = self.history[-100:]
        return rec

    def d6(self, modifier: int = 0, reason: str = "", note: str | None = None) -> RollRecord:
        return self.roll(1, 6, modifier, reason, note)

    def d2d6(self, modifier: int = 0, reason: str = "", note: str | None = None) -> RollRecord:
        return self.roll(2, 6, modifier, reason, note)

    def to_dict(self) -> dict[str, Any]:
        ver, internal, gauss = self._rng.getstate()
        return {
            "seed": self.seed,
            "roll_count": self.roll_count,
            "state": [ver, list(internal), gauss],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DiceRoller:
        dr = cls(seed=int(data.get("seed", 1981)))
        dr.roll_count = int(data.get("roll_count", 0))
        st = data.get("state")
        if st:
            dr._rng.setstate((st[0], tuple(st[1]), st[2]))
        return dr
