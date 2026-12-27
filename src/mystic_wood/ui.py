"""Arcade 3.x client for the headless Mystic Wood session."""

from __future__ import annotations

import os
from pathlib import Path

import arcade

from .bots.policies import PolicyProfile
from .engine.board import COLUMNS, ROWS, Direction
from .engine.catalog import KNIGHTS
from .engine.session import MysticWoodSession, Seat
from .engine.state import GameState

WINDOW_WIDTH = 1200
WINDOW_HEIGHT = 820
CELL_WIDTH = 100
CELL_HEIGHT = 74
BOARD_X = 34
BOARD_Y = 78
PANEL_X = 570
TOKEN_COLORS = ((184, 56, 58), (55, 105, 184), (194, 154, 48), (83, 150, 102))
BACKGROUND = (27, 41, 34)
PARCHMENT = (223, 208, 164)
FOREST = (55, 91, 58)


def _assets_root() -> Path:
    configured = os.environ.get("MYSTIC_WOOD_ASSETS")
    return Path(configured).expanduser().resolve() if configured else Path(__file__).resolve().parents[2] / "assets" / "mystic_wood"


def run_arcade(*, seed: int = 0, players: int = 2, human_seats: int = 1, profile: str = "quest") -> None:
    window = arcade.Window(WINDOW_WIDTH, WINDOW_HEIGHT, "Mystic Wood", resizable=True)
    window.show_view(SetupView(seed, players, human_seats, profile))
    arcade.run()


class SetupView(arcade.View):
    def __init__(self, seed: int, players: int, human_seats: int, profile: str) -> None:
        super().__init__()
        self.seed = seed
        self.players = min(4, max(2, players))
        self.human_seats = min(self.players, max(0, human_seats))
        self.profiles = tuple(profile.value for profile in PolicyProfile)
        self.profile_index = self.profiles.index(profile) if profile in self.profiles else 0

    @property
    def profile(self) -> str:
        return self.profiles[self.profile_index]

    def on_draw(self) -> None:
        self.clear(BACKGROUND)
        center = self.window.width / 2
        arcade.draw_text("MYSTIC WOOD", center, self.window.height - 120, PARCHMENT, 36, anchor_x="center")
        arcade.draw_text("A procedural, headless-first game prototype", center, self.window.height - 166, PARCHMENT, 16, anchor_x="center")
        lines = (
            f"Players: {self.players}   (click to cycle 2–4)",
            f"Human seats: {self.human_seats}   (click to cycle; 0 = all-bot game)",
            f"Bot behavior: {self.profile}   (click to cycle)",
            "Start game",
        )
        for index, text in enumerate(lines):
            y = self.window.height - 280 - index * 76
            arcade.draw_lbwh_rectangle_filled(center - 260, y - 12, 520, 52, (67, 82, 63) if index < 3 else (103, 76, 44))
            arcade.draw_text(text, center, y + 5, PARCHMENT, 18, anchor_x="center")
        arcade.draw_text("All bot seats act automatically. Press P to pause/resume; click a legal adjacent area for a human seat.", center, 120, PARCHMENT, 14, anchor_x="center")

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        center = self.window.width / 2
        if center - 260 <= x <= center + 260:
            if self.window.height - 292 <= y <= self.window.height - 240:
                self.players = 2 + (self.players - 1) % 3
                self.human_seats = min(self.human_seats, self.players)
            elif self.window.height - 368 <= y <= self.window.height - 316:
                self.human_seats = (self.human_seats + 1) % (self.players + 1)
            elif self.window.height - 444 <= y <= self.window.height - 392:
                self.profile_index = (self.profile_index + 1) % len(self.profiles)
            elif self.window.height - 520 <= y <= self.window.height - 468:
                self.window.show_view(GameView(self._make_session()))

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        if symbol == arcade.key.ENTER:
            self.window.show_view(GameView(self._make_session()))

    def _make_session(self) -> MysticWoodSession:
        ordered = list(KNIGHTS)
        seats = tuple(
            Seat(
                knight.id,
                self.profile,
                human=index < self.human_seats,
            )
            for index, knight in enumerate(ordered[: self.players])
        )
        return MysticWoodSession(seats, seed=self.seed)


