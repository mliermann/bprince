"""Travel, getting lost, river crossings (r205d), airborne drift (r205c), rafting (r213), and escape (r218)."""

from __future__ import annotations

from .data_loader import GameData
from .economy import all_party_mounted, all_party_winged
from .hexgrid import DIR_LABELS
from .state import GameState


def has_guide_for_hex(state: GameState, hex_id: str) -> str | None:
    """Return ID of a character acting as guide when leaving hex_id, or 'falcon'."""
    if state.has_falcon_scout:
        return "falcon"
    for c in state.party:
        if c.is_dead or not c.is_guide:
            continue
        if c.guide_hexes is None or hex_id in c.guide_hexes:
            return c.id
    return None


def legal_move_hexes(state: GameState, data: GameData, mode: str) -> list[str]:
    """Return legal adjacent destination hex IDs considering r205d virtual bank & forced retreats."""
    if state.impassable_return_hex:
        return [state.impassable_return_hex]
    neighbors = [nh for _, nh in data.hex_map.neighbors(state.current_hex)]
    if mode == "raft":
        return [nh for nh in neighbors if data.hex_map.has_river_bank(nh)]
    return neighbors


def available_travel_modes(state: GameState, data: GameData) -> list[tuple[str, int]]:
    """Return list of (mode, max_hexes) available today per r204a & r213."""
    modes: list[tuple[str, int]] = []
    if all_party_winged(state):
        modes.append(("airborne", state.air_max_moves))
        modes.append(("mounted", 2))
    elif all_party_mounted(state) and not state.desert_exhausted:
        modes.append(("mounted", 2))
    else:
        modes.append(("foot", 1))
    if state.raft_available_hex == state.current_hex or state.on_raft:
        modes.append(("raft", 1))
    return modes


def roll_travel_event_for_line(state: GameState, data: GameData, line_key: str) -> str | None:
    """Consult r207 for a given terrain/line key; return event_id (e.g. 'e052') or None."""
    row = data.travel_tables["r207"][line_key]
    threshold = row.get("event")
    if threshold is None:
        return None
    rec = state.add_roll(state.rng.d2d6(reason=f"r207 event check ({line_key}, {threshold}+)"))
    if rec.total < int(threshold):
        return None

    if line_key == "rafting":
        rr = state.add_roll(state.rng.d2d6(reason="r230 raft travel event"))
        raw_ref = data.travel_tables["r230_raft_events"][str(rr.total)]
        resolved, note = state.errata.resolve_ref(raw_ref)
        if note:
            state.add_log(f"[{note}]", ref_id="r230", category="errata")
        if resolved == "r232":
            return _roll_r_ref(state, data, "r232")
        return resolved

    r1 = state.add_roll(state.rng.d6(reason=f"r207 {line_key} ref"))
    ref = row["refs"][r1.total - 1]
    if ref == "r281":
        dest_terrain = data.hex_map.get(state.current_hex).terrain
        return roll_travel_event_for_line(state, data, dest_terrain)
    if ref.startswith("r"):
        return _roll_r_ref(state, data, ref)
    return ref


def _roll_r_ref(state: GameState, data: GameData, ref: str) -> str:
    entries = data.travel_tables["travel_refs"][ref]
    r = state.add_roll(state.rng.d6(reason=f"{ref} travel reference"))
    return str(entries[r.total - 1])


def check_lost(state: GameState, data: GameData, line_key: str, origin_hex: str) -> bool:
    """Return True if the party becomes lost leaving origin_hex (r205)."""
    row = data.travel_tables["r207"][line_key]
    threshold = row.get("lost")
    if threshold is None:
        return False
    guide_id = has_guide_for_hex(state, origin_hex)
    if guide_id == "falcon":
        state.add_log("Falcon scout (e107) prevents getting lost today!", ref_id="e107", category="event")
        return False
    mod = -1 if guide_id else 0
    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason=f"r205 lost check ({line_key}, {threshold}+)"))
    if rec.total < int(threshold):
        return False

    state.add_log(f"Party got LOST leaving {origin_hex}!", ref_id="r205", category="event")
    if guide_id:
        des = state.add_roll(state.rng.d6(reason="r205a guide desertion check (4+)"))
        if des.total >= 4:
            state.party = [c for c in state.party if c.id != guide_id]
            state.add_log("Your guide deserts in shame after getting lost!", ref_id="r205a", category="event")
    return True


