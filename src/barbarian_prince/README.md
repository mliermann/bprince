# Barbarian Prince Engine (`src/barbarian_prince/`)

Dedicated conversion of the 1981 Heritage USA solo board game by Arnold Hendrick.

## Modules
- `engine/`: Core game state models, travel mechanics, hex map geometry, economy rules, combat resolution tables (`r220c`), upkeep, and victory conditions.
- `app/`: Game session management, manual save slots, autosave, and automated heuristic player (`autoplay.py`, with anti-lingering stay caps, dwell cooldowns, and castle/temple prioritization).
- `ui/`: Arcade 3.3.x desktop presentation layer, flat-top hex map renderer (`map_renderer.py`), procedural SFX manager (`audio.py`), and views (`title_view.py`, `main_game_view.py`).
- `tools/`: Interactive map verification editor (`map_editor.py`) and CLI runner (`cli.py`).

## Commands (`uv run`)
- `uv run bp-game`: Launch Arcade 3.x desktop UI
- `uv run bp-map-editor`: Launch hex map editor/verifier
- `uv run bp-cli`: Interactive headless CLI play
- `uv run bp-autoplay --seed 1981`: Watch a headless automated campaign in stdout
- `uv run bp-benchmark --games 25`: Benchmark N headless automated runs (see `docs/AUTOPLAY_STRATEGY.md`)

