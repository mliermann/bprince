from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import arcade

from barbarian_prince.engine.hexgrid import HexInfo, HexMap
from barbarian_prince.ui.map_renderer import HexMapRenderer
from game_assets import ImageResourceCatalog
from game_assets.image_resources import PNG_SIGNATURE
from star_smuggler.engine.data_loader import load_game_data
from star_smuggler.engine.engine import GameEngine
from star_smuggler.ui.map_renderer import compute_map_hits, draw_map


def _write_manifest(asset_root: Path, game_id: str, images: dict[str, str]) -> Path:
    game_root = asset_root / "custom" / game_id
    game_root.mkdir(parents=True, exist_ok=True)
    manifest = game_root / "images.json"
    manifest.write_text(json.dumps({"version": 1, "images": images}), encoding="utf-8")
    return game_root


class TestImageResourceCatalog(unittest.TestCase):
    def test_optional_manifest_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_root = Path(tmp)
            fallback = asset_root / "tiles" / "forest.png"
            fallback.parent.mkdir()
            fallback.write_bytes(PNG_SIGNATURE)
            catalog = ImageResourceCatalog("barbarian_prince", asset_root)

            self.assertEqual(catalog.resolve("tile.terrain.forest", fallback), fallback)
            self.assertIsNone(catalog.resolve("token.prince"))

    def test_custom_override_resolves_inside_game_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_root = Path(tmp)
            game_root = _write_manifest(
                asset_root,
                "barbarian_prince",
                {"tile.terrain.forest": "tiles/woodland.png"},
            )
            image = game_root / "tiles" / "woodland.png"
            image.parent.mkdir()
            image.write_bytes(PNG_SIGNATURE)

            catalog = ImageResourceCatalog("barbarian_prince", asset_root)

            self.assertEqual(catalog.resolve("tile.terrain.forest"), image)

    def test_rejects_path_traversal_and_missing_images(self) -> None:
        for image_path, error in (("../outside.png", ValueError), ("tiles/missing.png", FileNotFoundError)):
            with self.subTest(image_path=image_path), tempfile.TemporaryDirectory() as tmp:
                asset_root = Path(tmp)
                _write_manifest(asset_root, "barbarian_prince", {"token.prince": image_path})

                with self.assertRaises(error):
                    ImageResourceCatalog("barbarian_prince", asset_root)

    def test_rejects_invalid_manifest_and_non_png_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_root = Path(tmp)
            game_root = _write_manifest(asset_root, "barbarian_prince", {"token.prince": "prince.png"})
            image = game_root / "prince.png"
            image.write_bytes(b"not a png")

            with self.assertRaisesRegex(ValueError, "not a PNG"):
                ImageResourceCatalog("barbarian_prince", asset_root)

            (game_root / "images.json").write_text("{invalid", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid image manifest"):
                ImageResourceCatalog("barbarian_prince", asset_root)


class TestStarSmugglerCustomMapImages(unittest.TestCase):
    def test_custom_background_and_node_images_preserve_hit_targets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_root = Path(tmp)
            game_root = _write_manifest(
                asset_root,
                "star_smuggler",
                {
                    "background.sector": "backgrounds/sector.png",
                    "tile.system.default": "tiles/system.png",
                    "token.duke": "tokens/duke.png",
                },
            )
            images = (
                game_root / "backgrounds" / "sector.png",
                game_root / "tiles" / "system.png",
                game_root / "tokens" / "duke.png",
            )
            for image in images:
                image.parent.mkdir(parents=True, exist_ok=True)
                image.write_bytes(PNG_SIGNATURE)

            data = load_game_data()
            state = GameEngine(data).new_game(seed=7).state
            resources = ImageResourceCatalog("star_smuggler", asset_root)
            rect = (12.0, 12.0, 742.0, 606.0)
            expected_hits, _ = compute_map_hits(state, data, "sector", rect)

            with (
                patch("star_smuggler.ui.map_renderer._load_image_texture", side_effect=lambda path: path) as loader,
                patch.object(arcade, "draw_texture_rect"),
                patch.object(arcade, "draw_lbwh_rectangle_filled"),
                patch.object(arcade, "draw_lbwh_rectangle_outline"),
                patch.object(arcade, "draw_circle_filled"),
                patch.object(arcade, "draw_circle_outline"),
                patch.object(arcade, "draw_line"),
                patch.object(arcade, "draw_text"),
            ):
                actual_hits = draw_map(state, data, "sector", rect, resources)

            self.assertEqual([hit.node_id for hit in actual_hits], [hit.node_id for hit in expected_hits])
            loaded_paths = {Path(call.args[0]) for call in loader.call_args_list}
            self.assertTrue(set(images).issubset(loaded_paths))


class TestBarbarianPrinceCustomMapImages(unittest.TestCase):
    def test_hex_terrain_icons_and_prince_use_custom_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_root = Path(tmp)
            game_root = _write_manifest(
                asset_root,
                "barbarian_prince",
                {
                    "tile.hex.0101": "tiles/hex.png",
                    "tile.terrain.forest": "tiles/forest.png",
                    "icon.site.town": "icons/town.png",
                    "icon.feature.oasis": "icons/oasis.png",
                    "token.prince": "tokens/prince.png",
                },
            )
            images = (
                game_root / "tiles" / "hex.png",
                game_root / "tiles" / "forest.png",
                game_root / "icons" / "town.png",
                game_root / "icons" / "oasis.png",
                game_root / "tokens" / "prince.png",
            )
            for image in images:
                image.parent.mkdir(parents=True, exist_ok=True)
                image.write_bytes(PNG_SIGNATURE)

            hex_map = HexMap(
                hexes={
                    "0101": HexInfo("0101", 1, 1, "forest"),
                    "0201": HexInfo("0201", 2, 1, "forest", structures=("town",)),
                    "0301": HexInfo("0301", 3, 1, "hills", has_oasis=True),
                },
                rivers=[],
                roads=[],
                width=3,
                height=1,
            )
            with (
                patch.object(arcade, "SpriteList", side_effect=MagicMock),
                patch.object(arcade, "Sprite", side_effect=MagicMock),
                patch.object(arcade, "load_texture", side_effect=lambda path: path) as loader,
            ):
                HexMapRenderer(hex_map, asset_root=asset_root)

            loaded_paths = {Path(call.args[0]) for call in loader.call_args_list}
            self.assertEqual(loaded_paths, set(images))


if __name__ == "__main__":
    unittest.main()
