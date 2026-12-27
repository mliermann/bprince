"""Three-tab interactive map renderer (Sector, System, Surface) with hit-testing."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from game_assets import ImageResourceCatalog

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
    label_x: float = 0.0
    label_y: float = 0.0
    label_anchor_x: str = "center"
    label_w: float = 80.0
    label_h: float = 14.0

    def label_bbox(self) -> tuple[float, float, float, float]:
        """Return (x1, y1, x2, y2) bounding box of the node's caption."""
        pad_x = 4.0
        pad_y = 2.0
        if self.label_anchor_x == "left":
            x1 = self.label_x - pad_x
            x2 = self.label_x + self.label_w + pad_x
        elif self.label_anchor_x == "right":
            x1 = self.label_x - self.label_w - pad_x
            x2 = self.label_x + pad_x
        else:
            x1 = self.label_x - self.label_w * 0.5 - pad_x
            x2 = self.label_x + self.label_w * 0.5 + pad_x
        return (x1, self.label_y - pad_y, x2, self.label_y + self.label_h + pad_y)


def _format_node_caption(data: GameData, node_id: str, kind: str) -> str:
    if kind == "system":
        return data.system_meta(node_id).name
    node = data.node_meta(node_id)
    short = node.terrain
    if node.banking and node.medical:
        short += " [mb]"
    elif node.banking:
        short += " [b]"
    elif node.medical:
        short += " [m]"
    if node.level == "system":
        if node.terrain == "Deep Space":
            return "Deep Space (Safe)"
        if node.planet_name:
            return f"{node.planet_name} · {short}"
        if "asteroids" in node.id or "ast" in node.id:
            return f"Asteroids · {short}"
    return short


def _rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def _circle_intersects_rect(cx: float, cy: float, r: float, box: tuple[float, float, float, float]) -> bool:
    nx = max(box[0], min(cx, box[2]))
    ny = max(box[1], min(cy, box[3]))
    return ((cx - nx) ** 2 + (cy - ny) ** 2) < ((r + 2.0) ** 2)


@lru_cache(maxsize=1)
def _default_image_resources() -> ImageResourceCatalog:
    return ImageResourceCatalog("star_smuggler")


@lru_cache(maxsize=128)
def _load_image_texture(path: str) -> Any:
    import arcade  # noqa: PLC0415

    return arcade.load_texture(path)


def _draw_image(
    arcade: Any,
    path: Path,
    center_x: float,
    center_y: float,
    width: float,
    height: float,
) -> None:
    texture = _load_image_texture(str(path))
    arcade.draw_texture_rect(
        texture,
        arcade.LRBT(
            center_x - width / 2,
            center_x + width / 2,
            center_y - height / 2,
            center_y + height / 2,
        ),
    )


def _resolve_image(resources: ImageResourceCatalog, *keys: str) -> Path | None:
    for key in keys:
        path = resources.resolve(key)
        if path is not None:
            return path
    return None


