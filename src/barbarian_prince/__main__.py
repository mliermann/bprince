"""Desktop entry point (`uv run bp-game`)."""

from __future__ import annotations

import arcade

from .app.session import GameSession
from .ui.theme import DEFAULT_HEIGHT, DEFAULT_WIDTH
from .ui.views.title_view import TitleView


def main() -> None:
    window = arcade.Window(
        DEFAULT_WIDTH,
        DEFAULT_HEIGHT,
        "Barbarian Prince — 1981 Solo Hex-Crawl",
        resizable=True,
    )
    window.set_minimum_size(1280, 720)
    session = GameSession()
    window.show_view(TitleView(session))
    arcade.run()


if __name__ == "__main__":
    main()
