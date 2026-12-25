# Barbarian Prince — Python & Arcade Implementation Proposal

**Target Stack:** Python 3.11 · Arcade 3.3.x · `uv` · Pydantic v2 · `pytest`  
**Source Material:** `reference/barbarianprince/` (1981 Heritage USA / Arnold Hendrick solo boardgame, freely distributed under the April 21, 2003 Reaper Miniatures Dwarfstar Distribution Agreement)  
**Status:** Draft Proposal for Review — *No application code written yet*

---

## 1. Executive Summary & Licensing Constraints

*Barbarian Prince* is a deterministic-rules, dice-driven, solo narrative hex-crawl boardgame spanning up to **70 days (10 weeks)** across a **20 × 23 flat-top hex map** (460 hexes, partial edge hexes playable). The player controls **Prince Cal Arath** (Combat Skill 8, Endurance 9, Wealth Code 2, Wit & Wiles 2–6) trying to reclaim the Northlands throne by raising 500 gold or triggering one of several alternate victory conditions.

Because the game is fundamentally a **turn-based state machine with heavy branching narrative events**, the core architectural principle of this proposal is a **strictly decoupled, headless simulation core** (`engine/`) that communicates with an **Arcade 3.x presentation layer** (`ui/`) via typed immutable snapshots and player commands/intents. This guarantees:

- 100% deterministic unit/integration testing with seeded RNG (`pytest`, no GPU/window required).
- Clean handling of deeply nested event continuations (`r204` → `r207` → `r231–r280` → `e052` → `r219` → `e053` → `r220` → `r225`).
- Zero risk of game logic leaking into `arcade.View` draw/input callbacks.
- Effortless save/load, autosave, and full replay logging for local debugging.

### Licensing & Distribution Constraint (Dwarfstar Agreement)
Per `BarbarianPrince_Improved Travel Table.pdf` (page 6, dated April 21, 2003, signed Ed Pugh, CEO, Reaper Miniatures):
- **Copyright remains solely with Reaper Miniatures** (not public domain).
- Digital reproductions of the copyrighted game text/graphics may be distributed **free of charge only**, with **no fee or monetization of any kind**.
- A copy of the Dwarfstar Distribution Agreement **must be conspicuously posted** alongside any distributed copyrighted assets/files (e.g., inside the repo `docs/` and an in-game Credits/License modal).

---

## 2. Ruleset & Subsystems Analysis

The reference ruleset is split into three numbered spaces:
- **Rules & Tables (`r201`–`r343`)** — core mechanics, daily actions, lookup tables, and recurring encounter resolution blocks (`r300`–`r343`). Note: `r229` and `r282`–`r299` do not exist; `r230`–`r281` live in `barbarianprince_travel.pdf`.
- **Narrative Events (`e001`–`e166`)** — story encounters, settlements, quests, hazards, secrets, and win/loss paths.
- **Special Possessions (`e180`–`e195`)** — magic items, potions, talismans, winged mounts, and victory relics. Note: `e167`–`e179` do not exist.

### 2.1 Core Resources & Tracks (`BarbarianPrince_GameTracks.pdf`)
- **Time Track:** 10 Weeks × 7 Days = 70 Days max. Losing condition at end of Week 10 Day 7 if victory has not been achieved.
- **Prince Stats (`r202`):** CS = 8, Max END = 9, Starting Wealth Code = 2 (rolled on `r226` → 0–4 gp), Wit & Wiles = `max(2, 1d6)`. *(Note: replay challenge rule allows W&W −1 after a win, +1 after a loss.)*
- **Food Supply:** Integer units (1 load each; doubles to 2× daily requirement in waterless desert hexes).
- **Gold:** Integer (note: porters cost ½ gp/day in `r210` roll 12 — track gold as integer half-units or `float`/`Decimal` with exact ½ increments).
- **Endurance & Wounds (`r221`):** Track `normal_wounds` and `poison_wounds` separately (poison cannot heal via rest `r222`). Serious wound at `total_wounds >= end / 2` (or `ceil` — flagged in §8). Unconscious at `total_wounds == end - 1` (CS drops to 0). Dead at `total_wounds >= end`.
- **Party Followers (`r201`):** Each follower carries `CS`, `END`, `wealth_code`, `normal_wounds`, `poison_wounds`, `daily_wage`, `mount`, `personal_gold`, `personal_items`, `flags` (e.g., `guide`, `guide_scope`, `true_love`, `escapee`, `fugitive`, `looter`, `magic_user`, `cleric`, `race`, `wing_capable`, `group_id` for bond-desertion like Amazons/bribe-to-hire groups, `starvation_days`).
- **Transport & Loads (`r206`):** Food = 1 load/unit; Gold = `ceil(gold / 100)` loads; Carried person = 20 loads; Unmounted human/porter = 10 load cap; Mount = 30 load cap (or rider + 10 loads). Certain special items have explicit load weights (e.g., Nerve Gas Bomb `e190`, Dragon's Eye `e098`, Roc's Beak `e099` = 1 load each).
- **World Memory (Persistent Hex/Game Flags):** Discovered hidden locations (ruins `e064`, hidden towns `e065`, halfling town `e070`, secret temple `e066`, elven town/fortress `e165`/`e166`, dwarf mines `e059`, wizard tower `e068a`, eagle lair `e115`), placed caches (`r214` with gold/items), per-hex reputation modifiers (e.g., `r209` roll 5/7, `r212` roll 2 abandoned temple, `r212` roll 4/10 banned hex, `r211` lord locks/bribes/purify flags, `e054` Goblin Keep return capture, `e046` Gateway entry count, `e042` Alcove used), global flags (Mark of Cain `e018`, kidnapped daughter `e154`, known secrets `e143`–`e146`, Royal Guard active north of Tragoth `e002`, active quest timers like `e044` 30-day pledge, `e024` slavery state, `e035` Spell of Chaos mindless state, `e092` flooded hex, `e079` continuing rains, `e086` High Pass entry direction, `e087`/`e089` impassable entry direction).

### 2.2 Subsystems Overview

