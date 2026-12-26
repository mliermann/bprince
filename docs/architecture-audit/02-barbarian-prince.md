# Barbarian Prince Implementation

## Overview

Barbarian Prince (BP) is implemented as a dedicated deterministic, headless Python rules engine with mutable dataclass state. It is not presently a `boardengine` cartridge. The key coordinator is [`GameEngine`](../../src/barbarian_prince/engine/engine.py#L42); the player/session adapter is [`GameSession`](../../src/barbarian_prince/app/session.py#L14).

## Initialization

`GameEngine.new_game` creates `GameState`, attaches a seeded `DiceRoller`, establishes Wit & Wiles from an override/carryover or a roll, creates Prince Cal Arath, rolls a starting border hex from a fixed six-entry mapping, resolves starting wealth, and prepares the first day. These are mechanics in Python, not declarative setup data. Map and rule tables are loaded by `load_game_data` from `data/map_hexes.json`, `map_edges.json`, travel/combat/treasure/action tables, and `events_catalog.json`; this returns typed `HexMap`/`GameData` objects.

The title view/session can select seed, errata/difficulty, and carryover. `GameSession.new_game` invokes the engine, clears undo/outcome bookkeeping, resets the replay stream, and writes the initial autosave.

## State ownership and representation

`GameState` is the aggregate mutable campaign state. It contains the calendar and phase; current/previous hex and river-crossing markers; gold, food, party, mounts, caches, and per-hex memory; daily travel flags; a large group of BP-specific quest/status counters; combat; event continuation and deferred-event queues; prompt/log/roll projections; terminal outcome; errata/difficulty; RNG; and a UID counter. This is a centralized model, but its fields are game-specific rather than general components.

The data model is decomposed into dataclasses such as `Character`, `Item`, `Mount`, `EnemyUnit`, `CombatState`, `CacheRecord`, `HexMemory`, `ContinuationFrame`, `DeferredEvent`, `Prompt`, and `LogEntry`. Inventory and party relationships are modeled directly. Persistent discovered sites and per-location effects live in `hex_memory`; status effects such as enslavement, captivity, chaos, and quests are named fields on `GameState`.

State is mutable in-place: `GameEngine.apply(state, command)` mutates the supplied object and returns it in `StepResult`. This is neither immutable/event-sourced state nor a reducer that returns a new state. Session undo obtains JSON-compatible snapshots before applying a command.

## Rules representation

The primary rule source is Python conditionals and dedicated modules:

- `engine/actions.py`: action eligibility and actions.
- `engine/travel.py` and `engine/hexgrid.py`: movement, terrain/river/road rules, connectivity and hex math.
- `engine/events/handlers.py`: direct event-ID dispatch, event matrices, recurring rule resolution, event choices, and direct state mutations.
- `engine/combat.py`: initiative, attacks, damage, combat-specific rules and cleanup.
- `engine/upkeep.py`, `economy.py`, and `victory.py`: daily costs, loot, equipment, and outcome checks.

JSON supplies maps, event text/metadata, and rule lookup tables. For example, event `meta["matrix"]` can provide outcome tables, but the Python resolver interprets the results. There is no general reusable BP rule class or command bus. Event IDs and numbered rule references are visible directly in source.

## Turn and input path

1. `TitleView` or CLI receives the player's selection.
2. The game view converts it into a typed command dictionary (`action`, `move_hex`, `event_choice`, `combat`, `upkeep`, etc.) and calls `GameSession.submit`.
3. `GameSession.submit` snapshots state for optional undo, appends the command to replay JSONL, and calls `GameEngine.apply`.
4. `GameEngine.apply` dispatches by command type into action, movement, event choice, combat, or upkeep functions. It then calls `_pump_state` to restore the next visible prompt.
5. Travel calls `execute_travel_step`; any event result can enter `trigger_event`. Matrix events push a `ContinuationFrame` and yield a choice prompt. Combat stores `CombatState` and yields its own prompt.
6. `_after_daily_action` checks the post-action northern guards; then `_enter_upkeep` yields upkeep choices. `_finish_upkeep_and_advance` processes queued post-meal events, end-of-day victory/defeat checks and next-day setup.
7. `StepResult` returns state, prompt, day-advance flag, and logs; UI redraws from this shared mutable state and emits sound cues.

Input validation is partly upstream: prompts enumerate allowed options and movement destinations, and movement functions check legality. `GameEngine.apply` itself has no single strict command-schema validator; several invalid action paths return/no-op rather than raising. CLI/UI normally select from prompt options.

## Encounters, combat, and events

`trigger_event` applies errata resolution, logs the event, and either resolves directly, dispatches a nested event, pushes a continuation for a matrix choice, or starts combat. It guards recursive event calls with depth `> 12`. `handle_event_choice` resumes the top continuation frame. The event module is a large imperative dispatcher (1,346 lines) with named event and rule IDs.

`CombatState` records enemies, round/initiative/surprise, matchups, escapes, special combat flags, shield usage and pending loot. `step_combat` consumes one combat command at a time. `start_combat` resolves initiative and establishes matchups. `finish_combat` removes dead party members, handles items/trophies/loot and resumes the enclosing event when a continuation remains.

Deferred resolution is explicit but narrowly timed: `DeferredEvent.when` includes `post_event`, `post_meal`, and `next_day_start`; the implemented `e075` wolf path uses `post_meal`. There is no general async event loop. Player decisions are sequential; network or simultaneous decisions are absent.

## Time and game completion

`_prepare_day_start` resets daily flags and resolves continuing rain/flood checks, recurring farm retaliation, captivity, chaos, enslavement, and imprisonment. `_finish_upkeep_and_advance` drains post-meal work, checks end-of-day outcome, increments the day, and prepares the next day.

`victory.py` checks multiple endings: 500 gold at end of day (when configured), returning the Royal Helm to a specific location, bringing the Staff of Command north of the river, fulfilling a timed pledge, and other narrative wins. Defeat includes Prince death and the 70-day limit. Some terminal checks occur on location entry and others at day end.

## Randomness and tests

The simulation uses `GameState.rng` (`random.Random` wrapped by `DiceRoller`) for engine rolls and stores the PRNG state in `GameState.to_dict`. Rolls carry formula, faces, modifier, reason, and are kept in a bounded recent list; test subclasses inject fixed rolls. The engine itself has no direct `random.*` calls in the primary rules path. Autoplay policy has its own RNG, outside the engine.

The behavioral tests include fixed-roll combat/upkeep tests, JSON round-trip, save/undo/Ironman, and a 200-seed no-crash/no-stuck campaign. `test_upkeep_and_victory.py` covers victory timing and post-meal combat behavior.

## Limits relevant to Mystic Wood

- The BP model is a useful example of mutable campaign persistence, rule-specific resolution and resumable narrative/combat, but its core state is single-player and hard-wired to one hex crawl.
- Its `HexMap` and renderer represent a fixed map; the map's terrain, edges, rivers and roads do not rotate or reveal as concealed tiles.
- Named flags and event dispatch are useful design precedents for fidelity, but copying this architecture for Mystic Wood would add another game-specific engine rather than reuse.
- The continuation stack can preserve a nested event decision and combat, but there is no table of active players or player-seat protocol.

## Evidence

- [GameEngine initialization and dispatcher](../../src/barbarian_prince/engine/engine.py#L48)
- [GameState fields and serialization](../../src/barbarian_prince/engine/state.py#L376), [continuation/deferred models](../../src/barbarian_prince/engine/state.py#L298)
- [event dispatch](../../src/barbarian_prince/engine/events/handlers.py#L362), [event choice resume](../../src/barbarian_prince/engine/events/handlers.py#L1195)
- [combat start and state machine](../../src/barbarian_prince/engine/combat.py#L68), [combat step](../../src/barbarian_prince/engine/combat.py#L400)
- [victory checks](../../src/barbarian_prince/engine/victory.py#L128)
- [session submit/undo](../../src/barbarian_prince/app/session.py#L77), [persistence](../../src/barbarian_prince/app/save_manager.py#L182)
