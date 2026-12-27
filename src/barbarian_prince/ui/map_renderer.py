"""Arcade 3.x flat-top hex map renderer using Camera2D, batched SpriteLists, and exact picking."""

from __future__ import annotations

import math
from pathlib import Path

import arcade

from game_assets import ImageResourceCatalog

from ..engine.hexgrid import HexMap, hex_center_pixel, pixel_to_hex
from ..engine.state import GameState
from . import theme

HEX_RADIUS = 56.0


def _assets_root() -> Path:
    return Path(__file__).resolve().parents[3] / "assets"


def _hex_corners(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [
        (cx + radius * math.cos(math.radians(60 * i)), cy + radius * math.sin(math.radians(60 * i)))
        for i in range(6)
    ]


def _shared_edge_segment(a: str, b: str, radius: float) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Return the two corner endpoints forming the shared border between adjacent hexes a and b."""
    ax, ay = hex_center_pixel(a, radius)
    bx, by = hex_center_pixel(b, radius)
    ac = _hex_corners(ax, ay, radius)
    bc = _hex_corners(bx, by, radius)
    shared: list[tuple[float, float]] = []
    for p in ac:
        for q in bc:
            if math.hypot(p[0] - q[0], p[1] - q[1]) < radius * 0.25:
                shared.append(((p[0] + q[0]) * 0.5, (p[1] + q[1]) * 0.5))
                break
    if len(shared) >= 2:
        return shared[0], shared[1]
    return None


class HexMapRenderer:
    """Pre-batches static terrain & icon sprites; renders dynamic overlays and Prince token."""

    def __init__(
        self,
        hex_map: HexMap,
        radius: float = HEX_RADIUS,
        asset_root: Path | None = None,
    ) -> None:
        self.hex_map = hex_map
        self.radius = radius
        self.asset_root = (asset_root or _assets_root()).resolve()
        self.image_resources = ImageResourceCatalog("barbarian_prince", self.asset_root)
        self.show_hex_ids = True
        self.show_rivers = True
        self.show_roads = True

        self.terrain_sprites = arcade.SpriteList()
        self.icon_sprites = arcade.SpriteList()
        self.prince_sprite: arcade.Sprite | None = None
        self._cache_icon_tex: arcade.Texture | None = None
        self._river_segments: list[tuple[tuple[float, float], tuple[float, float], bool]] = []
        self._road_segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
        self._label_items: list[tuple[float, float, str, str | None]] = []

        self._build_static_layers()

    def _build_static_layers(self) -> None:
        assets = self.asset_root
        texture_cache: dict[Path, arcade.Texture] = {}

        def texture_for(path: Path | None) -> arcade.Texture | None:
            if path is None:
                return None
            if path not in texture_cache:
                texture_cache[path] = arcade.load_texture(str(path))
            return texture_cache[path]

        terrain_paths: dict[str, Path | None] = {}
        for terrain in ("farmland", "countryside", "forest", "hills", "mountains", "desert", "swamp"):
            terrain_paths[terrain] = self.image_resources.resolve(
                f"tile.terrain.{terrain}",
                assets / "tiles" / f"{terrain}.png",
            )

        icon_textures: dict[str, arcade.Texture] = {}
        icon_resource_keys = {
            "town": "icon.site.town",
            "castle": "icon.site.castle",
            "temple": "icon.site.temple",
            "ruins": "icon.site.ruins",
            "oasis": "icon.feature.oasis",
            "prince_token": "token.prince",
            "cache": "icon.feature.cache",
        }
        for icon, resource_key in icon_resource_keys.items():
            texture = texture_for(
                self.image_resources.resolve(
                    resource_key,
                    assets / "icons" / f"{icon}.png",
                )
            )
            if texture is not None:
                icon_textures[icon] = texture

        self._cache_icon_tex = icon_textures.get("cache")
        tile_scale = (self.radius * 2.02) / 128.0

        for hid, info in self.hex_map.hexes.items():
            cx, cy = hex_center_pixel(hid, self.radius)
            tile_path = self.image_resources.resolve(f"tile.hex.{hid}", terrain_paths.get(info.terrain))
            tex = texture_for(tile_path)
            if tex:
                sp = arcade.Sprite(tex, scale=tile_scale)
                sp.center_x = cx
                sp.center_y = cy
                self.terrain_sprites.append(sp)

            icon_name: str | None = None
            if info.is_castle:
                icon_name = "castle"
            elif info.is_temple:
                icon_name = "temple"
            elif info.is_town:
                icon_name = "town"
            elif info.is_ruins:
                icon_name = "ruins"
            elif info.has_oasis:
                icon_name = "oasis"
            if icon_name and icon_name in icon_textures:
                isp = arcade.Sprite(icon_textures[icon_name], scale=1.05)
                isp.center_x = cx
                isp.center_y = cy + 2
                self.icon_sprites.append(isp)

            self._label_items.append((cx, cy, hid, info.name))

        for (a, b), edge in self.hex_map.rivers.items():
            seg = _shared_edge_segment(a, b, self.radius)
            if seg:
                self._river_segments.append((seg[0], seg[1], edge.has_bridge))

        for a, b in self.hex_map.roads:
            p1 = hex_center_pixel(a, self.radius)
            p2 = hex_center_pixel(b, self.radius)
            self._road_segments.append((p1, p2))

        if "prince_token" in icon_textures:
            self.prince_sprite = arcade.Sprite(icon_textures["prince_token"], scale=0.95)

    def world_center_of(self, hex_id: str) -> tuple[float, float]:
        return hex_center_pixel(hex_id, self.radius)

    def pick_hex(self, world_x: float, world_y: float) -> str | None:
        return pixel_to_hex(world_x, world_y, self.radius, self.hex_map.width, self.hex_map.height)

    def draw(
        self,
        state: GameState,
        highlighted_hexes: set[str],
        hovered_hex: str | None,
    ) -> None:
        self.terrain_sprites.draw()

        # Roads beneath icons & tokens
        if self.show_roads:
            for (x1, y1), (x2, y2) in self._road_segments:
                arcade.draw_line(x1, y1, x2, y2, theme.ROAD_BORDER, 9)
                arcade.draw_line(x1, y1, x2, y2, theme.ROAD_COLOR, 5)

        # Rivers along hex borders
        if self.show_rivers:
            for (x1, y1), (x2, y2), has_bridge in self._river_segments:
                arcade.draw_line(x1, y1, x2, y2, theme.RIVER_BLUE, 10)
                arcade.draw_line(x1, y1, x2, y2, theme.RIVER_HIGHLIGHT, 4)
                if has_bridge:
                    mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
                    arcade.draw_lbwh_rectangle_filled(mx - 8, my - 4, 16, 8, theme.BRIDGE_COLOR)

        self.icon_sprites.draw()

        # Hidden caches
        if self._cache_icon_tex and state.caches:
            for hid in state.caches:
                cx, cy = hex_center_pixel(hid, self.radius)
                arcade.draw_texture_rect(
                    self._cache_icon_tex,
                    arcade.LRBT(cx - 10, cx + 10, cy - 28, cy - 8),
                )

        # Discovered hidden sites badge
        for hid, mem in state.hex_memory.items():
            if mem.discovered_ruins or mem.discovered_hidden_town or mem.discovered_halfling_town or mem.discovered_secret_temple:
                cx, cy = hex_center_pixel(hid, self.radius)
                arcade.draw_circle_outline(cx, cy, self.radius * 0.42, theme.GOLD_BRIGHT, 2)

        # Highlighted reachable hexes
        for hid in highlighted_hexes:
            cx, cy = hex_center_pixel(hid, self.radius)
            pts = _hex_corners(cx, cy, self.radius * 0.96)
            arcade.draw_polygon_filled(pts, theme.AMBER_GLOW)
            arcade.draw_polygon_outline(pts, theme.AMBER_BORDER, 3)

        # Hovered hex crisp outline
        if hovered_hex and hovered_hex in self.hex_map.hexes:
            cx, cy = hex_center_pixel(hovered_hex, self.radius)
            pts = _hex_corners(cx, cy, self.radius * 0.98)
            arcade.draw_polygon_outline(pts, theme.GOLD_BRIGHT, 3)

        # Hex IDs & named settlements
        for cx, cy, hid, name in self._label_items:
            if self.show_hex_ids:
                arcade.draw_text(
                    hid,
                    cx,
                    cy - self.radius * 0.62,
                    theme.HEX_TEXT,
                    font_size=9,
                    anchor_x="center",
                    anchor_y="center",
                )
            if name:
                arcade.draw_text(
                    name,
                    cx,
                    cy + self.radius * 0.56,
                    theme.INK_DARK,
                    font_size=9,
                    bold=True,
                    anchor_x="center",
                    anchor_y="center",
                )

        # Prince Cal Arath token
        px, py = hex_center_pixel(state.current_hex, self.radius)
        if self.prince_sprite:
            self.prince_sprite.center_x = px
            self.prince_sprite.center_y = py
            arcade.draw_sprite(self.prince_sprite)
        else:
            arcade.draw_circle_filled(px, py, 16, theme.CRIMSON)
            arcade.draw_circle_outline(px, py, 16, theme.GOLD_BRIGHT, 3)