| Subsystem | Rules Covered | Key Complexity |
| :--- | :--- | :--- |
| **Hex Map & Topology** | Mapboard, Edges, `r204`, `r205`, `r213`, `r218` | Flat-top 20×23 grid; rivers sit on **hex edges**, not tiles; roads connect hex pairs with implicit bridges (e.g., `1318`–`1319`); direction vectors `1-N..6-NW`; edge clamping & river-blocked escapes; across-river virtual state (`r205d`). |
| **Daily Action Dispatcher** | `r203`, `r208`–`r214`, `r222` | Contextual gating (any hex vs town/castle/temple/ruins/raft/cache); override states when enslaved (`e024`), chaotic (`e035`), flooded (`e092`), imprisoned (`e061`–`e063`), or forced retreat (`e087`/`e089`). |
| **Travel & Movement** | `r204`–`r207`, `r213`, `r219`, `r230`–`r281` | Speed 1 (foot), 1–2 (mounted / short hop), 1–3 (airborne, 4 with `e104`), 2 up / 3 down (rafting). Per-step lost check, road bypass, airborne drift (`r205c`), river crossing double-lost check (`r205d`), event-halting semantics (`r204f`). |
| **Event Engine & Resolution Blocks** | `e001`–`e166`, `r300`–`r343` | Nested event chaining, dynamic modifiers (party composition, terrain, prior flags, Wit & Wiles, `e182` Gift of Charm rerolls, `e189` Charisma Talisman), deferred events (`e002` post-event pre-meal, `e075` post-meal). |
| **Combat & Injury** | `r220`, `r221`, `r300`–`r310`, `r330` | Match-up assignment UI, round-by-round strike ordering, surprise bonus round, `r220c` Combat Table lookup with exact wound modifiers, special combat hooks (Fireball `e023`, Troll regen `e057`, Spectre poison-only `e034`, Boar charge `e083`, Wolves mount-kill `e075`, Mirror friendly-fire `e047`, Nerve Gas Bomb `e190`, Shield of Light `e193`, Resistance Ring `e191`), rout (`r220f`), group escape (`r220e`). |
| **Economy, Loot & Inventory** | `r206`, `r214`, `r225`, `r226`, `e180`–`e195` | Wealth code rolling + recursive A/B/C possession draws, personal vs prince ownership (once gifted, cannot be reclaimed unless follower dies), looter equal-share checks (`r331`/`r340`), load redistribution & forced caching/abandonment. |
| **Evening Upkeep** | `r215`–`r217`, `r228`, `e096`, `e180`, `e181` | Hunting (with rest bonus & farmland constabulary/mob check `r215c`), purchased meals & rations, mount fodder/stables, desert 2× water penalty, starvation & desertion, lodging room-sharing rules (clergy/mages/true love require solo rooms), thieves stealing unstabled mounts, true love reunion roll (`r228`). |
| **Victory & Defeat Evaluator** | `e001`, `r212`, `e044`, `e144`, `e152`, `e161`, `e194`, `r221c` | Multi-path win/loss checks evaluated at event resolution, location entry, and day rollover; `e192` Resurrection Necklace intercepts Prince death once at end of day. |

---

## 3. Core Game Loop & Subsystem Flow Diagrams (Mermaid)

### 3.1 High-Level Core Daily Loop

```mermaid
flowchart TD
    Start([New Game: e001]) --> Init[Roll W&W r202, Starting Gold r226, Start Hex 1d6]
    Init --> DayStart[Day Start: Check Captivity / Chaos / Flood / Rains / Mob]
    DayStart --> ForcedState{Override Active?<br/>e024 / e035 / e061-63 / e092}
    ForcedState -- Yes --> ResolveForced[Resolve Forced Day Rule]
    ForcedState -- No --> SelectAction[Player Selects Daily Action r203]

    SelectAction --> ActionRouter{Action Type}
    ActionRouter -- Travel r204 / Raft r213 --> TravelSub[Travel Subsystem]
    ActionRouter -- Rest r222 --> RestSub[Check Terrain Event r207<br/>If safe: Heal 1 normal wound each]
    ActionRouter -- Search Cache r214 --> CacheSub[Check Event r207 -> Roll 1d6]
    ActionRouter -- Search Ruins r208 --> RuinsSub[Roll 2d6 on r208 Table]
    ActionRouter -- News r209 --> NewsSub[Roll 2d6 + Modifiers]
    ActionRouter -- Hire r210 --> HireSub[Roll 2d6 -> Party / Mounts]
    ActionRouter -- Audience r211 --> AudSub[Roll 2d6 on Hex Lord Table]
    ActionRouter -- Offering r212 --> OfferSub[Pay >=1gp -> Roll 2d6 + Mods]

    TravelSub & RestSub & CacheSub & RuinsSub & NewsSub & HireSub & AudSub & OfferSub --> EventStack[Drain Event Continuation Stack]
    ResolveForced --> PostEventChecks

    EventStack --> PostEventChecks{North of Tragoth?}
    PostEventChecks -- Yes --> GuardCheck[e002 Royal Guardsmen Check]
    PostEventChecks -- No --> EveningMeal
    GuardCheck --> EveningMeal[Evening Meal & Hunting r215]

    EveningMeal --> PostMealEvents[Deferred Night Events<br/>e.g., e075 Wolves, e084 Bear, e049]
    PostMealEvents --> Starvation[Starvation & Desertion r216]
    Starvation --> Lodging{In Town / Castle / Temple?}
    Lodging -- Yes --> PayLodging[Lodging & Stables r217]
    Lodging -- No --> EndDayItems
    PayLodging --> EndDayItems[End-of-Day Effects:<br/>e180/e181, e096 Mounts, e192 Revive, r228 Love]

    EndDayItems --> CheckOutcome{Win or Loss?}
    CheckOutcome -- Win --> Victory([Victory Screen])
    CheckOutcome -- Prince Dead / Day > 70 --> Defeat([Defeat Screen])
    CheckOutcome -- Continue --> AdvanceDay[Advance Time Track +1 Day<br/>Autosave Snapshot]
    AdvanceDay --> DayStart
```

### 3.2 Travel, Getting Lost, River Crossing & Airborne Flow (`r204`–`r205`, `r213`)

