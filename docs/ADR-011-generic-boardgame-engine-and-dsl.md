# ADR-011: Generic Data- & DSL-Driven Board Game Engine

| Field | Value |
|---|---|
| **ADR ID** | ADR-011 |
| **Title** | Generic Dynamically Created Rules Engine Driven by a Board Game DSL & Data Package Spec |
| **Status** | Proposed (Initial Draft for Review) |
| **Date** | 2026-12-25 |
| **Context Repo** | `mliermann/barbarian-prince` |
| **Related Docs** | `docs/IMPLEMENTATION_PROPOSAL.md` (ADR-001 through ADR-010), `IMPLEMENTATION.md`, `docs/DWARFSTAR_AGREEMENT.txt` |
| **Target Runtime** | Python 3.11+ (headless stdlib core) · Optional Arcade 3.x / CLI / Web frontends |

---

## 1. Executive Summary & Redesign Verdict

This ADR proposes **a clean, standalone generic board game engine (`boardengine`)** driven by a declarative **Board Game Definition Language (BGDL)** and a versioned **Game Package (`.bgpack` / directory bundle)** specification. Under this architecture, *Barbarian Prince* is no longer hardcoded into Python modules—it becomes a **game cartridge** loaded dynamically at runtime alongside any other solo or turn-based board game (hex crawls, point-to-point adventures, track/dice games, card-driven narrative games, or tactical skirmishers).

### Verdict: Clean New Core vs. Incremental Refactor

> **Recommendation: Build a clean new generic engine (`src/boardengine/`) side-by-side rather than refactoring `src/barbarian_prince/engine/` in place.**

A quantitative audit of the current codebase (`15,718` lines total across Python, JSON, scripts, and tests) shows why an in-place refactor would cost **more effort, introduce higher regression risk, and leave leaky abstractions** compared to a clean new core using the existing *Barbarian Prince* implementation as a golden behavioral oracle:

| Layer / File | Lines | Coupling to *Barbarian Prince* | Reuse Verdict |
|---|---:|---|---|
| `engine/events/handlers.py` | 1,346 | **Severe** — Imperative Python handlers hardcoding `e001`–`e195`, `r300`–`r343`, item IDs, and direct attribute mutation. | Replace with BGDL scripts & data tables (keep as behavioral oracle) |
| `engine/state.py` | 663 | **Severe** — ~40 game-specific flags (`mark_of_cain`, `chaga_doses`, `true_heir_in_party`, `across_river_from`, `prince` property). | Replace with generic `WorldState` (entities, zones, components, tags, vars) |
| `engine/combat.py` | 509 | **High** — Hardcodes `r220c`, `e186` Magic Sword, `e190` Nerve Gas, `e191` Ring, `e193` Shield, Spectre/Troll rules, `r221b`. | Generalize into hook-based resolution & DSL combat procedure |
| `engine/engine.py` | 457 | **High** — Hardcodes 70-day solo phase loop (`action -> travel -> e002 -> upkeep -> post_meal -> victory`). | Replace with generic phase graph / rule-VM interpreter |
| `engine/actions.py` / `upkeep.py` / `travel.py` / `economy.py` / `victory.py` | 1,246 | **High** — Hardcodes `r203`–`r217`, 500 gp victory, Royal Helm, Ogon/Weshor, Staff of Command, ½ gp porters. | Move rules into `barbarian_prince.bgpack`; extract generic table/load/path primitives |
| `engine/dice.py` | 84 | **None** — Pure seeded serializable PRNG with structured `RollRecord`. | **Reuse directly** |
| `engine/hexgrid.py` | 213 | **Low** — `odd-q` math & BFS are generic; only `is_north_of_tragoth` / `lord` fields are BP-specific. | **Reuse math** inside pluggable `Topology` interface |
| `app/save_manager.py` | 155 | **Low** — Atomic JSON writes, manual/auto/ironman slots, replay JSONL, profile persistence. | **Reuse directly** (parameterize `game_id` & `schema_version`) |
| `ui/audio.py` & `scripts/generate_sounds.py` | 450 | **Low** — Cue classification is BP-tuned; WAV player & synthesizer are fully generic. | **Reuse player**; drive cues from semantic DSL `emit_cue` / event hooks |
| `ui/views/main_game_view.py` & `map_renderer.py` | 918 | **Medium** — Dynamic card layout, scroll, wrapping, and dual `Camera2D` map are reusable; HUD stats (`GOLD/500`, `W&W`, `PARTY`) are hardcoded. | **Refactor into `GenericHostView`** driven by `ui_layout.json` |
| `tests/` (38 passing tests, 200-seed fuzz) | 696 | Behavioral parity oracle for *Barbarian Prince*. | **Keep untouched** as regression reference during migration |

**Estimated Effort Comparison:**
- **In-place refactor:** High churn across ~4,200 lines of tightly intertwined engine code while breaking existing tests continuously; risks ending up with a "BP engine with JSON patches" rather than a truly generic runtime.
- **Clean `boardengine` + parallel port:** Predictable phased milestones; existing *Barbarian Prince* remains 100% playable and passing 38/38 tests at every step; a second small proof-of-generality game validates abstraction boundaries *before* porting *Barbarian Prince* onto the new engine.

---

## 2. Goals, Non-Goals & Core Principles

