"""Victory and defeat evaluation honoring IMPLEMENTATION.md Decisions #1 and #7."""

from __future__ import annotations

from .data_loader import GameData
from .state import GameState


def build_campaign_summary(state: GameState, outcome_type: str, primary_reason: str) -> str:
    status_title = "VICTORY ACHIEVED" if outcome_type == "victory" else "CAMPAIGN DEFEAT"
    
    encounter_types: dict[str, int] = {}
    enemies_encountered: dict[str, int] = {}
    fights_won = 0
    fights_lost = 0
    enslaved_count = 0
    
    for entry in state.log:
        msg = entry.message.lower()
        cat = entry.category
        if entry.ref_id and entry.ref_id.startswith("e"):
            rtype = entry.ref_id
            encounter_types[rtype] = encounter_types.get(rtype, 0) + 1
        for ename in ("goblin", "orc", "bandit", "wolf", "troll", "spectre", "dragon", "giant", "harpy", "undead"):
            if ename in msg:
                enemies_encountered[ename.capitalize()] = enemies_encountered.get(ename.capitalize(), 0) + 1
        if cat == "combat":
            if "victory" in msg or "slays" in msg or "rout" in msg or "defeats" in msg:
                fights_won += 1
            elif "wounded" in msg or "slain" in msg or "takes" in msg or "damage" in msg:
                fights_lost += 1
        if "slave" in msg or "enslaved" in msg or "wizard" in msg or "imprisoned" in msg:
            enslaved_count += 1

    from .data_loader import load_game_data
    gdata = None
    try:
        gdata = load_game_data()
    except Exception:
        pass

    enc_items = []
    for rtype, count in list(encounter_types.items())[:6]:
        title = gdata.event_title(rtype) if gdata else rtype
        if title and title != rtype:
            enc_items.append(f"{rtype} '{title}' (x{count})")
        else:
            enc_items.append(f"{rtype} (x{count})")
    enc_summary = ", ".join(enc_items) or "None logged"

    enemy_summary = ", ".join(f"{k} (x{v})" for k, v in enemies_encountered.items()) or "None recorded"
    party_roster = ", ".join(f"{ch.name} (CS {ch.effective_cs}, END {ch.current_endurance}/{ch.effective_endurance})" for ch in state.party) or "None"

    week = ((state.day - 1) // 7) + 1
    wday = ((state.day - 1) % 7) + 1

    narrative = [
        f"=== {status_title} ===",
        f"• End State: {primary_reason}",
        f"• Duration: Day {state.day} of 70 (Week {week}, Day {wday})",
        f"• Final Treasury: {state.gold:g} gold pieces | Food Rations: {state.food}",
        f"• Final Location: Hex {state.current_hex}",
        f"",
        f"CONDENSED CAMPAIGN LOG SUMMARY:",
        f"• Surviving Party: {party_roster}",
        f"• Active Mounts: {len(state.mounts)} | Cached Stashes: {len(state.caches)}",
        f"• Key Narrative Encounters: {enc_summary}",
        f"• Enemies Encountered: {enemy_summary}",
        f"• Combat Record: {fights_won} Victory/Rout(s), {fights_lost} Wound/Defeat(s)",
        f"• Times Enslaved / Imprisoned: {enslaved_count}",
    ]
    return "\n".join(narrative)


def trigger_victory(state: GameState, reason: str, ref_id: str | None = None) -> None:
    state.outcome = "victory"
    state.outcome_reason = build_campaign_summary(state, "victory", reason)
    state.phase = "ended"
    state.pending_prompt = None
    state.continuation_stack.clear()
    state.add_log(f"VICTORY: {reason}", ref_id=ref_id, category="victory")


def trigger_defeat(state: GameState, reason: str, ref_id: str | None = None) -> None:
    state.outcome = "defeat"
    state.outcome_reason = build_campaign_summary(state, "defeat", reason)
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