def _relax_positions(
    pts: dict[str, list[float]],
    bounds: tuple[float, float, float, float],
    min_dx: float = 116.0,
    min_dy: float = 56.0,
    seam_x: float | None = None,
    sides: dict[str, int] | None = None,
    disc_center: tuple[float, float] | None = None,
    disc_max_r: float | None = None,
) -> None:
    """Deterministic pairwise separation preserving hemisphere side and container bounds."""
    keys = sorted(pts)
    bx1, by1, bx2, by2 = bounds
    for _ in range(48):
        moved = False
        for i in range(len(keys)):
            ka = keys[i]
            ax, ay = pts[ka]
            for j in range(i + 1, len(keys)):
                kb = keys[j]
                bx, by = pts[kb]
                dx = bx - ax
                dy = by - ay
                # Compute anisotropic elliptical clearance so horizontal captions have wide room
                nx = dx / max(1.0, min_dx)
                ny = dy / max(1.0, min_dy)
                dist = (nx * nx + ny * ny) ** 0.5
                if dist < 1.0:
                    moved = True
                    if dist < 1e-4:
                        ux, uy = 0.0, 1.0 if (i + j) % 2 == 0 else -1.0
                    else:
                        ux, uy = nx / dist, ny / dist
                    push = (1.0 - dist) * 0.52
                    px = ux * push * min_dx
                    py = uy * push * min_dy
                    ax -= px * 0.5
                    ay -= py * 0.5
                    bx += px * 0.5
                    by += py * 0.5
                    pts[ka][0], pts[ka][1] = ax, ay
                    pts[kb][0], pts[kb][1] = bx, by

            # Clamp individual node to disc / bounds / seam hemisphere
            x, y = pts[ka]
            if seam_x is not None and sides and ka in sides:
                margin_seam = 44.0
                if sides[ka] < 0:
                    x = min(x, seam_x - margin_seam)
                elif sides[ka] > 0:
                    x = max(x, seam_x + margin_seam)
            if disc_center is not None and disc_max_r is not None:
                dcx, dcy = disc_center
                vx, vy = x - dcx, y - dcy
                vr = (vx * vx + vy * vy) ** 0.5
                if vr > disc_max_r and vr > 1e-4:
                    x = dcx + (vx / vr) * disc_max_r
                    y = dcy + (vy / vr) * disc_max_r
            x = max(bx1, min(bx2, x))
            y = max(by1, min(by2, y))
            pts[ka][0], pts[ka][1] = x, y
        if not moved:
            break


def _assign_label_positions(hits: list[MapNodeHit], bounds: tuple[float, float, float, float]) -> None:
    """Place each node's caption in a non-overlapping slot (bottom preferred, then top/sides)."""
    bx1, by1, bx2, by2 = bounds
    placed_boxes: list[tuple[float, float, float, float]] = []

    # Sort deterministically top-to-bottom so layout never jitters
    ordered = sorted(hits, key=lambda h: (-round(h.screen_y, 1), round(h.screen_x, 1), h.node_id))
    for h in ordered:
        lw = max(36.0, len(h.label) * 6.4)
        lh = 14.0
        h.label_w = lw
        h.label_h = lh
        r = h.radius
        candidates = [
            (h.screen_x, h.screen_y - r - lh - 6.0, "center"),        # below node
            (h.screen_x, h.screen_y + r + 5.0, "center"),             # above node
            (h.screen_x + r + 8.0, h.screen_y - 6.0, "left"),         # right of node
            (h.screen_x - r - 8.0, h.screen_y - 6.0, "right"),        # left of node
            (h.screen_x + r + 5.0, h.screen_y - r - lh - 2.0, "left"),   # bottom-right
            (h.screen_x - r - 5.0, h.screen_y - r - lh - 2.0, "right"),  # bottom-left
            (h.screen_x + r + 5.0, h.screen_y + r + 3.0, "left"),     # top-right
            (h.screen_x - r - 5.0, h.screen_y + r + 3.0, "right"),    # top-left
        ]

        best_choice = candidates[0]
        best_penalty = float("inf")
        for idx, (lx, ly, anchor) in enumerate(candidates):
            h.label_x, h.label_y, h.label_anchor_x = lx, ly, anchor
            box = h.label_bbox()
            penalty = idx * 0.25  # small preference for canonical bottom/top placement when tie-free
            # Penalize out-of-bounds
            if box[0] < bx1 or box[2] > bx2 or box[1] < by1 or box[3] > by2:
                penalty += 500.0
            # Penalize intersecting ANY node circle
            for other in hits:
                if _circle_intersects_rect(other.screen_x, other.screen_y, other.radius, box):
                    penalty += 1000.0
            # Penalize overlapping already-placed captions
            for pbox in placed_boxes:
                if _rects_overlap(box, pbox):
                    penalty += 1000.0
            if penalty < best_penalty:
                best_penalty = penalty
                best_choice = (lx, ly, anchor)
                if penalty < 1.0:
                    break

        h.label_x, h.label_y, h.label_anchor_x = best_choice
        placed_boxes.append(h.label_bbox())