```mermaid
flowchart TD
    TStart([Begin Travel Step]) --> Mode{Travel Mode}
    Mode -- Road r204c --> RoadEvent[Roll Road Event r207<br/>Lost = NEVER]
    RoadEvent -- Event Triggered --> RunEvent[Run Event -> Check r204f<br/>Stops movement unless Talk or Combat Kill-All]
    RoadEvent -- No Event --> DestEvent[Roll Destination Terrain Event r207]

    Mode -- River Crossing r204e --> CrossLost[Check Lost Crossing River r205<br/>2d6 >= 8]
    CrossLost -- Lost --> StayOrigin[Remain in Origin Hex<br/>No Event, Day Ends]
    CrossLost -- Success --> CrossEvent[Roll 'Cross River' Event r207]
    CrossEvent --> VirtualBank[Mark Party 'Across River Edge' r205d]
    VirtualBank --> EnterLost[Check Lost Entering Dest Terrain r205]
    EnterLost -- Lost --> ReturnBank[Return to Origin Hex, KEEP Across-River Flag]
    EnterLost -- Success --> DestEvent

    Mode -- Ground / Foot / Mounted --> GroundLost[Check Lost Leaving Origin r205<br/>Guide -1; if lost 1d6>=4 guide deserts]
    GroundLost -- Lost --> LostEvent[Remain in Origin; Roll Dest Terrain Event r205]
    GroundLost -- Success --> DestEvent

    Mode -- Airborne r204d --> AirLost[Check Lost Airborne 2d6 >= 12]
    AirLost -- Lost --> Drift[1d6>=4 -> Drift 1 hex random dir r205c]
    AirLost -- Success --> AirEvent[Roll 'Airborne' Event r207]
    Drift --> AirEvent
    AirEvent --> LastStep{Final Hex of Day?}
    LastStep -- Yes & No Air Event --> DestEvent
    LastStep -- No --> NextStep[Continue Next Step if Moves Remain]

    Mode -- Rafting r213 --> RaftMove[Move 3 down / 2 up hex-sides]
    RaftMove --> RaftStop{Roll 2d6 == 12?}
    RaftStop -- Yes --> Dismantle[Raft Halts / Dismantles]
    RaftStop -- No --> RaftCamp[Pick Adjacent Bank Hex]
    Dismantle --> RaftCamp
    RaftCamp --> RaftEvent[Roll r230 Raft Event -> Then Hex Terrain Event]

    DestEvent --> MoveCheck{Remaining Move<br/>& r204f Allows?}
    MoveCheck -- Yes --> TStart
    MoveCheck -- No --> TEnd([End Travel Action])
```

### 3.3 Combat Resolution Flow (`r220` & `r221`)

```mermaid
flowchart TD
    CStart([Enter Combat r220]) --> InitRoll[Determine Initiative / Surprise<br/>r300-r310 or r330]
    InitRoll --> Surprise{Surprise Side?}
    Surprise -- Yes --> BonusRound[Free Bonus Strike Round<br/>Allow e190 Nerve Gas Bomb / e141 Hydra's Teeth]
    Surprise -- No --> RoundStart
    BonusRound --> RoundStart([Start Combat Round])

    RoundStart --> EscapeOpt{Player Chooses Group Escape?<br/>r220e}
    EscapeOpt -- Yes --> EscapeRoll[Roll 1d6 >= 4]
    EscapeRoll -- Success --> DoEscape([Trigger r218 Random Hex Escape])
    EscapeRoll -- Fail --> EnemyStrike

    EscapeOpt -- No --> Matchups[Player Assigns Party <-> Enemy Matchups<br/>Each PC faces >=1 enemy; extra PCs pile on]
    Matchups --> FirstSide[First-Strike Side Attacks Sequentially]
    FirstSide --> ResolveStrike[diff = attacker.CS - target.CS<br/>total = 2d6 + diff + wound_mods<br/>Lookup r220c Table -> Apply Wounds]
    ResolveStrike --> RingCheck[Trigger e191 Ring / e187 Amulet / e185 Poison / e186 Magic]
    RingCheck --> DownCheck{Target Dead or Unconscious?}
    DownCheck -- Unconscious --> SetZero[CS = 0; check Prince follower desertion r221b]
    DownCheck -- Dead --> KillHook[If Player Kill: Offer Rout Check r220f<br/>1d6 == 6 -> Non-elite foes flee]

    KillHook --> AllDead{Enemy Wiped Out / Routed?}
    AllDead -- Yes --> Loot[Loot Wealth r225/r226 if No Rout<br/>Equal Share Check for Looters r331/r340]
    AllDead -- No --> SecondSide{Second-Strike Side Alive?}
    SecondSide -- Yes --> EnemyStrike[Second-Strike Side Attacks]
    EnemyStrike --> EndRound[End-of-Round Hooks:<br/>e057 Troll Regen, e075 Wolf Mount Kill,<br/>e012 Protector Arrival, e008 Halfling Flee]
    EndRound --> PartyDead{All Party Down / Prince Dead?}
    PartyDead -- Yes --> DefeatCheck([Death / Unconscious Handling])
    PartyDead -- No --> RoundStart
    Loot --> Durability[Post-Combat Checks: e193 Shield, e185 Poison Wear]
    Durability --> CEnd([Exit Combat])
```

### 3.4 High-Level Layered Module Architecture

```mermaid
flowchart LR
    subgraph Presentation ["Arcade 3.x Presentation Layer (src/barbarian_prince/ui/)"]
        Views["Views: Title, MainGame, Combat, Inventory, Ending"]
        MapRender["HexMapRenderer (Camera2D + SpriteList)"]
        HUD["HUD & Event Card Panel (arcade.gui)"]
        Audio["Optional SFX / Audio Service"]
    end

    subgraph Controller ["Application Controller (app/)"]
        Loop["GameSession Facade"]
        SaveMgr["SaveManager (Atomic JSON + Replay Log)"]
    end

    subgraph Core ["Headless Rules Engine (engine/) — Zero Arcade Imports"]
        SM["StateMachine & Continuation Stack"]
        Rules["Subsystems: Travel, EventVM, Combat, Economy, Upkeep"]
        RNG["Seeded RNG Protocol"]
        Model["Domain Models: GameState, HexMap, Party, Item"]
        Audit["Victory & Errata Policy Config"]
    end

    subgraph Data ["Data-Driven Assets (data/ & assets/)"]
        MapJSON["map_hexes.json / edges.json"]
        TablesJSON["travel_tables.json / combat.json / treasure.json"]
        EventsJSON["events_e001_e195.json / rules_r300_r343.json"]
        Sprites["Hex Tiles / Icons / Parchment UI Art"]
    end

    Views --> Loop
    HUD --> Loop
    MapRender --> Views
    Loop --> SM
    Loop --> SaveMgr
    SM --> Rules
    Rules --> Model
    Rules --> RNG
    Rules --> Audit
    Data --> Model
    Sprites --> MapRender
    Sprites --> HUD
```

