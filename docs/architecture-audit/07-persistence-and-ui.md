# Persistence and User Interface

## Persistence comparison

### Barbarian Prince

`GameState.to_dict/from_dict` serialize campaign data including `schema_version`, combat, event continuation/deferred queues, prompts, logs, errata/difficulty, RNG state, and UID. `SaveManager` writes JSON atomically and provides manual slots, daily autosave, Ironman, profile, bot statistics and replay JSONL. The session snapshots state for undo and rebuilds the current prompt on load. `schema_version` is stored, but no migration table or version-aware converter was found. Save loading is direct JSON decoding and `GameState.from_dict`; errors can surface to callers.

Replay JSONL records the seed and submitted command objects. It does not embed an immutable rules/data hash. A replay therefore depends on the same code and data.

### Star Smuggler

`GameState.to_dict/from_dict` serialize active combat, trade offer, pending prompt, logs, campaign counters, seed and RNG state. There is no top-level save schema version or migration path in the inspected state/save code. Save manager uses atomic JSON writes and the session supports manual/autosave slots, undo, profile and bot statistics. No replay command log was found. `load_game` catches all exceptions and returns `None`; callers cannot distinguish absent/corrupt/incompatible saves through that API.

### BoardEngine

`WorldState` serializes game/pack version, ruleset hash, active overlays, seats, entities, zones, full VM frames, trigger queue, prompt, RNG, logs and outcome. `GenericSession` atomically writes JSON, checks ruleset hash on restore (strict error or warning), snapshots for undo and records command replay JSONL. State has pack version/hash but no explicit state schema migration mechanism. Hash mismatch detection is useful, but migration and compatibility policy remain unimplemented.

The persistence model can preserve a pending decision and active combat in each engine's current schema. It does not prove safe backward compatibility after changes; that requires migration/compatibility tests.

## UI architecture

### Barbarian Prince

`TitleView` handles new/load/configuration. `MainGameView` renders the fixed map, HUD, action/event/combat/upkeep prompt cards, party/log/rules overlays and converts click/key options into `GameSession.submit` commands. `HexMapRenderer` draws static terrain and icons, river/road edges, movement highlights, discovered-site rings, caches and one Prince token. The game core does not import Arcade.

### Star Smuggler

The SS UI wraps its stateful helper in an Arcade view. The helper builds HUD, cards, tabs and input rectangles; `map_renderer` provides sector, system and surface views with clickable legal movements/hyperjumps. The renderer consumes structured `GameData` node positions and action IDs. UI options are translated to `GameSession.apply`.

### BoardEngine

`GenericHostView` presents generic topology nodes, HUD tracks, prompts, recent outcomes, save/party/log/rules overlays, audio and autoplay. `HexBoardAdapter` and `GraphBoardAdapter` implement positions and picking. The current host is not a complete tile renderer: its world loop draws circles and IDs for topology nodes, not tile art/orientation/concealment/multiple tokens/cards. The host's prompt-button construction uses prompt options; a free-form amount prompt has no dedicated numeric entry widget. For privacy, `ViewSnapshot.from_world` filters hidden/owner zones, but a game-specific UI still needs to honor seat-scoped projections consistently.

## Mystic Wood map/UI fit

The existing `HexMapRenderer` offers camera, highlight, token and static map-art patterns. SS offers graph layout, tabs, hit-testing and location actions. BoardEngine provides a generic prompt panel and topology adapter. None directly renders a 9×5 board of individually hidden/rotatable tiles, path connectors, two-region state, stacked player tokens and persistent encounter cards. The new game needs a dedicated board view and card/encounter panel; reuse input, prompt and overlay conventions rather than assuming an existing renderer fits.

## Evidence

- [BP state serialization](../../src/barbarian_prince/engine/state.py#L520), [BP save manager](../../src/barbarian_prince/app/save_manager.py#L170), [BP session](../../src/barbarian_prince/app/session.py#L14)
- [SS state serialization](../../src/star_smuggler/engine/state.py#L521), [SS save manager](../../src/star_smuggler/app/save_manager.py#L97), [SS session](../../src/star_smuggler/app/session.py#L16)
- [Generic state/snapshot](../../src/boardengine/state.py#L289), [generic session](../../src/boardengine/engine.py#L202)
- [BP map renderer](../../src/barbarian_prince/ui/map_renderer.py), [SS map renderer](../../src/star_smuggler/ui/map_renderer.py), [generic host](../../src/boardengine/ui/host_view.py#L40)
