# Barbarian Prince (Python 3.11 + Arcade 3.3.x)

A solo boardgame conversion of **Barbarian Prince** (1981, Heritage USA / Arnold Hendrick), built with a strictly decoupled headless Python rules engine and an Arcade 3.x desktop UI.

> **Copyright & Licensing Notice:** All copyrighted Barbarian Prince text, names, and rules remain the sole copyright of **Reaper Miniatures**. They are included strictly under the free, non-commercial **Dwarfstar Distribution Agreement** (April 21, 2003) — see [`docs/DWARFSTAR_AGREEMENT.txt`](docs/DWARFSTAR_AGREEMENT.txt) and the in-game **License** view.

## Prerequisites

- **Python 3.11** (or 3.12)
- [`uv`](https://docs.astral.sh/uv/)

## Quick Start

```bash
uv sync --extra dev
uv run bp-game          # Launch the Arcade 3.x desktop game
uv run bp-map-editor    # Launch the interactive hex map verifier/editor
uv run bp-cli           # Play the headless engine in the terminal
```

## Validation & Tests

```bash
uv run python scripts/validate_data.py     # Audit tables, hexes, edges & cross-refs
uv run python scripts/generate_assets.py   # Regenerate flat-top procedural PNG hex tiles
uv run pytest                              # Run unit, invariant & fuzz tests
```

## Mystic Wood playable prototype

Mystic Wood now has a source-reviewed small-card catalog, headless rules
transitions, seeded bot autoplay, and an Arcade board client. Start the UI and
select 0–4 human seats (0 starts an all-bot game):

```bash
uv run mystic-wood
# or
uv run python -m mystic_wood
```

Run headless seeded autoplay and print a JSON result (a turn-limit result is
not a win):

```bash
uv run mystic-wood --headless --seed 42 --games 20 --players 3 --profile seeker
uv run pytest tests/test_mystic_wood_headless.py
```

The five profiles (`quest`, `seeker`, `cautious`, `challenger`, `cooperator`,
`random`) are shared by bot seats in a game. `P` pauses the Arcade client;
`+`/`-` change autoplay speed. See [the Mystic Wood prototype guide](docs/mystic-wood-prototype.md)
for controls, custom artwork filenames, and known gameplay limitations.

**Prototype/source-verification boundary:** the 9×5 board is currently
procedural, with four-way paths and randomly placed special-area labels. It is
not the canonical tile layout. The card catalog is transcribed from the OCR
review, but full encounter choices, spell effects, special-area rules, quest
victories, saving/replay, and canonical map masks remain incomplete. The UI and
headless runner are for exercising the prototype, not a claim of rules-complete
play.

Without `uv` or external packages installed, the engine test suite and data validator also run with standard library Python 3.11:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
python3 scripts/validate_data.py
```

## Key Decisions (from `IMPLEMENTATION.md`)

1. **500 Gold Victory:** Checked at the **end of the day** (anywhere on the map).
2. **Combat Table Bounds (`r220c`):** **Clamped** (`> 20` inflicts 6 wounds; `< -1` misses).
3. **Serious Wounding (`r221a`):** `ceil(endurance / 2)` (Prince END 9 → seriously wounded at 5 wounds).
4. **Errata Policy:** `"community_corrected"` default (toggleable to `"strict_print"` in New Game settings).
5. **Event Prose:** Verbatim booklet transcriptions alongside the conspicuously displayed Dwarfstar Agreement.
6. **Hex Map Visuals:** Custom-generated flat-top terrain tile sprites (`assets/tiles/`).
7. **Carryover Difficulty (`r202`):** Winning lowers next campaign's Wit & Wiles by 1; losing raises it by 1 (plus manual override).
8. **Saves & Undo:** 3 manual save slots + daily autosave + optional Ironman mode + optional Undo Last Move toggle.
9. **Map Editor / Verifier:** Included as `uv run bp-map-editor` overlaying `data/map_hexes.json` + `data/map_edges.json` over `reference/barbarianprince/barbarianprince_onepiecemap.jpg`.
10. **Audio:** Out of scope for v1.

## Map Digitization Note

The initial 460-hex dataset (`data/map_hexes.json` and `data/map_edges.json`) faithfully encodes the key regions, named towns, castles, temples, ruins, oases, major rivers (Tragoth, Nesser, Dienstal Branch, Largos), and roads from the map scans. Use **`uv run bp-map-editor`** locally to verify and fine-tune every single hex and edge against `reference/barbarianprince/barbarianprince_onepiecemap.jpg` (`[`/`]` to adjust opacity, `Ctrl+S` to save).

## Controls (Arcade Game)

- **Map:** Right/middle-drag or `WASD`/Arrow keys to pan, scroll wheel to zoom, `C` to center on Prince, left-click highlighted hex to travel.
- **Actions / Events:** `1`–`6` choose option, `Space`/`Enter` confirm or roll.
- **Panels:** `P` Party & Inventory/Load, `L` Chronicle Log, `?` Quick-Reference Rules, `Ctrl+S` Quick Save, `U` Undo Last Move (if enabled), `Esc` Close Overlay.
