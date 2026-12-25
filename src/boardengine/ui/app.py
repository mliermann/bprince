"""Arcade 3.3 application launcher entrypoint for boardengine."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import arcade

from ..engine import GenericEngine, GenericSession
from ..pack import load_pack
from .host_view import GenericHostView
from .launcher_view import LauncherView


def launch_ui(
    pack_path: str | Path | None = None,
    seed: int = 1,
    overlays: list[str] | None = None,
    autoplay: bool = False,
) -> int:
    """Launch the Arcade window with LauncherView or directly into GenericHostView."""
    try:
        window = arcade.Window(1440, 900, "Board Engine (Arcade 3.3)", resizable=True)
    except Exception as exc:
        print(f"Error initializing Arcade window (headless or missing display): {exc}")
        return 1

    def _start_game(path: str | Path, game_seed: int, is_auto: bool) -> None:
        try:
            pack = load_pack(path, overlays=overlays)
            engine = GenericEngine(pack)
            session = GenericSession(engine, Path.cwd() / "saves")
            session.new_game(seed=game_seed)
            view = GenericHostView(session, autoplay=is_auto)
            window.show_view(view)
        except Exception as exc:
            print(f"Failed to load pack {path}: {exc}")

    if pack_path:
        _start_game(Path(pack_path), seed, autoplay)
    else:
        window.show_view(LauncherView(_start_game))

    try:
        arcade.run()
        return 0
    except Exception:
        return 1


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    p_path = args[0] if args else None
    return launch_ui(pack_path=p_path)


if __name__ == "__main__":
    raise SystemExit(main())
