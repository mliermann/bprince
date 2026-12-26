"""Sector navigation, hyperdrive risk (r212c), surface access (r204g), and detection (r238)."""

from __future__ import annotations

from collections import deque

from .data_loader import EdgeInfo, GameData, NodeInfo
from .state import GameState


def system_adjacency(data: GameData, pattern_id: str) -> dict[str, list[str]]:
    pat = data.patterns.get(pattern_id, data.patterns["1"])
    adj: dict[str, list[str]] = {sid: [] for sid in data.systems}
    for a, b in pat:
        if a in adj and b in adj:
            adj[a].append(b)
            adj[b].append(a)
    return adj


def hyperjump_distances(data: GameData, pattern_id: str, origin_sys: str) -> dict[str, int]:
    """Return shortest hop count (1..3 reachable by single/double/triple hyperjump) from origin."""
    adj = system_adjacency(data, pattern_id)
    dist: dict[str, int] = {origin_sys: 0}
    q: deque[str] = deque([origin_sys])
    while q:
        cur = q.popleft()
        if dist[cur] >= 3:
            continue
        for nxt in adj.get(cur, ()):
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                q.append(nxt)
    return dist


def hyperjump_cost(hops: int) -> int | None:
    """r212b: single=1 HC, double=3 HC, triple=5 HC."""
    return {1: 1, 2: 3, 3: 5}.get(hops)


def legal_hyperjumps(state: GameState, data: GameData) -> list[tuple[str, int, int]]:
    """Return (dest_sys_id, hops, hc_cost) reachable right now."""
    if state.current_node != state.ship_location:
        return []
    if state.ship.drive_broken:
        return []
    dists = hyperjump_distances(data, state.connection_pattern, state.current_system)
    out: list[tuple[str, int, int]] = []
    for sid, hops in sorted(dists.items()):
        if hops == 0:
            continue
        cost = hyperjump_cost(hops)
        if cost is not None and cost <= state.ship.hypercharges:
            out.append((sid, hops, cost))
    return out


def hyperjump_risk_factor(state: GameState, data: GameData) -> int:
    """r212c Risk Factor: fail if 1d6 <= risk."""
    node = data.node_meta(state.current_node)
    if node.level == "surface":
        base = 5
    elif node.moves_out is not None and node.moves_out >= 4:
        base = 0
    elif node.terrain in ("Orbit", "Space Station", "Asteroids"):
        base = 4
    elif node.moves_out is not None:
        base = max(0, 4 - node.moves_out)
    else:
        base = 4
    return base + max(0, state.ship.hull_hits)


def node_access_allowed(node: NodeInfo, mode: str) -> bool:
    """r204g surface access rules."""
    acc = node.access
    if acc == "white":
        return True
    if acc == "yellow":
        return mode not in ("starship", "boat")
    if acc == "red":
        return mode in ("foot", "commercial")
    if acc == "purple":
        return mode in ("starship", "boat", "shuttle")
    return True


def move_hour_cost(edge: EdgeInfo, mode: str) -> int:
    """Compute hours to traverse edge in given mode (min 1 hr, except foot long land trips)."""
    if edge.edge_type in ("sublight", "orbital_drop", "station_dock"):
        return max(1, edge.hours)
    if edge.touching or edge.steps == 0:
        return 1
    if mode in ("starship", "boat"):
        return 1
    if mode in ("commercial", "skimmer"):
        return min(10, max(1, edge.steps))
    # On foot: 1 step per day (capped at remaining/10h day for clean pacing)
    return min(10, max(2, edge.steps * 2))


def legal_local_moves(state: GameState, data: GameData) -> list[tuple[EdgeInfo, NodeInfo, int, str]]:
    """Return list of (edge, dest_node, hour_cost, effective_mode) reachable from current_node."""
    if state.in_jail:
        return []
    cur = data.node_meta(state.current_node)
    on_ship = state.current_node == state.ship_location and not state.ship.drive_broken
    results: list[tuple[EdgeInfo, NodeInfo, int, str]] = []

    for edge in data.adjacency.get(cur.id, ()):
        dst = data.node_meta(edge.dst)
        # Space/orbit/station edges require ship (or shuttle between station/orbit/port)
        if edge.edge_type in ("sublight", "station_dock", "orbital_drop"):
            if on_ship:
                eff_mode = "starship"
            elif cur.level == "surface" and dst.terrain in ("Orbit", "Space Station"):
                eff_mode = "shuttle"
            elif cur.terrain in ("Orbit", "Space Station") and dst.level == "surface":
                eff_mode = "shuttle"
            else:
                continue
        else:
            # Surface <-> surface
            if on_ship and node_access_allowed(dst, "starship"):
                eff_mode = "starship"
            elif state.ship.has_skimmer and node_access_allowed(dst, "skimmer"):
                eff_mode = "skimmer"
            elif node_access_allowed(dst, "commercial"):
                eff_mode = "commercial"
            else:
                eff_mode = "foot"

        # If flying starship is restricted at destination, disembark on foot/commercial
        cost = move_hour_cost(edge, eff_mode)
        if cost <= state.hours_left:
            results.append((edge, dst, cost, eff_mode))

    # Deduplicate by destination keeping cheapest option
    best: dict[str, tuple[EdgeInfo, NodeInfo, int, str]] = {}
    for item in results:
        dst_id = item[1].id
        if dst_id not in best or item[2] < best[dst_id][2]:
            best[dst_id] = item
    return list(best.values())


def detection_threshold(data: GameData, sys_id: str, mode: str, node: NodeInfo) -> int:
    """r238 Entry Detection Table: roll 1d6 <= threshold triggers entry encounter."""
    tech = data.system_meta(sys_id).tech
    if tech <= 20:
        col = 0
    elif tech <= 40:
        col = 1
    elif tech <= 70:
        col = 2
    else:
        col = 3
    row = data.tables["r238_detection"].get(mode, data.tables["r238_detection"]["foot"])
    base = int(row[col])
    if node.terrain in ("Military", "Prison", "Palace", "Spaceport"):
        base = min(6, base + 1)
    elif node.terrain in ("Craters", "Rough", "Ruins", "Asteroids"):
        base = max(1, base - 1)
    return base


def check_life_support(state: GameState, data: GameData) -> tuple[bool, str]:
    """r213: safe inside starship, good air, or white-access area; otherwise expend LSU."""
    node = data.node_meta(state.current_node)
    if state.current_node == state.ship_location:
        return True, ""
    if node.good_air or node.access == "white":
        return True, ""
    if state.ship.total_cargo_items("lsu") > 0:
        state.ship.remove_item("lsu", 1)
        return True, "Expended 1 LSU for hazardous atmosphere (r213)."
    if state.duke.has_suit:
        return True, "Utility suit provided emergency air for today (r213)."
    state.duke.wounds += 1
    return False, "No air/life support! Duke suffers 1 wound from exposure (r213)."


def system_deep_space_node(data: GameData, sys_id: str) -> str:
    return f"{sys_id}_deep_space"


def system_arrival_orbit(data: GameData, sys_id: str) -> str:
    first_p = data.system_meta(sys_id).planets[0]["idx"]
    return f"{sys_id}_p{first_p}_orbit"


def used_cargo_cu(state: GameState, data: GameData) -> int:
    total = 0
    for item_id, qty in state.ship.cargo.items():
        total += int(data.equipment_meta(item_id).get("cu", 1)) * qty
    return total


def used_secret_cu(state: GameState, data: GameData) -> int:
    total = 0
    for item_id, qty in state.ship.secret_holds.items():
        total += int(data.equipment_meta(item_id).get("cu", 1)) * qty
    return total
