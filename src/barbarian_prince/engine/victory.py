"""Victory and defeat evaluation honoring IMPLEMENTATION.md Decisions #1 and #7."""

from __future__ import annotations

from .data_loader import GameData
from .state import GameState


def trigger_victory(state: GameState, reason: str, ref_id: str | None = None) -> None:
    state.outcome = "victory"
    state.outcome_reason = reason
    state.phase = "ended"
    state.pending_prompt = None
    state.continuation_stack.clear()
    state.add_log(f"VICTORY: {reason}", ref_id=ref_id, category="victory")


def trigger_defeat(state: GameState, reason: str, ref_id: str | None = None) -> None:
    state.outcome = "defeat"
    state.outcome_reason = reason
    state.phase = "ended"
    state.pending_prompt = None
    state.continuation_stack.clear()
    state.add_log(f"DEFEAT: {reason}", ref_id=ref_id, category="defeat")


def check_prince_death(state: GameState, allow_resurrection: bool = False) -> bool:
    """Check if Prince died; if e192 Resurrection Necklace is available at end of day, revive once."""
    prince = state.prince
    if not prince.is_dead:
        return False
    if allow_resurrection and prince.has_item("e192"):
        prince.remove_item("e192")
        prince.max_endurance = max(1, prince.max_endurance - 1)
        prince.normal_wounds = 0
        prince.poison_wounds = 0
        # Party scatters, possessions/wealth lost per e192
        state.gold = 0.0
        state.food = 0
        prince.items.clear()
        for ch in list(state.party):
            if not ch.is_prince:
                if ch.is_true_love:
                    state.true_love_separated = True
                    state.separated_love_name = ch.name
                state.party.remove(ch)
        state.mounts.clear()
        prince.mount_id = None
        state.add_log(
            "Resurrection Necklace (e192) activates! You rise at dusk with -1 max END; possessions & party lost.",
            ref_id="e192",
            category="event",
        )
        return False
    if not allow_resurrection and prince.has_item("e192"):
        # Hold until end-of-day revival
        return False
    trigger_defeat(state, "Prince Cal Arath has fallen.", ref_id="r221c")
    return True


def check_location_victory(state: GameState, data: GameData) -> bool:
    """Check immediate location-based alternate victories (Royal Helm, Staff of Command, God Pledge)."""
    if state.outcome is not None:
        return True
    hex_info = data.hex_map.get(state.current_hex)
    prince = state.prince

    # e194: Royal Helm returned to Ogon (0101) or Weshor (1501)
    if state.has_any_item("e194") and state.current_hex in ("0101", "1501"):
        trigger_victory(state, f"Returned the Royal Helm of the Northlands to {hex_info.name or state.current_hex}!", ref_id="e194")
        return True

    # r212 roll 14+: Staff of Command brought north of Tragoth River
    if state.has_any_item("staff_of_command") and hex_info.is_north_of_tragoth:
        trigger_victory(state, "Brought the Staff of Command north of the Tragoth River!", ref_id="r212")
        return True

    # e044 roll 6: Godly pledge returned north of Tragoth within 30 days
    if state.god_pledge_deadline_day is not None and hex_info.is_north_of_tragoth:
        if state.day <= state.god_pledge_deadline_day:
            trigger_victory(state, "Fulfilled the High Altar pledge and returned north of the Tragoth!", ref_id="e044")
            return True

    if check_prince_death(state, allow_resurrection=False):
        return True
    return False


def check_end_of_day_outcome(state: GameState, data: GameData) -> bool:
    """Check end-of-day outcomes including Decision #1 (500+ gp checked at end of day)."""
    if state.outcome is not None:
        return True

    if check_prince_death(state, allow_resurrection=True):
        return True

    if check_location_victory(state, data):
        return True

    # Decision #1: 500 gold victory condition evaluated at END OF DAY anywhere on map
    if state.errata.gold_victory_end_of_day_only and state.gold >= 500:
        trigger_victory(state, f"Amassed {state.gold:.0f} gold pieces to raise an army and reclaim the throne!", ref_id="e001")
        return True

    # Clear expired god pledge
    if state.god_pledge_deadline_day is not None and state.day > state.god_pledge_deadline_day:
        state.god_pledge_deadline_day = None
        state.add_log("The 30-day High Altar pledge deadline has elapsed.", ref_id="e044", category="event")

    # Week 10 Day 7 elapsed -> Defeat
    if state.day >= state.max_days:
        trigger_defeat(state, "Ten weeks (70 days) have elapsed before you could reclaim the throne.", ref_id="e001")
        return True

    return False


def next_campaign_wit(previous_wit: int, outcome: str | None) -> int:
    """Decision #7 (r202): win lowers starting W&W by 1, loss raises by 1 (clamped 2..6)."""
    if outcome == "victory":
        return max(2, previous_wit - 1)
    if outcome == "defeat":
        return min(6, previous_wit + 1)
    return max(2, min(6, previous_wit))
