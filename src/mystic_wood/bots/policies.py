"""Interpretable policies that score only supplied legal options and observations."""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import StrEnum


class PolicyProfile(StrEnum):
    QUEST = "quest"
    SEEKER = "seeker"
    CAUTIOUS = "cautious"
    CHALLENGER = "challenger"
    COOPERATOR = "cooperator"
    RANDOM = "random"


@dataclass(frozen=True)
class LegalOption:
    id: str
    kind: str
    progress: float = 0.0
    reveals_unknown: bool = False
    risk: float = 0.0
    resource_value: float = 0.0
    assists_ally: bool = False
    expected_win_probability: float = 0.5


@dataclass(frozen=True)
class Observation:
    """Seat-scoped facts only; hidden identities/paths are intentionally absent."""

    knight_id: str
    quest_progress: float = 0.0
    health_fraction: float = 1.0
    obligation_count: int = 0
    legal_options: tuple[LegalOption, ...] = ()


class HeuristicPolicy:
    """Deterministic weighted choice; random baseline has its own seeded RNG."""

    _WEIGHTS: dict[PolicyProfile, tuple[float, float, float, float, float]] = {
        PolicyProfile.QUEST: (5.0, 0.4, -1.2, 1.5, 0.5),
        PolicyProfile.SEEKER: (1.0, 4.0, -0.8, 0.6, 0.2),
        PolicyProfile.CAUTIOUS: (1.4, 0.5, -4.0, 0.8, 0.4),
        PolicyProfile.CHALLENGER: (1.8, 0.3, -0.8, 0.5, 3.0),
        PolicyProfile.COOPERATOR: (2.0, 0.8, -1.2, 1.2, 0.8),
        PolicyProfile.RANDOM: (0.0, 0.0, 0.0, 0.0, 0.0),
    }

    def __init__(self, profile: PolicyProfile, seed: int = 0) -> None:
        self.profile = profile
        self._rng = random.Random(seed)

    def choose(self, observation: Observation) -> LegalOption:
        if not observation.legal_options:
            raise ValueError("Cannot choose from an empty legal-option set.")
        if self.profile == PolicyProfile.RANDOM:
            return self._rng.choice(observation.legal_options)

        progress_weight, explore_weight, risk_weight, resource_weight, combat_weight = (
            self._WEIGHTS[self.profile]
        )

        def score(option: LegalOption) -> float:
            score_value = (
                progress_weight * option.progress
                + explore_weight * option.reveals_unknown
                + risk_weight * option.risk
                + resource_weight * option.resource_value
                + 2.0 * option.assists_ally
            )
            if option.kind == "challenge":
                score_value += combat_weight * (option.expected_win_probability - 0.5)
                score_value += risk_weight * (1.0 - option.expected_win_probability)
            if observation.health_fraction < 0.4:
                score_value += risk_weight * option.risk * 0.75
            score_value -= observation.obligation_count * max(0.0, option.risk) * 0.25
            return score_value

        return max(observation.legal_options, key=lambda option: (score(option), option.id))


def policy_for(profile: str, seed: int = 0) -> HeuristicPolicy:
    try:
        selected = PolicyProfile(profile)
    except ValueError as error:
        choices = ", ".join(item.value for item in PolicyProfile)
        raise ValueError(f"Unknown policy {profile!r}; choose from: {choices}") from error
    return HeuristicPolicy(selected, seed)
