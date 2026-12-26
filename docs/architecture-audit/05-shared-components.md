# Shared and Reusable Components

## Finding: the two existing games do not share engine code

BP and SS have similarly named modules but package-local implementations. No direct import of `boardengine` from either dedicated game package was found. Shared Arcade, Python conventions, audio asset directory and command-prompt style do not constitute shared game-engine components.

## Inventory and classification

Classification is for Mystic Wood reuse. “Direct” means a generic service is useful as-is; it does not claim the component is already consumed by BP or SS.

| Component | Responsibility / interface | Dependencies and consumers | Class | Mystic Wood fit and limits |
|---|---|---|---|---|
| `boardengine.engine.GenericEngine` | Loads `CompiledPack`; `new_game(seed, seats, viewer_seat)` and `apply(state, command)` return `StepResult` | `RuleVM`, `CompiledPack`, generic UI/CLI; not used by BP/SS | **B** | Best existing runtime boundary; extend seat-turn action and version semantics before multiplayer use |
| `boardengine.engine.GenericSession` | Owns state, snapshots for undo, JSON slot saves, ruleset-hash warning/strict check, command replay JSONL | `GenericEngine`, filesystem; BoardEngine UI | **B** | Good base for session persistence; no migration mechanism; replay is command log and not a network/session protocol |
| `boardengine.state.WorldState` / `Entity` / `Zone` / `SeatState` | Serializable generic state, entities with stats/data/tags/owner/location, ordered/visibility zones and seats | `DiceRoller`; GenericEngine/VM | **B** | Card, item, tile and character entities can be modeled; domain invariants and active seat progression need explicit rules/extensions |
| `boardengine.state.Prompt` / `StepResult` / `ViewSnapshot` | Prompt/command response types and seat-filtered view projection | VM and host UI | **B** | Reuse boundary for local turns and hidden zones; the projection masks zone contents but not hidden topology nodes as a native concept |
| `boardengine.dice.DiceRoller` | Seeded random roller with logged rolls, shuffle, integer draws and serializable PRNG state | Python `random`; BoardEngine VM | **A** | Good deterministic service. For new content, ensure every game-rule roll uses it and define how random draws appear in replay evidence |
| `boardengine.topology` | `BaseTopology`, odd-q hex, graph, linear track and null topology; neighbors, edge attributes, distance, BFS | Static pack JSON; `CompiledPack` | **B** | Supports fixed graph/hex geometry and edge metadata. Does not mutate paths for tile rotations or reveal hidden tiles dynamically |
| `boardengine.vm.RuleVM` | Runs compiled opcodes; stack frames, prompt yields, hooks, scheduler, loop/stack/gas guards | Compiled pack, world state, topology/tables | **B** | Useful for declarative event effects; prompts are sequential. Scheduled triggers run only when rule code invokes `run_scheduled`; no automatic turn expiry |
| `boardengine.bdgl` + `expr` | Compile restricted `.bdgl` into IR; safe expression AST evaluator | Pure Python; loaded by pack loader | **B** | Suitable if Mystic Wood's rules are authored as pack content; finite opcode surface may need carefully scoped additions |
| `boardengine.pack` + `overlays` | Directory/zip pack load, manifest/preflight/path guard, overlay merge, ruleset hash and reference checks | JSON, zip, BDGL | **B** | Reuse once Mystic Wood is a complete validated pack; current BP/SS directories are incomplete by this contract |
| `boardengine.ui.GenericHostView` and adapters | Arcade prompt panel, host navigation, generic node rendering and hex/graph adapters | `GenericSession`, Arcade | **C** | Interaction and overlay patterns can be reused. Current renderer draws generic circular nodes, not a 9×5 rotating-tile board, multiple tokens or persistent encounter cards; `amount` prompt is not represented by a dedicated input widget |
| BP `HexMap`/renderer | BP-specific fixed hex data, rivers/roads, markers and current Prince token | BP `GameData`, Arcade | **C** | Reuse geometric ideas only; BP identifiers/semantics and one-token renderer do not satisfy Mystic Wood |
| SS sector/local map and renderer | System graph and local nodes with action hit targets on sector/system/surface tabs | SS `GameData`, Arcade | **C** | Reuse spatial-scale and hit-target patterns, not its ship-specific data/model |
| BP/SS save managers, state classes, session APIs | Game-specific save slots, profile, statistics and undo | Only their own game package | **D** | Schemas are incompatible and include game-specific state. Do not make Mystic Wood depend on either save manager |
| BP/SS combat and event code | Rules for those two copyrighted games | Their respective engines/data | **D** | Not generic abstractions; porting would import unrelated rules and create tight coupling |

## Extension mechanisms already present

BoardEngine provides pack overlays, archetype hooks, a priority hook bus, event cancellation flags for select movement operations, scheduled procedure triggers, entity/zone mutation, and a closed VM opcode language. Those are real extension points. They do not automatically implement duration semantics, active-player rotation, encounter queues, tile rotation, or multiplayer interaction; these require game rules and in some cases VM/API changes.

## Existing pack limitation

`packs/README.md` labels BP and SS as validated packs. On disk, both directories contain only `rules/*.bdgl`; neither has a `manifest.json`, board, state/archetype data, or a complete set of pack files. The test suite's `test_barbarian_prince_pack` and `test_star_smuggler_pack` fail at missing manifest. The only complete runnable pack observed is `packs/ashen_road`.

## Recommendation

For Mystic Wood, prefer BoardEngine's deterministic state/session and rule VM, subject to a proof pack and narrow, tested extensions. Keep Mystic Wood-specific board, encounter, turn, and victory logic in its pack/domain layer. Build a bespoke map renderer. Do not consolidate BP or SS as part of this work.

## Evidence

- [Generic engine/session](../../src/boardengine/engine.py#L35)
- [World state and snapshot projection](../../src/boardengine/state.py#L289)
- [Dice service](../../src/boardengine/dice.py#L35), [topologies](../../src/boardengine/topology.py#L30)
- [RuleVM](../../src/boardengine/vm.py#L40), [pack loader](../../src/boardengine/pack.py#L1)
- [Generic UI host](../../src/boardengine/ui/host_view.py#L40), [map adapters](../../src/boardengine/ui/adapters.py)
- [Pack expectations](../../packs/README.md), [pack tests](../../tests/test_boardengine_packs.py#L11)
