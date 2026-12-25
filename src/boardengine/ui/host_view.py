"""Generic host gameplay view for boardengine (Arcade 3.x)."""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any

import arcade

from ..autoplay import choose_next_command
from ..engine import GenericSession
from .adapters import create_board_adapter, BoardViewport
from .layout_model import format_hud_tracks, extract_recent_outcomes
from .sound import SoundManager


def _wrap_lines(text: str, max_chars: int) -> list[str]:
    if max_chars <= 8:
        max_chars = 8
    out: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            out.append("")
            continue
        out.extend(textwrap.wrap(line, width=max_chars, break_long_words=True, break_on_hyphens=False))
    return out


class _Btn:
    def __init__(self, x: float, y: float, w: float, h: float, label: str, cmd: tuple[str, str], enabled: bool = True, accent: bool = False) -> None:
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label = label
        self.cmd = cmd
        self.enabled = enabled
        self.accent = accent

    def contains(self, mx: float, my: float) -> bool:
        return self.x <= mx <= self.x + self.w and self.y <= my <= self.y + self.h


class GenericHostView(arcade.View):
    """Generic gameplay host view supporting any validated CompiledPack."""

    def __init__(self, session: GenericSession, autoplay: bool = False) -> None:
        super().__init__()
        self.session = session
        self.board_adapter = create_board_adapter(session.engine.pack)
        self.sound = SoundManager(enabled=True)
        self.world_camera = arcade.Camera2D()
        self.gui_camera = arcade.Camera2D()

        self.autoplay = autoplay
        self._autoplay_timer = 0.0
        self.overlay: str | None = None  # None | "log" | "rules" | "party" | "save" | "license"
        self.status_banner: str | None = None
        self.panel_scroll = 0
        self.log_scroll = 0
        self._panning = False
        self._buttons: list[_Btn] = []
        self._log_box_rect: tuple[float, float, float, float] | None = None

    def on_show_view(self) -> None:
        arcade.set_background_color((24, 18, 13))

    def on_update(self, delta_time: float) -> None:
        if self.autoplay and not self.overlay and self.session.state and self.session.state.outcome is None:
            self._autoplay_timer += delta_time
            if self._autoplay_timer >= 0.4:
                self._autoplay_timer = 0.0
                snap = self.session.engine.snapshot(self.session.state) if hasattr(self.session.engine, "snapshot") else ViewSnapshot.from_world(self.session.state)
                cmd = choose_next_command(self.session.engine.pack, snap, strategy="heuristic")
                if cmd is None:
                    self.autoplay = False
                else:
                    try:
                        self.session.apply(cmd)
                        self.sound.play("ui_click")
                        if self.session.state.outcome is not None:
                            self.autoplay = False
                    except Exception:
                        self.autoplay = False

    def _map_width(self) -> float:
        return self.window.width * 0.62

    def _build_buttons(self) -> list[_Btn]:
        state = self.session.state
        if not state:
            return []
        w, h = self.window.width, self.window.height
        btns: list[_Btn] = []

        # Top bar quick buttons
        tb_y = h - 44
        rx = w - 12
        nav_items = [
            ("Menu", "title"),
            ("Save", "ov:save"),
            ("Rules", "ov:rules"),
            ("Log", "ov:log"),
            ("Party", "ov:party"),
            ("SFX" if self.sound.enabled else "Muted", "toggle_sfx"),
            ("Pause" if self.autoplay else "Auto", "toggle_autoplay"),
        ]
        for lbl, key in nav_items:
            bw = 54
            rx -= bw + 4
            is_accent = (self.overlay == key.replace("ov:", "")) or (key == "toggle_autoplay" and self.autoplay)
            btns.append(_Btn(rx, tb_y, bw, 34, lbl, ("nav", key), accent=is_accent))
        if self.session.can_undo():
            rx -= 56
            btns.append(_Btn(rx, tb_y, 52, 34, "Undo", ("nav", "undo")))

        if self.overlay:
            btns.append(_Btn(w * 0.5 - 80, 52, 160, 40, "CLOSE (Esc)", ("nav", "close_ov")))
            return btns

        # Prompt / Choice options
        prompt = state.pending_prompt
        if prompt:
            panel_x = self._map_width()
            panel_w = w - panel_x
            card_x = panel_x + 12
            card_w = panel_w - 24
            card_y = 100
            visible_opts = prompt.options[:6]
            if prompt.kind == "end_game":
                btns.append(_Btn(card_x + 12, card_y + 16, card_w - 24, 42, "Return to Title", ("nav", "title"), accent=True))
            else:
                for idx, opt in enumerate(visible_opts):
                    by = card_y + 12 + (len(visible_opts) - 1 - idx) * 36
                    btns.append(_Btn(card_x + 12, by, card_w - 24, 32, f"{idx + 1}. {opt.label}", (prompt.kind, opt.id), enabled=opt.enabled))
        return btns

    def on_draw(self) -> None:
        self.clear()
        state = self.session.state
        if not state:
            return
        w, h = self.window.width, self.window.height
        panel_x = self._map_width()
        panel_w = w - panel_x

        # 1. World Viewport (Left)
        self.world_camera.use()
        # Draw topological nodes / hexes
        for nid, nd in self.board_adapter.topology.nodes.items():
            nx, ny = self.board_adapter.node_pixel(nid) if hasattr(self.board_adapter, "node_pixel") else self.board_adapter.center_pixel(nid)
            arcade.draw_circle_filled(nx, ny, 22, (56, 40, 28))
            arcade.draw_circle_outline(nx, ny, 22, (218, 180, 92), 2)
            arcade.draw_text(nid, nx, ny, (240, 228, 200), 9, anchor_x="center", anchor_y="center")

        # 2. GUI Layer (Right panel & Top HUD)
        self.gui_camera.use()
        self._buttons = self._build_buttons()

        # Top HUD Track strip
        arcade.draw_lbwh_rectangle_filled(0, h - 52, w, 52, (38, 27, 19))
        arcade.draw_line(0, h - 52, w, h - 52, (218, 180, 92), 2)
        tracks = format_hud_tracks(self.session.engine.pack, ViewSnapshot.from_world(state))
        tx = 24
        for label, val in tracks:
            arcade.draw_text(f"{label}: {val}", tx, h - 32, (240, 228, 200), 11, bold=True)
            tx += max(140, len(label + val) * 8 + 30)

        # Right docked panel background
        arcade.draw_lbwh_rectangle_filled(panel_x, 0, panel_w, h - 52, (38, 27, 19))
        arcade.draw_line(panel_x, 0, panel_x, h - 52, (218, 180, 92), 2)

        # Upper prompt / narrative card
        card_x = panel_x + 12
        card_w = panel_w - 24
        card_y = 100
        card_h = h - 170
        arcade.draw_lbwh_rectangle_filled(card_x, card_y, card_w, card_h, (232, 217, 185))
        arcade.draw_lbwh_rectangle_outline(card_x, card_y, card_w, card_h, (158, 126, 62), 2)

        prompt = state.pending_prompt
        if prompt:
            arcade.draw_text(prompt.title, card_x + 16, card_y + card_h - 32, (34, 24, 16), 14, bold=True)
            # Text body & recent outcomes
            cy = card_y + card_h - 60
            for ln in _wrap_lines(prompt.text, int(card_w / 7.5)):
                arcade.draw_text(ln, card_x + 16, cy, (34, 24, 16), 11)
                cy -= 18

            cy -= 10
            arcade.draw_text("WHAT JUST HAPPENED:", card_x + 16, cy, (38, 27, 19), 10, bold=True)
            cy -= 16
            for ev in extract_recent_outcomes(ViewSnapshot.from_world(state))[-5:]:
                arcade.draw_text(f"• {ev.message}", card_x + 16, cy, (88, 68, 48), 10)
                cy -= 15

        # Render buttons
        for b in self._buttons:
            bg = (156, 42, 36) if b.accent else (82, 59, 41)
            arcade.draw_lbwh_rectangle_filled(b.x, b.y, b.w, b.h, bg)
            arcade.draw_lbwh_rectangle_outline(b.x, b.y, b.w, b.h, (218, 180, 92), 2)
            arcade.draw_text(
                b.label,
                b.x + b.w * 0.5,
                b.y + b.h * 0.5,
                (240, 228, 200),
                11,
                anchor_x="center",
                anchor_y="center",
            )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button != arcade.MOUSE_BUTTON_LEFT:
            return
        for b in self._buttons:
            if b.enabled and b.contains(x, y):
                self._dispatch_command(b.cmd[0], b.cmd[1])
                return

    def _dispatch_command(self, kind: str, ident: str) -> None:
        if kind == "nav":
            if ident == "title":
                from .launcher_view import LauncherView
                from .app import launch_ui
                self.window.show_view(LauncherView(launch_ui))
            elif ident == "toggle_sfx":
                self.sound.enabled = not self.sound.enabled
            elif ident == "toggle_autoplay":
                self.autoplay = not self.autoplay
            elif ident == "undo":
                self.session.undo()
            elif ident.startswith("ov:"):
                target = ident.split(":", 1)[1]
                self.overlay = None if self.overlay == target else target
            elif ident == "close_ov":
                self.overlay = None
            return

        cmd: dict[str, Any] = {}
        if kind == "choice":
            cmd = {"type": "choice", "choice_id": ident}
        elif kind == "node_select":
            cmd = {"type": "node_select", "node_id": ident}
        elif kind == "entity_select":
            cmd = {"type": "entity_select", "entity_id": ident}
        elif kind == "amount":
            cmd = {"type": "amount", "amount": int(ident)}

        if cmd:
            try:
                self.session.apply(cmd)
                self.sound.play("ui_click")
            except Exception:
                pass
