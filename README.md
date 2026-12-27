# Heritage Tabletop Conversions (`barbarian-prince` & `star-smuggler`)

Python 3.11 · Arcade 3.3.x · `uv` · Pydantic v2 · `pytest` · Vite / React HTML Overview

This repository houses three Python projects plus an interactive HTML project overview & command reference:
1. **Barbarian Prince (`src/barbarian_prince/`)**: A dedicated conversion of the 1981 Heritage USA solo board game by Arnold Hendrick.
2. **Star Smuggler (`src/star_smuggler/`)**: A dedicated conversion of the 1982 Heritage USA solo board game *Star Smuggler* (Eric Hanuise v1.1 OCR reference in `reference/star-smuggler/`), mirroring the decoupled architecture of `src/barbarian_prince/`.
3. **Generic Board Game Engine (`src/boardengine/`)**: Deprioritized for now — a general-purpose rules VM and data pack runner implementing **ADR-011**.

---

## Project Preview & HTML Documentation

- **Interactive Web Overview (`index.html` / `src/App.tsx`):** Includes an overview of all engines, empirical benchmark tables (`heuristic_v2` vs. baselines), architecture layout, and an interactive **`uv run` Headless Autoplay Command Builder**:
  ```bash
  npm install
  npm run dev      # Opens project overview & interactive command reference at http://localhost:3000
  npm run build    # Builds static bundle into dist/
  ```
- **Zero-Dependency Static HTML Overview (`docs/overview.html`):** Open `docs/overview.html` directly in any browser without Node or Vite for an offline summary, benchmark tables, and complete `uv run` script reference.

---

## Licensing & Distribution (Dwarfstar Agreement)
Per the April 21, 2003 Reaper Miniatures Dwarfstar Distribution Agreement (signed by Ed Pugh, CEO), digital reproductions of copyrighted game text and graphics are distributed **free of charge only**, with **no monetization of any kind**. A copy of the agreement is posted at [`docs/DWARFSTAR_AGREEMENT.txt`](docs/DWARFSTAR_AGREEMENT.txt).

---