def compute_map_hits(
    state: GameState,
    data: GameData,
    tab: str,
    rect: tuple[float, float, float, float],
) -> tuple[list[MapNodeHit], list[tuple[tuple[float, float], tuple[float, float], bool]]]:
    """Compute screen-space node positions, hit targets, and edges for the active map tab."""
    rx, ry, rw, rh = rect
    pad = 46.0
    hits: list[MapNodeHit] = []
    edges_out: list[tuple[tuple[float, float], tuple[float, float], bool]] = []
    bounds = (rx + 10.0, ry + 10.0, rx + rw - 10.0, ry + rh - 10.0)

    def scale_pt(gx: float, gy: float, max_x: float = 1000.0, max_y: float = 600.0) -> tuple[float, float]:
        sx = rx + pad + (gx / max_x) * (rw - pad * 2)
        sy = ry + rh - pad - (gy / max_y) * (rh - pad * 2)
        return sx, sy

    if tab == "sector":
        adj = system_adjacency(data, state.connection_pattern)
        jump_map = {sid: f"jump:{sid}:{hops}:{cost}" for sid, hops, cost in legal_hyperjumps(state, data)}
        pos: dict[str, list[float]] = {}
        for sid, sinfo in data.systems.items():
            px, py = scale_pt(sinfo.sx, sinfo.sy, 1000.0, 620.0)
            pos[sid] = [px, py]
        _relax_positions(pos, (rx + 42.0, ry + 34.0, rx + rw - 42.0, ry + rh - 28.0), min_dx=104.0, min_dy=64.0)
        for sid, sinfo in data.systems.items():
            px, py = pos[sid]
            hits.append(
                MapNodeHit(
                    node_id=sid,
                    screen_x=px,
                    screen_y=py,
                    radius=21.0,
                    kind="system",
                    label=sinfo.name,
                    action_id=jump_map.get(sid),
                )
            )
        _assign_label_positions(hits, bounds)
        seen_pairs: set[tuple[str, str]] = set()
        for a, nbrs in adj.items():
            for b in nbrs:
                key = (a, b) if a < b else (b, a)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    is_active = a == state.current_system or b == state.current_system
                    edges_out.append(((pos[a][0], pos[a][1]), (pos[b][0], pos[b][1]), is_active))
        return hits, edges_out

    move_map = {dst.id: f"move:{dst.id}" for _e, dst, _h, _m in legal_local_moves(state, data)}

    if tab == "system":
        nodes = data.system_nodes_for(state.current_system)
        pos_n: dict[str, list[float]] = {}
        for n in nodes:
            px, py = scale_pt(n.x, n.y, 920.0, 560.0)
            pos_n[n.id] = [px, py]
        _relax_positions(pos_n, (rx + 64.0, ry + 36.0, rx + rw - 64.0, ry + rh - 28.0), min_dx=130.0, min_dy=72.0)
        for n in nodes:
            px, py = pos_n[n.id]
            hits.append(
                MapNodeHit(
                    node_id=n.id,
                    screen_x=px,
                    screen_y=py,
                    radius=19.0,
                    kind="node",
                    label=_format_node_caption(data, n.id, "node"),
                    action_id=move_map.get(n.id),
                )
            )
        _assign_label_positions(hits, bounds)
        seen_e: set[tuple[str, str]] = set()
        for n in nodes:
            for e in data.adjacency.get(n.id, ()):
                if e.dst in pos_n:
                    k = (e.src, e.dst) if e.src < e.dst else (e.dst, e.src)
                    if k not in seen_e:
                        seen_e.add(k)
                        is_active = state.current_node in k
                        edges_out.append(((pos_n[e.src][0], pos_n[e.src][1]), (pos_n[e.dst][0], pos_n[e.dst][1]), is_active))
        return hits, edges_out

    # Surface tab (current planet or first planet in system)
    cur_node = data.node_meta(state.current_node)
    pidx = cur_node.planet_idx or data.system_meta(state.current_system).planets[0]["idx"]
    is_asteroids = cur_node.terrain == "Asteroids"
    snodes = (
        data.asteroid_nodes_for_system(state.current_system)
        if is_asteroids
        else data.surface_nodes_for_planet(state.current_system, pidx)
    )
    cx = rx + rw * 0.5
    cy = ry + rh * 0.5
    disc_r = min(rw, rh) * 0.40
    pos_s: dict[str, list[float]] = {}
    sides: dict[str, int] = {}

    if snodes:
        # Normalize local bounding box to fill the full planetary disc cleanly (~80% of disc_r)
        xs = [n.x for n in snodes]
        ys = [n.y for n in snodes]
        min_y, max_y = min(ys), max(ys)
        mid_y = (min_y + max_y) * 0.5
        half_y = max(1.0, (max_y - min_y) * 0.5)
        max_dx_seam = max(1.0, max(abs(x - 500.0) for x in xs))
        for n in snodes:
            if is_asteroids:
                nx = ((n.x - 500.0) / max_dx_seam) * (disc_r * 0.78)
                ny = -((n.y - mid_y) / half_y) * (disc_r * 0.72)
                sides[n.id] = 0
            else:
                # Tile data places raw nodes in [368..626]; flip seam-adjacent clustering outward
                # while keeping left tiles (< 500) on left and right tiles (>= 500) on right.
                side = -1 if n.x < 500.0 else 1
                sides[n.id] = side
                nx = ((n.x - 500.0) / max_dx_seam) * (disc_r * 0.78)
                ny = -((n.y - mid_y) / half_y) * (disc_r * 0.74)
            pos_s[n.id] = [cx + nx, cy + ny]

        _relax_positions(
            pos_s,
            (rx + 68.0, ry + 34.0, rx + rw - 68.0, ry + rh - 28.0),
            min_dx=124.0,
            min_dy=64.0,
            seam_x=None if is_asteroids else cx,
            sides=None if is_asteroids else sides,
            disc_center=(cx, cy),
            disc_max_r=disc_r * 0.84,
        )

    for n in snodes:
        px, py = pos_s[n.id]
        hits.append(
            MapNodeHit(
                node_id=n.id,
                screen_x=px,
                screen_y=py,
                radius=19.0,
                kind="node",
                label=_format_node_caption(data, n.id, "node"),
                action_id=move_map.get(n.id),
            )
        )
    _assign_label_positions(hits, bounds)

    seen_s: set[tuple[str, str]] = set()
    for n in snodes:
        for e in data.adjacency.get(n.id, ()):
            if e.dst in pos_s:
                k = (e.src, e.dst) if e.src < e.dst else (e.dst, e.src)
                if k not in seen_s:
                    seen_s.add(k)
                    is_active = state.current_node in k
                    edges_out.append(((pos_s[e.src][0], pos_s[e.src][1]), (pos_s[e.dst][0], pos_s[e.dst][1]), is_active))
    return hits, edges_out