def execute_travel_step(state: GameState, data: GameData, dest_hex: str, mode: str) -> tuple[bool, str | None]:
    """Attempt a single step from current_hex to dest_hex. Returns (moved, triggered_event_id)."""
    origin = state.current_hex
    origin_info = data.hex_map.get(origin)
    dest_info = data.hex_map.get(dest_hex)
    state.travel_mode = mode
    state.moved_today = True

    # Leave previous settlement flags cleanly
    if origin_info.is_settlement:
        state.memory(origin).visited_before = True

    # Clear High Pass / Impassable return checks when leaving appropriately
    if state.impassable_return_hex == dest_hex:
        state.impassable_return_hex = None
    if state.high_pass_return_hex and dest_hex != state.high_pass_return_hex:
        state.high_pass_return_hex = None
        _resolve_high_pass(state)

    # Raft travel (r213)
    if mode == "raft":
        state.on_raft = True
        state.prev_hex = origin
        state.current_hex = dest_hex
        state.raft_available_hex = dest_hex
        state.across_river_from = None
        halt = state.add_roll(state.rng.d2d6(reason="r213 raft halt check (12)"))
        if halt.total == 12:
            state.on_raft = False
            state.raft_available_hex = None
            state.add_log("Raft reaches a stopping point and is dismantled.", ref_id="r213", category="event")
        ev = roll_travel_event_for_line(state, data, "rafting")
        if ev is None:
            ev = roll_travel_event_for_line(state, data, dest_info.terrain)
        return True, ev

    # Airborne travel (r204d / r205c)
    if mode == "airborne":
        lost = check_lost(state, data, "airborne", origin)
        actual_dest = dest_hex
        if lost:
            drift = state.add_roll(state.rng.d6(reason="r205c airborne drift check (4+)"))
            if drift.total >= 4:
                d_roll = state.add_roll(state.rng.d6(reason="r205c drift direction"))
                nh = data.hex_map.neighbor_in_direction(dest_hex, d_roll.total)
                if nh:
                    actual_dest = nh
                    state.add_log(f"Wind drifts party {DIR_LABELS[d_roll.total - 1]} to {actual_dest}!", ref_id="r205c", category="event")
        state.prev_hex = origin
        state.current_hex = actual_dest
        state.across_river_from = None
        ev = roll_travel_event_for_line(state, data, "airborne")
        if ev is None and state.remaining_moves <= 1:
            ev = roll_travel_event_for_line(state, data, data.hex_map.get(actual_dest).terrain)
        return True, ev

    # Road travel (r204c): never lost, bridges rivers automatically
    on_road = data.hex_map.has_road(origin, dest_hex)
    if on_road:
        state.prev_hex = origin
        state.current_hex = dest_hex
        state.across_river_from = None
        state.add_log(f"Traveled by road {origin} -> {dest_hex}.", ref_id="r204c")
        ev = roll_travel_event_for_line(state, data, "on_road")
        if ev is None:
            ev = roll_travel_event_for_line(state, data, dest_info.terrain)
        return True, ev

    # River crossing (r204e / r205d)
    river = data.hex_map.river_between(origin, dest_hex)
    already_across = state.across_river_from == dest_hex or (
        state.across_river_from is not None and data.hex_map.river_between(origin, state.across_river_from) is not None
    )
    if river is not None and not already_across:
        if check_lost(state, data, "cross_river", origin):
            state.remaining_moves = 0
            return False, None
        ev_river = roll_travel_event_for_line(state, data, "cross_river")
        if ev_river is not None:
            # Mark across-river state and resolve river event
            state.across_river_from = dest_hex
            state.remaining_moves = 0
            return False, ev_river
        state.across_river_from = dest_hex

    # Normal ground lost check leaving origin terrain (r205)
    if check_lost(state, data, origin_info.terrain, origin):
        state.remaining_moves = 0
        # Roll travel event in destination hex per r205
        ev = roll_travel_event_for_line(state, data, dest_info.terrain)
        return False, ev

    # Success! Enter dest_hex
    state.prev_hex = origin
    state.current_hex = dest_hex
    state.across_river_from = None
    state.add_log(f"Traveled {origin} -> {dest_hex} ({dest_info.terrain}).", ref_id="r204")
    if dest_info.terrain == "desert" and not dest_info.has_oasis:
        pass
    elif state.desert_exhausted:
        state.desert_exhausted = False
    ev = roll_travel_event_for_line(state, data, dest_info.terrain)
    return True, ev


def _resolve_high_pass(state: GameState) -> None:
    rec = state.add_roll(state.rng.d2d6(reason="e086 High Pass cold check"))
    if rec.total <= 7:
        state.add_log("Traversed High Pass safely.", ref_id="e086")
        return
    wounds = rec.total - 7
    poison = 1 if rec.total >= 12 else 0
    for c in state.party:
        if not c.is_dead:
            c.normal_wounds += wounds
            c.poison_wounds += poison
    if rec.total >= 9:
        state.mounts.clear()
        for c in state.party:
            c.mount_id = None
        state.add_log("All mounts perish in the brutal alpine pass!", ref_id="e086", category="event")
    state.add_log(f"High Pass inflicts {wounds} wound(s)" + (" + 1 poison" if poison else "") + " on everyone!", ref_id="e086", category="event")


def random_escape_hex(state: GameState, data: GameData, can_fly: bool = False) -> str:
    """r218: escape randomly 1-N..6-NW; reroll off-map or across river unless flying."""
    candidates = []
    for d in range(1, 7):
        nh = data.hex_map.neighbor_in_direction(state.current_hex, d)
        if nh is None:
            continue
        if not can_fly and data.hex_map.river_between(state.current_hex, nh) is not None and not data.hex_map.is_across_bridge(state.current_hex, nh):
            continue
        candidates.append((d, nh))
    if not candidates:
        return state.current_hex
    for _ in range(12):
        r = state.add_roll(state.rng.d6(reason="r218 escape direction"))
        for d, nh in candidates:
            if d == r.total:
                state.memory(state.current_hex).left_by_escape = True
                state.prev_hex = state.current_hex
                state.current_hex = nh
                state.across_river_from = None
                state.hiding_today = False
                state.remaining_moves = 0
                state.add_log(f"Escaped {DIR_LABELS[d - 1]} to {nh}!", ref_id="r218", category="event")
                return nh
    _, fallback = candidates[0]
    state.memory(state.current_hex).left_by_escape = True
    state.prev_hex = state.current_hex
    state.current_hex = fallback
    state.remaining_moves = 0
    return fallback