## Prerequisites
- **Python 3.11** or **3.12**
- [`uv`](https://docs.astral.sh/uv/)
- *(Optional, for interactive web overview)* Node.js 20+

---

## Quick Start & `uv run` Commands

### 1. Environment Setup
```bash
uv sync --extra dev
```

### 2. Headless Autoplay & Benchmarks (`pyproject.toml` Scripts)

Dedicated `uv run` entry points run headless single-campaign traces (`watch`) or multi-seed statistical benchmarks directly:

| Command | Project | Default Behavior | Supported Headless Options |
| --- | --- | --- | --- |
| `uv run bp-autoplay` | Barbarian Prince | Watches a single campaign (seed `1981`) | `--seed N`, `--strategy {heuristic_v2,heuristic_v3_deadline,heuristic_v4_explore_recruit,random_baseline}`, `--delay SEC`, `--games N`, `--benchmark N`, `--reset-bot-stats` |
| `uv run bp-benchmark` | Barbarian Prince | Benchmarks `25` headless campaigns | `--games N` / `--benchmark N`, `--seed N`, `--strategy {heuristic_v2,heuristic_v3_deadline,heuristic_v4_explore_recruit,random_baseline}`, `--reset-bot-stats` |
| `uv run ss-autoplay` | Star Smuggler | Benchmarks `25` Standard campaigns (`80` days) | `--games N`, `--seed N`, `--max-days N`, `--pattern {1..6,random}`, `--novice`, `--strategy {heuristic_v2,heuristic_v1,random_baseline}`, `--save-stats`, `--watch`, `--delay SEC` |
| `uv run ss-autoplay-novice` | Star Smuggler | Benchmarks `25` Novice campaigns (`25,000 S` loan) | Same as `ss-autoplay` with `--novice` enabled by default (`--watch` supported) |
| `uv run boardengine-autoplay` | BoardEngine | Benchmarks `packs/ashen_road` (`20` games) | `[pack_path]`, `--games N`, `--seed N`, `--strategy {heuristic,random}`, `--max-steps N`, `--save-stats` |

Examples:
```bash
# Watch a single Barbarian Prince heuristic campaign step by step in stdout
uv run bp-autoplay --seed 1981 --delay 0.1

# Benchmark 100 Barbarian Prince campaigns and save bot_stats.json
uv run bp-benchmark --games 100 --seed 1

# Benchmark 20 Star Smuggler Novice runs up to Day 100 and save stats
uv run ss-autoplay-novice --games 20 --max-days 100 --save-stats

# Stream a single Star Smuggler campaign log step by step in stdout
uv run ss-autoplay --watch --seed 1982 --max-days 100 --novice

# Benchmark BoardEngine pack without desktop GUI
uv run boardengine-autoplay packs/ashen_road --games 25 --save-stats
```

### 3. Desktop Apps & Interactive Terminal CLIs

#### Barbarian Prince (`src/barbarian_prince/`)
```bash
uv run bp-game          # Launch the Arcade 3.x Barbarian Prince desktop game
uv run bp-map-editor    # Launch the interactive hex map verifier/editor
uv run bp-cli           # Play Barbarian Prince interactively (or pass --autoplay / --benchmark N)
```

#### Star Smuggler (`src/star_smuggler/`)
```bash
python3 scripts/build_ss_data.py                # Rebuild data/star_smuggler/*.json
uv run ss-game                                  # Launch the Arcade 3.x Star Smuggler desktop game
uv run ss-cli play --seed 1982                  # Play Star Smuggler interactively in the terminal
uv run ss-cli autoplay --games 25 --save-stats  # Subcommand alias matching ss-autoplay
```

#### Generic Board Game Engine (`boardengine`)
```bash
uv run boardengine validate packs/ashen_road
uv run boardengine test-pack packs/ashen_road --fuzz 20
uv run boardengine play packs/ashen_road --seed 1
uv run boardengine-ui
```

### Event Images

Each catalog event has a monochrome, text-based illustration placeholder shown in its event card. The per-game image directories, ID naming rules, and regeneration command are documented in [`docs/event-image-placeholders.md`](docs/event-image-placeholders.md).

---

## Running Tests (Standard Library / `pytest`)
```bash
uv run pytest
# Or purely with Python 3.11 stdlib (zero dependencies required for headless engine & tests):
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## Repository Architecture
- `index.html`, `src/App.tsx`, `src/data/projectOverview.ts`: Interactive Vite + React project overview, strategy benchmark explorer, and `uv run` command composer.
- `docs/overview.html`: Standalone static HTML project overview & CLI quick-reference page.
- `src/barbarian_prince/`: Dedicated headless engine, economy, combat tables, hexgrid math, chronicle generator, and Arcade UI views for Barbarian Prince.
- `src/star_smuggler/`: Dedicated headless engine, Pavonis Sector navigation, economy/loan/banking, combat, events, saves, Daring Smuggler (`heuristic_v2`) autoplay bot, CLI (`ss-cli`, `ss-autoplay`), and Arcade 3.x UI (`ss-game`) for Star Smuggler.
- `data/star_smuggler/`: Standalone JSON data files (`sector_map.json`, `tables.json`, `events_catalog.json`) generated by `scripts/build_ss_data.py`.
- `src/boardengine/`: Deprioritized game-agnostic headless rules VM (`vm.py`), AST expression evaluator (`expr.py`), spatial topologies (`topology.py`), and pack validator (`pack.py`).
- `packs/`: Game packs (`ashen_road/`, `barbarian_prince/`, `star_smuggler/`) containing `.bdgl` definitions and scenarios.
- `docs/`: Autoplay strategy analyses (`AUTOPLAY_STRATEGY.md`, `STAR_SMUGGLER_AUTOPLAY.md`), `overview.html`, ADRs, and licensing notices.
