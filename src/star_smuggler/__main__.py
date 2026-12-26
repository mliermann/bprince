"""Arcade 3.x desktop entry point for Star Smuggler (ss-game)."""

from __future__ import annotations

from .app.session import GameSession
from .ui import theme
from .ui.audio import SoundManager
from .ui.views.title_view import TitleView


def main() -> None:
    import arcade  # noqa: PLC0415

    window = arcade.Window(theme.WINDOW_WIDTH, theme.WINDOW_HEIGHT, "Star Smuggler — Pavonis Sector", resizable=True)
    session = GameSession()
    sound = SoundManager(enabled=session.profile.sfx_enabled)
    window.show_view(TitleView(session, sound).as_arcade_view())
    arcade.run()


if __name__ == "__main__":
    main()
