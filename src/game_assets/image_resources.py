"""Validated lookup for optional per-game custom PNG resources."""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def default_assets_root() -> Path:
    """Return the repository's shared assets directory."""
    return Path(__file__).resolve().parents[2] / "assets"


class ImageResourceCatalog:
    """Resolve manifest overrides while leaving fallback selection to each renderer."""

    def __init__(self, game_id: str, asset_root: Path | None = None) -> None:
        if re.fullmatch(r"[a-z0-9_-]+", game_id) is None:
            raise ValueError(f"Invalid game ID: {game_id!r}")

        self.asset_root = (asset_root or default_assets_root()).resolve()
        self.game_root = (self.asset_root / "custom" / game_id).resolve()
        manifest_path = self.game_root / "images.json"
        self._images: dict[str, Path] = {}
        if not manifest_path.exists():
            return
        if not manifest_path.is_file():
            raise ValueError(f"Image manifest is not a regular file: {manifest_path}")

        try:
            document: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid image manifest {manifest_path}: {exc}") from exc

        if not isinstance(document, dict) or type(document.get("version")) is not int or document["version"] != 1:
            raise ValueError(f"Image manifest {manifest_path} must have integer version 1")
        images = document.get("images")
        if not isinstance(images, dict):
            raise ValueError(f"Image manifest {manifest_path} must contain an 'images' object")

        for key, relative_path in images.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"Image manifest {manifest_path} contains an empty or invalid resource key")
            if not isinstance(relative_path, str) or not relative_path:
                raise ValueError(f"Image resource {key!r} in {manifest_path} must have a non-empty path")
            if "\\" in relative_path:
                raise ValueError(f"Image resource {key!r} must use '/' path separators")

            posix_path = PurePosixPath(relative_path)
            path_parts = relative_path.split("/")
            if posix_path.is_absolute() or ":" in relative_path or any(
                part in {"", ".", ".."} for part in path_parts
            ):
                raise ValueError(f"Image resource {key!r} has an unsafe path: {relative_path!r}")
            if posix_path.suffix.lower() != ".png":
                raise ValueError(f"Image resource {key!r} must reference a .png file")

            image_path = (self.game_root / Path(*posix_path.parts)).resolve()
            if not image_path.is_relative_to(self.game_root):
                raise ValueError(f"Image resource {key!r} escapes its custom resource directory")
            if not image_path.is_file():
                raise FileNotFoundError(f"Image resource {key!r} does not exist: {image_path}")
            with image_path.open("rb") as image_file:
                if image_file.read(len(PNG_SIGNATURE)) != PNG_SIGNATURE:
                    raise ValueError(f"Image resource {key!r} is not a PNG file: {image_path}")
            self._images[key] = image_path

    def resolve(self, key: str, fallback: Path | None = None) -> Path | None:
        """Return the custom resource, otherwise an existing renderer-provided fallback."""
        custom_path = self._images.get(key)
        if custom_path is not None:
            return custom_path
        if fallback is not None and fallback.is_file():
            return fallback
        return None
