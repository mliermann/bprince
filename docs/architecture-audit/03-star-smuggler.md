# Star Smuggler Implementation

## Overview

Star Smuggler (SS) has an independent headless Python engine and Arcade app. It does not extend the BP engine or run on `boardengine`. The coordinator is [`star_smuggler.engine.engine.GameEngine`](../../src/star_smuggler/engine/engine.py#L50); its separate session facade is [`GameSession`](../../src/star_smuggler/app/session.py#L16).

## Initialization and data

`GameEngine.new_game(seed, config)` builds its own dice roller, chooses a sector connection pattern (rolling if configured as random), establishes Cunning, creates Duke Springer and the Antelope, then initializes location, money, loan, day/hour, cargo, crew and starting travel state. The first prompt is constructed from current rules and topology.

`engine.data_loader.load_game_data` reads `data/star_smuggler/sector_map.json`, `tables.json`, and `events_catalog.json` into typed `SystemInfo`, `NodeInfo`, and `EdgeInfo` structures. The audited data contains 10 systems, 194 map nodes, six connection patterns (tests assert reachability for all six), and 243 catalog events. This data is separate from BP data.

## State and rules

`GameState` is a mutable, serialized campaign aggregate with time/hours, system/node position, travel mode, money/bank/debt, wanted systems, crew, ship/cargo, caches, current combat/trade, pending prompt, events seen, logs, outcome, and RNG state. Distinct dataclasses model characters, ship, combat, trade offers, caches, prompts and log entries. Unlike BP, it tracks a hierarchy of systems and local nodes with travel by hour, a ship position, hypercharges, market activity and loan servicing.

Rules are Python code in `engine/engine.py`, `sector.py`, `events.py`, `combat.py`, `economy.py`, and `victory.py`. JSON data supplies maps, tables, event descriptions and event `kind` metadata. Some event branches use catalog metadata; many outcomes are implemented in Python. There is no common rules engine shared with BP.

## Turn and encounter path

1. The Arcade/CLI prompt presents `PromptOption` IDs. The UI calls `GameSession.apply(action_id)`; the CLI calls `GameEngine.apply` directly.
2. `GameEngine.apply` reconstructs a `DiceRoller` from `seed` and serialized RNG state, captures log/roll boundaries, and dispatches the string action ID.
3. Movement and hyperjump actions use `sector.legal_local_moves`/`legal_hyperjumps`; entry may trigger detection and an event. Contact uses the r233 lookup. Trade, combat, jail, stasis, and event choices route into their specific modules.
4. `trigger_event` specializes trade, jail, inspection, wagers, hires and catalog combat kinds. For many remaining story/hazard entries, it uses a generic die-roll fallback that grants money, wounds the Duke, or logs generic intel rather than resolving event-specific rule logic.
5. `resolve_combat_round` mutates persistent combat/crew/ship state; enemy attacks can damage Duke or ship, and the combat state stays until an end condition.
6. When hours run out or RRR is chosen, `_advance_day` handles life support, wages, repair/healing, breakdown, weekly loan work, calendar and terminal checks.
7. Engine returns `StepResult(state, prompt, new_logs, rolls, day_advanced)`. UI recalculates its prompt and map panel.

The input contract is a string action ID rather than a typed command with a central validator. The UI and CLI normally forward an option ID from the current prompt. Several parsers assume their action ID structure; invalid IDs may no-op or fail while parsing.

## Events, combat, and completion

Event choices are represented as prompt options, but there is no serialized event continuation stack analogous to BP's `ContinuationFrame`. State can persist a pending prompt, active combat, active trade offer, jail state, and event counters. This is sufficient for the current choice/combat/trade flow, but does not establish a general nested/deferred effect engine.

Combat supports multiple enemies and crew attacks, but it is specialized to the Duke/ship. The active enemies are resolved in a fixed order; player action is shoot, brawl, escape or surrender. Space combat attacks hull and can apply starship criticals. It is not a reusable tactical combat module.

Victory/defeat is centered on paying off the Antelope loan, Duke death, ship destruction, and expired loan default. The dedicated game has no multiple human player winner protocol.

## Persistence and determinism

Each action's dice roller is restored from `state.seed` plus `rng_state_json`; after the action, PRNG state is saved back. Roll records are returned per step and a small recent-roll list is stored. `GameState.to_dict/from_dict` serialize active combat/trade/prompt and campaign state. Saves use atomic JSON writes; session autosaves at day changes and allows manual slots/undo. Profile and bot statistics are separate.

No replay command log was found for Star Smuggler. No save schema version or migration framework is represented in `GameState` or `SaveManager`. `load_game` catches all exceptions and returns `None`, so malformed or incompatible data is not distinguished from a missing save.

## Architectural differences from BP

- SS replaces BP's fixed 70-day/day-action hex loop with 10-hour days, system/local node travel, hyperjumps, commercial/shuttle access, resource markets, ship, and debt.
- SS's event catalog has typed metadata and data-driven node/system/map structures; event behavior is still Python and its fallback is deliberately broad.
- SS has a single top-level prompt and phase field, not BP's continuation/deferred queue.
- SS uses a serialized PRNG state string reconstructed for each command; BP keeps one roller object in state.
- Both engines remain pure of Arcade dependencies at their core, but have distinct state models, data, save managers, session APIs and UIs.
- SS's data-backed sector graph and mode-aware movement are useful references for multi-region connectivity, not for rotating tile-level paths.

## Mystic Wood implications

Reuse concepts, not SS classes: hierarchical locations, edge modes, event metadata, typed prompt rendering, and saving an in-progress combat are valuable patterns. SS's event fallback is not an acceptable implementation strategy for a fidelity-focused game; Mystic Wood needs explicit mechanics and persistent choice/state transitions. Its state/engine is solo-oriented and cannot provide player seats, hidden map state, trading between players, or shared combat out of the box.

## Evidence

- [SS GameEngine initialization and prompt model](../../src/star_smuggler/engine/engine.py#L68), [action dispatcher](../../src/star_smuggler/engine/engine.py#L431)
- [SS state model and JSON serialization](../../src/star_smuggler/engine/state.py#L423)
- [event dispatcher and generic fallback](../../src/star_smuggler/engine/events.py#L79), [event choice handler](../../src/star_smuggler/engine/events.py#L268)
- [sector travel](../../src/star_smuggler/engine/sector.py), [combat](../../src/star_smuggler/engine/combat.py)
- [victory/defeat](../../src/star_smuggler/engine/victory.py#L84)
- [SS session](../../src/star_smuggler/app/session.py#L32), [save manager](../../src/star_smuggler/app/save_manager.py#L97)