### Goals
1. **True Data/Logic Separation:** Zero game-specific titles, hex IDs, stat names, or event IDs inside `boardengine`.
2. **Safe, Serializable DSL (No `eval` / No Arbitrary Code):** Game packs are pure declarative data + constrained DSL AST/IR—safe to share, inspect, diff, lint, and load from untrusted archives.
3. **100% Deterministic & Headless:** Given `(pack_hash, seed, command_log)`, execution produces identical states, roll records, logs, and audio cues—enabling fuzzing, replay debugging, and zero-GPU CI testing.
4. **Mid-Event Persistence:** Every nested choice, die roll, deferred trigger, and stack frame is JSON-serializable, supporting save/load, autosave, Ironman, and Undo at any decision boundary.
5. **Edition / Errata Overlays as First-Class Data:** Ruleset variants (e.g., `strict_print` vs. `community_corrected` house rules/errata) are declarative patch overlays, not `if errata.mode:` branches in Python.
6. **Multi-Frontend Protocol:** One headless engine serves Arcade desktop GUI, CLI, automated test harnesses, and future web/WASM hosts through typed `Snapshot` / `Prompt` / `Command` messages.
7. **Localization & Licensing Separation:** Prose lives in keyed locale catalogs (`locales/en.json`), separate from rules logic, alongside mandatory pack license metadata (e.g., Dwarfstar Distribution Agreement).

### Non-Goals (v1)
- Real-time twitch/physics games (engine is strictly discrete, command-driven, turn/phase-based).
- Built-in online matchmaking server or accounts (design preserves multi-seat state & hidden-info visibility masks so networking can be added later without redesign).
- Visual drag-and-drop IDE for authoring DSL graphs (v1 provides CLI validator, JSON Schema, and existing map editor evolution).
- Executing arbitrary user-supplied Python/JS inside `.bgpack` bundles.

---

## 3. High-Level Architecture

```mermaid
flowchart TB
    subgraph Pack["Game Package (.bgpack / Directory)"]
        M[manifest.json<br/>id, version, license, seats]
        B[boards/<br/>hex / grid / graph / tracks]
        E[entities/<br/>archetypes, items, cards, units]
        R[rules/ & events/<br/>BGDL source or canonical IR JSON]
        T[tables/<br/>1D/2D/range/weighted lookup tables]
        O[overlays/<br/>errata & house-rule patches]
        L[locales/<br/>en.json prose & templates]
        U[ui/ & assets/<br/>layout hints, tiles, icons, sfx]
    end

    subgraph Build["Load, Validate & Compile Pipeline"]
        VAL[Schema & Overlay Merger]
        CMP[BGDL Parser & Compiler<br/>Surface DSL -> Typed IR]
        LINT[Static Analyzer<br/>refs, types, cycles, i18n keys]
    end

    subgraph Core["Generic Headless Runtime (src/boardengine/)"]
        REG[CompiledRuleset<br/>immutable IR + tables + topology]
        STATE[WorldState<br/>entities, zones, vars, stack, queue, rng]
        VM[Rule VM Interpreter<br/>opcodes + expression evaluator + gas limit]
        BUS[Hook / Trigger Bus<br/>before/after/replace interceptors]
        API[Engine API<br/>new_game / apply(cmd) -> StepResult]
    end

    subgraph Host["Presentation & Persistence Hosts"]
        SESS[SessionManager<br/>atomic saves, undo, replay.jsonl]
        ARC[Arcade 3.x GenericHostView<br/>data-driven HUD, map, cards, audio]
        CLI[Headless CLI / Fuzz Harness]
    end

    Pack --> VAL --> CMP --> LINT --> REG
    REG --> API
    STATE <--> VM
    VM <--> BUS
    API --> VM
    API <--> SESS
    SESS <--> ARC
    SESS <--> CLI
```

### Architectural Invariants
- **Zero GUI Imports in `boardengine`:** Pure Python 3.11 stdlib (+ optional `pydantic` / `jsonschema` for validation CLI).
- **Single-Step Command Contract:** `engine.apply(state, command) -> StepResult(state, view_snapshot, prompt, new_logs, audio_cues, finished)`.
- **Explicit Yield Points:** The VM never blocks waiting for user input. Any `prompt_*` opcode serializes its continuation frame onto `state.call_stack` and yields control back to the host.

---

## 4. Core Domain Model (Game-Agnostic Primitives)

Every board game handled by `boardengine` maps cleanly onto **eight orthogonal primitives**:

