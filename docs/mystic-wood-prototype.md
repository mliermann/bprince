# Mystic Wood playable prototype

This guide describes the current bespoke Python/Arcade prototype. It does not
use BoardEngine.

## Run

From the repository root, install the project dependencies with `uv sync`, then:

```bash
uv run mystic-wood
uv run mystic-wood --headless --seed 42 --games 20 --players 3 --profile seeker
```

The headless command emits one JSON object per game. `turn_limit` is a runner
stop condition, not a game result. Supported profiles are `quest`, `seeker`,
`cautious`, `challenger`, `cooperator`, and `random`. Headless games support
2–4 bot seats.

In the Arcade setup, click the player count, human-seat count, and bot profile
rows to cycle through options. Set human seats to zero to run all bots in the
window. Press Enter or click Start. During play, press `P` to pause, `+`/`-` to
adjust autoplay speed, and Escape to return to setup. A human seat selects an
adjacent highlighted area by clicking it. Bots play one movement action per
turn. In a human seat, press `R` to continue a tied challenge with seeded dice.

## Custom art

By default, tiles and Knight tokens are drawn procedurally. To override images,
set `MYSTIC_WOOD_ASSETS` to an external directory. PNG files are optional:
missing files use the procedural fallback.

```text
<asset-root>/
├── maps/
│   ├── wood-0-0.png
│   ├── cave.png
│   ├── castle.png
│   └── ...
└── tokens/
    ├── roland.png
    ├── guyon.png
    ├── george.png
    ├── perceval.png
    └── britomart.png
```

Map image filenames use the stable tile ID plus `.png`, not a board coordinate.
Generic forest IDs are `wood-<row>-<column>`; current prototype special IDs are
`island`, `palace`, `sacred-grove`, `chapel`, `cave`, `castle`, and `fountain`.
Fixed IDs are `tower`, `earthly-gate`, and `enchanted-gate`. Knight token
filenames use the Knight's lowercase stable ID. Use square/landscape RGBA PNGs
with transparent backgrounds for tokens and opaque or RGBA PNGs for map art;
images are fitted to the tile/token bounds. The source scans are not bundled.

## Current implementation boundary

- The small-card facts are based on the OCR review at
  [mystic-wood-card-ocr-review.md](./mystic-wood-card-ocr-review.md).
- The headless module and Arcade view share the same `MysticWoodSession` and
  tested deterministic movement/challenge transitions.
- The map is a **non-canonical development layout**: special-area labels are
  placed procedurally and ordinary areas have all four paths. The scanned map
  cards still need a source-verified edge-mask catalog.
- Automated opponents currently choose movement destinations. Encounter
  decision-making, exact spell/special-area effects, all quest milestones and
  victory conditions, Tower escape, multiplayer interaction, save/replay, and
  source-canonical setup are not implemented. The prototype must not be used
  to establish those rules or report a rules-complete win.

The original product proposal and UI concept remain in
[mystic-wood-mvp-proposal.md](./mystic-wood-mvp-proposal.md); the current
prototype should not be confused with the complete MVP described there.
