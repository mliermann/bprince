"""Generic launcher view for discovering and starting boardengine game packs (Arcade 3.x)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import arcade

from ..autoplay import load_bot_stats
from ..engine import GenericSession
from .layout_model import PackInfo, discover_packs
from .sound import SoundManager


class _Btn:
    def __init__(self, x: float, y: float, w: float, h: float, label: str, action: str, data: Any = None, active: bool = False) -> None:
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label = label
        self.action = action
        self.data = data
        self.active = active

    def contains(self, mx: float, my: float) -> bool:
        return self.x <= mx <= self.x + self.w and self.y <= my <= self.y + self.h


class LauncherView(arcade.View):
    """Generic pack launcher and config screen."""

    def __init__(self, on_launch: Any, initial_pack_path: Path | None = None) -> None:
        super().__init__()
        self.on_launch = on_launch
        self.packs = discover_packs()
        self.selected_pack: PackInfo | None = self.packs[0] if self.packs else None
        if initial_pack_path:
            for p in self.packs:
                if p.path.resolve() == initial_pack_path.resolve():
                    self.selected_pack = p
                    break
        self.seed = 1
        self.autoplay = False
        self.show_license = False
        self.sound = SoundManager(enabled=True)
        self._buttons: list[_Btn] = []

    def on_show_view(self) -> None:
        arcade.set_background_color((24, 18, 13))

    def _layout_buttons(self) -> list[_Btn]:
        w, h = self.window.width, self.window.height
        cx = w * 0.5
        btns: list[_Btn] = []

        if self.show_license:
            btns.append(_Btn(cx - 100, 50, 200, 44, "CLOSE", "close_license"))
            return btns

        # Pack selection buttons on left / center
        y0 = h * 0.74
        for idx, pack in enumerate(self.packs[:6]):
            is_sel = self.selected_pack and self.selected_pack.id == pack.id
            btns.append(_Btn(cx - 320, y0 - idx * 56, 300, 48, pack.title, "select_pack", pack, active=is_sel))

        # Launch controls
        lx = cx + 30
        btns.append(_Btn(lx, h * 0.52, 280, 50, "NEW GAME", "start_game", active=True))
        btns.append(_Btn(lx, h * 0.52 - 60, 280, 44, f"Autoplay Bot: {'ON' if self.autoplay else 'OFF'}", "toggle_autoplay"))
        btns.append(_Btn(lx, h * 0.52 - 120, 280, 40, f"Seed: {self.seed}", "cycle_seed"))
        if self.selected_pack and self.selected_pack.display_required:
            btns.append(_Btn(lx, h * 0.52 - 180, 280, 38, "VIEW LICENSE NOTICE", "open_license"))
        btns.append(_Btn(lx, 50, 280, 38, "QUIT", "quit"))
        return btns

    def on_draw(self) -> None:
        self.clear()
        w, h = self.window.width, self.window.height
        self._buttons = self._layout_buttons()

        # Frame
        arcade.draw_lbwh_rectangle_outline(24, 24, w - 48, h - 48, (158, 126, 62), 2)

        if self.show_license and self.selected_pack:
            arcade.draw_lbwh_rectangle_filled(w * 0.15, 100, w * 0.7, h - 160, (232, 217, 185))
            arcade.draw_text(f"License: {self.selected_pack.title}", w * 0.5, h - 90, (34, 24, 16), 22, bold=True, anchor_x="center")
            arcade.draw_text(
                self.selected_pack.summary,
                w * 0.18,
                h - 140,
                (34, 24, 16),
                13,
                width=int(w * 0.64),
                multiline=True,
                anchor_y="top",
            )
        else:
            arcade.draw_text("BOARD ENGINE", w * 0.5, h - 70, (218, 180, 92), 36, bold=True, anchor_x="center")
            arcade.draw_text("Generic Data & .BDGL Rules Engine (ADR-011)", w * 0.5, h - 115, (232, 217, 185), 14, anchor_x="center")

            # Selected Pack details
            if self.selected_pack:
                px = cx = w * 0.3
                arcade.draw_text(self.selected_pack.title, px - 150, h * 0.22, (218, 180, 92), 16, bold=True)
                arcade.draw_text(self.selected_pack.description, px - 150, h * 0.22 - 24, (232, 217, 185), 11)

                # Bot stats preview if any
                try:
                    dummy_eng = GenericSession(None, Path("/tmp")) # type: ignore
                    _ = dummy_eng
                    # load stats
                    from ..pack import load_pack
                    p_obj = load_pack(self.selected_pack.path)
                    bs = load_bot_stats(p_obj.game_id, p_obj.ruleset_hash)
                    if bs.games_played > 0:
                        b_text = f"Bot Stats ({bs.strategy}): {bs.wins}W / {bs.losses}L ({bs.win_rate:.1f}%) • Avg Turns: {bs.avg_turns:.1f}"
                        arcade.draw_text(b_text, px - 150, h * 0.22 - 56, (158, 126, 62), 10)
                except Exception:
                    pass

        for b in self._buttons:
            bg = (156, 42, 36) if b.active else (56, 40, 28)
            arcade.draw_lbwh_rectangle_filled(b.x, b.y, b.w, b.h, bg)
            arcade.draw_lbwh_rectangle_outline(b.x, b.y, b.w, b.h, (218, 180, 92), 2)
            arcade.draw_text(
                b.label,
                b.x + b.w * 0.5,
                b.y + b.h * 0.5,
                (240, 228, 200),
                12,
                bold=b.active,
                anchor_x="center",
                anchor_y="center",
            )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button != arcade.MOUSE_BUTTON_LEFT:
            return
        for b in self._buttons:
            if not b.contains(x, y):
                continue
            self.sound.play("ui_click")
            if b.action == "select_pack" and b.data:
                self.selected_pack = b.data
            elif b.action == "toggle_autoplay":
                self.autoplay = not self.autoplay
            elif b.action == "cycle_seed":
                self.seed = (self.seed % 10) + 1
            elif b.action == "open_license":
                self.show_license = True
            elif b.action == "close_license":
                self.show_license = False
            elif b.action == "start_game" and self.selected_pack:
                self.on_launch(self.selected_pack.path, self.seed, self.autoplay)
            elif b.action == "quit":
                arcade.exit()
            return
