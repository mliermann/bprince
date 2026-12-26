# Repository Overview

## Scope and evidence

This report describes the checked-out repository at audit time. Source and tests are treated as authoritative over architecture proposals and overview prose. Paths below are relative to the repository root.

## Technology stack

| Area | Observed implementation |
|---|---|
| Game runtime | Python 3.11–3.12, two independent game packages, and the separate `boardengine` package |
| Desktop UI | Arcade 3.x; each game has its own title/game views and renderer |
| Data | JSON maps, tables, event catalogs, and a `.bdgl` authoring file for the sample pack |
| Persistence | JSON state saves; atomic replace writes in the dedicated game save managers and generic session |
| Tests | Standard-library `unittest` test files; pytest is an optional development dependency |
| Package/build | `pyproject.toml`, Hatchling, `uv.lock`; console entry points for all three Python applications |
| Overview site | React 19 + TypeScript + Vite + Tailwind; it is a project/benchmark overview, not a game client or engine |

The Python dependencies declared in `pyproject.toml` are Arcade, Pydantic, platformdirs, and Pillow. The `dev` extra includes pytest, Hypothesis, Ruff, and mypy. The README also documents an `uv` workflow. No application dependency was installed for this audit.

## Relevant directory structure

```text
.
├── assets/                         # Game icons, terrain art, and sound effects
├── data/
│   ├── *.json                      # Barbarian Prince map and rules tables
│   └── star_smuggler/*.json        # Star Smuggler sector, rules tables, event catalog
├── docs/                           # ADRs, implementation/rules notes, overview, license
├── packs/
│   ├── ashen_road/                 # Complete example BoardEngine pack
│   ├── barbarian_prince/rules/     # BDGL files only; no manifest or complete cartridge
│   └── star_smuggler/rules/        # BDGL files only; no manifest or complete cartridge
├── reference/                      # Source/reference game materials
├── scripts/                        # Data/asset generation and validation utilities
├── src/
│   ├── barbarian_prince/           # Dedicated BP engine, app/session, UI, tools
│   ├── star_smuggler/              # Dedicated SS engine, app/session, UI, tools
│   ├── boardengine/                # Independent generic rules VM, pack loader, Arcade host
│   ├── App.tsx                     # Browser-based repository overview
│   ├── data/projectOverview.ts     # Overview-page data
│   └── main.tsx, index.css         # Vite/React entry and styles
└── tests/                          # Python unit, behavior, persistence, fuzz and pack tests
```

`src/barbarian_prince/engine/` owns the 70-day hex-crawl rules; `app/` owns session/saves/autoplay; `ui/` owns Arcade rendering; and `tools/` owns terminal play and the map editor. `src/star_smuggler/` repeats those concerns in its own package, with sector navigation, ship/economy rules, event handling, saves, bot, CLI, and three-tab map UI. `src/boardengine/` is not imported as the rules engine by either dedicated game. `data/` is likewise split by game.

The project overview is the only React application found. Its own README and `src/App.tsx` describe project information, benchmark tables, and command composition; it does not host either game's rules or UI.

## Architecture overview

There are three parallel Python runtimes:

1. **Barbarian Prince:** mutable, game-specific `GameState` passed through a Python `GameEngine`; event and rules are predominantly imperative code, with JSON tables/data.
2. **Star Smuggler:** a second, independent mutable `GameState` and Python `GameEngine`; it has separate sector/event/economy models and data.
3. **BoardEngine:** a pack-driven `GenericEngine` and `RuleVM`, `.bdgl` compiler, topology abstractions, state serialization, generic session, and generic Arcade host. Its complete runnable example is `packs/ashen_road`.

`README.md` explicitly calls `boardengine` “Deprioritized for now” and says the two games use their dedicated implementations. This accurately describes the runtime imports and package layout. In contrast, `packs/README.md` says the BP and SS directories are validated packs and the tests expect them to load, but the checked-out directories contain only rule source files and lack `manifest.json`; the corresponding tests fail. ADR-011 is an architecture decision/proposal for a generic engine and cartridge port, not evidence that the existing game engines were migrated.

## Startup sequences

### Barbarian Prince desktop

`bp-game` maps to `barbarian_prince.__main__:main` in `pyproject.toml`. The entry point creates an Arcade window, constructs `app.session.GameSession`, and shows `ui.views.title_view.TitleView`. `GameSession` creates `GameEngine`, loads saves/profile/bot stats, and on new game calls `GameEngine.new_game`; the title flow then opens the game view. The engine loads JSON data through `engine.data_loader.load_game_data`.

### Star Smuggler desktop

`ss-game` maps to `star_smuggler.__main__:main`. It creates the Arcade window, session and sound manager, then presents `TitleView`. `GameSession.start_new` calls `GameEngine.new_game`; that engine loads Star Smuggler JSON through its own `engine.data_loader`. The game view is an Arcade adapter created by `MainGameView.as_arcade_view`.

### BoardEngine

`boardengine` and `boardengine-ui` enter through `boardengine.cli` and `boardengine.ui.app`. The UI either discovers packs with `LauncherView` or loads a supplied pack, creates `GenericEngine` and `GenericSession`, then presents `GenericHostView`. Pack load performs manifest/file preflight, optional BDGL compilation and overlay application, then static reference checks.

### Browser overview

`src/main.tsx` mounts `App.tsx` in the Vite root. It is independent of the game processes; no API/backend or game-state connection is established in the inspected source.

## Major dependencies and architecture documentation

- `arcade` is used by the desktop presentation layers.
- `pydantic` is mentioned by the BP JSON data-loader documentation, but the inspected loader constructs dataclasses directly and imports no Pydantic validation.
- Python standard-library JSON, dataclasses, random, and pathlib underpin the engines and persistence.
- React, TypeScript, and Vite serve the informational web overview.
- `docs/ADR-011-generic-boardgame-engine-and-dsl.md` records the intended generic pack/VM architecture. Its goals (including cartridge ports and a full multi-seat contract) exceed the checked-in BP/SS pack contents and VM behavior; treat those passages as design intent, not shipped integration.
- `README.md`, `README_PYTHON.md`, and package READMEs document the dedicated games and separate BoardEngine. `docs/IMPLEMENTATION_PROPOSAL.md` is explicitly a proposal and contains intended behavior diagrams, not implementation evidence.
- No `.github/workflows/` directory was found, so CI execution is **Not established from repository evidence.**

## Evidence index

- [README.md](../../README.md), [pyproject.toml](../../pyproject.toml), [package.json](../../package.json)
- [Barbarian Prince entry point](../../src/barbarian_prince/__main__.py), [Star Smuggler entry point](../../src/star_smuggler/__main__.py)
- [BoardEngine CLI](../../src/boardengine/cli.py), [BoardEngine UI launcher](../../src/boardengine/ui/app.py)
- [ADR-011](../ADR-011-generic-boardgame-engine-and-dsl.md), [packs README](../../packs/README.md)
