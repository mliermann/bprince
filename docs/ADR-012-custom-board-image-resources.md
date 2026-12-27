# ADR-012: Custom Board Image Resources

| Field | Value |
|---|---|
| **ADR ID** | ADR-012 |
| **Title** | Versioned custom image resources for Barbarian Prince and Star Smuggler |
| **Status** | Accepted |
| **Date** | 2026-12-27 |
| **Context Repo** | `mliermann/barbarian-prince` |
| **Related Code** | `src/game_assets/image_resources.py`, both games' `ui/map_renderer.py` |

## Context

*Barbarian Prince* currently loads generated PNG terrain tiles, site icons, and a Prince token from `assets/tiles/` and `assets/icons/`. Its generator is `scripts/generate_assets.py`. *Star Smuggler* draws its sector, system, and surface maps using Arcade primitives and text; its Duke and ship markers are text labels. Both renderers are game-specific and do not have a user-facing way to replace those visuals.

Custom artwork must be selectable without changing game rules or replacing the existing fallback visuals. It must support both semantic terrain art and map/player markers, preserve existing click geometry and overlays, be safe to resolve from disk, and be testable without creating an Arcade window.

## Decision

Use an optional, versioned per-game `images.json` manifest and a shared path resolver. Keep existing generated or vector art as the fallback when a custom key is absent. A listed-but-missing or invalid custom file is an explicit configuration error; it must not silently fall back.

The custom resource root is:

```text
assets/custom/<game_id>/
```

where `<game_id>` is `barbarian_prince` or `star_smuggler`. Image paths in the manifest are relative to that directory, use `/` separators, and may not escape it.

### Manifest format

`images.json` is UTF-8 JSON:

```json
{
  "version": 1,
  "images": {
    "tile.terrain.forest": "tiles/forest.png",
    "tile.hex.1008": "tiles/hexes/1008.png",
    "token.prince": "tokens/prince.png"
  }
}
```

- `version` is the integer `1`.
- `images` maps a supported semantic resource key to a relative `.png` path.
- Unlisted keys use the built-in fallback where one exists.
- Referenced files must exist, be regular files, and have the PNG signature. Invalid JSON, paths, or files produce a descriptive error when the resource catalog loads.
- Unknown keys are permitted so the format can grow without making older renderers reject newer manifests.

### Supported keys

| Game | Resource key | Meaning and precedence |
|---|---|---|
| Barbarian Prince | `tile.hex.<CCRR>` | Per-hex image; overrides the terrain tile. Hex IDs retain their four-digit map spelling. |
| Barbarian Prince | `tile.terrain.<terrain_id>` | Terrain image, e.g. `tile.terrain.forest`; falls back to `assets/tiles/<terrain_id>.png`. |
| Barbarian Prince | `icon.site.<site_id>` | `town`, `castle`, `temple`, or `ruins`; falls back to the generated site icon. |
| Barbarian Prince | `icon.feature.<feature_id>` | `oasis` or `cache`; falls back to the generated feature icon. |
| Barbarian Prince | `token.prince` | Prince map token; falls back to `assets/icons/prince_token.png`, then the existing circle marker. |
| Star Smuggler | `background.<tab>` | Full map viewport background for `sector`, `system`, or `surface`; absent backgrounds retain the existing panel/planet artwork. |
| Star Smuggler | `tile.system.<system_id>` | Per-system node tile; overrides `tile.system.default`. |
| Star Smuggler | `tile.system.default` | Default tile for sector-map system nodes; absent images retain the existing circles. |
| Star Smuggler | `tile.node.<node_id>` | Per-location node tile; overrides `tile.node.default`. Node IDs are the exact IDs from `data/star_smuggler/sector_map.json`. |
| Star Smuggler | `tile.node.default` | Default tile for system/surface location nodes; absent images retain the existing circles. |
| Star Smuggler | `token.duke` | Duke marker at the current system/location; absent images retain existing map styling and text. |
| Star Smuggler | `token.ship` | Ship marker at `ship_location`; absent images retain existing map styling and text. |

More-specific Star Smuggler node keys take precedence over their corresponding default tile key. Existing outlines, legal-move highlights, labels, and hit testing remain on top of custom artwork. Custom images change presentation only; they do not change node positions, map topology, rules, or hit areas.

### Image format and authoring guidance

- PNG, 8-bit RGBA is the supported format. Transparency is recommended for hex edges, node tiles, and tokens.
- Barbarian Prince terrain tiles should use a flat-top hex canvas close to the generated `128 × 112` aspect ratio. Site icons and the Prince token should use square canvases close to the generated `48 × 48` icon size.
- Star Smuggler backgrounds are stretched to the selected map viewport. Node tiles are drawn within the existing node diameter (about `38–42 px` at the current layout); token artwork is drawn within the node and should remain legible at small sizes.
- Use lowercase, descriptive filenames with hyphens or underscores; keep the resource key semantic and stable even if the file name changes.
- The repository's existing procedural/vector art remains available and is not overwritten by custom art.

## Consequences

- Authors can replace a single resource or provide a coherent custom art pack without changing map data.
- Custom art is local filesystem content under `assets/custom`; no image binaries or art licensing assumptions are added to the default distribution.
- The shared resolver owns manifest/path validation. Game renderers own supported keys, fallback behavior, and drawing/scaling.
- Existing project-root asset loading is retained. Wheel/standalone asset bundling is not redesigned in this change.

## Implementation Action Items

### Shared infrastructure

- [x] Add a shared, headless `ImageResourceCatalog` for versioned manifest parsing, PNG validation, and safe path resolution.
- [x] Add resolver tests for absent manifests, fallback resources, valid overrides, malformed manifests, missing/corrupt files, and path traversal.
- [x] Include the shared package in the Python wheel package list.

### Barbarian Prince

- [x] Resolve per-hex overrides before terrain PNGs while preserving the current generated terrain fallback.
- [x] Resolve custom site/feature icons and the Prince token while preserving existing fallback sprites and circle marker.
- [x] Allow renderer asset-root injection for isolated tests and alternate local art directories.

### Star Smuggler

- [x] Add optional background and system/location tile images to all three map tabs, preserving vector fallbacks and overlays.
- [x] Add optional Duke and ship tokens while preserving existing labels when no token is supplied.
- [x] Keep hit targets, node positions, and game state independent of art.

### Cross-game verification

- [x] Exercise resource resolution without opening an Arcade window.
- [x] Run focused resource tests and the existing Star Smuggler map hit-testing tests.

## Questions for Review

1. Should user-authored image packs remain repository-local under `assets/custom`, or should a later change add a platform-specific user-data directory and GUI/CLI selector?
2. Should Star Smuggler use separate Duke markers for the current surface node and the current system, or is the same `token.duke` artwork appropriate at both zoom levels?
3. Is PNG-only sufficient, or should a future manifest version support SVG/WebP and explicit crop/anchor/scale metadata?
4. Should per-hex/per-node art remain supported, or should the public format be limited to reusable terrain/site/system categories to keep packs smaller?
