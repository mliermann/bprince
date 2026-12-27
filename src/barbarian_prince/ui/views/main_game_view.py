"""Main gameplay view matching ADR-008 mockup with explicit event cards, recent outcome recap, scrollable chronicle, and procedural SFX."""

from __future__ import annotations

import textwrap
from pathlib import Path

import arcade

from ...app.autoplay import choose_next_command
from ...app.session import GameSession
from ...engine.economy import party_load_summary
from ...engine.state import LogEntry
from .. import theme
from ..audio import SoundManager
from ..map_renderer import HexMapRenderer


def _wrap_lines(text: str, max_chars: int) -> list[str]:
    """Deterministic paragraph-preserving word wrap for overlap-free Arcade layout."""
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
    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        cmd: tuple[str, str],
        enabled: bool = True,
        accent: bool = False,
    ) -> None:
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label = label
        self.cmd = cmd
        self.enabled = enabled
        self.accent = accent

    def contains(self, mx: float, my: float) -> bool:
        return self.x <= mx <= self.x + self.w and self.y <= my <= self.y + self.h


class MainGameView(arcade.View):
    """Dual Camera2D Arcade 3.x view: world hex map + non-overlapping narrative panel & SFX."""

    def __init__(self, session: GameSession, autoplay: bool = False) -> None:
        super().__init__()
        self.session = session
        self.map_renderer = HexMapRenderer(session.engine.data.hex_map)
        self.sound = SoundManager(enabled=session.profile.sfx_enabled)
        self.world_camera = arcade.Camera2D()
        self.gui_camera = arcade.Camera2D()
        self.world_camera.zoom = 0.85

        self.autoplay = autoplay
        self._autoplay_speeds = (0.15, 0.45, 1.0)
        self._speed_idx = 1
        self._autoplay_timer = 0.0

        self.hovered_hex: str | None = None
        self.overlay: str | None = None  # None | "party" | "log" | "rules" | "save" | "license"
        self.status_banner: str | None = None
        self.event_headline: tuple[str, str] | None = None  # (category, text)
        self.panel_scroll = 0
        self.log_scroll = 0
        self._panning = False
        self._last_mouse = (0.0, 0.0)
        self._keys_held: set[int] = set()
        self._buttons: list[_Btn] = []
        self._log_box_rect: tuple[float, float, float, float] | None = None
        self._event_image_textures: dict[Path, arcade.Texture] = {}
        self._license_text = self._load_license()
        self._refresh_headline_from_recent()
        self._center_on_prince(snap=True)

    def _load_license(self) -> str:
        p = Path(__file__).resolve().parents[4] / "docs" / "DWARFSTAR_AGREEMENT.txt"
        return p.read_text(encoding="utf-8") if p.exists() else "Dwarfstar Distribution Agreement"

    def _refresh_headline_from_recent(self) -> None:
        state = self.session.state
        if not state or not state.recent_events:
            self.event_headline = None
            return
        priority = {"victory": 6, "defeat": 6, "combat": 5, "event": 4, "errata": 3, "upkeep": 2, "info": 1, "dice": 0}
        best = max(state.recent_events, key=lambda e: priority.get(e.category, 0))
        if best.category == "dice":
            self.event_headline = None
            return
        prefix = f"[{best.ref_id}] " if best.ref_id else ""
        msg = best.message
        if len(msg) > 96:
            msg = msg[:93] + "..."
        self.event_headline = (best.category, f"{prefix}{msg}")

    def _map_viewport_width(self) -> float:
        return self.window.width * (1.0 - theme.PANEL_RATIO)

    def _center_on_prince(self, snap: bool = False) -> None:
        if not self.session.state:
            return
        px, py = self.map_renderer.world_center_of(self.session.state.current_hex)
        offset_x = (self.window.width * theme.PANEL_RATIO * 0.5) / max(0.25, self.world_camera.zoom)
        target = (px + offset_x, py)
        self.world_camera.position = target if snap else arcade.math.lerp_2d(self.world_camera.position, target, 0.14)

    def _upper_card_geom(self, w: float, h: float) -> tuple[float, float, float, float]:
        panel_x = self._map_viewport_width()
        panel_w = w - panel_x
        card_x = panel_x + 14
        card_w = panel_w - 28
        avail_h = h - theme.TOP_BAR_H
        card_top = avail_h - 10
        card_h = max(410.0, card_top - 178.0)
        card_y = card_top - card_h
        return card_x, card_y, card_w, card_h

    def _event_image_texture(self, event_id: str) -> arcade.Texture | None:
        image_path = self.session.engine.data.event_image_path(event_id)
        if image_path is None:
            return None
        if image_path not in self._event_image_textures:
            self._event_image_textures[image_path] = arcade.load_texture(str(image_path))
        return self._event_image_textures[image_path]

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

        if self.autoplay and not self.overlay and self.session.state and self.session.state.outcome is None:
            self._autoplay_timer += delta_time
            if self._autoplay_timer >= self._autoplay_speeds[self._speed_idx]:
                self._autoplay_timer = 0.0
                cmd = choose_next_command(
                    self.session.state,
                    self.session.engine.data,
                    strategy=self.session.autoplay_strategy,
                )
                if cmd is None:
                    self.autoplay = False
                else:
                    self._submit_with_sfx(cmd)
                    self._center_on_prince(snap=True)
                    if self.session.state and self.session.state.outcome is not None:
                        self.autoplay = False
                        suffix = " (Bot stats saved)" if self.session.autoplay_mode else ""
                        self.status_banner = f"Autoplay finished: {self.session.state.outcome.upper()}{suffix}"

    def _build_buttons(self) -> list[_Btn]:
        state = self.session.state
        if not state:
            return []
        w, h = self.window.width, self.window.height
        btns: list[_Btn] = []

        # Top bar quick buttons (including Autoplay & SFX mute toggles)
        tb_y = h - theme.TOP_BAR_H + 8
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
            is_accent = (
                (self.overlay == key.replace("ov:", ""))
                or (key == "toggle_sfx" and self.sound.enabled)
                or (key == "toggle_autoplay" and self.autoplay)
            )
            btns.append(_Btn(rx, tb_y, bw, 36, lbl, ("nav", key), accent=is_accent))
        if self.session.can_undo():
            rx -= 56
            btns.append(_Btn(rx, tb_y, 52, 36, "Undo", ("nav", "undo")))

        # Map corner utility buttons
        btns.append(_Btn(14, 14, 108, 30, "Center Prince", ("map", "center")))
        btns.append(_Btn(128, 14, 68, 30, "IDs", ("map", "toggle_ids"), accent=self.map_renderer.show_hex_ids))
        btns.append(_Btn(202, 14, 70, 30, "Rivers", ("map", "toggle_rivers"), accent=self.map_renderer.show_rivers))
        btns.append(_Btn(278, 14, 70, 30, "Roads", ("map", "toggle_roads"), accent=self.map_renderer.show_roads))

        if self.overlay:
            btns.append(_Btn(w * 0.5 - 80, 62, 160, 40, "CLOSE (Esc)", ("nav", "close_ov")))
            if self.overlay == "save":
                for slot in (1, 2, 3):
                    btns.append(_Btn(w * 0.5 - 170, h * 0.62 - (slot - 1) * 58, 340, 44, f"Save Manual Slot {slot}", ("save_slot", str(slot))))
                btns.append(_Btn(w * 0.5 - 170, h * 0.62 - 3 * 58, 340, 44, "View Dwarfstar Agreement", ("nav", "ov:license")))
            return btns

        # Action / Choice buttons anchored cleanly to the BOTTOM of the upper card (zero overlap!)
        prompt = state.pending_prompt
        if prompt:
            card_x, card_y, card_w, _card_h = self._upper_card_geom(w, h)
            bx = card_x + 14
            bw = card_w - 28
            visible_opts = prompt.options[:7]
            if prompt.kind == "end_game":
                btns.append(_Btn(bx, card_y + 16, bw, 42, "Return to Title", ("nav", "title"), accent=True))
            else:
                btn_h = 30
                gap = 5
                top_btn_idx = len(visible_opts) - 1
                for idx, opt in enumerate(visible_opts):
                    by = card_y + 12 + (top_btn_idx - idx) * (btn_h + gap)
                    label = f"{idx + 1}. {opt.label}"
                    max_lbl = max(24, int(bw / 7.2))
                    if len(label) > max_lbl:
                        label = label[: max_lbl - 3] + "..."
                    btns.append(
                        _Btn(
                            bx,
                            by,
                            bw,
                            btn_h,
                            label,
                            (prompt.kind, opt.id),
                            enabled=opt.enabled,
                            accent=(idx == 0 and prompt.kind == "combat"),
                        )
                    )

        return btns

    def _draw_upper_card(self, w: float, h: float) -> None:
        state = self.session.state
        assert state is not None
        card_x, card_y, card_w, card_h = self._upper_card_geom(w, h)
        card_top = card_y + card_h

        arcade.draw_lbwh_rectangle_filled(card_x, card_y, card_w, card_h, theme.PARCHMENT)
        arcade.draw_lbwh_rectangle_outline(card_x, card_y, card_w, card_h, theme.GOLD_MUTED, 2)

        prompt = state.pending_prompt
        # Reserve exact vertical band at bottom for option buttons
        opt_count = len(prompt.options[:7]) if prompt else 0
        if prompt and prompt.kind == "end_game":
            buttons_zone_h = 66.0
        elif opt_count > 0:
            buttons_zone_h = 12.0 + opt_count * 35.0 + 6.0
        else:
            buttons_zone_h = 12.0

        text_floor_y = card_y + buttons_zone_h
        if opt_count > 0 or (prompt and prompt.kind == "end_game"):
            arcade.draw_line(card_x + 12, text_floor_y + 2, card_x + card_w - 12, text_floor_y + 2, theme.GOLD_MUTED, 1)

        cursor_y = card_top - 12
        inner_x = card_x + 14
        inner_w = card_w - 28
        chars_per_line = max(28, int(inner_w / 6.7))

        # 1. Prompt Title + Reference Badge
        if prompt:
            ref_badge = f"[{prompt.ref_id}]" if prompt.ref_id else f"[{prompt.kind.upper()}]"
            badge_w = max(56.0, len(ref_badge) * 7.6 + 14)
            badge_color = theme.CATEGORY_COLORS.get(
                "combat" if prompt.kind == "combat" else ("victory" if state.outcome == "victory" else ("defeat" if state.outcome == "defeat" else "event")),
                theme.WALNUT_MID,
            )
            arcade.draw_lbwh_rectangle_filled(card_x + card_w - 14 - badge_w, cursor_y - 22, badge_w, 22, badge_color)
            arcade.draw_text(
                ref_badge,
                card_x + card_w - 14 - badge_w * 0.5,
                cursor_y - 11,
                theme.PARCHMENT_CARD,
                9,
                bold=True,
                anchor_x="center",
                anchor_y="center",
            )
            title_lines = _wrap_lines(prompt.title, max(20, int((inner_w - badge_w - 10) / 8.0)))[:2]
            for tl in title_lines:
                arcade.draw_text(tl, inner_x, cursor_y, theme.INK_DARK, 14, bold=True, anchor_y="top")
                cursor_y -= 20
            cursor_y -= 4
            arcade.draw_line(inner_x, cursor_y, card_x + card_w - 14, cursor_y, theme.GOLD_MUTED, 1)
            cursor_y -= 8

        line_h = 16.0
        content_h = max(40.0, cursor_y - (text_floor_y + 8))
        event_texture = self._event_image_texture(prompt.ref_id) if prompt and prompt.ref_id else None
        # 2. Build flowing vertical lines inside [text_floor_y + 8 .. cursor_y]

        prompt_rows: list[tuple[str, tuple[int, int, int], bool, tuple[int, int, int] | None]] = []

        if prompt and prompt.text.strip():
            for ln in _wrap_lines(prompt.text.strip(), chars_per_line):
                prompt_rows.append((ln, theme.INK_DARK, False, None))

        # 3. Explicit "WHAT JUST HAPPENED" section right below prompt text
        outcome_rows: list[tuple[str, tuple[int, int, int], bool, tuple[int, int, int] | None]] = []
        recent_entries: list[LogEntry] = state.recent_events or []
        narrative_recent = [e for e in recent_entries if e.category != "dice"]
        if not narrative_recent and state.log:
            narrative_recent = [e for e in state.log[-4:] if e.category != "dice"]

        if narrative_recent or state.last_rolls:
            if prompt_rows:
                outcome_rows.append(("", theme.INK_MUTED, False, None))
            outcome_rows.append(("WHAT JUST HAPPENED:", theme.WALNUT_DARK, True, theme.GOLD_MUTED))
            for entry in narrative_recent[-7:]:
                prefix = f"[{entry.ref_id}] " if entry.ref_id else ""
                accent = theme.CATEGORY_COLORS.get(entry.category, theme.INK_MUTED)
                wrapped = _wrap_lines(f"{prefix}{entry.message}", chars_per_line - 2)
                for w_line in wrapped:
                    outcome_rows.append((w_line, theme.INK_DARK if entry.category != "errata" else theme.SLATE_BLUE, entry.category in ("combat", "victory", "defeat"), accent))
            if state.last_rolls:
                last = state.last_rolls[-1]
                dice_str = " ".join(f"[{d}]" for d in last.dice)
                mod_str = f"{last.modifier:+d}" if last.modifier else ""
                roll_txt = f"Latest Roll: {dice_str}{mod_str} = {last.total} ({last.reason})"
                for w_line in _wrap_lines(roll_txt, chars_per_line - 2):
                    outcome_rows.append((w_line, theme.INK_MUTED, True, theme.CATEGORY_COLORS["dice"]))

        if event_texture is not None:
            desired_image_h = inner_w * 0.94 * 9 / 16
            min_outcome_lines = min(len(outcome_rows), 3)
            max_prompt_lines = max(
                2,
                int((content_h - desired_image_h - min_outcome_lines * line_h - 16) // line_h),
            )
            visible_prompt_rows = prompt_rows[:max_prompt_lines]
            if len(prompt_rows) > max_prompt_lines:
                visible_prompt_rows[-1] = ("...", theme.INK_MUTED, False, None)

            prompt_y = cursor_y
            for txt, color, is_bold, _bar_color in visible_prompt_rows:
                arcade.draw_text(txt, inner_x, prompt_y - 1, color, 11, bold=is_bold, anchor_y="top")
                prompt_y -= line_h
            cursor_y = prompt_y - 8

            image_height = min(
                desired_image_h,
                max(0.0, prompt_y - (text_floor_y + 8) - min_outcome_lines * line_h - 12),
            )
            if image_height > 0:
                image_width = image_height * 16 / 9
                image_left = inner_x + (inner_w - image_width) * 0.5
                image_top = prompt_y - 6
                arcade.draw_texture_rect(
                    event_texture,
                    arcade.LRBT(
                        image_left,
                        image_left + image_width,
                        image_top - image_height,
                        image_top,
                    ),
                )
                cursor_y = image_top - image_height - 8
            rows = outcome_rows
        else:
            rows = prompt_rows + outcome_rows

        content_h = max(40.0, cursor_y - (text_floor_y + 8))
        max_visible = max(3, int(content_h // line_h))

        max_scroll = max(0, len(rows) - max_visible)
        self.panel_scroll = max(0, min(self.panel_scroll, max_scroll))
        slice_rows = rows[self.panel_scroll : self.panel_scroll + max_visible]

        # Draw soft parchment backdrop specifically behind the "WHAT JUST HAPPENED" block
        yy = cursor_y
        in_outcome = False
        for txt, color, is_bold, bar_color in slice_rows:
            if txt == "WHAT JUST HAPPENED:":
                in_outcome = True
            if in_outcome:
                arcade.draw_lbwh_rectangle_filled(inner_x - 4, yy - line_h + 1, inner_w + 8, line_h, theme.PARCHMENT_OUTCOME)
            if bar_color is not None:
                arcade.draw_lbwh_rectangle_filled(inner_x - 4, yy - line_h + 2, 3, line_h - 2, bar_color)
            if txt:
                arcade.draw_text(
                    txt,
                    inner_x + (5 if bar_color is not None else 0),
                    yy - 1,
                    color,
                    10 if in_outcome and txt != "WHAT JUST HAPPENED:" else 11,
                    bold=is_bold,
                    anchor_y="top",
                )
            yy -= line_h

        if max_scroll > 0:
            hint = f"Scroll panel ({self.panel_scroll + 1}-{min(len(rows), self.panel_scroll + max_visible)}/{len(rows)})"
            arcade.draw_text(hint, card_x + card_w - 14, text_floor_y + 10, theme.INK_MUTED, 8, anchor_x="right", anchor_y="bottom")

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

        # Upper parchment event/action/outcome card
        self._draw_upper_card(w, h)

        # Lower right split: Party Roster | Wrapped Chronicle Log
        card_x, card_y, _card_w, _card_h = self._upper_card_geom(w, h)
        low_h = min(card_y - 18, 160.0)
        if low_h > 70:
            half_w = (panel_w - 36) * 0.5
            # Party box
            arcade.draw_lbwh_rectangle_filled(card_x, 12, half_w, low_h, theme.PARCHMENT_CARD)
            arcade.draw_lbwh_rectangle_outline(card_x, 12, half_w, low_h, theme.GOLD_MUTED, 1)
            arcade.draw_text(f"PARTY ({len(state.party)})", card_x + 10, 12 + low_h - 16, theme.INK_DARK, 10, bold=True)
            for idx, ch in enumerate(state.party[:6]):
                yy = 12 + low_h - 34 - idx * 21
                if yy < 20:
                    break
                tag = " (G)" if ch.is_guide else (" (L)" if ch.is_true_love else "")
                arcade.draw_text(
                    f"{ch.name}{tag}  CS {ch.effective_cs}  E {ch.current_endurance}/{ch.effective_endurance}",
                    card_x + 10,
                    yy,
                    theme.CRIMSON if ch.is_seriously_wounded(state.errata.serious_wound_ceil) else theme.INK_DARK,
                    9,
                )

            # Chronicle Log preview box (wrapped multi-line, click to open full Log)
            lx = card_x + half_w + 8
            self._log_box_rect = (lx, 12, half_w, low_h)
            arcade.draw_lbwh_rectangle_filled(lx, 12, half_w, low_h, theme.PARCHMENT_CARD)
            arcade.draw_lbwh_rectangle_outline(lx, 12, half_w, low_h, theme.GOLD_MUTED, 1)
            arcade.draw_text("LOG (Click / L for all)", lx + 10, 12 + low_h - 16, theme.INK_DARK, 10, bold=True)
            max_chars = max(18, int((half_w - 22) / 5.7))
            ly = 12 + low_h - 30
            for entry in reversed(state.log[-5:]):
                if ly < 22:
                    break
                color = theme.CATEGORY_COLORS.get(entry.category, theme.INK_MUTED)
                lines = _wrap_lines(f"D{entry.day}: {entry.message}", max_chars)[:2]
                arcade.draw_lbwh_rectangle_filled(lx + 6, ly - 10, 3, 10, color)
                for seg in lines:
                    if ly < 20:
                        break
                    arcade.draw_text(seg, lx + 13, ly, theme.INK_DARK if entry.category != "dice" else theme.INK_MUTED, 8, anchor_y="top")
                    ly -= 12
                ly -= 3

        # Map Headline Event Banner (explicitly flags the latest major event over the map)
        if self.event_headline and not self.overlay:
            cat, text = self.event_headline
            bar_color = theme.CATEGORY_COLORS.get(cat, theme.WALNUT_MID)
            bw = min(panel_x - 36, max(320.0, len(text) * 7.2 + 44))
            bx = 18
            by = h - theme.TOP_BAR_H - 40
            arcade.draw_lbwh_rectangle_filled(bx, by, bw, 30, theme.WALNUT_DARK)
            arcade.draw_lbwh_rectangle_filled(bx, by, 6, 30, bar_color)
            arcade.draw_lbwh_rectangle_outline(bx, by, bw, 30, theme.GOLD_BRIGHT, 1)
            arcade.draw_text(text, bx + 14, by + 15, theme.PARCHMENT_CARD, 10, bold=True, anchor_y="center")

        # Autoplay live badge
        if self.autoplay and not self.overlay:
            spd = self._autoplay_speeds[self._speed_idx]
            badge_txt = f"AUTO {spd:.2f}s  [B pause • [/] speed]"
            badge_y = h - theme.TOP_BAR_H - (76 if self.event_headline else 40)
            arcade.draw_lbwh_rectangle_filled(18, badge_y, 268, 26, theme.CRIMSON)
            arcade.draw_lbwh_rectangle_outline(18, badge_y, 268, 26, theme.GOLD_BRIGHT, 1)
            arcade.draw_text(badge_txt, 30, badge_y + 13, theme.PARCHMENT_CARD, 9, bold=True, anchor_y="center")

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
            f"GOLD: {state.gold:g}/500   •   FOOD: {state.food} ({used_load}/{max_load})   •   "
            f"{p.name.upper()} CS {p.effective_cs} END {p.current_endurance}/{p.effective_endurance} W&W {state.effective_wit()}"
        )
        arcade.draw_text(hud_text, 16, h - theme.TOP_BAR_H * 0.5, theme.PARCHMENT_CARD, 11, bold=True, anchor_y="center")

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
            arcade.draw_text(b.label, b.x + b.w * 0.5, b.y + b.h * 0.5, fg, 10, bold=b.accent, anchor_x="center", anchor_y="center")

        if self.status_banner:
            arcade.draw_lbwh_rectangle_filled(panel_x * 0.5 - 150, h - theme.TOP_BAR_H - 78, 300, 30, theme.EMERALD)
            arcade.draw_text(self.status_banner, panel_x * 0.5, h - theme.TOP_BAR_H - 63, theme.PARCHMENT_CARD, 11, anchor_x="center", anchor_y="center")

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
            arcade.draw_text("Campaign Chronicle (Scroll with mouse wheel)", w * 0.5, my + mh - 32, theme.INK_DARK, 18, bold=True, anchor_x="center")
            max_chars = max(50, int((mw - 70) / 6.3))
            rows: list[tuple[str, tuple[int, int, int]]] = []
            for e in reversed(state.log):
                color = theme.CATEGORY_COLORS.get(e.category, theme.INK_DARK)
                tag = f"[D{e.day} | {e.ref_id}] " if e.ref_id else f"[D{e.day}] "
                for seg in _wrap_lines(tag + e.message, max_chars):
                    rows.append((seg, color))
            line_h = 16.0
            vis = max(8, int((mh - 92) // line_h))
            max_scroll = max(0, len(rows) - vis)
            self.log_scroll = max(0, min(self.log_scroll, max_scroll))
            yy = my + mh - 68
            for seg, color in rows[self.log_scroll : self.log_scroll + vis]:
                arcade.draw_lbwh_rectangle_filled(mx + 18, yy - 12, 4, 12, color)
                arcade.draw_text(seg, mx + 28, yy, theme.INK_DARK if color != theme.CATEGORY_COLORS["dice"] else theme.INK_MUTED, 10, anchor_y="top")
                yy -= line_h
            arcade.draw_text(f"Showing {self.log_scroll + 1}-{min(len(rows), self.log_scroll + vis)} of {len(rows)} lines", mx + mw - 24, my + 16, theme.INK_MUTED, 9, anchor_x="right")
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

    def _submit_with_sfx(self, command: dict) -> None:
        state = self.session.state
        if not state:
            return
        prev_phase = state.phase
        prev_hex = state.current_hex
        prev_gold = state.gold
        prev_wounds = sum(c.total_wounds for c in state.party)

        res = self.session.submit(command)
        self.panel_scroll = 0
        self.log_scroll = 0
        self._refresh_headline_from_recent()

        after = res.state
        self.sound.play_for_step(
            new_logs=res.new_logs,
            prev_phase=prev_phase,
            next_phase=after.phase,
            prev_hex=prev_hex,
            next_hex=after.current_hex,
            outcome=after.outcome,
            prev_gold=prev_gold,
            next_gold=after.gold,
            prev_wounds=prev_wounds,
            next_wounds=sum(c.total_wounds for c in after.party),
        )

    def _dispatch_command(self, kind: str, ident: str) -> None:
        self.status_banner = None
        if kind == "nav":
            if ident == "title":
                self.sound.play("page_flip")
                from .title_view import TitleView
                self.window.show_view(TitleView(self.session))
            elif ident == "undo":
                if self.session.undo():
                    self.sound.play("page_flip")
                    self.panel_scroll = 0
                    self._refresh_headline_from_recent()
            elif ident == "toggle_sfx":
                enabled = self.sound.toggle()
                self.session.profile.sfx_enabled = enabled
                self.session.saves.save_profile(self.session.profile)
            elif ident == "toggle_autoplay":
                if self.session.state and self.session.state.outcome is not None:
                    self.autoplay = False
                    return
                self.autoplay = not self.autoplay
                self._autoplay_timer = 0.0
                if self.autoplay:
                    self.session.autoplay_mode = True
                    spd = self._autoplay_speeds[self._speed_idx]
                    self.status_banner = f"Autoplay ON ({spd:.2f}s/step — Bot stats tracked)"
                else:
                    self.status_banner = "Autoplay paused"
                self.sound.play("ui_click")
            elif ident == "close_ov":
                self.sound.play("page_flip")
                self.overlay = None
            elif ident.startswith("ov:"):
                target = ident.split(":", 1)[1]
                self.overlay = None if self.overlay == target else target
                self.log_scroll = 0
                self.sound.play("page_flip")
            return
        if kind == "map":
            self.sound.play("ui_click")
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
            self.sound.play("save" if path else "warning")
            self.status_banner = f"Saved to {path.name}" if path else "Save failed"
            self.overlay = None
            return

        if kind == "action":
            self._submit_with_sfx({"type": "action", "action_id": ident})
        elif kind == "hex_select":
            if ident == "stop":
                self._submit_with_sfx({"type": "stop_travel"})
            else:
                self._submit_with_sfx({"type": "move_hex", "hex_id": ident})
                self._center_on_prince(snap=True)
        elif kind == "choice":
            self._submit_with_sfx({"type": "event_choice", "choice_id": ident})
        elif kind == "combat":
            self._submit_with_sfx({"type": "combat", "choice_id": ident})
        elif kind == "upkeep":
            self._submit_with_sfx({"type": "upkeep", "choice_id": ident})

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

        # Clicking the bottom-right Log preview opens the full scrollable Chronicle
        if not self.overlay and self._log_box_rect:
            lx, ly, lw, lh = self._log_box_rect
            if lx <= x <= lx + lw and ly <= y <= ly + lh:
                self._dispatch_command("nav", "ov:log")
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
        step = -2 if scroll_y > 0 else 2
        if self.overlay == "log":
            self.log_scroll = max(0, self.log_scroll + step)
            return
        if x >= self._map_viewport_width() and not self.overlay:
            self.panel_scroll = max(0, self.panel_scroll + step)
            return
        if x < self._map_viewport_width() and not self.overlay:
            factor = 1.12 if scroll_y > 0 else 0.89
            self.world_camera.zoom = max(0.45, min(2.2, self.world_camera.zoom * factor))

    def on_key_press(self, key: int, modifiers: int) -> None:
        self._keys_held.add(key)
        if key == arcade.key.ESCAPE:
            if self.overlay:
                self.sound.play("page_flip")
            self.overlay = None
        elif key == arcade.key.M:
            self._dispatch_command("nav", "toggle_sfx")
        elif key == arcade.key.B:
            self._dispatch_command("nav", "toggle_autoplay")
        elif key == arcade.key.BRACKETLEFT:
            self._speed_idx = max(0, self._speed_idx - 1)
            self.status_banner = f"Autoplay speed: {self._autoplay_speeds[self._speed_idx]:.2f}s/step"
            self.sound.play("ui_click")
        elif key == arcade.key.BRACKETRIGHT:
            self._speed_idx = min(len(self._autoplay_speeds) - 1, self._speed_idx + 1)
            self.status_banner = f"Autoplay speed: {self._autoplay_speeds[self._speed_idx]:.2f}s/step"
            self.sound.play("ui_click")
        elif key == arcade.key.C:
            self.sound.play("ui_click")
            self._center_on_prince(snap=True)
        elif key == arcade.key.P:
            self.overlay = None if self.overlay == "party" else "party"
            self.sound.play("page_flip")
        elif key == arcade.key.L:
            self.overlay = None if self.overlay == "log" else "log"
            self.log_scroll = 0
            self.sound.play("page_flip")
        elif key == arcade.key.SLASH and (modifiers & arcade.key.MOD_SHIFT):
            self.overlay = None if self.overlay == "rules" else "rules"
            self.sound.play("page_flip")
        elif key == arcade.key.U and self.session.can_undo():
            self._dispatch_command("nav", "undo")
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
