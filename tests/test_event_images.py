from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import arcade
from PIL import Image

from barbarian_prince.engine.data_loader import load_game_data as load_barbarian_prince_data
from barbarian_prince.engine.state import GameState, LogEntry, Prompt, PromptOption
from barbarian_prince.ui.views.main_game_view import MainGameView as BarbarianPrinceView
from star_smuggler.engine.data_loader import load_game_data as load_star_smuggler_data
from star_smuggler.engine.engine import GameEngine
from star_smuggler.engine.state import Prompt as StarSmugglerPrompt
from star_smuggler.engine.state import PromptOption as StarSmugglerPromptOption
from star_smuggler.ui.views.main_game_view import MainGameView as StarSmugglerView


class TestEventImageData(unittest.TestCase):
    def test_every_catalog_event_has_a_valid_image(self) -> None:
        barbarian_prince = load_barbarian_prince_data()
        star_smuggler = load_star_smuggler_data()
        games = (
            (barbarian_prince, barbarian_prince.events_catalog["events"]),
            (star_smuggler, star_smuggler.events),
        )
        for data, events in games:
            with self.subTest(game=type(data).__name__):
                for event_id in events:
                    image_path = data.event_image_path(event_id)
                    self.assertIsNotNone(image_path, event_id)
                    assert image_path is not None
                    with Image.open(image_path) as image:
                        self.assertEqual(image.size, (640, 360))
                        self.assertEqual(image.mode, "L")

    def test_unknown_and_unsafe_event_ids_do_not_resolve(self) -> None:
        for data in (load_barbarian_prince_data(), load_star_smuggler_data()):
            self.assertIsNone(data.event_image_path("unknown-event"))
            self.assertIsNone(data.event_image_path("../e001"))


