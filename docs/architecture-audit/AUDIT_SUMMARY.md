# Architecture Audit Summary

## Overall assessment

This repository contains two playable, dedicated solo game engines and a separate generic data-driven rules runtime. Barbarian Prince and Star Smuggler do **not** share game-engine code. BoardEngine is the most promising foundation for Mystic Wood, but its multi-seat behavior, tile-map support and pack integration are not complete enough to treat it as turnkey.

## Major differences between the existing games

- BP is a 70-day hex-crawl with a large party/quest state, event continuation stack, deferred post-meal events and table-driven combat.
- SS is an hour/day sci-fi campaign with a 194-node sector/local map, six system connection patterns, ship/economy/loan state and a single active event/combat/trade prompt.
- Both use mutable, JSON-serializable state and a seeded RNG, but have distinct rule engines, map models, save/session APIs, event mechanisms, and Arcade interfaces.
- SS catalog metadata routes event categories, but its broad fallback is a generic roll-based windfall/hazard rather than event-specific handling.

## Most reusable components

From BoardEngine: `GenericEngine`/`GenericSession`, `WorldState`/`Entity`/`Zone`/`SeatState`, seeded `DiceRoller`, serializable VM frames/prompts, graph/hex topology, pack validator/compiler, and generic prompt host. From BP: explicit continuation/deferred event patterns and persistent multi-turn combat. From SS: hierarchical map data, movement modes, and map hit-testing.

These are design and code candidates, not existing BP/SS shared services. Neither current game imports BoardEngine.

## Recommended Mystic Wood foundation

Build Mystic Wood as a new BoardEngine-backed game pack and game-specific Arcade board/card view. Keep BP and SS intact. First prove a complete valid pack and actual seat-to-seat turn progression. Represent tiles as stateful entities on a fixed 9×5 board; compute rotated path connectivity from orientation, rather than assuming the static topology supports rotation. Use entity/zone state for encounters, equipment and ownership, with explicit, tested timed-effect and event-queue semantics.

## Required architectural extensions

1. Active player/seat turn progression, command ownership and viewer-specific prompts.
2. Dynamic tile reveal/orientation/path calculation and snapshots that do not leak unrevealed tile data.
3. Ordered persistent encounter state that resumes across decisions and turns.
4. Defined scheduler/expiry points for multi-turn modifiers and delayed events.
5. Save schema versioning/migration, plus golden replay and multiplayer persistence tests.
6. Dedicated 9×5 tile and encounter-card UI; existing generic map host draws generic nodes and is not a board renderer.

## Top five technical risks

1. **BoardEngine is not yet demonstrated for multiplayer turns:** seats and projections exist, but the VM lacks active-seat transition.
2. **Current BP/SS pack claims do not match the checkout:** both pack directories lack manifests; pack discovery and their pack tests fail.
3. **Rules fidelity risk in Star Smuggler:** a generic fallback handles broad story/hazard entries rather than their detailed rules.
4. **Three parallel architectures:** BP, SS and BoardEngine duplicate state/session/persistence/UI concerns; Mystic Wood should not add a fourth dedicated rules engine.
5. **Save compatibility and CI gaps:** no migration strategy was found; no CI workflow directory was found; 4/95 standard-library tests failed in the audit environment.

## Test result

Executed `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v`: **95 tests, 91 passed, 4 failed**. Failures: one audio-backend assumption mismatch; pack discovery expected a BP pack; BP and SS pack validation both failed on missing `manifest.json`. Pytest was unavailable in the local virtualenv; no package installation was performed. No coverage measurement is configured.

## Recommended sequence

1. Reconcile the incomplete BP/SS pack test expectations and establish a green pack-validation baseline.
2. Build a tiny Mystic Wood pack and prove load, prompt, save/reload, undo, and deterministic golden replay.
3. Add explicit seat/turn transitions and test 2–4 players with privacy-aware snapshots.
4. Prove the rotating/revealed tile state and legal-path calculation independently.
5. Implement ordered encounters, multi-turn combat, trading/co-op/PvP, quest obligations, expiry and victory rules incrementally.
6. Build the dedicated tile/card UI and establish non-GPU CI, migration tests, seeded fuzzing and rule-specific golden scenarios.

## Unresolved architectural questions

- What is the exact active-seat order and decision ownership for cooperative/shared encounters?
- Which information is hidden from each player, and can another player inspect a card/location after movement?
- When do tile rotation, encounter ordering, temporary effects and delayed events resolve relative to a turn?
- How are simultaneous terminal conditions and multiple victory mechanisms prioritized?
- Should Mystic Wood be exclusively a BoardEngine pack, or may a small Python domain module own dynamic tile connectivity?
- What state-save compatibility policy and source-material licensing constraints apply to Mystic Wood?

## Generated reports

- [01-repository-overview.md](./01-repository-overview.md)
- [02-barbarian-prince.md](./02-barbarian-prince.md)
- [03-star-smuggler.md](./03-star-smuggler.md)
- [04-comparative-architecture.md](./04-comparative-architecture.md)
- [05-shared-components.md](./05-shared-components.md)
- [06-state-and-event-processing.md](./06-state-and-event-processing.md)
- [07-persistence-and-ui.md](./07-persistence-and-ui.md)
- [08-testing-and-quality.md](./08-testing-and-quality.md)
- [09-mystic-wood-compatibility.md](./09-mystic-wood-compatibility.md)
- [10-recommended-integration.md](./10-recommended-integration.md)
- [11-architecture-diagrams.md](./11-architecture-diagrams.md)
