"""Title screen with New Game options (Seed, Carryover W&W, Errata, Ironman, Undo), Load, and Dwarfstar License."""

from __future__ import annotations

import time
from pathlib import Path

import arcade

from ...app.autoplay import STRATEGY_OPTIMIZED
from ...app.session import GameSession
from ...engine.errata import DifficultyConfig, ErrataConfig
from .. import theme
from ..audio import SoundManager


class _RectBtn:
    def __init__(self, x: float, y: float, w: float, h: float, label: str, action: str, active: bool = False) -> None:
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label = label
        self.action = action
        self.active = active

    def contains(self, mx: float, my: float) -> bool:
        return self.x <= mx <= self.x + self.w and self.y <= my <= self.y + self.h


class TitleView(arcade.View):
    """Dark walnut & antique brass title screen adhering to Dwarfstar Agreement display terms."""

    def __init__(self, session: GameSession) -> None:
        super().__init__()
        self.session = session
        self.errata_mode = "community_corrected"
        self.use_carryover_wit = True
        self.ironman = False
        self.allow_undo = True
        self.show_license = False
        self.show_load = False
        self.sound = SoundManager(enabled=session.profile.sfx_enabled)
        self._buttons: list[_RectBtn] = []
        self._license_text = self._load_license_text()

    def _load_license_text(self) -> str:
        p = Path(__file__).resolve().parents[4] / "docs" / "DWARFSTAR_AGREEMENT.txt"
        return p.read_text(encoding="utf-8") if p.exists() else "Dwarfstar Distribution Agreement (April 21, 2003)."

    def on_show_view(self) -> None:
        arcade.set_background_color(theme.BG_VOID)

    def _layout_buttons(self) -> list[_RectBtn]:
        w, h = self.window.width, self.window.height
        cx = w * 0.5
        btns: list[_RectBtn] = []
        if self.show_license or self.show_load:
            btns.append(_RectBtn(cx - 100, 60, 200, 44, "CLOSE", "close_modal"))
            if self.show_load:
                slots = self.session.saves.list_slots()
                for idx, slot in enumerate(slots[:5]):
                    s = slot["summary"]
                    lbl = f"{slot['slot']} — Day {s.get('day')} | Hex {s.get('hex')} | {s.get('gold', 0):g} gp"
                    btns.append(_RectBtn(cx - 260, h * 0.68 - idx * 62, 520, 48, lbl, f"load:{slot['slot']}"))
            return btns

        bw, bh = 320, 44
        y0 = h * 0.57
        btns.append(_RectBtn(cx - bw / 2, y0, bw, bh, "NEW CAMPAIGN (e001)", "new_game", active=True))
        btns.append(_RectBtn(cx - bw / 2, y0 - 52, bw, bh, "AUTOPLAY WATCH (BOT)", "autoplay_watch"))
        btns.append(_RectBtn(cx - bw / 2, y0 - 104, bw, bh, "CONTINUE / LOAD SAVE", "open_load"))
        btns.append(_RectBtn(cx - bw / 2, y0 - 154, bw, 40, f"Errata: {self.errata_mode}", "toggle_errata"))
        next_w = self.session.profile.next_wit
        carry_lbl = f"Carryover W&W: {'ON' if self.use_carryover_wit else 'OFF'}" + (f" (next: {next_w})" if next_w else "")
        btns.append(_RectBtn(cx - bw / 2, y0 - 200, bw, 38, carry_lbl, "toggle_carryover"))
        btns.append(_RectBtn(cx - bw / 2, y0 - 246, 102, 38, f"Iron: {'ON' if self.ironman else 'OFF'}", "toggle_ironman"))
        btns.append(_RectBtn(cx - 51, y0 - 246, 102, 38, f"Undo: {'ON' if self.allow_undo else 'OFF'}", "toggle_undo"))
        btns.append(_RectBtn(cx + 58, y0 - 246, 102, 38, f"SFX: {'ON' if self.sound.enabled else 'OFF'}", "toggle_sfx"))
        btns.append(_RectBtn(cx - bw / 2, y0 - 294, bw, 38, "DWARFSTAR LICENSE NOTICE", "open_license"))
        btns.append(_RectBtn(cx - bw / 2, y0 - 340, bw, 38, "QUIT", "quit"))
        return btns

    def on_draw(self) -> None:
        self.clear()
        w, h = self.window.width, self.window.height
        self._buttons = self._layout_buttons()

        # Decorative outer brass frame
        arcade.draw_lbwh_rectangle_outline(24, 24, w - 48, h - 48, theme.GOLD_MUTED, 2)
        arcade.draw_lbwh_rectangle_outline(32, 32, w - 64, h - 64, theme.WALNUT_LIGHT, 1)

        if self.show_license:
            arcade.draw_lbwh_rectangle_filled(w * 0.14, 120, w * 0.72, h - 200, theme.PARCHMENT)
            arcade.draw_lbwh_rectangle_outline(w * 0.14, 120, w * 0.72, h - 200, theme.GOLD_BRIGHT, 3)
            arcade.draw_text("Dwarfstar Distribution Agreement", w * 0.5, h - 115, theme.INK_DARK, 22, bold=True, anchor_x="center")
            arcade.draw_text(
                self._license_text,
                w * 0.17,
                h - 155,
                theme.INK_DARK,
                font_size=12,
                width=int(w * 0.66),
                multiline=True,
                anchor_y="top",
            )
        elif self.show_load:
            arcade.draw_lbwh_rectangle_filled(w * 0.22, 120, w * 0.56, h - 200, theme.WALNUT_DARK)
            arcade.draw_lbwh_rectangle_outline(w * 0.22, 120, w * 0.56, h - 200, theme.GOLD_BRIGHT, 3)
            arcade.draw_text("Load Campaign", w * 0.5, h - 125, theme.GOLD_BRIGHT, 24, bold=True, anchor_x="center")
            if not self.session.saves.list_slots():
                arcade.draw_text("No saved campaigns found yet.", w * 0.5, h * 0.5, theme.PARCHMENT, 14, anchor_x="center")
        else:
            arcade.draw_text("BARBARIAN PRINCE", w * 0.5, h * 0.78, theme.GOLD_BRIGHT, 46, bold=True, anchor_x="center")
            arcade.draw_text(
                "Solo Hex-Crawl Adventure • 1981 Heritage USA Ruleset",
                w * 0.5,
                h * 0.71,
                theme.PARCHMENT,
                16,
                anchor_x="center",
            )
            arcade.draw_text(
                f"Campaign Record — Wins: {self.session.profile.wins}  |  Losses: {self.session.profile.losses}",
                w * 0.5,
                h * 0.675,
                theme.GOLD_MUTED,
                13,
                anchor_x="center",
            )
            bs = self.session.bot_stats
            best_win = f"{bs.best_days_win}d" if bs.best_days_win is not None else "—"
            bot_line = (
                f"Autoplay Bot ({bs.strategy_version}) — {bs.wins}W/{bs.losses}L ({bs.win_rate:.1f}%)  |  "
                f"Avg Gold: {bs.avg_gold:.1f} gp  |  Best Win: {best_win}"
            )
            arcade.draw_text(
                bot_line,
                w * 0.5,
                h * 0.642,
                theme.PARCHMENT,
                11,
                anchor_x="center",
            )
            arcade.draw_text(
                "Free non-commercial release under the Reaper Miniatures Dwarfstar Distribution Agreement (April 21, 2003).",
                w * 0.5,
                44,
                theme.GOLD_MUTED,
                11,
                anchor_x="center",
            )

        for b in self._buttons:
            bg = theme.CRIMSON if b.active else theme.WALNUT_MID
            arcade.draw_lbwh_rectangle_filled(b.x, b.y, b.w, b.h, bg)
            arcade.draw_lbwh_rectangle_outline(b.x, b.y, b.w, b.h, theme.GOLD_BRIGHT, 2)
            arcade.draw_text(
                b.label,
                b.x + b.w * 0.5,
                b.y + b.h * 0.5,
                theme.PARCHMENT_CARD,
                13,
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
            if b.action == "close_modal":
                self.sound.play("page_flip")
                self.show_license = False
                self.show_load = False
            elif b.action == "open_license":
                self.sound.play("page_flip")
                self.show_license = True
            elif b.action == "open_load":
                self.sound.play("page_flip")
                self.show_load = True
            elif b.action == "toggle_errata":
                self.sound.play("ui_click")
                self.errata_mode = "strict_print" if self.errata_mode == "community_corrected" else "community_corrected"
            elif b.action == "toggle_carryover":
                self.sound.play("ui_click")
                self.use_carryover_wit = not self.use_carryover_wit
            elif b.action == "toggle_ironman":
                self.sound.play("ui_click")
                self.ironman = not self.ironman
                if self.ironman:
                    self.allow_undo = False
            elif b.action == "toggle_undo":
                self.sound.play("ui_click")
                if not self.ironman:
                    self.allow_undo = not self.allow_undo
            elif b.action == "toggle_sfx":
                enabled = self.sound.toggle()
                self.session.profile.sfx_enabled = enabled
                self.session.saves.save_profile(self.session.profile)
            elif b.action == "new_game":
                self.sound.play("event_alert")
                self.session.new_game(
                    errata=ErrataConfig(mode=self.errata_mode),  # type: ignore[arg-type]
                    difficulty=DifficultyConfig(
                        use_carryover_wit=self.use_carryover_wit,
                        ironman=self.ironman,
                        allow_undo=self.allow_undo,
                    ),
                )
                from .main_game_view import MainGameView
                self.window.show_view(MainGameView(self.session))
            elif b.action == "autoplay_watch":
                self.sound.play("event_alert")
                seed = (int(time.time() * 1000) % 100000) + 1
                self.session.new_game(
                    seed=seed,
                    errata=ErrataConfig(mode=self.errata_mode),  # type: ignore[arg-type]
                    difficulty=DifficultyConfig(
                        use_carryover_wit=False,
                        ironman=False,
                        allow_undo=True,
                    ),
                    autoplay=True,
                    strategy=STRATEGY_OPTIMIZED,
                )
                from .main_game_view import MainGameView
                self.window.show_view(MainGameView(self.session, autoplay=True))
            elif b.action.startswith("load:"):
                slot = b.action.split(":", 1)[1]
                if self.session.load_slot(slot):
                    self.sound.play("page_flip")
                    from .main_game_view import MainGameView
                    self.window.show_view(MainGameView(self.session))
            elif b.action == "quit":
                arcade.exit()
            break
