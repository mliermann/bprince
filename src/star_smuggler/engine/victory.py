"""Victory/defeat evaluation, end-of-game narrative summary, and Cunning carryover."""

from __future__ import annotations

from .data_loader import GameData
from .state import GameState


def build_campaign_summary(
    state: GameState,
    outcome_type: str,
    primary_reason: str,
    data: GameData | None = None,
) -> str:
    """Build detailed narrative end-of-game summary with event titles and campaign stats."""
    status_title = "VICTORY ACHIEVED" if outcome_type == "victory" else "CAMPAIGN DEFEAT"
    enc_items: list[str] = []
    for eid, count in sorted(state.events_seen.items(), key=lambda kv: (-kv[1], kv[0]))[:8]:
        title = data.event_title(eid) if data else eid
        if title and title != eid:
            enc_items.append(f"{eid} '{title}' (x{count})")
        else:
            enc_items.append(f"{eid} (x{count})")
    enc_summary = ", ".join(enc_items) or "None logged"

    enemy_summary = (
        ", ".join(f"{name} (x{cnt})" for name, cnt in sorted(state.enemies_encountered.items(), key=lambda kv: (-kv[1], kv[0]))[:8])
        or "None recorded"
    )
    crew_roster = (
        ", ".join(f"{c.name} ({c.role.title()}, END {c.current_endurance}/{c.max_endurance})" for c in state.crew)
        or "Solo"
    )
    sys_name = data.system_meta(state.current_system).name if (data and state.current_system in data.systems) else state.current_system
    node_name = data.node_meta(state.current_node).name if (data and state.current_node in data.nodes) else state.current_node
    wanted_str = ", ".join(
        data.system_meta(s).name if (data and s in data.systems) else s
        for s in state.wanted_systems
    ) or "None"

    lines = [
        f"=== {status_title} ===",
        f"• End State: {primary_reason}",
        f"• Duration: Week {state.week}, Day {state.day_of_week} (Total Day {state.day})",
        f"• Finances: {state.money_on_hand:,} S cash | {state.total_bank:,} S in banks | Loan Left: {state.loan_principal:,} S",
        f"• Loan Ledger: {state.total_interest_paid:,} S interest paid | {state.total_principal_paid:,} S principal paid",
        f"• Final Location: {node_name} ({sys_name})",
        "",
        "CONDENSED CAMPAIGN LOG SUMMARY:",
        f"• Surviving Crew: {crew_roster}",
        f"• Ship Status: {state.ship.name} (Hull {state.ship.hull_hits}/{state.ship.max_hull}, HC {state.ship.hypercharges}/{state.ship.max_hypercharges})",
        f"• Hyperjumps Made: {state.total_jumps} | Trade Deals: {state.total_trades} | Caches: {len(state.caches)}",
        f"• Key Narrative Encounters: {enc_summary}",
        f"• Enemies Encountered: {enemy_summary}",
        f"• Combat Record: {state.total_fights_won} Victory/Rout(s), {state.total_fights_lost} Defeat/Surrender(s)",
        f"• Times Jailed: {state.times_jailed} | Stasis Recoveries: {state.times_in_stasis}",
        f"• Wanted In: {wanted_str}",
    ]
    return "\n".join(lines)


def trigger_victory(state: GameState, reason: str, data: GameData | None = None, ref_id: str | None = None) -> None:
    state.outcome = "victory"
    state.short_outcome = reason
    state.outcome_reason = build_campaign_summary(state, "victory", reason, data=data)
    state.phase = "ended"
    state.pending_prompt = None
    state.combat = None
    state.active_trade = None
    state.add_log(f"VICTORY: {reason}", category="victory", ref_id=ref_id)


def trigger_defeat(state: GameState, reason: str, data: GameData | None = None, ref_id: str | None = None) -> None:
    state.outcome = "defeat"
    state.short_outcome = reason
    state.outcome_reason = build_campaign_summary(state, "defeat", reason, data=data)
    state.phase = "ended"
    state.pending_prompt = None
    state.combat = None
    state.active_trade = None
    state.add_log(f"DEFEAT: {reason}", category="defeat", ref_id=ref_id)


def check_victory_or_defeat(state: GameState, data: GameData) -> bool:
    if state.outcome is not None:
        return True
    if state.loan_principal <= 0:
        wealth = state.total_wealth
        if wealth >= 25_000:
            tier = "Overwhelming Victory — Magnate of the Pavonis Sector!"
        elif wealth >= 5_000:
            tier = "Clear Victory — Free Captain with a healthy stake!"
        else:
            tier = "Victory — The Antelope is paid off and yours!"
        trigger_victory(state, f"{tier} (Final wealth: {wealth:,} S)", data=data, ref_id="r203f")
        return True
    if state.duke.is_dead:
        trigger_defeat(state, "Duke Springer was killed in the Pavonis Sector.", data=data, ref_id="r231")
        return True
    if state.ship.is_destroyed:
        trigger_defeat(state, "The Antelope-class starship was destroyed.", data=data, ref_id="r217")
        return True
    if state.loan_in_default and state.loan_default_days_left <= 0:
        trigger_defeat(state, "Bank repossessed the Antelope after loan default expired.", data=data, ref_id="r203e")
        return True
    return False


def next_campaign_cunning(prev_cunning: int, outcome: str) -> int:
    """r202 carryover rule: win -> -1, loss -> +1, clamped to 0..6."""
    delta = -1 if outcome == "victory" else 1
    return max(0, min(6, prev_cunning + delta))
