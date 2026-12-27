"""Main interactive Arcade 3.x gameplay view for Star Smuggler."""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any

from ...app.autoplay import choose_bot_action
from ...app.session import GameSession
from .. import theme
from ..audio import SoundManager, classify_step_sound
from ..map_renderer import MapNodeHit, draw_map


class MainGameView:
    """HUD + 3-tab interactive map + right narrative/choice card with explicit 'WHAT JUST HAPPENED:' recap."""

    def __init__(self, session: GameSession, sound: SoundManager, auto_watch: bool = False) -> None:
        import arcade  # noqa: PLC0415

        self._arcade = arcade
        self.session = session
        self.sound = sound
        self.auto_watch = auto_watch
        self.auto_timer = 0.0
        self.map_tab = "surface"  # "sector" | "system" | "surface"
        self.overlay: str | None = None  # None | "cargo" | "log" | "tables" | "save"
        self.last_recap = "Welcome aboard the Antelope. Check your route, trade smart, and pay down the bank loan."
        self._map_hits: list[MapNodeHit] = []
        self._option_rects: list[tuple[tuple[float, float, float, float], str]] = []
        self._nav_rects: list[tuple[tuple[float, float, float, float], str]] = []
        self._tab_rects: list[tuple[tuple[float, float, float, float], str]] = []
        self._event_image_textures: dict[Path, Any] = {}

    def _event_image(self, event_id: str | None) -> tuple[Path, Any] | None:
        if event_id is None:
            return None
        image_path = self.session.data.event_image_path(event_id)
        if image_path is None:
            return None
        if image_path not in self._event_image_textures:
            self._event_image_textures[image_path] = self._arcade.load_texture(str(image_path))
        return image_path, self._event_image_textures[image_path]

    def _run_action(self, action_id: str, view: Any) -> None:
        st = self.session.state
        if st is None:
            return
        prev_phase = st.phase
        prev_node = st.current_node
        prev_cash = st.money_on_hand
        prev_wounds = st.duke.wounds

        res = self.session.apply(action_id)
        if res.new_logs:
            self.last_recap = " · ".join(e.message for e in res.new_logs[-2:])
        cue = classify_step_sound(
            res.new_logs,
            prev_phase,
            res.state.phase,
            prev_node,
            res.state.current_node,
            res.state.outcome,
            prev_cash,
            res.state.money_on_hand,
            prev_wounds,
            res.state.duke.wounds,
        )
        self.sound.play(cue)

        # Keep map tab aligned when transitioning space <-> surface
        cur_lvl = self.session.data.node_meta(res.state.current_node).level
        if cur_lvl == "system" and self.map_tab == "surface":
            self.map_tab = "system"
        elif cur_lvl == "surface" and self.map_tab == "system":
            self.map_tab = "surface"

        if res.state.outcome is not None:
            self.auto_watch = False

    def as_arcade_view(self) -> Any:
        arcade = self._arcade
        parent = self

        class _View(arcade.View):
            def on_update(self, delta_time: float) -> None:
                if not parent.auto_watch:
                    return
                st = parent.session.state
                pr = parent.session.prompt
                if st is None or pr is None or st.outcome is not None:
                    parent.auto_watch = False
                    return
                parent.auto_timer += delta_time
                if parent.auto_timer >= 0.45:
                    parent.auto_timer = 0.0
                    act = choose_bot_action(st, pr, parent.session.data)
                    parent._run_action(act, self)

            def on_draw(self) -> None:
                self.clear(theme.BG_VOID)
                st = parent.session.state
                pr = parent.session.prompt
                if st is None or pr is None:
                    return
                w, h = self.window.width, self.window.height
                parent._nav_rects.clear()
                parent._tab_rects.clear()
                parent._option_rects.clear()

                # --- HUD Bar ---
                hud_y = h - theme.HUD_HEIGHT
                arcade.draw_lbwh_rectangle_filled(0, hud_y, w, theme.HUD_HEIGHT, theme.BG_CARD_HEADER)
                arcade.draw_line(0, hud_y, w, hud_y, theme.BORDER_SUBTLE, 2)
                sys_name = parent.session.data.system_meta(st.current_system).name
                hud_left = (
                    f"WK {st.week} · DAY {st.day_of_week} · {st.hours_left}h LEFT   |   "
                    f"CASH: {st.money_on_hand:,} S   |   BANK: {st.total_bank:,} S   |   "
                    f"LOAN: {st.loan_principal:,} S"
                )
                if st.loan_in_default:
                    hud_left += f" [DEFAULT {st.loan_default_days_left}d]"
                arcade.draw_text(hud_left, 16, hud_y + 29, theme.TEXT_BRASS, 12, bold=True)
                hud_sub = (
                    f"DUKE: E {st.duke.current_endurance}/{st.duke.max_endurance}  M {st.duke.marksmanship}  "
                    f"H {st.duke.hand_to_hand}  C {st.cunning}   |   "
                    f"ANTELOPE: Hull {st.ship.hull_hits}/{st.ship.max_hull}  HC {st.ship.hypercharges}/{st.ship.max_hypercharges}   |   "
                    f"SYSTEM: {sys_name}"
                )
                arcade.draw_text(hud_sub, 16, hud_y + 9, theme.TEXT_LIGHT, 11)

                # --- Nav Bar ---
                nav_y = hud_y - theme.NAV_HEIGHT
                arcade.draw_lbwh_rectangle_filled(0, nav_y, w, theme.NAV_HEIGHT, theme.BG_PANEL)
                arcade.draw_line(0, nav_y, w, nav_y, theme.BORDER_SUBTLE, 1.5)
                nav_items = [
                    ("auto", f"AUTO: {'ON' if parent.auto_watch else 'OFF'}"),
                    ("undo", "UNDO"),
                    ("sfx", f"SFX: {'ON' if parent.sound.enabled else 'OFF'}"),
                    ("cargo", "CREW & CARGO (P)"),
                    ("log", "LOG (L)"),
                    ("tables", "TABLES (?)"),
                    ("save", "SAVE (S)"),
                    ("menu", "MENU"),
                ]
                nx = 14.0
                for key, lbl in nav_items:
                    bw = max(72.0, len(lbl) * 8.2 + 18)
                    rect = (nx, nav_y + 7, bw, 28)
                    active = (key == "auto" and parent.auto_watch) or (key == parent.overlay)
                    arcade.draw_lbwh_rectangle_filled(*rect, theme.BG_PANEL_ALT)
                    arcade.draw_lbwh_rectangle_outline(*rect, theme.TEXT_CYAN if active else theme.BORDER_SUBTLE, 1.5)
                    arcade.draw_text(lbl, nx + bw * 0.5, nav_y + 15, theme.TEXT_LIGHT, 10, anchor_x="center")
                    parent._nav_rects.append((rect, key))
                    nx += bw + 8

                # --- Map Panel (Left 60%) ---
                map_w = int(w * 0.58)
                map_x = 12
                map_y = 12
                tab_h = 30
                map_h = nav_y - map_y - tab_h - 14

                tx = map_x
                for tkey, tlbl in (("sector", "SECTOR MAP"), ("system", "SYSTEM MAP"), ("surface", "SURFACE MAP")):
                    trect = (tx, map_y + map_h + 4, 132, tab_h - 2)
                    sel = parent.map_tab == tkey
                    arcade.draw_lbwh_rectangle_filled(*trect, theme.BG_PANEL_ALT if sel else theme.BG_PANEL)
                    arcade.draw_lbwh_rectangle_outline(*trect, theme.TEXT_CYAN if sel else theme.BORDER_SUBTLE, 2 if sel else 1)
                    arcade.draw_text(tlbl, tx + 66, map_y + map_h + 12, theme.TEXT_LIGHT if sel else theme.TEXT_MUTED, 10, anchor_x="center", bold=sel)
                    parent._tab_rects.append((trect, tkey))
                    tx += 140

                parent._map_hits = draw_map(st, parent.session.data, parent.map_tab, (map_x, map_y, map_w, map_h))

                # --- Right Card (Narrative + Explicit Recap + Options) ---
                card_x = map_x + map_w + 14
                card_w = w - card_x - 12
                card_y = 12
                card_h = nav_y - 24
                arcade.draw_lbwh_rectangle_filled(card_x, card_y, card_w, card_h, theme.BG_CARD)
                arcade.draw_lbwh_rectangle_outline(card_x, card_y, card_w, card_h, theme.BORDER_BRASS, 2)

                # Card Header
                hdr_h = 44
                hdr_y = card_y + card_h - hdr_h
                arcade.draw_lbwh_rectangle_filled(card_x, hdr_y, card_w, hdr_h, theme.BG_CARD_HEADER)
                arcade.draw_text(pr.title[:48], card_x + 14, hdr_y + 15, theme.TEXT_BRASS, 14, bold=True)

                opts = pr.options[:8]
                opt_h = 34
                gap = 6
                event_image = parent._event_image(pr.event_id)
                recap_h = 62
                recap_y = hdr_y - recap_h - 8
                body_floor_y = card_y + 260
                if event_image is not None:
                    option_top_y = card_y + 14 + max(0, len(opts) - 1) * (opt_h + gap)
                    body_floor_y = option_top_y + opt_h + 12
                    available_image_h = hdr_y - body_floor_y - 141
                    if available_image_h < 72:
                        opt_h = 31
                        gap = 5
                        option_top_y = card_y + 14 + max(0, len(opts) - 1) * (opt_h + gap)
                        body_floor_y = option_top_y + opt_h + 12
                        available_image_h = hdr_y - body_floor_y - 126
                    image_h = min((card_w - 28) * 9 / 16, max(0.0, available_image_h))
                    if image_h > 0:
                        image_w = image_h * 16 / 9
                        image_x = card_x + (card_w - image_w) * 0.5
                        image_top = hdr_y - 8
                        image_bottom = image_top - image_h
                        arcade.draw_texture_rect(
                            event_image[1],
                            arcade.LRBT(image_x, image_x + image_w, image_bottom, image_top),
                        )
                        recap_y = image_bottom - 8 - recap_h

                # Explicit WHAT JUST HAPPENED recap band
                arcade.draw_lbwh_rectangle_filled(card_x + 10, recap_y, card_w - 20, recap_h, theme.BG_RECAP)
                arcade.draw_lbwh_rectangle_outline(card_x + 10, recap_y, card_w - 20, recap_h, theme.BORDER_ACCENT, 1.2)
                arcade.draw_text("WHAT JUST HAPPENED:", card_x + 18, recap_y + recap_h - 17, theme.TEXT_DARK, 9, bold=True)
                recap_lines = textwrap.wrap(parent.last_recap, width=max(32, int((card_w - 38) / 6.7)))[:2]
                ry_txt = recap_y + recap_h - 33
                for ln in recap_lines:
                    arcade.draw_text(ln, card_x + 18, ry_txt, theme.TEXT_DARK, 10)
                    ry_txt -= 14

                # Prompt body
                body_y = recap_y - 18
                body_chars = max(32, int((card_w - 34) / 6.9))
                for para in pr.body.split("\n"):
                    for ln in textwrap.wrap(para, width=body_chars) or [""]:
                        if body_y < body_floor_y:
                            break
                        arcade.draw_text(ln, card_x + 14, body_y, theme.TEXT_DARK, 11)
                        body_y -= 15

                # Latest roll badge
                if st.last_rolls:
                    last_r = st.last_rolls[-1]
                    badge = f"Last Roll [{last_r.expr}] = {last_r.total} ({last_r.reason[:36]})"
                    arcade.draw_text(badge, card_x + 14, card_y + card_h - 120 - 62, theme.TEXT_CARD_MUTED, 9)

                # Options list (bottom-anchored cleanly so zero overlap)
                oy = card_y + 14 + (len(opts) - 1) * (opt_h + gap)
                for idx, opt in enumerate(opts, start=1):
                    rect = (card_x + 12, oy, card_w - 24, opt_h)
                    fill = (255, 255, 255) if opt.enabled else (222, 226, 232)
                    edge = theme.BORDER_SUBTLE if opt.enabled else (180, 188, 198)
                    arcade.draw_lbwh_rectangle_filled(*rect, fill)
                    arcade.draw_lbwh_rectangle_outline(*rect, edge, 1.5)
                    lbl_col = theme.TEXT_DARK if opt.enabled else theme.TEXT_CARD_MUTED
                    arcade.draw_text(f"[{idx}] {opt.label[:44]}", rect[0] + 10, oy + 18, lbl_col, 10, bold=opt.enabled)
                    if opt.detail:
                        arcade.draw_text(opt.detail[:56], rect[0] + 10, oy + 5, theme.TEXT_CARD_MUTED, 9)
                    if opt.enabled:
                        parent._option_rects.append((rect, opt.id))
                    oy -= opt_h + gap

                # Optional modal overlay
                if parent.overlay or st.outcome is not None:
                    self._draw_overlay(st, w, h)

            def _draw_overlay(self, st: Any, w: float, h: float) -> None:
                ow, oh = min(820, w - 80), min(540, h - 80)
                ox, oy = (w - ow) * 0.5, (h - oh) * 0.5
                arcade.draw_lbwh_rectangle_filled(0, 0, w, h, (6, 10, 18, 185))
                arcade.draw_lbwh_rectangle_filled(ox, oy, ow, oh, theme.BG_PANEL)
                arcade.draw_lbwh_rectangle_outline(ox, oy, ow, oh, theme.BORDER_BRASS, 2.5)

                if st.outcome is not None:
                    title = "VICTORY ACHIEVED" if st.outcome == "victory" else "CAMPAIGN DEFEAT"
                    text = st.outcome_reason
                elif parent.overlay == "cargo":
                    title = "CREW, STARSHIP & CARGO"
                    cargo_str = ", ".join(f"{k}: {v}" for k, v in st.ship.cargo.items()) or "Empty"
                    secret_str = ", ".join(f"{k}: {v}" for k, v in st.ship.secret_holds.items()) or "Empty"
                    crew_lines = [f"- {c.name} ({c.role.title()}) E:{c.current_endurance}/{c.max_endurance} M:{c.marksmanship} H:{c.hand_to_hand}" for c in st.crew]
                    text = (
                        f"Ship: {st.ship.name} | Hull: {st.ship.hull_hits}/{st.ship.max_hull} | HC: {st.ship.hypercharges}/{st.ship.max_hypercharges}\n"
                        f"Broken Systems: {', '.join(st.ship.broken_systems) or 'None'}\n"
                        f"ID Papers: {st.papers_type.upper()} | Caches Active: {len(st.caches)}\n\n"
                        f"Main Hold: {cargo_str}\nSecret Bays: {secret_str}\n\n"
                        "Crew:\n" + "\n".join(crew_lines)
                    )
                elif parent.overlay == "log":
                    title = "CAMPAIGN LOG (LATEST)"
                    text = "\n".join(f"D{e.day} H{e.hour} [{e.category}] {e.message}" for e in st.log[-22:])
                elif parent.overlay == "tables":
                    title = "QUICK RULES & TABLES (v1.1)"
                    text = (
                        "Hyperdrive Risk (r212c, fail if 1d6 <= risk):\n"
                        "  Surface +5 | Orbit/Station/Asteroid +4 | Deep Space (4 out) 0 | +1 per Hull hit\n"
                        "Hyperjump Costs (r212b): Single = 1 HC | Double = 3 HC | Triple = 5 HC\n"
                        "Surface Access (r204g): White=Any | Yellow=No Ship/Boat | Red=Foot/Comm | Purple=Ship/Boat/Shuttle\n"
                        "Loan (r203e): 300 S interest every 10-day week; missing triggers 30-day default.\n"
                        "Victory (r203f): Pay off full loan principal!\n"
                        "Stasis (r240): 1=Lost, 2=850k yrs die, 3-4=Broke, 5=Half cash, 6=Intact."
                    )
                else:
                    title = "SAVE / LOAD"
                    slots = parent.session.saves.list_slots()
                    text = "\n".join(
                        f"{sl.slot}: " + (f"Week {sl.week} Day {sl.day} ({sl.system}) {sl.cash:,} S" if sl.exists else "Empty")
                        for sl in slots
                    ) + "\n\nPress 1/2/3 to save slot, Esc to close."

                arcade.draw_text(title, ox + 22, oy + oh - 36, theme.TEXT_BRASS, 18, bold=True)
                y_ln = oy + oh - 68
                for para in text.split("\n"):
                    for ln in textwrap.wrap(para, width=88) or [""]:
                        if y_ln < oy + 36:
                            break
                        arcade.draw_text(ln, ox + 22, y_ln, theme.TEXT_LIGHT, 11)
                        y_ln -= 17
                hint = "Press M for Title Menu" if st.outcome is not None else "Press Esc or click anywhere to close"
                arcade.draw_text(hint, ox + ow * 0.5, oy + 14, theme.TEXT_MUTED, 11, anchor_x="center")

            def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
                if parent.overlay is not None:
                    parent.overlay = None
                    return
                for (rx, ry, rw, rh), key in parent._nav_rects:
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        parent.sound.play("ui_click")
                        if key == "auto":
                            parent.auto_watch = not parent.auto_watch
                        elif key == "undo":
                            parent.session.undo()
                        elif key == "sfx":
                            parent.sound.toggle()
                        elif key in ("cargo", "log", "tables", "save"):
                            parent.overlay = key
                        elif key == "menu":
                            from .title_view import TitleView  # noqa: PLC0415

                            self.window.show_view(TitleView(parent.session, parent.sound).as_arcade_view())
                        return
                for (rx, ry, rw, rh), tkey in parent._tab_rects:
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        parent.map_tab = tkey
                        return
                for (rx, ry, rw, rh), act_id in parent._option_rects:
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        parent._run_action(act_id, self)
                        return
                for hit in parent._map_hits:
                    if hit.action_id and ((x - hit.screen_x) ** 2 + (y - hit.screen_y) ** 2) <= (hit.radius + 4) ** 2:
                        parent._run_action(hit.action_id, self)
                        return

            def on_key_press(self, symbol: int, modifiers: int) -> None:
                st = parent.session.state
                if symbol == arcade.key.ESCAPE:
                    parent.overlay = None
                elif symbol == arcade.key.P:
                    parent.overlay = None if parent.overlay == "cargo" else "cargo"
                elif symbol == arcade.key.L:
                    parent.overlay = None if parent.overlay == "log" else "log"
                elif symbol == arcade.key.SLASH:
                    parent.overlay = None if parent.overlay == "tables" else "tables"
                elif symbol == arcade.key.S:
                    if parent.session.save_slot("slot1"):
                        parent.last_recap = "Saved campaign to slot1."
                elif symbol == arcade.key.M and st and st.outcome is not None:
                    from .title_view import TitleView  # noqa: PLC0415

                    self.window.show_view(TitleView(parent.session, parent.sound).as_arcade_view())
                elif arcade.key.KEY_1 <= symbol <= arcade.key.KEY_8:
                    idx = symbol - arcade.key.KEY_1
                    if idx < len(parent._option_rects):
                        parent._run_action(parent._option_rects[idx][1], self)

        return _View()