```mermaid
classDiagram
    class WorldState {
        +string game_id
        +string pack_version
        +string ruleset_hash
        +list~string~ active_overlays
        +int turn
        +string phase
        +string active_seat
        +dict~string, Value~ globals
        +dict~string, Entity~ entities
        +dict~string, Zone~ zones
        +dict~string, SeatState~ seats
        +list~Frame~ call_stack
        +list~ScheduledTrigger~ trigger_queue
        +RNGState rng
        +Prompt pending_prompt
        +list~LogEvent~ recent_events
        +list~LogEvent~ history
        +Outcome outcome
    }

    class Entity {
        +string id
        +string archetype
        +string owner_seat
        +string zone_id
        +string location_id
        +dict~string, Value~ stats
        +set~string~ tags
        +dict~string, Value~ data
        +list~string~ children
    }

    class Zone {
        +string id
        +string kind  "deck|discard|hand|pool|bag|inventory|board|track"
        +string visibility  "public|owner|hidden"
        +bool ordered
        +list~string~ entity_ids
    }

    class Frame {
        +string proc_id
        +int ip
        +dict~string, Value~ locals
        +string awaiting_var
        +string resume_mode
    }

    class ScheduledTrigger {
        +string trigger_id
        +string when  "immediate|post_action|post_phase|end_of_turn|day_num:N"
        +string proc_id
        +dict~string, Value~ args
        +int priority
    }

    class SeatState {
        +string id
        +string kind  "human|bot|solo"
        +dict~string, Value~ resources
        +set~string~ tags
    }

    WorldState "1" *-- "*" Entity
    WorldState "1" *-- "*" Zone
    WorldState "1" *-- "*" SeatState
    WorldState "1" *-- "*" Frame
    WorldState "1" *-- "*" ScheduledTrigger
```

### Mapping Existing *Barbarian Prince* Concepts to Generic Primitives

| *Barbarian Prince* Concept | Generic `boardengine` Representation |
|---|---|
| Prince Cal Arath & followers | `Entity` with archetype `character`, tags `["prince"]` / `["guide", "looter", "elf"]`, stats `cs`, `max_end`, `wounds`, `poison_wounds`, `daily_wage`. |
| Mounts (horse, pegasus) | `Entity` with archetype `mount`, tag `winged`, linked via `carrier_id` or `children`. |
| Special items (`e180`–`e194`) | `Entity` inside owner's `inventory` `Zone`, carrying declarative `hooks` (e.g., `e191` listens to `on_damage_received`). |
| Hidden caches (`r214`) | `Entity` of archetype `cache` placed on board node `hex_id` containing nested `inventory` zone + `gold` stat. |
| 20×23 flat-top hex map + rivers/roads/bridges | `BoardTopology(kind="hex_flat_odd_q")`, node tags (`north_of_tragoth`, `settlement`, `oasis`), edge attributes (`river`, `bridge`, `road`). |
| Virtual river bank (`r205d`) | Component datum `data.across_river_from = "1017"` on the `party` entity. |
| Global flags (`mark_of_cain`, `enslaved`, `chaos_days_left`) | `globals` / `party.tags` / timed `ScheduledTrigger` or `status` entities with `duration_turns`. |
| Event decks / Card games (future) | `Zone(kind="deck", visibility="hidden", ordered=True)` + `Zone(kind="hand", visibility="owner")` + `draw` / `shuffle` / `discard` opcodes. |
| Tracks (70-day Time Track, VP track) | `globals.day` (or `SeatState.resources.vp`) + `board` track renderer binding in `ui/layout.json`. |

---

## 5. Rules & Game Logic DSL Specification (`BGDL` v0.1)

### 5.1 Design Choice: Dual Representation (Canonical JSON IR + Optional `.bgdl` Surface Syntax)

- **Canonical Runtime Format — JSON IR (`.ir.json` / inline inside `rules/*.json`):** Strongly schema-validated via JSON Schema, trivially parsed by stdlib `json`, safe, diffable, and directly editable by tools/validators.
- **Human Authoring Format (Optional Phase 2) — `.bgdl`:** Compact indentation- or brace-based syntax that **compiles strictly 1:1 into the canonical JSON IR**. The VM only ever executes validated IR.

This avoids inventing a bespoke runtime parser before semantics are proven, while keeping rules clean and readable for game authors.

### 5.2 Type System & Expression Language

**Value Types:** `int`, `float` / `decimal` (exact fixed-point `Decimal` stored as string for ½ gp arithmetic like porters!), `bool`, `str`, `id`, `list<T>`, `map<str, T>`, `entity_ref`, `zone_ref`, `null`.

**Expression Grammar (EBNF, evaluated as pure side-effect-free JSON AST):**
```ebnf
expr      ::= literal | var_ref | path_get | unary_op | binary_op | call | ternary
literal   ::= int | decimal | bool | string | null | list_lit | map_lit
var_ref   ::= { "var": ident }                       ; local > param > seat > global
path_get  ::= { "get": [expr, string] }              ; safe dotted/key lookup
unary_op  ::= { "op": "not" | "neg" | "abs" | "ceil" | "floor", "arg": expr }
binary_op ::= { "op": "+" | "-" | "*" | "/" | "//" | "%" | "==" | "!="
                    | "<" | "<=" | ">" | ">=" | "and" | "or" | "in", "left": expr, "right": expr }
ternary   ::= { "if": expr, "then": expr, "else": expr }
call      ::= { "fn": builtin_name, "args": [expr, ...] }
```

*(Authoring sugar: simple expressions may also be written in compact string form like `"$wit >= $r"` or `"ceil($party.gold / 100)"` and compiled to the exact AST above at load time—never `eval()`ed at runtime!)*

