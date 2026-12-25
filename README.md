# Barbarian Prince & Generic Board Game Engine (`boardengine`)

Python 3.11 · Arcade 3.3.x · `uv` · Pydantic v2 · `pytest`

This repository houses two tightly integrated Python projects:
1. **Barbarian Prince (`src/barbarian_prince/`)**: A dedicated conversion of the 1981 Heritage USA solo board game by Arnold Hendrick.
2. **Generic Board Game Engine (`src/boardengine/`)**: A general-purpose rules VM and data pack runner implementing **ADR-011**, supporting multiple rulesets (*Barbarian Prince*, *Star Smuggler*, and *The Ashen Road*) with headless execution, JSON IR `.bdgl` compilation, RFC-6902 patch overlays, automated AI bot benchmarking, and an Arcade 3.x desktop UI.

---

## Licensing & Distribution (Dwarfstar Agreement)
Per the April 21, 2003 Reaper Miniatures Dwarfstar Distribution Agreement (signed by Ed Pugh, CEO), digital reproductions of copyrighted game text and graphics are distributed **free of charge only**, with **no monetization of any kind**. A copy of the agreement is posted at [`docs/DWARFSTAR_AGREEMENT.txt`](docs/DWARFSTAR_AGREEMENT.txt).

---

## Prerequisites
- **Python 3.11** or **3.12**
- [`uv`](https://docs.astral.sh/uv/)

---

## Quick Start & `uv` Commands

### 1. Environment Setup
```bash
uv sync --extra dev
```

### 2. Barbarian Prince Desktop App & Tools
```bash
uv run bp-game          # Launch the Arcade 3.x Barbarian Prince desktop game
uv run bp-map-editor    # Launch the interactive hex map verifier/editor
uv run bp-cli           # Play Barbarian Prince headless in the terminal
```

### 3. Generic Board Game Engine (`boardengine`)
```bash
# Validate any game pack manifest and static rules/topology references
uv run boardengine validate packs/barbarian_prince
uv run boardengine validate packs/star_smuggler
uv run boardengine validate packs/ashen_road

# Run golden test scenarios and automated fuzzing (e.g. 100 random seeds)
uv run boardengine test-pack packs/barbarian_prince --fuzz 100
uv run boardengine test-pack packs/star_smuggler --fuzz 100
uv run boardengine test-pack packs/ashen_road --fuzz 20

# Run automated AI player benchmark (heuristic strategy vs random baseline)
uv run boardengine autoplay packs/barbarian_prince --games 25 --save-stats
uv run boardengine autoplay packs/star_smuggler --games 25 --save-stats

# Play interactively in the terminal
uv run boardengine play packs/barbarian_prince --seed 1

# Launch the generic Arcade desktop UI (pack launcher)
uv run boardengine-ui
```

---

## Running Tests (Standard Library / `pytest`)
```bash
uv run pytest
# Or purely with Python 3.11 stdlib (zero dependencies required for headless engine & tests):
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## Repository Architecture
- `src/barbarian_prince/`: Dedicated headless engine, econometrics, combat tables, hexgrid math, and Arcade UI views for Barbarian Prince.
- `src/boardengine/`: Game-agnostic headless rules VM (`vm.py`), safe AST expression evaluator (`expr.py`), spatial topologies (`topology.py`), multi-game loader (`pack.py`), session manager (`engine.py`), and autoplay bot (`autoplay.py`).
- `src/boardengine/ui/`: Pluggable Arcade 3.x desktop UI (`app.py`, `launcher_view.py`, `host_view.py`, `adapters.py`).
- `packs/`: Validated game packs (`barbarian_prince/`, `star_smuggler/`, `ashen_road/`) containing `.bdgl` source files, maps, tables, entities, and golden scenarios.
- `docs/`: Implementation proposal, ADRs (including ADR-011 for the generic engine), and licensing notices.