def draw_map(
    state: GameState,
    data: GameData,
    tab: str,
    rect: tuple[float, float, float, float],
    image_resources: ImageResourceCatalog | None = None,
) -> list[MapNodeHit]:
    """Draw the active map tab via Arcade and return hit targets for click handling."""
    import arcade  # noqa: PLC0415

    rx, ry, rw, rh = rect
    resources = image_resources or _default_image_resources()
    background_path = resources.resolve(f"background.{tab}")
    arcade.draw_lbwh_rectangle_filled(rx, ry, rw, rh, theme.BG_PANEL)
    if background_path is not None:
        _draw_image(arcade, background_path, rx + rw / 2, ry + rh / 2, rw, rh)
    arcade.draw_lbwh_rectangle_outline(rx, ry, rw, rh, theme.BORDER_SUBTLE, 2)

    hits, edges = compute_map_hits(state, data, tab, rect)

    # Subtle planetary backdrop disc on Surface tab
    if tab == "surface" and background_path is None:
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
            system_tile = _resolve_image(
                resources,
                f"tile.system.{h.node_id}",
                "tile.system.default",
            )
            if system_tile is None:
                arcade.draw_circle_filled(h.screen_x, h.screen_y, h.radius, fill)
            else:
                _draw_image(arcade, system_tile, h.screen_x, h.screen_y, h.radius * 2, h.radius * 2)
            arcade.draw_circle_outline(h.screen_x, h.screen_y, h.radius, ring, 3 if (is_cur or h.action_id) else 1.5)
            duke_token = resources.resolve("token.duke") if is_cur else None
            if duke_token is not None:
                _draw_image(arcade, duke_token, h.screen_x + h.radius * 0.48, h.screen_y + h.radius * 0.48, 16, 16)
            arcade.draw_text(
                f"W{sinfo.wealth} T{sinfo.tech}",
                h.screen_x,
                h.screen_y - 5,
                theme.BG_VOID if is_cur else theme.TEXT_MUTED,
                9,
                anchor_x="center",
            )
            bx1, by1, bx2, by2 = h.label_bbox()
            arcade.draw_lbwh_rectangle_filled(bx1, by1, bx2 - bx1, by2 - by1, (14, 21, 34, 215))
            arcade.draw_text(
                h.label,
                h.label_x,
                h.label_y + 2,
                theme.TEXT_LIGHT,
                11,
                anchor_x=h.label_anchor_x,
                bold=is_cur,
            )
        else:
            node = data.node_meta(h.node_id)
            is_cur = h.node_id == state.current_node
            is_ship = h.node_id == state.ship_location
            col = theme.ACCESS_COLORS.get(node.access, theme.TEXT_LIGHT)
            node_tile = _resolve_image(
                resources,
                f"tile.node.{h.node_id}",
                "tile.node.default",
            )
            if node_tile is None:
                arcade.draw_circle_filled(h.screen_x, h.screen_y, h.radius, col if is_cur else (28, 42, 64))
            else:
                _draw_image(arcade, node_tile, h.screen_x, h.screen_y, h.radius * 2, h.radius * 2)
            ring = theme.TEXT_BRASS if is_ship else (theme.TEXT_CYAN if h.action_id else col)
            arcade.draw_circle_outline(h.screen_x, h.screen_y, h.radius, ring, 3 if (is_cur or h.action_id) else 1.8)
            bx1, by1, bx2, by2 = h.label_bbox()
            arcade.draw_lbwh_rectangle_filled(bx1, by1, bx2 - bx1, by2 - by1, (14, 21, 34, 215))
            arcade.draw_text(
                h.label,
                h.label_x,
                h.label_y + 2,
                theme.TEXT_LIGHT if (is_cur or h.action_id) else theme.TEXT_MUTED,
                10,
                anchor_x=h.label_anchor_x,
                bold=is_cur,
            )
            duke_token = resources.resolve("token.duke") if is_cur else None
            ship_token = resources.resolve("token.ship") if is_ship else None
            if duke_token is not None:
                duke_x = h.screen_x - 7 if is_ship and ship_token is not None else h.screen_x
                _draw_image(arcade, duke_token, duke_x, h.screen_y, 18, 18)
            if ship_token is not None:
                ship_x = h.screen_x + 7 if is_cur and duke_token is not None else h.screen_x
                _draw_image(arcade, ship_token, ship_x, h.screen_y, 18, 18)
            if is_cur and duke_token is None:
                arcade.draw_text("DUKE", h.screen_x, h.screen_y - 4, theme.BG_VOID, 8, anchor_x="center", bold=True)
            elif is_ship and ship_token is None:
                arcade.draw_text("SHIP", h.screen_x, h.screen_y - 4, theme.TEXT_BRASS, 8, anchor_x="center", bold=True)
    return hits