**Built-in Pure Functions (Initial Stdlib):**
- **Math:** `min`, `max`, `clamp(x, lo, hi)`, `ceil`, `floor`, `round`, `abs`
- **Collections:** `len`, `sum`, `count(list, pred)`, `filter`, `any`, `all`, `first`, `contains`
- **Entities & Zones:** `entities(zone_or_tag, owner?)`, `has_tag(ent, tag)`, `stat(ent, key, default?)`, `items(ent, archetype?)`, `zone_items(zone_id)`, `find_by_id(id)`
- **Boards & Topology:** `node(id)`, `neighbors(node_id, filter?)`, `distance(a, b)`, `edge_attr(a, b, key)`, `bfs_nearest(node_id, pred, max_dist)`
- **Tables:** `lookup(table_id, key, clamp?)`, `lookup2d(table_id, row, col)`
- **Text:** `t(locale_key, params?)` (safe template lookup, no code execution)

### 5.3 Statement / Effect VM Opcodes

All state mutations go through a finite, closed opcode set executed by the VM:

| Category | Opcode | Behavior |
|---|---|---|
| **Control** | `seq` | Execute list of statements in order |
| | `if` | Conditional `then` / `else` branch |
| | `match` | Exact / range / wildcard dispatch on expression (ideal for dice tables!) |
| | `for_each` | Loop over bounded list with loop variable (counts against gas limit) |
| | `while` | Bounded loop with explicit `max_iters` guard (default 256) |
| | `call` | Push child `Frame` onto `call_stack` for sub-procedure `proc_id` (supports recursion & returns) |
| | `return` | Pop current `Frame`, optionally bind return value into parent frame's `awaiting_var` |
| **Randomness** | `roll` | Roll `count`d`sides` + `mod`, emit `RollRecord`, bind total to `into` var (fires `on_before_roll` / `on_after_roll` hooks) |
| | `draw` | Draw top/random `n` entities from `Zone` (`deck`/`bag`) to destination `Zone` |
| | `shuffle` | Deterministic Fisher-Yates shuffle using `WorldState.rng` |
| **State** | `let` | Bind local variable in current `Frame` |
| | `set` / `add` | Mutate `globals.*`, `seat.resources.*`, `entity.stats.*`, or `entity.data.*` (emits mutation delta) |
| | `add_tag` / `remove_tag` | Manage entity, node, or seat tags |
| **Entities & Zones** | `spawn` | Create `Entity` from archetype into zone/node with stat overrides |
| | `destroy` | Remove entity from world (fires `on_entity_destroyed`) |
| | `move_entity` | Move entity to board node (fires `on_before_move` / `on_after_move`, cancellable!) |
| | `transfer_zone` | Move card/item/token between zones (e.g. deck → hand → discard, party → cache) |
| **Events & Time** | `schedule` | Enqueue `ScheduledTrigger` (`post_action`, `post_phase`, `end_of_turn`, `turn_offset: N`) |
| | `fire_hook` | Dispatch named hook through priority-sorted listeners; supports `cancel` and value replacement |
| **Interaction (Yield!)** | `prompt_choice` | Push continuation frame, yield `Prompt(kind="choice", options=[...])` |
| | `prompt_select_node` | Yield `Prompt(kind="node_select", allowed_nodes=[...])` for map clicks |
| | `prompt_select_entity` | Yield `Prompt(kind="entity_select", candidates=[...])` (e.g. pick target/discard/transfer) |
| | `prompt_amount` | Yield numeric selector (e.g. gold to bribe or cache) |
| **Output** | `log` | Append `LogEvent(turn, ref_id, category, text=t(...))` |
| | `cue` | Emit semantic audio/VFX cue (e.g., `sfx:sword_hit`, `vfx:shake`) |
| | `end_game` | Set `WorldState.outcome` (`victory` / `defeat` / `draw` / ranking), halt VM |

### 5.4 Hook & Interceptor Bus (How Special Rules Stay Declarative)

Instead of hardcoding magic items, curses, or special powers inside Python combat/travel loops, **every entity, tag, global rule, or overlay can declare `hooks`**:

```json
{
  "id": "e191_resistance_ring",
  "archetype": "item",
  "name_key": "item.e191.name",
  "hooks": [
    {
      "on": "before_damage",
      "when": "event.target.id == self.owner_id and (event.normal + event.poison) > 0",
      "priority": 100,
      "do": [
        { "roll": { "dice": "2d6", "reason": "hook.e191.reason", "into": "r" } },
        {
          "match": {
            "expr": "$r",
            "cases": {
              "..8": [
                { "set": { "target": "event.normal", "value": 0 } },
                { "set": { "target": "event.poison", "value": 0 } },
                { "log": { "category": "combat", "ref": "e191", "key": "log.e191.block_all" } }
              ],
              "9..11": [
                {
                  "if": {
                    "cond": "event.normal > 0",
                    "then": [{ "add": { "target": "event.normal", "value": -1 } }],
                    "else": [{ "add": { "target": "event.poison", "value": -1 } }]
                  }
                },
                { "log": { "category": "combat", "ref": "e191", "key": "log.e191.deflect_one" } }
              ],
              "12..": [
                { "add": { "target": "event.normal", "value": 1 } },
                { "destroy": { "entity": "self.id" } },
                { "log": { "category": "combat", "ref": "e191", "key": "log.e191.melt" } },
                { "cue": "sfx:warning" }
              ]
            }
          }
        }
      ]
    }
  ]
}
```

**Why this matters:** Adding `e193 Shield of Light`, `e187 Anti-poison Amulet`, `e057 Troll regeneration`, `e018 Mark of Cain`, or a *completely different game's* armor card/trap/aura requires **zero engine code changes**.

