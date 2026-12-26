# Recommended Mystic Wood Integration

## Recommendation

Build Mystic Wood as a new game using the `boardengine` runtime for generic state, deterministic prompts/commands, JSON persistence, undo/replay, and pack validation—but only after validating the actual extension surface with a small playable proof pack. Keep BP and SS untouched. They are useful behavioral/UX references, but neither is a shared engine and both are solo, game-specific implementations.

This recommendation is conditional: current repository evidence does not establish production-ready multi-seat execution. `WorldState` supports seats and viewer filtering, but there is no active-seat mutation/turn advance in the VM. The BP and SS pack test expectations also currently fail because their pack manifests are missing. Resolve these foundations before building the full game.

## Integration boundaries

### New game-owned material

- New `src/mystic_wood/` package for domain helpers that cannot be expressed clearly as pack data, setup helpers, and the Arcade board view.
- New `data/mystic_wood/` data for board/tile definitions, events, and rule tables if the project keeps runtime data outside packs. Prefer one authoritative representation rather than duplicated source and cartridge data.
- New `packs/mystic_wood/` manifest, topology/cell definitions, entities, rule files, locales, UI hints and golden scenarios.
- New focused tests under `tests/` for setup, tile connectivity/rotation, visibility, interactions, effects, save/reload, and all victory paths.

### Reuse without altering the old games

- Reuse `boardengine.engine.GenericEngine` + `GenericSession` as host/runtime contract.
- Reuse `WorldState`, `Entity`, `Zone`, `SeatState`, prompts, view snapshots and the seeded `DiceRoller`.
- Reuse `BaseTopology` or `GraphTopology` for fixed board cell IDs if helpful, but keep tile orientation/revealed state on tile entities; do not mutate shared topology globally without defining snapshot semantics.
- Use `schedule`/`run_scheduled` only after specifying timing semantics; add a shared phase/turn timing mechanism if status expiry or delayed encounters must be reliable.
- Use generic prompt/overlay ideas from `GenericHostView`. Add a Mystic Wood-specific board renderer and encounter-card/participant panels rather than forcing the current circular-node view to represent board tiles.
- Retain the existing license/attribution conventions as applicable; permissions for Mystic Wood source material are an open question outside this architecture evidence.

## Required existing-file extensions

These are proposed, not implemented:

| Existing file | Proposed extension |
|---|---|
| `src/boardengine/state.py` | Add only the minimum explicit turn/seat or staged-status state required; retain JSON codecs and backward-compatibility tests |
| `src/boardengine/engine.py` | Provide validated active-seat/turn progression at a stable command boundary; ensure save/undo/replay captures it |
| `src/boardengine/vm.py` | Add a narrowly scoped, validated seat-transition primitive if pack rules cannot express it safely; add expiry/timing support only with a defined contract |
| `src/boardengine/topology.py` | Extend only if a generic mutable topology contract proves necessary; initial tile rotation can remain a game-owned pure connectivity calculation |
| `src/boardengine/ui/host_view.py` | Keep generic host stable; add a renderer hook/interface only if Mystic Wood-specific layout cannot be contained in its own Arcade view |
| `pyproject.toml` | Add Mystic Wood entry point only if a distinct CLI/desktop entry point is needed |

No BP or SS source changes are necessary for this integration.

## Proposed directory layout

```text
src/
├── boardengine/                    # Existing generic runtime (small tested extensions)
└── mystic_wood/                    # Proposed game-specific client/presentation helpers
    ├── __init__.py
    ├── __main__.py                 # Optional desktop entry point
    ├── engine/
    │   ├── __init__.py
    │   ├── setup.py                # Knight/player setup helpers, if not declarative
    │   └── board.py                # Tile state and legal-path calculation, if not VM data
    ├── app/
    │   └── session.py              # Only if a game-specific session wrapper is needed
    └── ui/
        ├── board_view.py           # 9×5 map, tile orientation, hidden/revealed rendering
        └── encounter_panel.py      # Persistent card/decision presentation

packs/
└── mystic_wood/                    # Proposed complete validated cartridge
    ├── manifest.json
    ├── boards/
    ├── entities/
    ├── rules/
    ├── tables/
    ├── locales/
    ├── ui/
    └── tests/
        └── golden_scenarios.json

tests/
├── test_mystic_wood_setup.py
├── test_mystic_wood_board.py
├── test_mystic_wood_encounters.py
├── test_mystic_wood_multiplayer.py
└── test_mystic_wood_persistence.py
```

All listed Mystic Wood files are proposed, not existing. `board.py` should exist only if orientation/connectivity rules are clearer as a typed pure function than as BDGL; avoid duplicating rule authority in Python and pack data.

## Suggested execution sequence

1. **Repair the evidence gate:** Make a minimal valid pack load through `validate_pack`/`GenericEngine`, then add a deterministic golden start/resume scenario. Decide whether incomplete BP/SS pack tests should be updated to reality or completed; do not assume those packs currently work.
2. **Prove turn-taking:** Add 2-seat and 4-seat tests that demonstrate action actor, prompt ownership, seat transition, undo, save/reload and hidden view projection.
3. **Prove board state:** Add pure tests for a 9×5 coordinate model, tile rotation, path exits, region links, and hidden-to-revealed snapshots. Decide how random tile placement and seeded setup are serialized.
4. **Prove resumability:** Save/reload while a multi-card encounter, combat round, trade/rescue decision, and temporary effect are pending.
5. **Implement rules incrementally:** Keep game-specific rule procedures isolated in `packs/mystic_wood/rules/`; use focused unit tests and golden scenarios per requirement.
6. **Build the view:** New game-specific board rendering and encounter card presentation; use prompts/snapshots as the contract, not direct hidden engine state.
7. **Add release quality gates:** deterministic CI test path, pack validation, golden scenarios, fuzzing of tile states and multi-seat actions; version saves and test migrations.

## Explicitly not recommended

- Do not port BP's `GameState` or event handler into Mystic Wood.
- Do not reuse SS `GameState`, ship/economy or event fallback.
- Do not assume `ViewSnapshot` alone provides a complete multiplayer privacy/network protocol.
- Do not encode rotated adjacency by silently mutating a shared `CompiledPack.topology`; it is static ruleset data and hash input.
- Do not build all rules before testing seat transitions, hidden data projection and persistence.

## Evidence

- [BoardEngine contract](../../src/boardengine/engine.py#L35), [state types](../../src/boardengine/state.py#L289)
- [VM extension boundary](../../src/boardengine/vm.py#L108), [topology](../../src/boardengine/topology.py#L30)
- [Generic UI host](../../src/boardengine/ui/host_view.py#L40)
- [Missing pack tests](../../tests/test_boardengine_packs.py#L24)
