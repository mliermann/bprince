"""Deterministic seeded dice roller recording every roll for replay and UI badges."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RollRecord:
    expr: str
    dice: list[int]
    modifier: int
    total: int
    reason: str
    rule_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "expr": self.expr,
            "dice": list(self.dice),
            "modifier": self.modifier,
            "total": self.total,
            "reason": self.reason,
            "rule_ref": self.rule_ref,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RollRecord:
        return cls(
            expr=str(data["expr"]),
            dice=[int(x) for x in data.get("dice", [])],
            modifier=int(data.get("modifier", 0)),
            total=int(data["total"]),
            reason=str(data.get("reason", "")),
            rule_ref=data.get("rule_ref"),
        )


@dataclass
class DiceRoller:
    rng: random.Random = field(default_factory=random.Random)
    history: list[RollRecord] = field(default_factory=list)

    @classmethod
    def from_seed(cls, seed: int) -> DiceRoller:
        return cls(rng=random.Random(seed))

    def roll(
        self,
        count: int,
        sides: int = 6,
        modifier: int = 0,
        reason: str = "",
        rule_ref: str | None = None,
    ) -> RollRecord:
        dice = [self.rng.randint(1, sides) for _ in range(count)]
        total = sum(dice) + modifier
        expr = f"{count}d{sides}" + (f"{modifier:+d}" if modifier else "")
        rec = RollRecord(
            expr=expr,
            dice=dice,
            modifier=modifier,
            total=total,
            reason=reason,
            rule_ref=rule_ref,
        )
        self.history.append(rec)
        return rec

    def d6(self, reason: str = "", modifier: int = 0, rule_ref: str | None = None) -> RollRecord:
        return self.roll(1, 6, modifier=modifier, reason=reason, rule_ref=rule_ref)

    def d66_sum(self, reason: str = "", modifier: int = 0, rule_ref: str | None = None) -> RollRecord:
        return self.roll(2, 6, modifier=modifier, reason=reason, rule_ref=rule_ref)

    def choice(self, seq: list[Any] | tuple[Any, ...]) -> Any:
        return self.rng.choice(seq)

    def get_state(self) -> Any:
        return self.rng.getstate()

    def set_state(self, st: Any) -> None:
        self.rng.setstate(st)