### 5.5 VM Execution & Continuation Flow

```mermaid
sequenceDiagram
    participant Host as Host UI (Arcade / CLI)
    participant Eng as GenericEngine.apply()
    participant VM as Rule VM
    participant Bus as Hook Bus
    participant State as WorldState (JSON)

    Host->>Eng: command (e.g. choice "fight" or node "0802")
    Eng->>State: bind command value into top Frame.awaiting_var
    Eng->>VM: resume(State, gas_budget=10_000)
    loop While call_stack non-empty & outcome is None
        VM->>VM: fetch op at frame.proc_id[frame.ip++]
        alt Mutation / Roll / Move
            VM->>Bus: fire_hook(before_*, event)
            Bus-->>VM: modified or cancelled event
            VM->>State: apply mutation & append LogEvent
            VM->>Bus: fire_hook(after_*, event)
        else Yield Opcode (prompt_*)
            VM->>State: set pending_prompt & keep Frame on call_stack
            VM-->>Eng: YIELD (PROMPT)
        end
    end
    Eng-->>Host: StepResult(state, snapshot, prompt, new_logs, audio_cues)
    Note over Host,State: State is 100% JSON-serializable at every YIELD!
```

### 5.6 Worked Example 2 — *Barbarian Prince* Matrix Encounter (`e002`)

```json
{
  "id": "e002",
  "title_key": "event.e002.title",
  "body_key": "event.e002.body",
  "params": {
    "unit": { "archetype": "enemy", "name_key": "unit.royal_guardsman", "cs": 5, "end": 4, "wealth": 4, "count": "1d6", "mounted": true }
  },
  "do": [
    { "call": { "proc": "bp.spawn_encounter_group", "args": { "spec": "$params.unit" }, "into": "enemies" } },
    {
      "prompt_choice": {
        "title_key": "event.e002.title",
        "text_key": "event.e002.body",
        "ref": "e002",
        "options": [
          { "id": "negotiate", "label_key": "opt.negotiate" },
          { "id": "evade",     "label_key": "opt.evade" },
          { "id": "fight",     "label_key": "opt.fight" }
        ],
        "into": "approach"
      }
    },
    {
      "let": {
        "name": "mod",
        "value": "($approach == 'evade' and has_tag($party, 'mounted')) ? 1 : 0"
      }
    },
    { "roll": { "dice": "1d6", "mod": "$mod", "reason": "event.e002.roll", "into": "roll" } },
    { "let": { "name": "rule_ref", "value": "lookup2d('e002_matrix', $approach, $roll)" } },
    { "call": { "proc": "bp.resolve_r_rule", "args": { "rule": "$rule_ref", "enemies": "$enemies" } } }
  ]
}
```

### 5.7 Proof of Generality — Second Mini-Game Sketch (Card/Track Game: *Courier Race*)

To prove `boardengine` is not *Barbarian Prince* in disguise, here is a **2-player deck/track race game** using the exact same runtime:

```json
{
  "manifest": { "id": "courier_race", "seats": { "min": 2, "max": 4 }, "topology": "track_linear" },
  "zones": [
    { "id": "event_deck", "kind": "deck", "visibility": "hidden", "ordered": true },
    { "id": "discard", "kind": "discard", "visibility": "public", "ordered": true },
    { "id": "hand_*", "kind": "hand", "visibility": "owner", "ordered": false }
  ],
  "phases": [
    {
      "id": "turn",
      "do": [
        { "draw": { "from": "event_deck", "to": "hand_${active_seat}", "count": 1 } },
        { "prompt_select_entity": { "candidates": "zone_items('hand_' + $active_seat)", "into": "card" } },
        { "call": { "proc": "card.play", "args": { "card": "$card" } } },
        { "transfer_zone": { "entity": "$card", "to": "discard" } },
        {
          "if": {
            "cond": "stat($active_seat_pawn, 'pos') >= 30",
            "then": [{ "end_game": { "outcome": "victory", "winner": "$active_seat", "reason_key": "win.reached_capital" } }]
          }
        },
        { "call": { "proc": "core.next_seat" } }
      ]
    }
  ]
}
```

Zero hexes, zero combat tables, zero solo day-track—yet it runs on the **exact same VM, `Zone` visibility rules, `SaveManager`, and `GenericHostView`**!

---

## 6. Game Package & Data Specification (`.bgpack`)

A game package is either a directory or a `.bgpack` ZIP archive containing:

