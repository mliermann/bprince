"""Board coordinates, transport pairs, and path-aware movement."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntFlag

Coord = tuple[int, int]
ROWS = 9
COLUMNS = 5
ENCHANTED_GATE: Coord = (0, 2)
TOWER: Coord = (4, 2)
EARTHLY_GATE: Coord = (8, 2)


class Direction(IntFlag):
    NORTH = 1
    EAST = 2
    SOUTH = 4
    WEST = 8

    @property
    def opposite(self) -> Direction:
        return {
            Direction.NORTH: Direction.SOUTH,
            Direction.EAST: Direction.WEST,
            Direction.SOUTH: Direction.NORTH,
            Direction.WEST: Direction.EAST,
        }[self]

    @property
    def delta(self) -> Coord:
        return {
            Direction.NORTH: (-1, 0),
            Direction.EAST: (0, 1),
            Direction.SOUTH: (1, 0),
            Direction.WEST: (0, -1),
        }[self]


_DIRECTIONS = tuple(Direction)


@dataclass(frozen=True)
class Tile:
    id: str
    paths: Direction
    revealed: bool = False
    fixed: bool = False
    rotatable: bool = False
    rotation: int = 0

    @property
    def oriented_paths(self) -> Direction:
        if self.rotation % 360 == 0:
            return self.paths
        rotated = Direction(0)
        for direction in _DIRECTIONS:
            if self.paths & direction:
                rotated |= _rotate_180(direction)
        return rotated

    def rotate_180(self) -> Tile:
        if not self.rotatable or self.fixed:
            raise ValueError(f"Tile {self.id!r} cannot be rotated.")
        return Tile(
            id=self.id,
            paths=self.paths,
            revealed=self.revealed,
            fixed=self.fixed,
            rotatable=self.rotatable,
            rotation=(self.rotation + 180) % 360,
        )


def _rotate_180(direction: Direction) -> Direction:
    return {
        Direction.NORTH: Direction.SOUTH,
        Direction.EAST: Direction.WEST,
        Direction.SOUTH: Direction.NORTH,
        Direction.WEST: Direction.EAST,
    }[direction]


@dataclass(frozen=True)
class Board:
    """A 9×5 coordinate grid; tile identity is independent of coordinate."""

    tiles: Mapping[Coord, Tile]

    def __post_init__(self) -> None:
        expected = {(row, column) for row in range(ROWS) for column in range(COLUMNS)}
        if set(self.tiles) != expected:
            raise ValueError(f"Board must define all {ROWS * COLUMNS} coordinates.")
        ids = [tile.id for tile in self.tiles.values()]
        if len(ids) != len(set(ids)):
            raise ValueError("Each physical tile must have a unique id.")
        for coord, fixed in (
            (ENCHANTED_GATE, "enchanted-gate"),
            (TOWER, "tower"),
            (EARTHLY_GATE, "earthly-gate"),
        ):
            tile = self.tiles[coord]
            if tile.id != fixed or not tile.fixed or not tile.revealed:
                raise ValueError(f"{fixed} must be fixed and face up at {coord}.")

    def neighbor(self, coord: Coord, direction: Direction) -> Coord | None:
        row, column = coord
        delta_row, delta_column = direction.delta
        neighbor = row + delta_row, column + delta_column
        return neighbor if neighbor in self.tiles else None

    def connected(self, origin: Coord, destination: Coord) -> bool:
        direction = direction_between(origin, destination)
        if direction is None:
            return False
        source_tile = self.tiles[origin]
        target_tile = self.tiles[destination]
        return bool(
            source_tile.oriented_paths & direction
            and target_tile.oriented_paths & direction.opposite
        )

    def legal_neighbors(self, origin: Coord) -> tuple[Coord, ...]:
        return tuple(
            neighbor
            for direction in _DIRECTIONS
            if (neighbor := self.neighbor(origin, direction)) is not None
            and self.connected(origin, neighbor)
        )


def direction_between(origin: Coord, destination: Coord) -> Direction | None:
    for direction in _DIRECTIONS:
        row_delta, column_delta = direction.delta
        if (origin[0] + row_delta, origin[1] + column_delta) == destination:
            return direction
    return None


def map_number_coordinates() -> dict[int, tuple[Coord, ...]]:
    """Return printed area-number coordinates from the supplied board diagram."""
    number_rows = (
        (1, 2, None, 3, 4),
        (9, 8, 7, 6, 5),
        (10, 11, 12, 13, 14),
        (19, 18, 17, 16, 15),
        (20, 21, None, 21, 20),
        (15, 16, 17, 18, 19),
        (14, 13, 12, 11, 10),
        (5, 6, 7, 8, 9),
        (4, 3, None, 2, 1),
    )
    coordinates: dict[int, list[Coord]] = {}
    for row, values in enumerate(number_rows):
        for column, number in enumerate(values):
            if number is not None:
                coordinates.setdefault(number, []).append((row, column))
    return {number: tuple(coords) for number, coords in coordinates.items()}


def transport_destination(coord: Coord) -> Coord:
    if coord == ENCHANTED_GATE:
        return EARTHLY_GATE
    if coord == EARTHLY_GATE:
        return ENCHANTED_GATE
    coordinates_by_number = map_number_coordinates()
    number = next(
        (number for number, coords in coordinates_by_number.items() if coord in coords),
        None,
    )
    if number is None:
        raise ValueError(f"Coordinate {coord} has no transport counterpart.")
    counterparts = tuple(
        counterpart for counterpart in coordinates_by_number[number] if counterpart != coord
    )
    if len(counterparts) != 1:
        raise ValueError(f"Area number {number} has no printed counterpart.")
    return counterparts[0]