---

## 4. Architecture Decision Records (ADRs)

### ADR-001: Runtime, Packaging & Quality Tooling
- **Status:** Proposed
- **Context:** `DESIGN-PROMPT.md` mandates Python 3.11 and the most recent compatible version of Arcade, managed and packaged with `uv`.
- **Decision:**
  - Pin `requires-python = ">=3.11,<3.13"` (targeting **Python 3.11.x** as primary tested version).
  - Use **Arcade 3.3.x** (Pyglet 2.x backend, `Camera2D`, modern `arcade.gui` widgets). Avoid all deprecated Arcade 2.6 APIs (`arcade.Camera`, `draw_rectangle_filled` legacy signatures).
  - Use **`uv`** with `pyproject.toml` and committed `uv.lock` using the `src/` layout.
  - Core runtime deps: `arcade>=3.3,<4.0`, `pydantic>=2.7,<3.0`.
  - Dev deps: `pytest`, `hypothesis` (property tests), `ruff` (lint/format), `mypy --strict` on `engine/`.
- **Consequences:** Single-command bootstrap (`uv sync && uv run bp-game`), reproducible builds, fast CI checks (`uv run pytest`).

### ADR-002: Strictly Decoupled Headless Simulation Engine
- **Status:** Proposed
- **Context:** Solo boardgames have intricate nested rules that break quickly if intertwined with rendering or `on_mouse_press` callbacks.
- **Decision:** Enforce a hard architectural boundary: `barbarian_prince.engine` may **never** import `arcade` or `pyglet`.
  - The engine exposes `apply(state, command) -> (new_state, ui_events, pending_prompt)`.
  - Whenever player input is required (daily action, hex selection, event choice, combat matchups, gift/loot distribution, item use, sacrifice choice), the engine halts cleanly with a typed `Prompt` object (e.g., `ChoicePrompt`, `HexSelectPrompt`, `CombatMatchupPrompt`, `TradePrompt`, `LoadRebalancePrompt`).
  - The Arcade layer renders the active `Prompt`, collects user selection, and submits a typed `Command`.
- **Consequences:** Enables automated headless playthrough fuzzing (10,000 random games checking for crashes/deadlocks), instant save/load at *any* decision point, and potential future CLI/web frontends at zero cost.

### ADR-003: Flat-Top Hex Grid Coordinate System & Edge Topology
- **Status:** Proposed
- **Context:** The original mapboard has 20 columns (`01`–`20`) × 23 rows (`01`–`23`) = 460 flat-top hexes, with four-digit `CCRR` IDs, rivers running **along hex edges**, roads connecting adjacent hex centers, and partial edge hexes marked playable.
- **Mathematical Proof from Reference Rules (`r205d`, Rules p.5):**
  > *"If you start in `1017`, try to cross to `1118`, and cross the river but get lost going into `1118`, you end your move back in `1017`. However, you are now over the river, so tomorrow you can try to enter either `1016`, `1117` or `1118`..."*
  
  This proves the coordinate layout is **0-indexed `odd-q` offset** (equivalently **1-indexed `even-q`**, where even columns `02, 04, ..., 20` are shifted down by +0.5 hex height):
  ```python
  # Hex ID "CCRR" -> q = int(CC) - 1 (0..19), row = int(RR) - 1 (0..22)
  # Neighbors in clockwise order matching rulebook 1-N, 2-NE, 3-SE, 4-S, 5-SW, 6-NW:
  EVEN_COL_0_DIRS = [(0, -1), (1, -1), (1, 0), (0, 1), (-1, 0), (-1, -1)]  # odd 1-indexed col
  ODD_COL_0_DIRS  = [(0, -1), (1, 0),  (1, 1), (0, 1), (-1, 1), (-1, 0)]   # even 1-indexed col
  # Verify 1017 (q=9 odd, row=16): N=1016, NE=1117, SE=1118, S=1018, SW=0918, NW=0917. Exact match!
  ```
- **Decision:**
  - Store `HexId` as canonical `"CCRR"` string (e.g., `"1212"`) with typed conversion helpers to offset `(q, row)` and axial `(q, r)` for distance math (needed for `e050` "within 3 hexes of settlement", `e048` "within 5 hexes").
  - Represent **rivers and roads explicitly as undirected/directed edge records** (`frozenset[HexId]` pairs):
    - River edge record stores `river_name` (`Tragoth`, `Nesser`, `Dienstal`, `Largos`), `downstream_edge` links for `r213` rafting, and `has_bridge: bool` (true wherever a road edge crosses the same pair, e.g., `1318`–`1319`).
    - Tag hexes north of Tragoth (`is_north_of_tragoth: bool`) directly in data for `e001`/`e002`/`r212`/`e044` accuracy.
  - Store `terrain: TerrainType`, `structures: list[Structure]`, `has_oasis: bool`, `region_name: str | None`, `is_partial: bool`, and `tile_variant: int` in `data/map_hexes.json`.
  - **Visual Assets Strategy:** Default to **clean, generated flat-top procedural/vector hex tile PNGs** (custom medieval palette matching the 1981 map key: farmland, countryside, forest, hills/badlands, mountains, desert, oasis, swamp + vector icons for town, castle, temple, ruins, road, river) — optionally allowing a local developer-only overlay mode using the user's scanned `barbarianprince_onepiecemap.jpg` for verification and nostalgia during digitization.
- **Consequences:** Distance calculations, direction rolls (`1-N..6-NW`), river crossings, rafting paths, and edge clamping become exact and trivial to unit-test.