```text
barbarian_prince.bgpack/
├── manifest.json                 # id, title, version, engine_semver, license, seats, entry_phase
├── licenses/
│   └── DWARFSTAR_AGREEMENT.txt   # Displayed mandatorily in host UI when required by manifest
├── boards/
│   └── northlands.json           # Topology kind, dimensions, nodes, edges, regions, tags
├── entities/
│   ├── archetypes.json           # Character, Mount, Item, Cache, Enemy templates + default hooks
│   └── items_catalog.json        # e180–e194 declarative items & hooks
├── tables/
│   ├── combat_r220c.json         # Lookup table w/ explicit bounds_policy: clamp|error|default
│   ├── travel_r207.json
│   ├── treasure_r226.json
│   └── encounter_matrices.json
├── rules/
│   ├── core_phases.ir.json       # Turn/day loop, win/loss evaluators
│   ├── combat.ir.json            # Reusable combat loop calling hook bus
│   ├── travel.ir.json            # Hex travel, river/bridge, lost/event tables
│   └── events/
│       ├── e001_e050.ir.json
│       └── ...
├── overlays/
│   ├── strict_print.patch.json   # JSON Merge Patch / RFC 6902 patch restoring print typos
│   └── house_easy_mode.patch.json
├── locales/
│   ├── en.json                   # All prose, button labels, log templates, error text
│   └── de.json                   # Optional future translation without touching rules
├── ui/
│   ├── layout.json               # Top HUD bindings, map renderer mode, theme colors, keybinds
│   └── asset_manifest.json       # Semantic ID -> relative PNG/WAV paths
├── assets/
│   ├── tiles/
│   ├── icons/
│   └── sounds/
└── tests/
    └── golden_scenarios.json     # Seeded command scripts asserting exact final state hashes
```

### 6.1 Edition / Errata Overlay Specification
Instead of hardcoding `if state.errata.mode == "strict_print":` inside game logic, overlays apply **RFC 6902 JSON Patch** operations strictly before static validation and compilation:

```json
{
  "id": "strict_print",
  "title_key": "overlay.strict_print.title",
  "conflicts_with": ["community_corrected"],
  "patches": [
    { "op": "replace", "path": "/tables/travel_r230/entries/3", "value": "e226" },
    { "op": "replace", "path": "/tables/combat_r220c/bounds_policy/mode", "value": "default_zero" }
  ]
}
```

At game start, `ruleset_hash = sha256(canonical_json(merged_pack))` is saved into `WorldState`. Loading a save verifies the ruleset hash (warning cleanly if a pack or overlay changed).

### 6.2 Lookup Table Specification
Every table declares its own **lookup type** and **out-of-bounds policy**:
- `kind`: `"exact"` | `"range"` | `"matrix_2d"` | `"weighted"`
- `bounds_policy`: `"clamp"` | `"default"` (`default_value`) | `"error"` | `"wrap"`
- Example (`r220c`):
```json
{
  "id": "combat_r220c",
  "kind": "exact",
  "bounds_policy": { "mode": "clamp_split", "min_key": -1, "below_min": 0, "max_key": 20, "above_max": 6 },
  "entries": { "-1": 1, "3": 1, "5": 1, "8": 1, "11": 1, "10": 2, "12": 2, "13": 2, "17": 2, "14": 3, "16": 5, "18": 5, "19": 5, "20": 6 }
}
```

