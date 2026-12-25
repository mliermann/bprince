"""Main gameplay view matching ADR-008 mockup: top status bar, dual Camera2D hex map, docked parchment panel."""

from __future__ import annotations

from pathlib import Path

import arcade

from ...app.session import GameSession
from ...engine.economy import party_load_summary
from .. import theme
from ..map_renderer import HexMapRenderer


class _Btn:
    def __init__(self, x: float, y: float, w: float, h: float, label: str, cmd: tuple[str, str], enabled: bool = True, accent: bool = False) -> None:
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label = label
        self.cmd = cmd
        self.enabled = enabled
        self.accent = accent

    def contains(self, mx: float, my: float) -> bool:
        return self.x <= mx <= self.x + self.w and self.y <= my <= self.y + self.h


class MainGameView(arcade.View):
    """Dual Camera2D Arcade 3.x view: world hex map + crisp screen-space HUD & overlays."""

    def __init__(self, session: GameSession) -> None:
        super().__init__()
        self.session = session
        self.map_renderer = HexMapRenderer(session.engine.data.hex_map)
        self.world_camera = arcade.Camera2D()
        self.gui_camera = arcade.Camera2D()
        self.world_camera.zoom = 0.85

        self.hovered_hex: str | None = None
        self.overlay: str | None = None  # None | "party" | "log" | "rules" | "save" | "license"
        self.status_banner: str | None = None
        self._panning = False
        self._last_mouse = (0.0, 0.0)
        self._keys_held: set[int] = set()
        self._buttons: list[_Btn] = []
        self._license_text = self._load_license()
        self._center_on_prince(snap=True)

    def _load_license(self) -> str:
        p = Path(__file__).resolve().parents[4] / "docs" / "DWARFSTAR_AGREEMENT.txt"
        return p.read_text(encoding="utf-8") if p.exists() else "Dwarfstar Distribution Agreement"

    def _map_viewport_width(self) -> float:
        return self.window.width * (1.0 - theme.PANEL_RATIO)

    def _center_on_prince(self, snap: bool = False) -> None:
        if not self.session.state:
            return
        px, py = self.map_renderer.world_center_of(self.session.state.current_hex)
        # Offset slightly right so Prince centers inside left 62% map viewport
        offset_x = (self.window.width * theme.PANEL_RATIO * 0.5) / max(0.25, self.world_camera.zoom)
        target = (px + offset_x, py)
        self.world_camera.position = target if snap else arcade.math.lerp_2d(self.world_camera.position, target, 0.14)

    def on_show_view(self) -> None:
        arcade.set_background_color(theme.BG_VOID)

    def on_update(self, delta_time: float) -> None:
        speed = 540.0 * delta_time / max(0.3, self.world_camera.zoom)
        dx = dy = 0.0
        if arcade.key.A in self._keys_held or arcade.key.LEFT in self._keys_held:
            dx -= speed
        if arcade.key.D in self._keys_held or arcade.key.RIGHT in self._keys_held:
            dx += speed
        if arcade.key.W in self._keys_held or arcade.key.UP in self._keys_held:
            dy += speed
        if arcade.key.S in self._keys_held or arcade.key.DOWN in self._keys_held:
            dy -= speed
        if dx or dy:
            cx, cy = self.world_camera.position
            self.world_camera.position = (cx + dx, cy + dy)

    def _build_buttons(self) -> list[_Btn]:
        state = self.session.state
        if not state:
            return []
        w, h = self.window.width, self.window.height
        btns: list[_Btn] = []

        # Top bar quick buttons
        tb_y = h - theme.TOP_BAR_H + 8
        rx = w - 12
        for lbl, key in [("Menu", "title"), ("Save", "ov:save"), ("Rules", "ov:rules"), ("Log", "ov:log"), ("Party", "ov:party")]:
            bw = 64
            rx -= bw + 6
            btns.append(_Btn(rx, tb_y, bw, 36, lbl, ("nav", key), accent=(self.overlay == key.replace("ov:", ""))))
        if self.session.can_undo():
            rx -= 68
            btns.append(_Btn(rx, tb_y, 62, 36, "Undo", ("nav", "undo")))

        # Map corner utility buttons
        btns.append(_Btn(14, 14, 108, 30, "Center Prince", ("map", "center")))
        btns.append(_Btn(128, 14, 72, 30, "IDs", ("map", "toggle_ids"), accent=self.map_renderer.show_hex_ids))
        btns.append(_Btn(206, 14, 72, 30, "Rivers", ("map", "toggle_rivers"), accent=self.map_renderer.show_rivers))
        btns.append(_Btn(284, 14, 72, 30, "Roads", ("map", "toggle_roads"), accent=self.map_renderer.show_roads))

        if self.overlay:
            btns.append(_Btn(w * 0.5 - 80, 62, 160, 40, "CLOSE (Esc)", ("nav", "close_ov")))
            if self.overlay == "save":
                for slot in (1, 2, 3):
                    btns.append(_Btn(w * 0.5 - 170, h * 0.62 - (slot - 1) * 58, 340, 44, f"Save Manual Slot {slot}", ("save_slot", str(slot))))
                btns.append(_Btn(w * 0.5 - 170, h * 0.62 - 3 * 58, 340, 44, "View Dwarfstar Agreement", ("nav", "ov:license")))
            return btns

        # Right panel options for active prompt
        prompt = state.pending_prompt
        if prompt:
            panel_x = self._map_viewport_width()
            panel_w = w - panel_x
            bx = panel_x + 22
            bw = panel_w - 44
            by = h - theme.TOP_BAR_H - 350
            for idx, opt in enumerate(prompt.options[:7]):
                btns.append(_Btn(bx, by - idx * 38, bw, 32, f"{idx+1}. {opt.label}", (prompt.kind, opt.id), enabled=opt.enabled, accent=(idx == 0 and prompt.kind == "combat")))
            if prompt.kind == "end_game":
                btns.append(_Btn(bx, h * 0.42, bw, 46, "Return to Title", ("nav", "title"), accent=True))

        return btns

    def on_draw(self) -> None:
        self.clear()
        state = self.session.state
        if not state:
            return
        w, h = self.window.width, self.window.height
        panel_x = self._map_viewport_width()
        panel_w = w - panel_x

        # 1. WORLD LAYER (Hex Map under world_camera)
        self.world_camera.use()
        highlighted = set(state.pending_prompt.allowed_hexes) if (state.pending_prompt and state.pending_prompt.kind == "hex_select") else set()
        self.map_renderer.draw(state, highlighted, self.hovered_hex)

        # 2. GUI LAYER (fixed screen coordinates)
        self.gui_camera.use()
        self._buttons = self._build_buttons()

        # Right docked walnut panel
        arcade.draw_lbwh_rectangle_filled(panel_x, 0, panel_w, h - theme.TOP_BAR_H, theme.WALNUT_DARK)
        arcade.draw_line(panel_x, 0, panel_x, h - theme.TOP_BAR_H, theme.GOLD_BRIGHT, 3)

        # Upper parchment event/action card
        card_x, card_w = panel_x + 14, panel_w - 28
        card_top = h - theme.TOP_BAR_H - 14
        card_h = max(360, (h - theme.TOP_BAR_H) * 0.64)
        card_y = card_top - card_h
        arcade.draw_lbwh_rectangle_filled(card_x, card_y, card_w, card_h, theme.PARCHMENT)
        arcade.draw_lbwh_rectangle_outline(card_x, card_y, card_w, card_h, theme.GOLD_MUTED, 2)

        prompt = state.pending_prompt
        if prompt:
            arcade.draw_text(prompt.title, card_x + 14, card_top - 26, theme.INK_DARK, 15, bold=True, width=int(card_w - 28))
            arcade.draw_line(card_x + 14, card_top - 36, card_x + card_w - 14, card_top - 36, theme.GOLD_MUTED, 1)
            arcade.draw_text(
                prompt.text,
                card_x + 14,
                card_top - 48,
                theme.INK_DARK,
                11,
                width=int(card_w - 28),
                multiline=True,
                anchor_y="top",
            )

        # Latest dice roll widget
        if state.last_rolls:
            last = state.last_rolls[-1]
            dy = card_y + card_h - 148
            arcade.draw_lbwh_rectangle_filled(card_x + 12, dy, card_w - 24, 42, theme.PARCHMENT_DARK)
            arcade.draw_lbwh_rectangle_outline(card_x + 12, dy, card_w - 24, 42, theme.WALNUT_LIGHT, 1)
            dice_str = "  ".join(f"[{d}]" for d in last.dice)
            mod_str = f" {last.modifier:+d}" if last.modifier else ""
            arcade.draw_text(f"Dice: {dice_str}{mod_str}  =  {last.total}   ({last.reason})", card_x + 22, dy + 21, theme.INK_DARK, 11, bold=True, anchor_y="center")

        # Lower right split: Party Roster | Event Log
        low_h = card_y - 20
        if low_h > 90:
            half_w = (panel_w - 36) * 0.5
            # Party box
            arcade.draw_lbwh_rectangle_filled(card_x, 12, half_w, low_h, theme.PARCHMENT_CARD)
            arcade.draw_lbwh_rectangle_outline(card_x, 12, half_w, low_h, theme.GOLD_MUTED, 1)
            arcade.draw_text(f"PARTY ({len(state.party)})", card_x + 10, low_h - 8, theme.INK_DARK, 11, bold=True)
            for idx, ch in enumerate(state.party[:6]):
                yy = low_h - 28 - idx * 24
                if yy < 22:
                    break
                tag = " (G)" if ch.is_guide else (" (L)" if ch.is_true_love else "")
                arcade.draw_text(
                    f"{ch.name}{tag}  CS {ch.effective_cs}  E {ch.current_endurance}/{ch.effective_endurance}",
                    card_x + 10,
                    yy,
                    theme.CRIMSON if ch.is_seriously_wounded(state.errata.serious_wound_ceil) else theme.INK_DARK,
                    10,
                )
            # Log box
            lx = card_x + half_w + 8
            arcade.draw_lbwh_rectangle_filled(lx, 12, half_w, low_h, theme.PARCHMENT_CARD)
            arcade.draw_lbwh_rectangle_outline(lx, 12, half_w, low_h, theme.GOLD_MUTED, 1)
            arcade.draw_text("CHRONICLE LOG", lx + 10, low_h - 8, theme.INK_DARK, 11, bold=True)
            for idx, entry in enumerate(reversed(state.log[-10:])):
                yy = low_h - 28 - idx * 20
                if yy < 20:
                    break
                msg = f"D{entry.day}: {entry.message}"
                if len(msg) > 40:
                    msg = msg[:37] + "..."
                arcade.draw_text(msg, lx + 8, yy, theme.INK_MUTED, 9)

        # Hover Hex Tooltip (bottom left above toolbar)
        if self.hovered_hex and not self.overlay:
            info = self.session.engine.data.hex_map.get(self.hovered_hex)
            row = self.session.engine.data.travel_tables["r207"][info.terrain]
            tx, ty, tw, th = 14, 54, 342, 62
            arcade.draw_lbwh_rectangle_filled(tx, ty, tw, th, theme.WALNUT_DARK)
            arcade.draw_lbwh_rectangle_outline(tx, ty, tw, th, theme.GOLD_BRIGHT, 2)
            title = f"{info.id} — {info.name + ' • ' if info.name else ''}{info.terrain.title()}"
            arcade.draw_text(title, tx + 12, ty + 39, theme.GOLD_BRIGHT, 11, bold=True)
            sub = f"Lost: {row['lost']}+ | Event: {row['event']}+ | Hunt: {'Y' if row['hunt'] else 'N'} | Fodder: {'Y' if row['fodder'] else 'N'}"
            arcade.draw_text(sub, tx + 12, ty + 16, theme.PARCHMENT, 10)

        # Top Status Bar
        arcade.draw_lbwh_rectangle_filled(0, h - theme.TOP_BAR_H, w, theme.TOP_BAR_H, theme.WALNUT_DARK)
        arcade.draw_line(0, h - theme.TOP_BAR_H, w, h - theme.TOP_BAR_H, theme.GOLD_BRIGHT, 2)
        p = state.prince
        used_load, max_load = party_load_summary(state)
        hud_text = (
            f"DAY {state.day}/{state.max_days} | WK {state.week}/10   •   "
            f"GOLD: {state.gold:g}/500   •   FOOD: {state.food} (LOAD {used_load}/{max_load})   •   "
            f"{p.name.upper()}  CS {p.effective_cs}  END {p.current_endurance}/{p.effective_endurance}  W&W {state.effective_wit()}"
        )
        arcade.draw_text(hud_text, 16, h - theme.TOP_BAR_H * 0.5, theme.PARCHMENT_CARD, 12, bold=True, anchor_y="center")

        # Modal Overlay
        if self.overlay:
            self._draw_overlay(w, h)

        # Buttons (always drawn last so crisp)
        for b in self._buttons:
            if not b.enabled:
                bg = theme.WALNUT_DARK
                fg = theme.INK_MUTED
            elif b.accent:
                bg = theme.CRIMSON
                fg = theme.PARCHMENT_CARD
            else:
                bg = theme.WALNUT_MID
                fg = theme.PARCHMENT_CARD
            arcade.draw_lbwh_rectangle_filled(b.x, b.y, b.w, b.h, bg)
            arcade.draw_lbwh_rectangle_outline(b.x, b.y, b.w, b.h, theme.GOLD_BRIGHT if b.enabled else theme.WALNUT_LIGHT, 1)
            arcade.draw_text(b.label, b.x + b.w * 0.5, b.y + b.h * 0.5, fg, 11, bold=b.accent, anchor_x="center", anchor_y="center")

        if self.status_banner:
            arcade.draw_lbwh_rectangle_filled(panel_x * 0.5 - 150, h - theme.TOP_BAR_H - 42, 300, 30, theme.EMERALD)
            arcade.draw_text(self.status_banner, panel_x * 0.5, h - theme.TOP_BAR_H - 27, theme.PARCHMENT_CARD, 11, anchor_x="center", anchor_y="center")

    def _draw_overlay(self, w: float, h: float) -> None:
        state = self.session.state
        assert state is not None
        mx, my, mw, mh = w * 0.14, 110, w * 0.72, h - 190
        arcade.draw_lbwh_rectangle_filled(mx, my, mw, mh, theme.PARCHMENT)
        arcade.draw_lbwh_rectangle_outline(mx, my, mw, mh, theme.GOLD_BRIGHT, 3)

        if self.overlay == "party":
            arcade.draw_text("Party Roster, Mounts & Items", w * 0.5, my + mh - 32, theme.INK_DARK, 20, bold=True, anchor_x="center")
            lines = [f"Mounts ({len(state.mounts)}): " + (", ".join(f"{m.kind}{'(W)' if m.winged else ''}" for m in state.mounts) or "None")]
            lines.append(f"Caches ({len(state.caches)}): " + (", ".join(f"{k}:{int(v.gold)}gp" for k, v in state.caches.items()) or "None"))
            lines.append(f"Known Secrets: {', '.join(state.known_secrets) or 'None'}")
            lines.append("")
            for ch in state.party:
                items = ", ".join(it.name for it in ch.items) or "No items"
                lines.append(f"• {ch.name}: CS {ch.effective_cs} | END {ch.current_endurance}/{ch.effective_endurance} (P:{ch.poison_wounds}) | Wage {ch.daily_wage:g}gp | {items}")
            arcade.draw_text("\n".join(lines), mx + 28, my + mh - 70, theme.INK_DARK, 12, width=int(mw - 56), multiline=True, anchor_y="top")
        elif self.overlay == "log":
            arcade.draw_text("Campaign Chronicle", w * 0.5, my + mh - 32, theme.INK_DARK, 20, bold=True, anchor_x="center")
            text = "\n".join(f"[Day {e.day}] {e.message}" for e in reversed(state.log[-28:]))
            arcade.draw_text(text, mx + 24, my + mh - 68, theme.INK_DARK, 10, width=int(mw - 48), multiline=True, anchor_y="top")
        elif self.overlay == "rules":
            arcade.draw_text("Quick-Reference Tables (r206, r207, r220c)", w * 0.5, my + mh - 32, theme.INK_DARK, 20, bold=True, anchor_x="center")
            ref = (
                "r206 TRANSPORT LOADS: Food=1 | Gold=ceil(g/100) | Carried Person=20 | Foot Cap=10 | Mount Cap=30 (rider=20)\n\n"
                "r207 TRAVEL TABLE (Lost / Event):\n"
                "  Farmland: 10+ / 8+ (Hunt Y, Fodder Y)   Countryside: 9+ / 9+ (Y, Y)\n"
                "  Forest:    8+ / 9+ (Y, Y)                Hills:       8+ / 10+ (Y, Y)\n"
                "  Mountains: 7+ / 9+ (N, N)                Swamp:       5+ / 10+ (Y, N)\n"
                "  Desert:    6+ / 10+ (N, N; 2x water)     Cross River: 8+ / 10+\n"
                "  On Road:   never / 9+                    Airborne:   12+ / 10+ (3 hexes)\n\n"
                "r220c COMBAT TABLE (2d6 + CS_diff + mods; clamped >20=6, <-1=0):\n"
                "  -1, 3, 5, 8, 11 -> 1 wound   |   10, 12, 13, 17 -> 2 wounds\n"
                "  14              -> 3 wounds  |   16, 18, 19     -> 5 wounds   |   20+ -> 6 wounds\n"
                "  Mods: +2 Target seriously wounded | -1 Striker wounded | -1 Striker seriously wounded"
            )
            arcade.draw_text(ref, mx + 28, my + mh - 70, theme.INK_DARK, 12, width=int(mw - 56), multiline=True, anchor_y="top")
        elif self.overlay == "save":
            arcade.draw_text("Save Game & License", w * 0.5, my + mh - 32, theme.INK_DARK, 20, bold=True, anchor_x="center")
        elif self.overlay == "license":
            arcade.draw_text("Dwarfstar Distribution Agreement", w * 0.5, my + mh - 32, theme.INK_DARK, 18, bold=True, anchor_x="center")
            arcade.draw_text(self._license_text, mx + 24, my + mh - 66, theme.INK_DARK, 11, width=int(mw - 48), multiline=True, anchor_y="top")

    def _dispatch_command(self, kind: str, ident: str) -> None:
        self.status_banner = None
        if kind == "nav":
            if ident == "title":
                from .title_view import TitleView
                self.window.show_view(TitleView(self.session))
            elif ident == "undo":
                self.session.undo()
            elif ident == "close_ov":
                self.overlay = None
            elif ident.startswith("ov:"):
                target = ident.split(":", 1)[1]
                self.overlay = None if self.overlay == target else target
            return
        if kind == "map":
            if ident == "center":
                self._center_on_prince(snap=True)
            elif ident == "toggle_ids":
                self.map_renderer.show_hex_ids = not self.map_renderer.show_hex_ids
            elif ident == "toggle_rivers":
                self.map_renderer.show_rivers = not self.map_renderer.show_rivers
            elif ident == "toggle_roads":
                self.map_renderer.show_roads = not self.map_renderer.show_roads
            return
        if kind == "save_slot":
            path = self.session.save_manual(int(ident))
            self.status_banner = f"Saved to {path.name}" if path else "Save failed"
            self.overlay = None
            return

        if kind == "action":
            self.session.submit({"type": "action", "action_id": ident})
        elif kind == "hex_select":
            if ident == "stop":
                self.session.submit({"type": "stop_travel"})
            else:
                self.session.submit({"type": "move_hex", "hex_id": ident})
                self._center_on_prince(snap=True)
        elif kind == "choice":
            self.session.submit({"type": "event_choice", "choice_id": ident})
        elif kind == "combat":
            self.session.submit({"type": "combat", "choice_id": ident})
        elif kind == "upkeep":
            self.session.submit({"type": "upkeep", "choice_id": ident})

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self._panning:
            cx, cy = self.world_camera.position
            self.world_camera.position = (cx - dx / self.world_camera.zoom, cy - dy / self.world_camera.zoom)
            return
        if x < self._map_viewport_width() and y < self.window.height - theme.TOP_BAR_H and not self.overlay:
            wx, wy = self.world_camera.unproject((x, y))[:2]
            self.hovered_hex = self.map_renderer.pick_hex(wx, wy)
        else:
            self.hovered_hex = None

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button in (arcade.MOUSE_BUTTON_RIGHT, arcade.MOUSE_BUTTON_MIDDLE):
            self._panning = True
            self._last_mouse = (x, y)
            return
        if button != arcade.MOUSE_BUTTON_LEFT:
            return
        for b in self._buttons:
            if b.enabled and b.contains(x, y):
                self._dispatch_command(b.cmd[0], b.cmd[1])
                return

        # Direct hex click during travel selection
        state = self.session.state
        if (
            not self.overlay
            and state
            and state.pending_prompt
            and state.pending_prompt.kind == "hex_select"
            and x < self._map_viewport_width()
            and y < self.window.height - theme.TOP_BAR_H
        ):
            wx, wy = self.world_camera.unproject((x, y))[:2]
            hid = self.map_renderer.pick_hex(wx, wy)
            if hid and hid in state.pending_prompt.allowed_hexes:
                self._dispatch_command("hex_select", hid)

    def on_mouse_release(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button in (arcade.MOUSE_BUTTON_RIGHT, arcade.MOUSE_BUTTON_MIDDLE):
            self._panning = False

    def on_mouse_scroll(self, x: float, y: float, scroll_x: float, scroll_y: float) -> None:
        if x < self._map_viewport_width():
            factor = 1.12 if scroll_y > 0 else 0.89
            self.world_camera.zoom = max(0.45, min(2.2, self.world_camera.zoom * factor))

    def on_key_press(self, key: int, modifiers: int) -> None:
        self._keys_held.add(key)
        if key == arcade.key.ESCAPE:
            self.overlay = None
        elif key == arcade.key.C:
            self._center_on_prince(snap=True)
        elif key == arcade.key.P:
            self.overlay = None if self.overlay == "party" else "party"
        elif key == arcade.key.L:
            self.overlay = None if self.overlay == "log" else "log"
        elif key == arcade.key.SLASH and (modifiers & arcade.key.MOD_SHIFT):
            self.overlay = None if self.overlay == "rules" else "rules"
        elif key == arcade.key.U and self.session.can_undo():
            self.session.undo()
        elif key == arcade.key.S and (modifiers & arcade.key.MOD_CTRL):
            self._dispatch_command("save_slot", "1")
        elif arcade.key.KEY_1 <= key <= arcade.key.KEY_7 and not self.overlay:
            idx = key - arcade.key.KEY_1
            state = self.session.state
            if state and state.pending_prompt and idx < len(state.pending_prompt.options):
                opt = state.pending_prompt.options[idx]
                if opt.enabled:
                    self._dispatch_command(state.pending_prompt.kind, opt.id)

    def on_key_release(self, key: int, modifiers: int) -> None:
        self._keys_held.discard(key)
