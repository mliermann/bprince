# Comparative Architecture

## Side-by-side findings

| Concern | Barbarian Prince | Star Smuggler | Shared or different? |
|---|---|---|---|
| Game initialization | `GameEngine.new_game`: seed, Wit & Wiles, Prince, starting hex/gold, day-start checks | `GameEngine.new_game`: pattern, Cunning, Duke, ship, loan/cash, start system/node | Different engine and state construction |
| Game-state representation | One mutable `GameState`; party, mounts, caches, per-hex memory, flags, combat | One mutable `GameState`; crew, ship, cargo, banks, node/system, combat, trade | Similar aggregate pattern; incompatible schemas |
| Turn management | Day/action → multi-step travel/events → upkeep → next day; 70-day campaign | 10-hour day, movement/contact/actions, end-of-day expenses, weekly loans | Different phase machines |
| Rule evaluation | Python rule modules and large event-ID dispatcher; JSON tables/data | Python rule modules and event dispatcher; JSON table/catalog metadata | Same language/pattern, no shared rule layer |
| Event processing | Continuation frames for choices, recursive event calls, deferred queue for special timing | One pending prompt; active event state inferred from phase/prompt and action ID | Different control-flow support |
| Randomness | `GameState.rng` shared roller; seed and PRNG internals serialized | Each apply reconstructs PRNG from seed/state JSON and stores it again | Both seeded; different API and persistence |
| Map representation | 460 fixed odd-q hexes with terrain/structures and edge rivers/roads | 10 systems and 194 local/sector nodes; six connection graphs and edge movement metadata | Different spatial models; no shared topology class |
| Movement | Hex adjacency, terrain/travel mode, rivers, roads, lost checks | Local graph traversal with hours/modes and inter-system hyperjumps | Different rules and model |
| Encounters | e-ID and r-rule handling, some matrix data, event recursion, persistent continuation | Event catalog kinds and hard-coded dispatch plus broad generic fallback | Different implementation; both Python-led |
| Combat | Party-vs-enemy table combat with matchups, surprise, escape, special effects | Duke/crew combat and starship hull combat | Distinct domain mechanics |
| Inventory | Personal character items, mounts, gold, food, caches and loads | Ship cargo/secret holds, equipment, currency, caches | Similar resource concept; separate models |
| Character management | Prince, companions, enemies, numerous game-specific roles/traits | Duke, crew roles, enemy units | No shared character abstraction |
| Victory conditions | Gold at end of day, location/relic/quest wins, death/time defeat | Loan payoff, Duke death, ship destruction, loan repossession | Different policies |
| Persistence | JSON state with schema_version, RNG, combat/continuations; manual/autosave/Ironman; replay JSONL | JSON state with seed/RNG string, combat/trade; manual/autosave; no replay log found | Same format only; different save contracts |
| UI integration | `MainGameView` plus fixed hex renderer and session submit | `MainGameView` Arcade wrapper plus sector/system/surface map renderer | Similar Arcade and prompt-driven flow; separate presentation |
| Testing | unittest for rules, combat, saves, 200-seed fuzz, map geometry | unittest for data, navigation, combat, saves, 150-seed fuzz and bot | Common conventions; separate fixtures and no shared engine tests |

## What is actually shared?

No shared BP/SS game engine modules or common domain types were found. They have parallel `GameEngine`, `GameState`, `GameSession`, `SaveManager`, `DiceRoller`, data-loader, UI, and autoplay implementations. The commonality is convention and technology, not a shared executable API.

The package `boardengine` is a third runtime. It contains potentially reusable generic types and services but neither dedicated game imports it. ADR-011 says the generic runtime is intended for cartridge ports; the current complete pack is only the `ashen_road` sample.

## Relative fit for Mystic Wood

Neither dedicated game is a suitable base for a multi-player rotating-tile game without substantial game-specific duplication:

- BP is the better behavioral reference for multiple dependent encounter effects, multi-turn combat and timed narrative states, because it serializes continuation frames and deferred events.
- SS is the better reference for multiple connected spatial scales, selectable movement modes and structured map data.
- BoardEngine is the best candidate foundation for a new game because it already models entities/zones, hidden-zone snapshots, a seeded RNG, generic prompts, persisted VM frames and pluggable graph/hex topology. However, its active-seat state has no VM transition and its generic UI does not implement tile/node presentation or map mutation. It is a starting platform, not proven ready-made support.

The choice should be BoardEngine for new Mystic Wood work only after its pack and turn-control gaps are addressed. Importing BP or SS abstractions directly would couple the new game to rules unrelated to Mystic Wood; building another standalone engine would repeat data/session/UI infrastructure.

## Evidence

- [BP engine](../../src/barbarian_prince/engine/engine.py#L42), [BP state](../../src/barbarian_prince/engine/state.py#L376)
- [SS engine](../../src/star_smuggler/engine/engine.py#L50), [SS state](../../src/star_smuggler/engine/state.py#L423)
- [BoardEngine generic engine](../../src/boardengine/engine.py#L35), [BoardEngine state](../../src/boardengine/state.py#L289)
- [Test inventory](../../tests/)