### 6.3 Localization & Text Template Spec
- **Zero prose inside `rules/*.ir.json`**. Rules emit locale keys (`event.e002.body`) + structured interpolation parameters (`{ "gold": 12, "target": "Bandit #1" }`).
- **Pluralization & formatting** supported safely via minimal formatter (e.g. `"{gold:g} gp"`, `"{count} day(s)"`).
- **License enforcement:** `manifest.license.display_required: true` forces any conforming host UI to display the referenced license file in the Title Screen and in-game menu (preserving Reaper Miniatures' Dwarfstar Distribution Agreement requirement automatically!).

---

## 7. Generic Host UI Protocol & Wireframe

The headless engine never calls Arcade. Instead, `StepResult` emits a **`ViewSnapshot`** shaped by `ui/layout.json`, allowing one Arcade host (or web/CLI host) to render any game pack cleanly:

```text
+---------------------------------------------------------------------------------+
| [HUD Slots from ui/layout.json]   DAY 12/70 • GOLD 142/500 • CAL ARATH CS 8 E 7 |
| [Seat/Turn indicator if >1]               [SFX] [Party] [Log] [Rules] [Save] [Q]|
+--------------------------------------------------+------------------------------+
|                                                  | [Header + Ref Badge]  [e052] |
|                                                  | Encounter Title              |
|            SPATIAL VIEWPORT                      |------------------------------|
|   (Rendered by BoardAdapter selected via         | Active Narrative / Prompt    |
|    manifest.topology: Hex | Grid | Graph |       | (word-wrapped, scrollable)   |
|    Track | CardTable)                            |                              |
|                                                  | +--------------------------+ |
|   [Headline Event Banner: last major event]      | | WHAT JUST HAPPENED       | |
|                                                  | | • [r207] Lost in Hills   | |
|   [Highlighted Legal Nodes / Pieces]             | | • [e052] Bandits ambush! | |
|                                                  | | Dice: [4] [5] = 9        | |
|                                                  | +--------------------------+ |
|                                                  |------------------------------|
|   [Hover Node Tooltip]  [View Toggle Buttons]    | [1. Negotiate]               |
+--------------------------------------------------+ [2. Evade]                   |
|                                                  | [3. Fight]                   |
|  (Card Hand Tray shown only if game has hands)   +------------------------------+
|                                                  | Entities / Roster | Log Prev |
+--------------------------------------------------+------------------------------+
```

### Board Renderer Plugin Contract
| `manifest.topology` | Renderer Adapter | Used By |
|---|---|---|
| `hex_flat_odd_q` / `hex_pointy_axial` | `HexBoardAdapter` (reuses `HexMapRenderer`) | *Barbarian Prince*, wargames |
| `square_grid` | `SquareGridAdapter` | Dungeon crawlers, chess-like tactics |
| `graph_p2p` | `GraphBoardAdapter` | Point-to-point campaigns, *Arkham*-style maps |
| `track_linear` / `none` | `TrackCardAdapter` | Pure narrative gamebooks, card races |

---

## 8. Static Validation, Sandboxing & Tooling

Before any game pack can run, `boardengine validate <path>` executes 6 deterministic checks:
1. **Schema Validation:** Every JSON file matches versioned JSON Schemas.
2. **Overlay Dry-Run:** Every overlay applies cleanly without path errors or undeclared conflict violations.
3. **Referential Integrity:** All `proc_id`, `table_id`, `archetype`, `zone_id`, `node_id`, `edge` references, `asset_manifest` paths, and `locale` keys resolve.
4. **Type & Expression Check:** Operator signatures, builtin arity, and literal formats (`Decimal` strings, dice formulas) validate statically.
5. **Graph & Flow Checks:** Flags unreachable events/procedures, dead-end phases without exit or `end_game`, and missing table roll ranges (e.g., `1d6` table missing key `4`).
6. **Runtime Safety Guards:**
   - **Zero `eval` / `exec` / dynamic `import`**.
   - **Gas limit** per `apply()` call (e.g. `10,000` VM ops; raises `GasLimitExceeded` cleanly instead of hanging UI).
   - **Max call stack depth** (e.g. `64` frames).
   - **Path traversal guard** for archive extraction & asset loading.
   - **Golden replay runner:** `boardengine test-pack <path>` executes `tests/golden_scenarios.json` + N seeded fuzz runs headlessly.

---

## 9. Challenges, Decision Points & Ambiguities

| ID | Decision Point / Challenge | Options | Trade-offs & Recommended Default |
|---|---|---|---|
| **DP-01** | **DSL Execution Model** | A. JSON AST tree-walker<br>B. Compiled bytecode VM<br>C. Embedded Lua / WASM | **Rec: A (AST/IR walker with flat op list + `ip`) for v1.** Stdlib-only, trivial serialization mid-frame, easy debugging; can compile to bytecode later if profiling ever matters (turn-based games run <1ms/step). |
| **DP-02** | **Authoring Syntax** | A. JSON IR only<br>B. YAML + JSON Schema<br>C. Custom `.bgdl` text syntax compiling to IR | **Rec: A+C staged.** Define canonical JSON IR first (zero ambiguity, stdlib parsing); add optional `.bgdl` sugar compiler once 2 games prove ergonomics. |
| **DP-03** | **Fractional Currency / Precision** | A. IEEE `float`<br>B. Fixed-point `Decimal` strings<br>C. Scaled integer (half-units) | **Rec: B (`Decimal` serialized as string where flagged).** Prevents floating drift for ½ gp porters (*Barbarian Prince* `r210`) without forcing every game into arbitrary fixed scaling. |
| **DP-04** | **Combat: Built-in Module vs. DSL Procedure?** | A. Hardcoded combat engine<br>B. Pure DSL procedure calling hook bus | **Rec: B (shipped as optional stdlib pack `stdlib/skirmish.ir.json`).** Keeps engine truly generic while avoiding boilerplate for RPG/hex games. |
| **DP-05** | **Deeply Nested Event Continuations** | A. Single `current_event` slot<br>B. First-class `call_stack` of `Frame`s | **Rec: B.** *Barbarian Prince* routinely chains 5+ nested events (`r204 -> r207 -> r231 -> e052 -> r219 -> e053 -> r220 -> r225`). A real serialized call stack handles arbitrary nesting cleanly. |
| **DP-06** | **Multiplayer & Hidden Information** | A. Solo-only state<br>B. Seat-aware state + `Zone.visibility` projections | **Rec: B from Day 1.** Filtering `ViewSnapshot` by `viewer_seat` costs ~40 lines now and prevents a painful rewrite later for card games or multiplayer. |
| **DP-07** | **Undo Granularity Across RNG** | A. Disable undo after rolls<br>B. Snapshot-stack undo (host policy) | **Rec: B (matching current `SessionManager`).** Pack manifest declares `allow_undo_default`; host stores pre-command JSON snapshots (with RNG state included). |
| **DP-08** | **UI Layout Expressiveness** | A. Fixed BP layout<br>B. Declarative `ui/layout.json` + BoardAdapters<br>C. Full custom view plugin API | **Rec: B for v1.** Covers 90% of board/card/hex games safely; custom Python view plugins (C) would break sandboxing/portability. |
| **DP-09** | **Rule Ambiguities & Errata** | A. Hardcode one ruling<br>B. Declarative `overlays/*.patch.json` | **Rec: B.** Handles `strict_print` vs. `community_corrected`, *and* lets players ship community balance mods/house rules without forking packs. |
| **DP-10** | **Backward Compatibility of Saves** | A. Break saves on pack update<br>B. Store `ruleset_hash` + migration hooks | **Rec: B.** Detect pack hash mismatch explicitly; optional `migrations/` transform table maps older save schemas forward. |
| **DP-11** | **Card/Stack Rule Conflicts & Infinite Hook Loops** | A. Naive recursive broadcast<br>B. Priority order + `max_hook_depth` + `once_per_event` tag | **Rec: B.** Prevents infinite loops when two items mutually modify damage or triggers. |
| **DP-12** | **Non-Standard Spatial Edge Cases** | e.g. BP `r205d` virtual river bank, split groups, off-map limbo | **Rec:** Model via entity `data` fields + explicit `"limbo"` zone + edge predicates in topology queries—never hack into core grid coordinates. |

### Key Ambiguities Requiring User Confirmation Before M1
1. **Scope of Multi-Game Target:** Should v1 optimize primarily for **solo/coop RPG hex-crawls & gamebooks**, or also prioritize **2–6 player competitive card/euro board games** (hands, bidding, hidden objectives) in M1?
2. **DSL Authoring Preference:** Do you prefer **JSON/YAML-only** packs (zero custom compiler), or should we invest early in a **concise `.bgdl` text syntax** that compiles to JSON IR?
3. **Distribution & Packaging:** Should game packs stay **local folders / `.bgpack` zips** loaded from disk, with an optional future catalog/importer?
4. **Compatibility Goal:** Should `barbarian_prince` keep running in parallel until **100% parity** is proven via seeded replay comparison, then retire the legacy hardcoded engine?

---

## 10. Phased Migration & Implementation Roadmap

```mermaid
flowchart LR
    M0["M0: Spec & Schemas<br/>JSON Schemas + Validator CLI<br/>Approve DP-01..DP-12"]
    M1["M1: Headless VM Core<br/>WorldState, Dice, Expr AST,<br/>Opcodes, Call Stack, Gas Limit"]
    M2["M2: Hooks, Boards, Tables<br/>Hook Bus, Topology Adapters,<br/>Decks/Zones, Overlay Patcher"]
    M3["M3: Second Mini-Game<br/>Ship 'Courier Race' pack<br/>Prove zero BP leakage"]
    M4["M4: Generic Host UI<br/>layout.json HUD, BoardAdapters,<br/>Semantic Audio & License Modal"]
    M5["M5: BP Cartridge Port<br/>Port e001–e195 & r201–r343<br/>200-seed parity vs legacy oracle"]

    M0 --> M1 --> M2 --> M3 --> M4 --> M5
```

| Milestone | Concrete Deliverables | Exit Criteria |
|---|---|---|
| **M0 — Spec** | JSON Schemas (`manifest`, `board`, `table`, `ir`, `overlay`, `locale`), `boardengine validate` CLI skeleton. | Sample valid & invalid packs pass/fail with line-clear diagnostics. |
| **M1 — VM Core** | Pure-stdlib `WorldState`, `DiceRoller` (reused), expression evaluator, core opcodes, serialized `Frame` stack, gas guard. | Unit tests cover recursion, mid-event save/load, gas limit, deterministic replay. |
| **M2 — Subsystems** | Priority hook bus with cancel/modify, `Hex`/`Grid`/`Graph`/`Track` topologies, `Zone` visibility masks, RFC 6902 overlay patcher. | Overlays switch table entries & policies cleanly; `e191` Ring prototype passes in pure IR. |
| **M3 — Proof Game** | Complete 2-player *Courier Race* `.bgpack` (deck, hands, track, hidden visibility). | Full game runs headlessly + fuzzes 500 seeds with **zero** game-specific code in `boardengine`. |
| **M4 — Generic UI** | `GenericHostView` (Arcade 3.x) consuming `ViewSnapshot` + `ui/layout.json`, semantic SFX cues, dynamic card/outcome panel. | *Courier Race* playable in Arcade GUI with mouse/keys, saves, undo, and SFX. |
| **M5 — BP Port** | `packs/barbarian_prince/` translating all tables, 460 hexes, edges, `e001`–`e195`, `r201`–`r343`, Dwarfstar license, `strict_print` overlay. | 200+ seeded fuzz runs + golden parity tests match legacy `barbarian_prince` oracle; legacy engine can then be archived or deprecated. |

---

## 11. Consequences & Risk Mitigation

### Positive
- Adding new games (or community variants/errata) becomes **data authoring**, not Python refactoring.
- Saves, undo, replays, fuzzing, and deterministic debugging work uniformly across every game.
- Strict separation of prose (`locales/`) enables translations and clean legal compliance (mandatory license display).
- Current *Barbarian Prince* desktop app stays stable and playable throughout development.

### Negative / Risks & Mitigations
- **Upfront engineering & tooling cost** (schemas, validator, compiler, static checks) before the first ported game matches feature parity → *Mitigate by shipping small M3 proof game early and keeping M1–M2 minimal.*
- **Verbosity of raw JSON IR** for 180+ narrative events → *Mitigate with reusable templates/macros (`bp.matrix_encounter`) and optional `.bgdl` surface syntax compiler.*
- **Subtle rules edge cases** (e.g. *Barbarian Prince*'s one-off quests, slave/prison days, group bonds) may stretch generic primitives → *Mitigate via the priority hook bus + `entity.data` bag + `stdlib` reusable procedures rather than leaking special cases into the VM.*
- **Performance of AST walker** for large fuzz suites → *Mitigate with pre-compiled integer-indexed `Proc`/opcode tuples and node lookup caches; benchmark target ≥100 campaigns/sec headless.*
