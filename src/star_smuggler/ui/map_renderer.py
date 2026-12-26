"""Three-tab interactive map renderer (Sector, System, Surface) with hit-testing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..engine.data_loader import GameData
from ..engine.sector import legal_hyperjumps, legal_local_moves, system_adjacency
from ..engine.state import GameState
from . import theme


@dataclass
class MapNodeHit:
    node_id: str
    screen_x: float
    screen_y: float
    radius: float
    kind: str  # "system" | "node"
    label: str
    action_id: str | None = None


def compute_map_hits(
    state: GameState,
    data: GameData,
    tab: str,
    rect: tuple[float, float, float, float],
) -> tuple[list[MapNodeHit], list[tuple[tuple[float, float], tuple[float, float], bool]]]:
    """Compute screen-space node positions, hit targets, and edges for the active map tab."""
    rx, ry, rw, rh = rect
    pad = 42.0
    hits: list[MapNodeHit] = []
    edges_out: list[tuple[tuple[float, float], tuple[float, float], bool]] = []

    def scale_pt(gx: float, gy: float, max_x: float = 1000.0, max_y: float = 600.0) -> tuple[float, float]:
        sx = rx + pad + (gx / max_x) * (rw - pad * 2)
        sy = ry + rh - pad - (gy / max_y) * (rh - pad * 2)
        return sx, sy

    if tab == "sector":
        adj = system_adjacency(data, state.connection_pattern)
        jump_map = {sid: f"jump:{sid}:{hops}:{cost}" for sid, hops, cost in legal_hyperjumps(state, data)}
        pos: dict[str, tuple[float, float]] = {}
        for sid, sinfo in data.systems.items():
            px, py = scale_pt(sinfo.sx, sinfo.sy, 1000.0, 620.0)
            pos[sid] = (px, py)
            hits.append(
                MapNodeHit(
                    node_id=sid,
                    screen_x=px,
                    screen_y=py,
                    radius=22.0,
                    kind="system",
                    label=sinfo.name,
                    action_id=jump_map.get(sid),
                )
            )
        seen_pairs: set[tuple[str, str]] = set()
        for a, nbrs in adj.items():
            for b in nbrs:
                key = (a, b) if a < b else (b, a)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    is_active = a == state.current_system or b == state.current_system
                    edges_out.append((pos[a], pos[b], is_active))
        return hits, edges_out

    move_map = {dst.id: f"move:{dst.id}" for _e, dst, _h, _m in legal_local_moves(state, data)}

    if tab == "system":
        nodes = data.system_nodes_for(state.current_system)
        pos_n: dict[str, tuple[float, float]] = {}
        for n in nodes:
            px, py = scale_pt(n.x, n.y, 920.0, 560.0)
            pos_n[n.id] = (px, py)
            hits.append(
                MapNodeHit(
                    node_id=n.id,
                    screen_x=px,
                    screen_y=py,
                    radius=20.0,
                    kind="node",
                    label=n.name,
                    action_id=move_map.get(n.id),
                )
            )
        seen_e: set[tuple[str, str]] = set()
        for n in nodes:
            for e in data.adjacency.get(n.id, ()):
                if e.dst in pos_n:
                    k = (e.src, e.dst) if e.src < e.dst else (e.dst, e.src)
                    if k not in seen_e:
                        seen_e.add(k)
                        is_active = state.current_node in k
                        edges_out.append((pos_n[e.src], pos_n[e.dst], is_active))
        return hits, edges_out

    # Surface tab (current planet or first planet in system)
    cur_node = data.node_meta(state.current_node)
    pidx = cur_node.planet_idx or data.system_meta(state.current_system).planets[0]["idx"]
    snodes = (
        data.asteroid_nodes_for_system(state.current_system)
        if cur_node.terrain == "Asteroids"
        else data.surface_nodes_for_planet(state.current_system, pidx)
    )
    pos_s: dict[str, tuple[float, float]] = {}
    for n in snodes:
        px, py = scale_pt(n.x, n.y, 1000.0, 600.0)
        pos_s[n.id] = (px, py)
        hits.append(
            MapNodeHit(
                node_id=n.id,
                screen_x=px,
                screen_y=py,
                radius=20.0,
                kind="node",
                label=n.terrain,
                action_id=move_map.get(n.id),
            )
        )
    seen_s: set[tuple[str, str]] = set()
    for n in snodes:
        for e in data.adjacency.get(n.id, ()):
            if e.dst in pos_s:
                k = (e.src, e.dst) if e.src < e.dst else (e.dst, e.src)
                if k not in seen_s:
                    seen_s.add(k)
                    is_active = state.current_node in k
                    edges_out.append((pos_s[e.src], pos_s[e.dst], is_active))
    return hits, edges_out


def draw_map(
    state: GameState,
    data: GameData,
    tab: str,
    rect: tuple[float, float, float, float],
) -> list[MapNodeHit]:
    """Draw the active map tab via Arcade and return hit targets for click handling."""
    import arcade  # noqa: PLC0415

    rx, ry, rw, rh = rect
    arcade.draw_lbwh_rectangle_filled(rx, ry, rw, rh, theme.BG_PANEL)
    arcade.draw_lbwh_rectangle_outline(rx, ry, rw, rh, theme.BORDER_SUBTLE, 2)

    hits, edges = compute_map_hits(state, data, tab, rect)

    # Subtle planetary backdrop disc on Surface tab
    if tab == "surface":
        cx, cy = rx + rw * 0.5, ry + rh * 0.5
        rad = min(rw, rh) * 0.40
        arcade.draw_circle_filled(cx, cy, rad, (22, 34, 52))
        arcade.draw_circle_outline(cx, cy, rad, theme.BORDER_SUBTLE, 2)
        arcade.draw_line(cx, cy - rad, cx, cy + rad, (48, 66, 92), 1)

    for (x1, y1), (x2, y2), active in edges:
        col = theme.BORDER_ACCENT if active else (64, 86, 118)
        arcade.draw_line(x1, y1, x2, y2, col, 2.5 if active else 1.5)

    for h in hits:
        if h.kind == "system":
            sinfo = data.system_meta(h.node_id)
            is_cur = h.node_id == state.current_system
            is_wanted = h.node_id in state.wanted_systems
            fill = theme.TEXT_BRASS if is_cur else ((92, 42, 42) if is_wanted else (34, 52, 78))
            ring = theme.TEXT_CYAN if h.action_id else theme.BORDER_SUBTLE
            arcade.draw_circle_filled(h.screen_x, h.screen_y, h.radius, fill)
            arcade.draw_circle_outline(h.screen_x, h.screen_y, h.radius, ring, 3 if (is_cur or h.action_id) else 1.5)
            arcade.draw_text(
                sinfo.name,
                h.screen_x,
                h.screen_y - h.radius - 14,
                theme.TEXT_LIGHT,
                11,
                anchor_x="center",
                bold=is_cur,
            )
            arcade.draw_text(
                f"W{sinfo.wealth} T{sinfo.tech}",
                h.screen_x,
                h.screen_y - 5,
                theme.BG_VOID if is_cur else theme.TEXT_MUTED,
                9,
                anchor_x="center",
            )
        else:
            node = data.node_meta(h.node_id)
            is_cur = h.node_id == state.current_node
            is_ship = h.node_id == state.ship_location
            col = theme.ACCESS_COLORS.get(node.access, theme.TEXT_LIGHT)
            arcade.draw_circle_filled(h.screen_x, h.screen_y, h.radius, col if is_cur else (28, 42, 64))
            ring = theme.TEXT_BRASS if is_ship else (theme.TEXT_CYAN if h.action_id else col)
            arcade.draw_circle_outline(h.screen_x, h.screen_y, h.radius, ring, 3 if (is_cur or h.action_id) else 1.8)
            short = node.terrain
            if node.banking and node.medical:
                short += " [mb]"
            elif node.banking:
                short += " [b]"
            elif node.medical:
                short += " [m]"
            arcade.draw_text(
                short,
                h.screen_x,
                h.screen_y - h.radius - 13,
                theme.TEXT_LIGHT if (is_cur or h.action_id) else theme.TEXT_MUTED,
                10,
                anchor_x="center",
                bold=is_cur,
            )
            if is_cur:
                arcade.draw_text("DUKE", h.screen_x, h.screen_y - 4, theme.BG_VOID, 8, anchor_x="center", bold=True)
            elif is_ship:
                arcade.draw_text("SHIP", h.screen_x, h.screen_y - 4, theme.TEXT_BRASS, 8, anchor_x="center", bold=True)
    return hits