### ADR-004: Continuation-Stack Event Engine & Resolution DSL
- **Status:** Proposed
- **Context:** Events in *Barbarian Prince* frequently push sub-events, loop, defer to later phases, or jump between booklets (e.g., `r208` roll 8 → reroll `r208`; `e053` roll 5 → double band and reroll; `e024` → multi-day slave loop; `e006` roll 6 → substitute `e058` *while preserving* already-selected player option; `e075` → postpone combat until *after* evening meal `r215`; `r330` → battle initiative chain).
- **Decision:** Model execution with an explicit serializable **`continuation_stack: list[Frame]`** and **`deferred_queue: list[DeferredEvent]`** stored inside `GameState`:
  - Each `Frame` holds `handler_id` (e.g., `"e052"`, `"r219"`, `"r330"`), `step` (program counter string), and `locals: dict[str, Any]` (e.g., rolled enemy count, chosen option `"talk"`, pending modifiers, reroll budget from `e182`).
  - Simple data-driven events (static lookup tables like `r208`, `r209`, `r210`, `r211`, `r212`, `r230`–`r281`, `r330`, `r341`, `r342`, `e003`–`e005` encounter matrices) live in **JSON schemas**.
  - Complex stateful events (`e024` Wizard Slavery, `e035` Chaos, `e046` Gateway, `e053` Campsite, `e060`–`e063` Prison, `e144` Baron Huldra heir quest, `e163` Slave Market, combat specials) register **pure Python handler functions** keyed by event ID.
  - Because `continuation_stack` contains only JSON-serializable data, **saving mid-event or mid-combat works out of the box** without pickle or closures.
- **Consequences:** Eliminates spaghetti callback chains, prevents stack overflows on recursive rerolls (caps safety guards with clear log entries), and makes complex multi-day/deferred events straightforward to debug.

### ADR-005: Data-Driven Content Schema & Seeded RNG
- **Status:** Proposed
- **Context:** Hardcoding 195 events and 50+ travel reference tables (`r231`–`r280`) inside Python makes auditing against the source PDFs error-prone.
- **Decision:**
  - Store all structured game tables under `data/`:
    - `map_hexes.json`, `map_edges.json` (460 hexes, rivers, roads, bridges, named settlements)
    - `travel_tables.json` (`r207` terrain rows, `r230` raft table, `r231`–`r280` 6-entry matrices)
    - `combat_table.json` (`r220c` exact lookup mapping + modifiers)
    - `treasure_table.json` (`r226` wealth codes `0..110` + lines `A/B/C`)
    - `action_tables.json` (`r208`, `r209`, `r210`, `r211` per-lord, `r212`, `r330`, `r341`, `r342`, `e195`)
    - `events_catalog.json` (`e001`–`e195` metadata, narrative summaries/text, flags, choices, lookup matrices)
  - Validate every file at load time using **Pydantic v2** schemas (catching dangling event IDs like `e226` or `e250` via a static cross-reference validator script `scripts/validate_data.py`!).
  - Inject a serializable `DiceRoller` wrapping `random.Random` whose state (or seed + roll counter) lives in `GameState`. Every roll emits a structured `DiceRollEvent(formula, dice, modifiers, total, reason)` so the UI can display animated ivory dice and exact modifier breakdowns.
- **Consequences:** Guarantees zero broken cross-references at runtime, makes balancing/errata patches single-line JSON changes, and keeps copyright-sensitive verbatim text cleanly isolated from engine code.

### ADR-006: Save/Load, Autosave & Replay Log
- **Status:** Proposed
- **Context:** A 70-day campaign takes 1–3 hours. Players need safe resumption, crash recovery, and developers need reproducible bug logs.
- **Decision:**
  - Save format: versioned JSON (`schema_version: 1`) stored in OS user data dir (`~/.local/share/barbarian_prince/saves/` via `platformdirs` or local `saves/` toggle).
  - Use **atomic write** (write `.tmp` → `fsync` → `os.replace`) to prevent save corruption.
  - Maintain 3 manual save slots + `autosave_day_start.json` (written at the start of every day) + optional **ironman mode** toggle.
  - Append every submitted `Command` (and RNG seed at game start) to a compact `replay.jsonl` file so any reported bug can be replayed deterministically step-by-step in `pytest`.
- **Consequences:** Near-zero serialization code (Pydantic `.model_dump_json()`), robust crash recovery, and effortless regression test creation from real play sessions.

### ADR-007: Arcade 3.x Rendering Pipeline & Camera Architecture
- **Status:** Proposed
- **Context:** A 20×23 hex map with crisp typography, icons, river edges, and roads needs smooth panning/zooming while keeping HUD controls pixel-sharp and click hitboxes exact.
- **Decision:**
  - Use **two `arcade.Camera2D` instances**:
    1. `world_camera`: constrained to the left/center **map viewport** (`0..62%` window width, `0..H-top_bar_h`), supports middle/right-drag pan, WASD/arrow pan, scroll-wheel zoom (`0.6×` to `2.2×`), and smooth `lerp_2d` auto-focus on the Prince token or target hex.
    2. `gui_camera`: static screen-space camera driving the top status bar, right-hand docked parchment panel, modal overlays, and tooltips.
  - Pre-bake terrain hexes, borders, rivers, roads, and static structure icons into batched `SpriteList` layers (`terrain_layer`, `edge_layer`, `structure_layer`, `overlay_layer`, `token_layer`). Only rebuild `overlay_layer` when valid moves, caches, or hovered hex change.
  - Screen-to-hex picking converts mouse coordinates through `world_camera.unproject()`, then applies exact flat-top pixel-to-cube rounding.
  - Responsive window default: `1440 × 900` (minimum `1280 × 720`, resizable).
- **Consequences:** Steady 60 FPS on integrated laptops, razor-sharp UI text at any zoom level, and accurate hex clicking even when zoomed/panned.

### ADR-008: User Interface, Layout & Mockup
- **Status:** Proposed
- **Style Direction:** Tactile 1981 dark-fantasy tabletop — **dark walnut/ironwood chrome**, **antique brass/gold hairline borders**, **warm parchment event cards**, **muted moss/ochre/slate terrain palette**, classic serif headings paired with clean high-contrast sans/tabular-mono numbers.
- **Visual Concept Mockup:** Generated and saved in the project at `src/assets/images/bp_arcade_ui_mockup_1798210921139.jpg` (viewable in the chat preview above). *Note: This AI-generated concept illustrates the visual layout, palette, and component proportions; actual in-game hex IDs, river placement, and event prose will be rendered crisply from data by Arcade.*

