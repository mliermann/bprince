"""Title screen and campaign setup view for Star Smuggler (Arcade 3.x)."""

from __future__ import annotations

import random
from typing import Any

from ...app.session import GameSession
from ...engine.config import DifficultyConfig
from .. import theme
from ..audio import SoundManager


class TitleView:
    """Interactive Arcade title view configuring pattern, novice loan, Ironman, Undo, and SFX."""

    def __init__(self, session: GameSession, sound: SoundManager) -> None:
        import arcade  # noqa: PLC0415

        self._arcade = arcade
        self.session = session
        self.sound = sound
        self.pattern_idx = 0
        self.patterns = ("1", "2", "3", "4", "5", "6", "random")
        self.novice_mode = False
        self.ironman = False
        self.allow_undo = True
        self._buttons: list[tuple[tuple[float, float, float, float], str]] = []

    def _build_arcade_view(self) -> Any:
        arcade = self._arcade
        parent = self

        class _View(arcade.View):
            def on_draw(self) -> None:
                self.clear(theme.BG_VOID)
                w, h = self.window.width, self.window.height
                cx = w * 0.5
                parent._buttons.clear()

                arcade.draw_text("STAR SMUGGLER", cx, h - 108, theme.TEXT_BRASS, 46, anchor_x="center", bold=True)
                arcade.draw_text(
                    "Pavonis Sector Solo Campaign · Heritage USA (1982) / Eric Hanuise v1.1",
                    cx,
                    h - 144,
                    theme.TEXT_CYAN,
                    14,
                    anchor_x="center",
                )

                # Central setup card
                card_w, card_h = 640, 340
                card_x = cx - card_w * 0.5
                card_y = h * 0.5 - 155
                arcade.draw_lbwh_rectangle_filled(card_x, card_y, card_w, card_h, theme.BG_PANEL)
                arcade.draw_lbwh_rectangle_outline(card_x, card_y, card_w, card_h, theme.BORDER_SUBTLE, 2)

                pat_label = parent.patterns[parent.pattern_idx]
                cunning_str = (
                    str(parent.session.profile.carryover_cunning)
                    if parent.session.profile.carryover_cunning is not None
                    else "Roll 1d6"
                )
                toggles = [
                    ("pattern", f"Sector Pattern: {pat_label.upper()} (r234)"),
                    ("novice", f"Loan Mode: {'NOVICE (25,000 S)' if parent.novice_mode else 'STANDARD (120,000 S)'}"),
                    ("ironman", f"Ironman Mode: {'ON' if parent.ironman else 'OFF'}"),
                    ("undo", f"Allow Undo: {'ON' if parent.allow_undo else 'OFF'}"),
                    ("sfx", f"Sound Effects: {'ON' if parent.sound.enabled else 'OFF'}"),
                ]
                ty = card_y + card_h - 62
                for key, lbl in toggles:
                    rect = (card_x + 44, ty, card_w - 88, 36)
                    arcade.draw_lbwh_rectangle_filled(*rect, theme.BG_PANEL_ALT)
                    arcade.draw_lbwh_rectangle_outline(*rect, theme.BORDER_SUBTLE, 1.5)
                    arcade.draw_text(lbl, cx, ty + 10, theme.TEXT_LIGHT, 13, anchor_x="center")
                    parent._buttons.append((rect, key))
                    ty -= 46

                # Primary CTA row
                btn_y = card_y - 68
                primary = [
                    ("new_game", "NEW CAMPAIGN", theme.TEXT_BRASS),
                    ("autoplay", "WATCH AUTOPLAY", theme.TEXT_CYAN),
                    ("load", "LOAD AUTOSAVE", theme.TEXT_OK),
                ]
                bw = 198
                gap = 20
                bx = cx - (bw * 3 + gap * 2) * 0.5
                for key, lbl, col in primary:
                    rect = (bx, btn_y, bw, 46)
                    arcade.draw_lbwh_rectangle_filled(*rect, theme.BG_PANEL_ALT)
                    arcade.draw_lbwh_rectangle_outline(*rect, col, 2.5)
                    arcade.draw_text(lbl, bx + bw * 0.5, btn_y + 15, col, 13, anchor_x="center", bold=True)
                    parent._buttons.append((rect, key))
                    bx += bw + gap

                prof = parent.session.profile
                from ...app.autoplay import STRATEGY_OPTIMIZED  # noqa: PLC0415

                bot_raw = parent.session.saves.load_bot_stats().get("strategies", {}).get(STRATEGY_OPTIMIZED, {})
                footer = (
                    f"Captain Record: {prof.victories}W / {prof.defeats}L · Next Cunning: {cunning_str}  |  "
                    f"Bot ({STRATEGY_OPTIMIZED}): {bot_raw.get('victories', 0)}W / {bot_raw.get('games', 0)} games"
                )
                arcade.draw_text(footer, cx, 42, theme.TEXT_MUTED, 11, anchor_x="center")
                arcade.draw_text(
                    "Note: Rules & events sourced from community OCR v1.1 (Eric Hanuise).",
                    cx,
                    22,
                    theme.TEXT_MUTED,
                    10,
                    anchor_x="center",
                )

            def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
                for (rx, ry, rw, rh), key in parent._buttons:
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        parent.sound.play("ui_click")
                        if key == "pattern":
                            parent.pattern_idx = (parent.pattern_idx + 1) % len(parent.patterns)
                        elif key == "novice":
                            parent.novice_mode = not parent.novice_mode
                        elif key == "ironman":
                            parent.ironman = not parent.ironman
                        elif key == "undo":
                            parent.allow_undo = not parent.allow_undo
                        elif key == "sfx":
                            parent.sound.toggle()
                        elif key == "new_game":
                            cfg = DifficultyConfig(
                                connection_pattern=parent.patterns[parent.pattern_idx],
                                novice_mode=parent.novice_mode,
                                ironman=parent.ironman,
                                allow_undo=parent.allow_undo,
                            )
                            parent.session.start_new(seed=random.randint(1, 999_999), config=cfg, is_bot_run=False)
                            from .main_game_view import MainGameView  # noqa: PLC0415

                            self.window.show_view(MainGameView(parent.session, parent.sound).as_arcade_view())
                        elif key == "autoplay":
                            cfg = DifficultyConfig(
                                connection_pattern=parent.patterns[parent.pattern_idx],
                                novice_mode=parent.novice_mode,
                                allow_undo=False,
                            )
                            parent.session.start_new(seed=random.randint(1, 999_999), config=cfg, is_bot_run=True)
                            from .main_game_view import MainGameView  # noqa: PLC0415

                            mv = MainGameView(parent.session, parent.sound, auto_watch=True)
                            self.window.show_view(mv.as_arcade_view())
                        elif key == "load":
                            if parent.session.load_slot("autosave"):
                                from .main_game_view import MainGameView  # noqa: PLC0415

                                self.window.show_view(MainGameView(parent.session, parent.sound).as_arcade_view())
                        return

        return _View()

    def as_arcade_view(self) -> Any:
        return self._build_arcade_view()