class TestEventImageUIHandlers(unittest.TestCase):
    def test_barbarian_prince_lower_panel_fits_six_party_rows(self) -> None:
        view = object.__new__(BarbarianPrinceView)
        view.window = SimpleNamespace(width=1280)
        _card_x, card_y, _card_w, _card_h = view._upper_card_geom(1280, 900)
        lower_panel_h = min(card_y - 18, 160.0)
        visible_rows = sum(
            1 for index in range(6) if 12 + lower_panel_h - 34 - index * 21 >= 20
        )

        self.assertEqual(lower_panel_h, 160.0)
        self.assertEqual(visible_rows, 6)

    def test_barbarian_prince_card_centers_image_before_event_recap(self) -> None:
        data = load_barbarian_prince_data()
        state = GameState()
        state.pending_prompt = Prompt(
            kind="choice",
            title="The Adventure Begins",
            text="The party encounters a new situation.",
            ref_id="e001",
            options=[PromptOption(id="continue", label="Continue")],
        )
        state.recent_events = [LogEntry(day=1, message="The journey begins.", ref_id="e001", category="event")]
        view = object.__new__(BarbarianPrinceView)
        view.session = SimpleNamespace(state=state, engine=SimpleNamespace(data=data))
        view.window = SimpleNamespace(width=1280)
        view.panel_scroll = 0
        view._event_image_textures = {}
        draw_order: list[str] = []

        with (
            patch("barbarian_prince.ui.views.main_game_view.arcade.load_texture", return_value=object()),
            patch(
                "barbarian_prince.ui.views.main_game_view.arcade.LRBT",
                side_effect=lambda *bounds: bounds,
            ) as make_bounds,
            patch(
                "barbarian_prince.ui.views.main_game_view.arcade.draw_texture_rect",
                side_effect=lambda *_args: draw_order.append("image"),
            ),
            patch(
                "barbarian_prince.ui.views.main_game_view.arcade.draw_text",
                side_effect=lambda text, *_args, **_kwargs: draw_order.append(str(text)),
            ),
            patch("barbarian_prince.ui.views.main_game_view.arcade.draw_lbwh_rectangle_filled"),
            patch("barbarian_prince.ui.views.main_game_view.arcade.draw_lbwh_rectangle_outline"),
            patch("barbarian_prince.ui.views.main_game_view.arcade.draw_line"),
        ):
            view._draw_upper_card(1280, 900)

        card_x, _card_y, card_w, _card_h = view._upper_card_geom(1280, 900)
        left, right, bottom, top = make_bounds.call_args.args
        self.assertAlmostEqual((left + right) / 2, card_x + card_w / 2)
        self.assertAlmostEqual((right - left) / (top - bottom), 16 / 9)
        self.assertLess(draw_order.index("image"), draw_order.index("WHAT JUST HAPPENED:"))

    def test_barbarian_prince_prompt_image_is_loaded_and_cached(self) -> None:
        data = load_barbarian_prince_data()
        view = object.__new__(BarbarianPrinceView)
        view.session = SimpleNamespace(engine=SimpleNamespace(data=data))
        view._event_image_textures = {}
        texture = object()

        with patch(
            "barbarian_prince.ui.views.main_game_view.arcade.load_texture",
            return_value=texture,
        ) as load_texture:
            self.assertIs(view._event_image_texture("e001"), texture)
            self.assertIs(view._event_image_texture("e001"), texture)

        load_texture.assert_called_once_with(str(data.event_image_path("e001")))

    def test_star_smuggler_prompt_image_is_loaded_and_cached(self) -> None:
        data = load_star_smuggler_data()
        view = object.__new__(StarSmugglerView)
        load_texture = MagicMock(return_value=object())
        view._arcade = SimpleNamespace(load_texture=load_texture)
        view.session = SimpleNamespace(data=data)
        view._event_image_textures = {}

        first = view._event_image("e001")
        second = view._event_image("e001")

        self.assertIsNotNone(first)
        self.assertEqual(first, second)
        assert first is not None
        load_texture.assert_called_once_with(str(first[0]))

    def test_star_smuggler_card_centers_image_above_recap(self) -> None:
        data = load_star_smuggler_data()
        state = GameEngine(data).new_game(seed=7).state
        parent = object.__new__(StarSmugglerView)
        parent._arcade = arcade
        parent.session = SimpleNamespace(
            data=data,
            state=state,
            prompt=StarSmugglerPrompt(
                kind="choice",
                title="A New Encounter",
                body="The crew faces a new situation.",
                event_id="e001",
                options=[StarSmugglerPromptOption(id="continue", label="Continue")],
            ),
        )
        parent.sound = SimpleNamespace(enabled=False)
        parent.auto_watch = False
        parent.auto_timer = 0.0
        parent.map_tab = "surface"
        parent.overlay = None
        parent.last_recap = "The crew reaches a new destination."
        parent._map_hits = []
        parent._option_rects = []
        parent._nav_rects = []
        parent._tab_rects = []
        parent._event_image_textures = {}

        class HeadlessView:
            pass

        with patch.object(arcade, "View", HeadlessView):
            game_view = parent.as_arcade_view()
        game_view.window = SimpleNamespace(width=1280, height=900)
        game_view.clear = lambda *_args: None
        draw_order: list[str] = []

        with (
            patch("star_smuggler.ui.views.main_game_view.draw_map", return_value=[]),
            patch.object(arcade, "load_texture", return_value=object()),
            patch.object(arcade, "LRBT", side_effect=lambda *bounds: bounds) as make_bounds,
            patch.object(
                arcade,
                "draw_texture_rect",
                side_effect=lambda *_args: draw_order.append("image"),
            ),
            patch.object(
                arcade,
                "draw_text",
                side_effect=lambda text, *_args, **_kwargs: draw_order.append(str(text)),
            ),
            patch.object(arcade, "draw_lbwh_rectangle_filled"),
            patch.object(arcade, "draw_lbwh_rectangle_outline"),
            patch.object(arcade, "draw_line"),
        ):
            game_view.on_draw()

        left, right, bottom, top = make_bounds.call_args.args
        card_x = 12 + int(1280 * 0.58) + 14
        card_w = 1280 - card_x - 12
        self.assertAlmostEqual((left + right) / 2, card_x + card_w / 2)
        self.assertAlmostEqual((right - left) / (top - bottom), 16 / 9)
        self.assertLess(draw_order.index("image"), draw_order.index("WHAT JUST HAPPENED:"))


if __name__ == "__main__":
    unittest.main()