class GameView(arcade.View):
    def __init__(self, session: MysticWoodSession) -> None:
        super().__init__()
        self.session = session
        self.paused = False
        self.bot_delay = 0.35
        self.elapsed = 0.0
        self.assets_root = _assets_root()
        self.tile_textures: dict[str, arcade.Texture] = {}
        self.token_sprites: dict[str, arcade.Sprite] = {}
        self.status = session.last_event

    def on_update(self, delta_time: float) -> None:
        if self.paused or self.session.state.outcome:
            return
        seat = self.session.seats[self.session.state.active_index]
        if seat.human:
            return
        self.elapsed += delta_time
        if self.elapsed >= self.bot_delay:
            self.elapsed = 0.0
            self.session.advance_bot()
            self.status = self.session.last_event

    def on_draw(self) -> None:
        self.clear(BACKGROUND)
        state = self.session.state
        self._draw_board(state)
        self._draw_panel(state)

    def _draw_board(self, state: GameState) -> None:
        legal = set(state.board.legal_neighbors(state.active_knight.position))
        for row in range(ROWS):
            for column in range(COLUMNS):
                coord = row, column
                tile = state.board.tiles[coord]
                x = BOARD_X + column * CELL_WIDTH
                y = BOARD_Y + (ROWS - 1 - row) * CELL_HEIGHT
                color = PARCHMENT if tile.revealed else FOREST
                special = tile.id in {"castle", "cave", "chapel", "fountain", "island", "palace", "sacred-grove", "tower", "earthly-gate", "enchanted-gate"}
                if tile.revealed and special:
                    color = (191, 169, 105)
                arcade.draw_lbwh_rectangle_filled(x, y, CELL_WIDTH - 3, CELL_HEIGHT - 3, color)
                texture = self._tile_texture(tile.id) if tile.revealed else None
                if texture:
                    sprite = arcade.Sprite(texture)
                    sprite.center_x = x + (CELL_WIDTH - 3) / 2
                    sprite.center_y = y + (CELL_HEIGHT - 3) / 2
                    sprite.width, sprite.height = CELL_WIDTH - 5, CELL_HEIGHT - 5
                    sprite.draw()
                else:
                    if tile.revealed:
                        self._draw_paths(tile.id, tile.oriented_paths, x, y, True)
                        arcade.draw_text(tile.id.replace("-", " "), x + 5, y + 5, (50, 43, 29), 9, width=CELL_WIDTH - 10)
                    else:
                        arcade.draw_text("unexplored", x + 5, y + 5, (221, 224, 197), 9)
                if coord in legal and self.session.seats[state.active_index].human:
                    arcade.draw_lbwh_rectangle_outline(x, y, CELL_WIDTH - 3, CELL_HEIGHT - 3, (245, 212, 96), 3)
                for seat_index, knight in enumerate(state.knights):
                    if knight.position == coord:
                        token = self._token(knight.id)
                        if token:
                            token.center_x = x + CELL_WIDTH / 2
                            token.center_y = y + CELL_HEIGHT / 2
                            token.width = token.height = 26
                            token.draw()
                        else:
                            arcade.draw_circle_filled(x + CELL_WIDTH / 2, y + CELL_HEIGHT / 2, 12, TOKEN_COLORS[seat_index])
                            arcade.draw_text(knight.name[0], x + CELL_WIDTH / 2, y + CELL_HEIGHT / 2 - 6, (255, 255, 255), 12, anchor_x="center")
        arcade.draw_text("ENCHANTED WOOD", BOARD_X, self.window.height - 38, (182, 199, 185), 13)
        arcade.draw_text("EARTHLY WOOD", BOARD_X, 42, (182, 199, 185), 13)

    def _draw_paths(self, tile_id: str, paths: Direction, x: float, y: float, revealed: bool) -> None:
        center_x, center_y = x + CELL_WIDTH / 2, y + CELL_HEIGHT / 2
        edge_points = {
            Direction.NORTH: (center_x, y + CELL_HEIGHT - 3),
            Direction.EAST: (x + CELL_WIDTH - 3, center_y),
            Direction.SOUTH: (center_x, y),
            Direction.WEST: (x, center_y),
        }
        color = (124, 93, 60) if revealed else (84, 126, 83)
        for direction, (edge_x, edge_y) in edge_points.items():
            if paths & direction:
                arcade.draw_line(center_x, center_y, edge_x, edge_y, color, 5)

    def _draw_panel(self, state: GameState) -> None:
        arcade.draw_lbwh_rectangle_filled(PANEL_X, 0, self.window.width - PANEL_X, self.window.height, (40, 49, 39))
        knight = state.active_knight
        seat = self.session.seats[state.active_index]
        y = self.window.height - 54
        lines = [
            f"Turn {state.turn}  |  {knight.name} ({'human' if seat.human else seat.policy_profile})",
            f"Quest: {knight.quest}   Strength {knight.strength}   Prowess {knight.prowess}",
            f"Companions: {', '.join(knight.companions) or 'none'}",
            f"Things: {', '.join(knight.items) or 'none'}",
            f"Rescue obligations: {', '.join(knight.obligations) or 'none'}",
            f"Cards left: {len(self.session.draw_pile)}   |   Explored: {sum(tile.revealed for tile in state.board.tiles.values())}/45",
            "",
            "Latest event:",
            self.status,
            "Click an adjacent tile to move.",
            "R resumes a tied challenge with dice.",
            "",
            "Seats:",
        ]
        for index, line in enumerate(lines):
            arcade.draw_text(line, PANEL_X + 22, y - index * 31, PARCHMENT, 14, width=self.window.width - PANEL_X - 40)
        log_y = y - len(lines) * 31
        for index, entry in enumerate(reversed(state.log[-12:])):
            arcade.draw_text(str(entry.get("type", "event")).replace("_", " "), PANEL_X + 22, log_y - index * 24, (186, 192, 167), 11)
        for index, player in enumerate(state.knights):
            label = "human" if self.session.seats[index].human else self.session.seats[index].policy_profile
            arcade.draw_text(f"{player.name}: {label}", PANEL_X + 22, 230 - index * 25, PARCHMENT, 12)
        arcade.draw_text("P pause  |  ESC setup", PANEL_X + 22, 30, PARCHMENT, 12)
        if self.paused:
            arcade.draw_text("PAUSED", PANEL_X + 22, 270, (247, 211, 108), 22)

    def _tile_texture(self, tile_id: str) -> arcade.Texture | None:
        path = self.assets_root / "maps" / f"{tile_id}.png"
        if not path.is_file():
            return None
        if tile_id not in self.tile_textures:
            self.tile_textures[tile_id] = arcade.load_texture(path)
        return self.tile_textures[tile_id]

    def _token(self, knight_id: str) -> arcade.Sprite | None:
        path = self.assets_root / "tokens" / f"{knight_id}.png"
        if not path.is_file():
            return None
        if knight_id not in self.token_sprites:
            self.token_sprites[knight_id] = arcade.Sprite(path)
        return self.token_sprites[knight_id]

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.paused or self.session.state.outcome:
            return
        state = self.session.state
        if not self.session.seats[state.active_index].human:
            return
        column = int((x - BOARD_X) // CELL_WIDTH)
        row = ROWS - 1 - int((y - BOARD_Y) // CELL_HEIGHT)
        destination = (row, column)
        if 0 <= row < ROWS and 0 <= column < COLUMNS and destination in state.board.legal_neighbors(state.active_knight.position):
            self.session.move_active(destination)
            self.session.finish_turn()
            self.status = self.session.last_event

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        if symbol == arcade.key.P:
            self.paused = not self.paused
        elif (
            symbol == arcade.key.R
            and self.session.state.pending_challenge is not None
            and self.session.state.pending_challenge.knight_id == self.session.state.active_knight.id
            and self.session.seats[self.session.state.active_index].human
        ):
            self.session.resume_active_challenge()
            self.status = self.session.last_event
        elif symbol == arcade.key.ESCAPE:
            self.window.show_view(SetupView(self.session.seed, len(self.session.seats), sum(seat.human for seat in self.session.seats), self.session.seats[0].policy_profile))
        elif symbol in (arcade.key.PLUS, arcade.key.EQUAL):
            self.bot_delay = max(0.05, self.bot_delay / 1.5)
        elif symbol == arcade.key.MINUS:
            self.bot_delay = min(2.0, self.bot_delay * 1.5)