#### ASCII Wireframe (1440 × 900 Reference Viewport)
```text
+---------------------------------------------------------------------------------------------------+
| DAY 12 | WK 2/10 | GOLD 84/500 | FOOD 18 | LOAD 26/40 | CAL ARTH CS:8 END:7/9 W&W:4 [M][P][L][?][S] |
+------------------------------------------------------------+--------------------------------------+
|                                                            |  PARCHMENT EVENT / ACTION PANEL      |
|  INTERACTIVE FLAT-TOP HEX MAP (62% width, Camera2D)        |  +--------------------------------+  |
|                                                            |  | e052 — GOBLINS                 |  |
|   [0911]  [1011]  [1111]  [1211]  [1311]                   |  | [woodcut]  You sight a band    |  |
|        [0912]  [1012]  [1112*] [1212:Huldra Castle]        |  |            of 7 Goblins + Hob. |  |
|   [0913]  [1013]  [1113]  [1213]  [1313]                   |  |                                |  |
|        [Prince Token @ 1012]                               |  |  [🎲 3] [🎲 5]  Total: 8       |  |
|        Adjacent reachable hexes glow amber                 |  |  (Modifiers: Guide -1)         |  |
|                                                            |  |                                |  |
|   +------------------------------------------+             |  |  [  EVADE (r218)            ]  |  |
|   | Hover Tooltip: 1112 — Countryside        |             |  |  [  FOLLOW (r219)           ]  |  |
|   | Lost: 9+ | Event: 9+ | Hunt: Y | Fodder:Y|             |  |  [  FIGHT (r220)            ]  |  |
|   +------------------------------------------+             |  +--------------------------------+  |
|                                                            |  +---------------+--------------+  |
|   [Center Prince] [Zoom -/+] [Overlays: IDs|Rivers|Caches] |  | PARTY (4)     | EVENT LOG    |  |
|                                                            |  | Cal CS8 E7/9  | D11: Hunt +4 |  |
|                                                            |  | Dwarf CS6 E7  | D12: 1011->  |  |
|                                                            |  | Horse 30 load | 1112 (r204)  |  |
|                                                            |  | Guide: Yes    | D12: e052    |  |
|                                                            |  +---------------+--------------+  |
+------------------------------------------------------------+--------------------------------------+
```

#### Key Views & Modals (`arcade.gui`)
1. **TitleView:** New Game (seed input optional, W&W challenge toggle), Continue/Load Save, License & Dwarfstar Agreement, Settings (Rules Errata mode, Audio, Ironman), Quit.
2. **MainGameView:** Persistent top bar + interactive hex map + docked right-hand Action/Event Panel (displays active daily actions `r203` when idle, or active event narrative + dice roll animator + legal choice buttons during event resolution).
3. **CombatOverlay / CombatView:** Dual-column party vs enemy matchup board with click/drag pairing, first-strike indicator, live CS differential & wound modifier preview (`+2` / `-1` / `-1`), Surprise/Nerve Gas/Hydra's Teeth triggers, **Roll Round**, **Flee (`r220e`)**, and **Rout Check (`r220f`)** buttons.
4. **Party / Inventory / Load Drawer (`[P]`):** Shows every character's wounds (normal vs poison), mount, personal gold/items, permanent flags (True Love, Fugitive, Guide scope, Magic User), load bar (`used / cap`), transfer/gift warning ("Gifted items cannot be taken back!"), and cache drop/view (`r214`).
5. **Evening Upkeep Drawer:** Interactive step-through for hunting party selection (with rest bonus & farmland risk badge), meal/store spending, desert 2× warning, and lodging room allocation (`r217` solo-room rule visualization).
6. **Chronicle / Log Drawer (`[L]`):** Searchable day-by-day history with dice formulas and exact rule/event references.
7. **In-Game Rule Quick-Reference (`[?]`):** Offline tables for `r207`, `r220c`, `r226`, `r206`, plus the Dwarfstar Distribution Agreement.
8. **Keyboard Shortcuts:** `Space` / `Enter` confirm/roll, `1–6` pick event option, `WASD`/Arrows pan map, `C` center on Prince, `P` party/inventory, `L` log, `Ctrl+S` save, `Esc` close modal.

### ADR-009: Rules Errata & Configurable Strictness Policy
- **Status:** Proposed
- **Context:** Careful inspection of the reference PDFs revealed multiple genuine print typos, dangling cross-references, and ambiguities (see §7).
- **Decision:** Centralize all rule interpretations in an `ErrataConfig` dataclass stored with each save game (default: `mode="community_corrected"`, toggleable to `"strict_print"` where meaningful):
  - Never crash on dangling references (`e226`, `e250`, `r119`, `r229`).
  - Surface tooltips/log tags whenever an errata fix fires (e.g., `"[errata: r230 roll 3 -> e126]"`).
- **Consequences:** Transparent fidelity to the 1981 game without inheriting broken print typos.

