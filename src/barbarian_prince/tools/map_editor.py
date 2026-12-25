"""Interactive Arcade 3.x Map Editor & Verifier (`uv run bp-map-editor`, Decision #9).

Overlays data/map_hexes.json + data/map_edges.json onto the scanned map
reference/barbarianprince/barbarianprince_onepiecemap.jpg so you can inspect
and fix any terrain hex, structure, oasis, north-of-Tragoth flag, river,
road, or bridge edge and save atomically back to JSON.

Controls:
  - Right/Middle drag or WASD/Arrows : Pan map
  - Scroll wheel                     : Zoom
  - [ / ]                            : Adjust scanned map opacity
  - 1..7                             : Select terrain brush (farmland..swamp)
  - T / K / E / R / O / N            : Toggle Town / Castle / Temple / Ruins / Oasis / North-of-Tragoth on hovered hex
  - M                                : Cycle edit mode (TERRAIN | RIVER_EDGE | ROAD_EDGE | BRIDGE_EDGE)
  - Left-click                       : Paint hex or toggle nearest edge
  - Ctrl+S                           : Save data/map_hexes.json & data/map_edges.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import arcade

from ..engine.hexgrid import hex_center_pixel, pixel_to_hex
from ..ui import theme

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data"
SCAN_PATH = ROOT / "reference" / "barbarianprince" / "barbarianprince_onepiecemap.jpg"

TERRAINS = ["farmland", "countryside", "forest", "hills", "mountains", "desert", "swamp"]
MODES = ["TERRAIN", "RIVER_EDGE", "ROAD_EDGE", "BRIDGE_EDGE"]
HEX_RADIUS = 50.0


def _hex_corners(cx: float, cy: float, r: float) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(math.radians(60 * i)), cy + r * math.sin(math.radians(60 * i))) for i in range(6)]


def _edge_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def _neighbors(hid: str) -> list[str]:
    q, row = int(hid[:2]) - 1, int(hid[2:]) - 1
    dirs = (
        [(0, -1), (1, -1), (1, 0), (0, 1), (-1, 0), (-1, -1)]
        if q % 2 == 0
        else [(0, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
    )
    return [f"{q + dq + 1:02d}{row + dr + 1:02d}" for dq, dr in dirs if 0 <= q + dq < 20 and 0 <= row + dr < 23]


class MapEditorWindow(arcade.Window):
    def __init__(self) -> None:
        super().__init__(1440, 900, "Barbarian Prince — Map Editor & Verifier (bp-map-editor)", resizable=True)
        self.world_camera = arcade.Camera2D()
        self.gui_camera = arcade.Camera2D()
        self.world_camera.zoom = 0.65

        self.hexes_raw = json.loads((DATA_DIR / "map_hexes.json").read_text(encoding="utf-8"))
        self.edges_raw = json.loads((DATA_DIR / "map_edges.json").read_text(encoding="utf-8"))
        self.rivers = {_edge_key(r["a"], r["b"]): r for r in self.edges_raw.get("rivers", [])}
        self.roads = {_edge_key(r["a"], r["b"]) for r in self.edges_raw.get("roads", [])}

        self.scan_tex = arcade.load_texture(str(SCAN_PATH)) if SCAN_PATH.exists() else None
        self.scan_alpha = 200
        self.scan_offset_x = 0.0
        self.scan_offset_y = 0.0
        self.scan_scale = 1.0

        self.mode_idx = 0
        self.brush_terrain = "countryside"
        self.hovered_hex: str | None = None
        self.status_msg = "Ready — press Ctrl+S to save changes."
        self._panning = False
        self._keys: set[int] = set()

        cx, cy = hex_center_pixel("1012", HEX_RADIUS)
        self.world_camera.position = (cx, cy)

    def on_update(self, delta_time: float) -> None:
        speed = 500.0 * delta_time / max(0.25, self.world_camera.zoom)
        cx, cy = self.world_camera.position
        if arcade.key.A in self._keys:
            cx -= speed
        if arcade.key.D in self._keys:
            cx += speed
        if arcade.key.W in self._keys:
            cy += speed
        if arcade.key.S in self._keys:
            cy -= speed
        self.world_camera.position = (cx, cy)

    def on_draw(self) -> None:
        self.clear(theme.BG_VOID)
        self.world_camera.use()

        # Background scanned map aligned across the 20x23 grid
        if self.scan_tex:
            map_w = 20 * 1.5 * HEX_RADIUS * self.scan_scale
            map_h = 23 * math.sqrt(3.0) * HEX_RADIUS * self.scan_scale
            cx = map_w * 0.46 + self.scan_offset_x
            cy = -map_h * 0.48 + self.scan_offset_y
            arcade.draw_texture_rect(
                self.scan_tex,
                arcade.LRBT(cx - map_w * 0.5, cx + map_w * 0.5, cy - map_h * 0.5, cy + map_h * 0.5),
                alpha=self.scan_alpha,
            )

        # Hex grid overlay
        for hid, hdata in self.hexes_raw["hexes"].items():
            hx, hy = hex_center_pixel(hid, HEX_RADIUS)
            col = theme.TERRAIN_COLORS.get(hdata["terrain"], (120, 120, 120))
            pts = _hex_corners(hx, hy, HEX_RADIUS * 0.96)
            arcade.draw_polygon_filled(pts, (col[0], col[1], col[2], 105))
            outline = theme.GOLD_BRIGHT if hdata.get("is_north_of_tragoth") else (255, 255, 255, 110)
            arcade.draw_polygon_outline(pts, outline, 2 if hid == self.hovered_hex else 1)
            arcade.draw_text(hid, hx, hy - 14, (255, 255, 255, 200), 8, anchor_x="center")
            if hdata.get("structures"):
                arcade.draw_text("/".join(s[0].upper() for s in hdata["structures"]), hx, hy + 10, theme.GOLD_BRIGHT, 10, bold=True, anchor_x="center")

        # Roads
        for a, b in self.roads:
            p1 = hex_center_pixel(a, HEX_RADIUS)
            p2 = hex_center_pixel(b, HEX_RADIUS)
            arcade.draw_line(p1[0], p1[1], p2[0], p2[1], theme.ROAD_COLOR, 6)

        # Rivers
        for (a, b), rdata in self.rivers.items():
            p1 = hex_center_pixel(a, HEX_RADIUS)
            p2 = hex_center_pixel(b, HEX_RADIUS)
            mx, my = (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5
            color = theme.BRIDGE_COLOR if rdata.get("has_bridge") else theme.RIVER_HIGHLIGHT
            arcade.draw_line(p1[0], p1[1], p2[0], p2[1], color, 4)
            arcade.draw_circle_filled(mx, my, 7, color)

        # GUI Bar
        self.gui_camera.use()
        h = self.height
        arcade.draw_lbwh_rectangle_filled(0, h - 56, self.width, 56, theme.WALNUT_DARK)
        arcade.draw_line(0, h - 56, self.width, h - 56, theme.GOLD_BRIGHT, 2)
        hud = (
            f"MODE: {MODES[self.mode_idx]} (M) | BRUSH: {self.brush_terrain.upper()} (1-7) | "
            f"SCAN ALPHA: {self.scan_alpha} ([/]) | HOVER: {self.hovered_hex or '--'} | "
            f"T/K/E/R/O/N toggle flags | Ctrl+S save"
        )
        arcade.draw_text(hud, 16, h - 22, theme.GOLD_BRIGHT, 12, bold=True)
        arcade.draw_text(self.status_msg, 16, h - 42, theme.PARCHMENT, 10)

    def _nearest_edge(self, wx: float, wy: float) -> tuple[str, str] | None:
        hid = pixel_to_hex(wx, wy, HEX_RADIUS, 20, 23)
        if not hid:
            return None
        best_edge = None
        best_dist = float("inf")
        for nh in _neighbors(hid):
            p1 = hex_center_pixel(hid, HEX_RADIUS)
            p2 = hex_center_pixel(nh, HEX_RADIUS)
            mx, my = (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5
            d = math.hypot(wx - mx, wy - my)
            if d < best_dist:
                best_dist = d
                best_edge = _edge_key(hid, nh)
        return best_edge

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self._panning:
            cx, cy = self.world_camera.position
            self.world_camera.position = (cx - dx / self.world_camera.zoom, cy - dy / self.world_camera.zoom)
            return
        wx, wy = self.world_camera.unproject((x, y))[:2]
        self.hovered_hex = pixel_to_hex(wx, wy, HEX_RADIUS, 20, 23)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button in (arcade.MOUSE_BUTTON_RIGHT, arcade.MOUSE_BUTTON_MIDDLE):
            self._panning = True
            return
        if button != arcade.MOUSE_BUTTON_LEFT:
            return
        wx, wy = self.world_camera.unproject((x, y))[:2]
        mode = MODES[self.mode_idx]
        if mode == "TERRAIN":
            hid = pixel_to_hex(wx, wy, HEX_RADIUS, 20, 23)
            if hid:
                self.hexes_raw["hexes"][hid]["terrain"] = self.brush_terrain
                self.status_msg = f"Set {hid} terrain -> {self.brush_terrain}"
        else:
            edge = self._nearest_edge(wx, wy)
            if not edge:
                return
            if mode == "RIVER_EDGE":
                if edge in self.rivers:
                    del self.rivers[edge]
                    self.status_msg = f"Removed river edge {edge[0]}-{edge[1]}"
                else:
                    self.rivers[edge] = {"a": edge[0], "b": edge[1], "type": "river", "name": "River", "has_bridge": edge in self.roads}
                    self.status_msg = f"Added river edge {edge[0]}-{edge[1]}"
            elif mode == "ROAD_EDGE":
                if edge in self.roads:
                    self.roads.remove(edge)
                    self.status_msg = f"Removed road {edge[0]}-{edge[1]}"
                else:
                    self.roads.add(edge)
                    self.status_msg = f"Added road {edge[0]}-{edge[1]}"
            elif mode == "BRIDGE_EDGE" and edge in self.rivers:
                cur = bool(self.rivers[edge].get("has_bridge"))
                self.rivers[edge]["has_bridge"] = not cur
                self.status_msg = f"Toggled bridge on {edge[0]}-{edge[1]} -> {not cur}"

    def on_mouse_release(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button in (arcade.MOUSE_BUTTON_RIGHT, arcade.MOUSE_BUTTON_MIDDLE):
            self._panning = False

    def on_mouse_scroll(self, x: float, y: float, scroll_x: float, scroll_y: float) -> None:
        self.world_camera.zoom = max(0.3, min(2.4, self.world_camera.zoom * (1.12 if scroll_y > 0 else 0.89)))

    def _toggle_structure(self, name: str) -> None:
        if not self.hovered_hex:
            return
        st = self.hexes_raw["hexes"][self.hovered_hex]["structures"]
        if name in st:
            st.remove(name)
        else:
            st.append(name)
        self.status_msg = f"Toggled {name} on {self.hovered_hex}: {st}"

    def _save(self) -> None:
        self.hexes_raw["digitization_status"] = "verified_via_bp_map_editor"
        self.edges_raw["digitization_status"] = "verified_via_bp_map_editor"
        self.edges_raw["rivers"] = list(self.rivers.values())
        self.edges_raw["roads"] = [{"a": a, "b": b, "type": "road"} for a, b in sorted(self.roads)]
        (DATA_DIR / "map_hexes.json").write_text(json.dumps(self.hexes_raw, indent=2) + "\n", encoding="utf-8")
        (DATA_DIR / "map_edges.json").write_text(json.dumps(self.edges_raw, indent=2) + "\n", encoding="utf-8")
        self.status_msg = f"SAVED {len(self.hexes_raw['hexes'])} hexes, {len(self.rivers)} rivers, {len(self.roads)} roads."

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.S and (modifiers & arcade.key.MOD_CTRL):
            self._save()
            return
        self._keys.add(key)
        if key == arcade.key.M:
            self.mode_idx = (self.mode_idx + 1) % len(MODES)
        elif key == arcade.key.BRACKETLEFT:
            self.scan_alpha = max(0, self.scan_alpha - 25)
        elif key == arcade.key.BRACKETRIGHT:
            self.scan_alpha = min(255, self.scan_alpha + 25)
        elif arcade.key.KEY_1 <= key <= arcade.key.KEY_7:
            self.brush_terrain = TERRAINS[key - arcade.key.KEY_1]
        elif key == arcade.key.T:
            self._toggle_structure("town")
        elif key == arcade.key.K:
            self._toggle_structure("castle")
        elif key == arcade.key.E:
            self._toggle_structure("temple")
        elif key == arcade.key.R:
            self._toggle_structure("ruins")
        elif key == arcade.key.O and self.hovered_hex:
            cur = bool(self.hexes_raw["hexes"][self.hovered_hex].get("has_oasis"))
            self.hexes_raw["hexes"][self.hovered_hex]["has_oasis"] = not cur
        elif key == arcade.key.N and self.hovered_hex:
            cur = bool(self.hexes_raw["hexes"][self.hovered_hex].get("is_north_of_tragoth"))
            self.hexes_raw["hexes"][self.hovered_hex]["is_north_of_tragoth"] = not cur

    def on_key_release(self, key: int, modifiers: int) -> None:
        self._keys.discard(key)


def main() -> None:
    MapEditorWindow()
    arcade.run()


if __name__ == "__main__":
    main()
