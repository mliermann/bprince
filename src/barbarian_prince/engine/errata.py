"""Rules errata and difficulty configuration honoring IMPLEMENTATION.md decisions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

ErrataMode = Literal["community_corrected", "strict_print"]


@dataclass(frozen=True)
class ErrataConfig:
    """Centralizes known 1981 PDF print errata and rules ambiguities."""

    mode: ErrataMode = "community_corrected"
    # Decision #2: Combat table totals >20 inflict 6 wounds; <-1 miss
    clamp_combat_table: bool = True
    # Decision #3: ceil(endurance / 2) — Prince END 9 seriously wounded at 5 wounds
    serious_wound_ceil: bool = True
    # Decision #1: 500gp victory checked at end of day (anywhere on map)
    gold_victory_end_of_day_only: bool = True

    def resolve_ref(self, ref: str) -> tuple[str, str | None]:
        """Resolve a rule/event reference, returning (resolved_id, errata_note)."""
        if self.mode != "community_corrected":
            return ref, None
        fixes = {
            "e226": ("e126", "errata: r230 roll 3 e226 -> e126"),
            "e250": ("e150", "errata: r211 temple roll 9 e250 -> e150"),
            "r229": ("r228", "errata: r212 roll 10 r229 -> r228"),
            "r119": ("r319", "errata: e005 evade 4 r119 -> r319"),
            "e341": ("r341", "errata: e008 talk 4-5 e341 -> r341"),
        }
        if ref in fixes:
            return fixes[ref]
        return ref, None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ErrataConfig:
        if not data:
            return cls()
        return cls(
            mode=data.get("mode", "community_corrected"),
            clamp_combat_table=bool(data.get("clamp_combat_table", True)),
            serious_wound_ceil=bool(data.get("serious_wound_ceil", True)),
            gold_victory_end_of_day_only=bool(data.get("gold_victory_end_of_day_only", True)),
        )


@dataclass(frozen=True)
class DifficultyConfig:
    """Game difficulty, save policy, and carryover options (Decisions #7 & #8)."""

    # Decision #7: Carryover Wit & Wiles progression (-1 after win, +1 after loss)
    use_carryover_wit: bool = True
    manual_wit_override: int | None = None
    # Decision #8: Optional Ironman (single overwriting save) & Undo Last Move
    ironman: bool = False
    allow_undo: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> DifficultyConfig:
        if not data:
            return cls()
        return cls(
            use_carryover_wit=bool(data.get("use_carryover_wit", True)),
            manual_wit_override=data.get("manual_wit_override"),
            ironman=bool(data.get("ironman", False)),
            allow_undo=bool(data.get("allow_undo", True)),
        )