### ADR-010: Testing, Fuzzing & Verification Strategy
- **Status:** Proposed
- **Decision:**
  - **Unit Tests:** Every deterministic table lookup (`r207`, `r220c`, `r226`), coordinate conversion (`1017` ↔ `1118` proof), load calculation (`r206`), wound/unconscious/poison thresholds (`r221`), lodging room allocation (`r217`), and every special possession (`e180`–`e195`).
  - **Property Tests (`hypothesis`):** Non-negative food/gold/loads invariants, map boundary clamping, river-crossing bank preservation, combat termination guarantee (no infinite loop when PCs can't harm Spectre `e034` without escape!).
  - **Headless Fuzzing Bot:** Run 5,000+ seeded full campaigns with random valid commands asserting zero unhandled exceptions, zero stuck prompts, and valid JSON round-trip serialization at every turn.
  - **Data Integrity Validator (`scripts/validate_data.py`):** Verifies 100% reachability of event IDs, reciprocal edge symmetry (if `A` has river edge to `B`, `B` has river edge to `A`), and valid hex neighbor links.
  - **Map Overlay Verification Tool:** Dev script that renders digitized `map_hexes.json` + `map_edges.json` semi-transparently over `barbarianprince_onepiecemap.jpg` so you can visually spot any mis-digitized terrain/river/road edge in seconds.

---

## 5. Proposed Repository Layout

```text
barbarian-prince/
├── pyproject.toml                   # Python 3.11, Arcade 3.3.x, pydantic, uv config
├── uv.lock
├── DESIGN-PROMPT.md
├── docs/
│   ├── IMPLEMENTATION_PROPOSAL.md   # This document
│   └── DWARFSTAR_AGREEMENT.txt      # Verbatim 2003 Reaper Miniatures agreement
├── reference/barbarianprince/       # Original PDFs and map scans (unchanged)
├── data/
│   ├── map_hexes.json               # 460 hexes (terrain, structures, oasis, flags)
│   ├── map_edges.json               # River edges, downstream links, roads, bridges
│   ├── travel_tables.json           # r207, r230, r231-r280
│   ├── action_tables.json           # r208-r212, r330, r341, r342, e195
│   ├── combat_table.json            # r220c
│   ├── treasure_table.json          # r226 + A/B/C lines
│   └── events_catalog.json          # e001-e195 narrative & table metadata
├── assets/
│   ├── tiles/                       # Flat-top procedural/CC0 hex terrain sprites
│   ├── icons/                       # Structures, tokens, item & status icons
│   ├── ui/                          # Parchment panels, dice faces, fonts
│   └── sfx/                         # Optional dice clatter, sword clash, page turn
├── scripts/
│   ├── validate_data.py             # Cross-reference & symmetry audit
│   └── verify_map_overlay.py        # Dev tool: overlay JSON grid on scanned map
├── src/barbarian_prince/
│   ├── __main__.py                  # Entry point (`uv run bp-game`)
│   ├── engine/
│   │   ├── state.py                 # GameState, Character, Item, Cache, Flags
│   │   ├── hexgrid.py               # odd-q/even-q math, neighbors, distance, edges
│   │   ├── dice.py                  # Seeded DiceRoller + RollRecord
│   │   ├── commands.py              # Typed player commands & UI Prompt models
│   │   ├── errata.py                # ErrataConfig & rule toggles
│   │   ├── data_loader.py           # Pydantic v2 schemas + JSON loader
│   │   ├── engine.py                # StateMachine facade + continuation stack
│   │   ├── travel.py                # r204, r205, r213, r218, r219
│   │   ├── actions.py               # r203, r208-r214, r222
│   │   ├── combat.py                # r220, r221, r300-r310, special combat hooks
│   │   ├── economy.py               # r206, r225, r226, trades, equal-share loot
│   │   ├── upkeep.py                # r215-r217, r228, e096, e180/e181
│   │   ├── victory.py               # Win/loss checks + e192 Resurrection Necklace
│   │   └── events/                  # Pure handler modules grouped by range
│   │       ├── encounters.py        # e002-e029, e048-e058, e071-e074, etc.
│   │       ├── locations.py         # e059-e070, e131-e139, e165-e166
│   │       ├── hazards.py           # e075-e121, e123-e127, e164
│   │       ├── quests_secrets.py    # e042-e047, e128-e130, e140-e163
│   │       └── possessions.py       # e180-e195 hooks
│   ├── app/
│   │   ├── session.py               # Bridges engine <-> Arcade views
│   │   └── save_manager.py          # Atomic JSON saves, autosave, replay.jsonl
│   └── ui/
│       ├── theme.py                 # Colors, fonts, medieval styling helpers
│       ├── map_renderer.py          # Camera2D, SpriteLists, overlays, picking
│       ├── dice_widget.py           # Animated d6 roll + modifier breakdown
│       ├── views/                   # Title, MainGame, Ending
│       └── panels/                  # EventCard, Combat, Party, Upkeep, Log, Rules
└── tests/
    ├── test_hexgrid.py
    ├── test_combat.py
    ├── test_economy_and_loads.py
    ├── test_upkeep.py
    ├── test_events_smoke.py
    └── test_fuzz_campaigns.py
```

---

## 6. Phased Implementation Roadmap

| Phase | Deliverables | Exit Criteria |
| :--- | :--- | :--- |
| **Phase 0: Foundation & Data** | `uv` project, Pydantic schemas, `data/` tables (`r207`–`r342`, `e001`–`e195` stubs), full 460-hex map digitization + `verify_map_overlay.py`, `validate_data.py`. | Visual overlay confirms map accuracy; `validate_data.py` exits 0 with zero broken refs. |
| **Phase 1: Core Headless MVP** | `engine.py`, `hexgrid.py`, `dice.py`, `travel.py`, `actions.py` (`r203`, `r222`, `r208`–`r212`), `combat.py`, `upkeep.py`, `economy.py`, `victory.py`, CLI smoke driver. | A full playable 70-day loop runs headlessly in CLI & passes unit tests. |
| **Phase 2: Arcade Map & Core UI** | `TitleView`, dual-`Camera2D` `MainGameView`, generated hex tiles, road/river edge rendering, Prince token, reachable-hex highlights, tooltip, basic Event Card & Action buttons, `SaveManager`. | You can start a game, pan/zoom the map, travel, rest, hunt, fight, save, and reload locally in Arcade. |
| **Phase 3: Complete Events & Items** | All handlers `e001`–`e166` and `e180`–`e195`, deferred queues (`e002`, `e075`), multi-day overrides (`e024`, `e035`, `e061`–`e063`, `e092`), alternate victories & quests (`e144`, `e152`, `e161`, `e194`, `r212`, `e044`). | 5,000-campaign headless fuzz bot completes with 0 crashes/deadlocks. |
| **Phase 4: Specialized UI & Polish** | Dedicated `CombatOverlay`, `Party/Load Drawer`, `Evening Upkeep Drawer`, `Chronicle Log`, animated ivory dice, offline Quick-Ref & Dwarfstar License modal, optional SFX, replay loader. | Full local QA checklist passes across `1280×720` and `1440×900` windows. |

---

## 7. Reference PDF Audit: Real Errata & Typos Found

During page-by-page review of `reference/barbarianprince/`, the following genuine errata were identified and should be explicitly handled by `ErrataConfig`:

| Source | Printed Text | Issue | Recommended Resolution |
| :--- | :--- | :--- | :--- |
| `r230` (Raft Events, roll 3) | `e226` | Non-existent event (noted in Improved Travel Table p.4). | Map to `e126` (Raft Caught in Current). |
| `r211` (Temple, roll 9) | `e250` | Non-existent event (`"Permitted to pay your respects"`). | Map to `e150` (Pay Your Respects — matching wording). |
| `r212` (Offering, roll 10) | `r229` | Non-existent rule (`"Fall in love with priestess"`). | Map to `r228` (True Love). |
| `e005` (Amazons, evade 4) | `hide r119` | Non-existent rule. | Map to `r319` (Hide). |
| `e008` (Halfling, talk 4–5) | `e341` | Wrong prefix; also roll 2 prints `4-&`. | Map to `r341` (Conversation) and `4-S`. |
| `e060` (Arrested) | `e06 2` / `e06 3` | OCR spacing typo in PDF. | Map to `e062` / `e063`. |
| `e067` (Abandoned Mines, 3) | `e-e046` | Formatting typo; roll 2 is `e051`. | Map to `e046` (Gateway to Darkness). |
| `e076` (Cat) & `e084` (Bear) | `r341` | Points to Conversation instead of Victim Selection. | Map to `r343` (Victim Selection). |
| `e112` (Eagle Clan footnote) | `r319` | Points to Hide instead of Following procedure. | Map to `r219` (Following). |
| `e129` (Caravan, roll 4) | `el 87` | OCR typo. | Map to `e187` (Anti-poison Amulet). |
| `r221b` (Unconscious Prince) | `r207` | Points to Travel Table instead of Transport. | Map to `r206` (Transport). |
| `r207` sheet (`r231–r280` note) | `(r201)` | Points to Characters instead of Travel Table. | Map to `r207`. |
| `r209` (News, roll 5) | `r209 or r210` | Missing context in `r210` text itself. | Apply `+1` to both `r209` and `r210` in that hex. |
| `e090` (Quicksand) | Roll `4` merged into `1,2,3` line | Easy to miss during digitization. | Parse `4` separately ("free only if another char/mount is already free"). |
| `e010` / `e009` (Farm) | `e017` mob trigger wording | Says "if you remain in this hex at the end of today... tomorrow morning". | Trigger check at start of next day if still in raid hex. |
| `r220c` (Combat Table) | Lists `-1,3,5,8,11`, `10,12,13,17`, `14`, `16,18,19`, `20` | Unspecified behavior for `< -1` or `> 20`. | Exact table match for `-1..20`; document policy for `> 20` (e.g., 6 wounds) and `< -1` (miss) — confirm in §8. |
| `e009` / `e052` / `e098` / `e034` | `e034` Spectre only hurt by poison/magic sword | If party lacks magic/poison weapons & fights, stalemate possible. | Verify player can always flee (`r220e`) or surrender to avoid softlock. |

---

## 8. Open Questions & Ambiguities for Clarification

Please review and let me know your preferences on these points before implementation begins:

1. **500 Gold Victory Condition Location (`e001`):** Does reaching `500+` gold trigger victory **anywhere immediately**, only at the **end of the day**, or only once you **return north of the Tragoth River** (or reach Ogon `0101` / Weshor `1501`)? *(The printed text in `e001` says "collect 500 gold pieces... return to take them out in ten weeks", which is famously ambiguous compared to `r212`/`e044`/`e194`.)* DECISION: only at the **end of the day**
2. **Combat Table Bounds (`r220c`):** Should totals **above 20** inflict 6 wounds (clamped) or miss (strict table lookup)? And should totals **below −1** always miss?
3. **Serious Wounding Rounding (`r221a`):** "equals or exceeds half his endurance" — for odd Endurance like Prince Cal Arath (END 9), is seriously wounded at **5 wounds (`ceil(9/2)`)** or **4.5 → 4**? *(Standard reading: `total_wounds >= end / 2`, so 5 wounds for END 9.)* DECISION: clamped, and 5 wounds as per standard reading
4. **Errata Default (`ADR-009`):** Do you want `"community_corrected"` as the default (fixing `e226→e126`, `e250→e150`, `r119→r319`, `r341→r343`, etc.) with a toggle for `"strict_print"`, or strict print first? DECISION: community corrected
5. **Event Prose & Copyright Handling:** Should `data/events_catalog.json` store **original concise paraphrases** of the event text (cleaner, safer for public GitHub distribution) or verbatim transcriptions of the 1981 booklets alongside the conspicuously displayed Dwarfstar Agreement? DECISION: verbatim transcriptions of the 1981 booklets alongside the conspicuously displayed Dwarfstar Agreement
6. **Hex Map Visual Style:** Do you prefer **custom-generated flat-top terrain tile sprites** (sharp at any zoom, clean indie look as in the mockup), a **freely licensed CC0 fantasy hex pack**, or an option to **render directly over `barbarianprince_onepiecemap.jpg`** with transparent highlight overlays? DECISION: custom-generated flat-top terrain tile sprites
7. **Carryover Difficulty / Wit & Wiles (`r202`):** Do you want to implement the optional rulebook campaign progression where winning lowers starting W&W by 1 and losing raises it by 1 (plus manual override)? DECISION: yes
8. **Save Policy & Undo:** Should the default be **3 manual save slots + daily autosave** with an optional **Ironman (single auto-overwriting save, no reload)** mode, or strictly roguelike permadeath? Also, should we allow an "Undo last move" option? DECISION: use 3 manual save slots and a daily autosave plus ironman option. Allow an optional undo option as part of game difficulty settings.
9.  **Digitization Workflow:** Since the 460-hex map has rich river/road edge geometry, do you want a small **interactive Arcade map-editor/verifier mode** in Phase 0 so you can quickly verify and fix any hex/river/road edge against `barbarianprince_onepiecemap.jpg` locally? DECISION: yes, generate a lightweight map editor and verifier.
10. **Scope of Audio & Polish:** Are lightweight procedural/CC0 sound effects (dice roll, sword hit, page turn, coin clink, ambient toggle) in scope for v1, or strictly visual/silent until after core gameplay is solid? DECISION: declare sounds out of scope for now
