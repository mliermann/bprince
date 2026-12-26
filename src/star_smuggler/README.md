# Star Smuggler (`src/star_smuggler/`)

Python 3.11 + Arcade 3.x port of the 1982 Heritage USA solo boardgame **Star Smuggler** (rules/events sourced from Eric Hanuise's OCR v1.1 reference in `reference/star-smuggler/`).

## Layout

- `engine/` — Pure, deterministic, stdlib-only rules engine (`dice`, `config`, `data_loader`, `state`, `sector`, `economy`, `combat`, `events`, `victory`, `engine`).
- `app/` — Session facade (`GameSession`), atomic JSON saves with Cunning carryover and isolated `BotStats` (`SaveManager`), and heuristic/random autoplay bots (`autoplay`).
- `ui/` — Arcade 3.x desktop UI (`theme`, lazy `audio` reusing `assets/sounds/*.wav`, 3-tab `Sector`/`System`/`Surface` `map_renderer`, `title_view`, `main_game_view` with explicit `"WHAT JUST HAPPENED:"` recap).
- `tools/cli.py` — Terminal play and autoplay benchmark runner (`ss-cli`).

## Running

```bash
# Rebuild data/star_smuggler/*.json from reference/star-smuggler/
python3 scripts/build_ss_data.py

# Launch Arcade 3.x desktop game
uv run ss-game

# Play interactively in the terminal
uv run ss-cli play --seed 1982

# Headless autoplay commands (defined in pyproject.toml)
uv run ss-autoplay --games 25 --save-stats
uv run ss-autoplay --watch --seed 1982 --max-days 100
uv run ss-autoplay-novice --games 20 --max-days 100 --save-stats
```

## Autoplay Strategy Documentation

See [`docs/STAR_SMUGGLER_AUTOPLAY.md`](../../docs/STAR_SMUGGLER_AUTOPLAY.md) for the `heuristic_v2` ("Daring Smuggler") policy design and 20-game headless benchmark evaluation against `heuristic_v1` and `random_baseline`.

