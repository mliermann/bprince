# Architecture Diagrams

Solid boxes/arrows describe observed source relationships. The Mystic Wood diagram is explicitly proposed; dashed arrows mark necessary extensions.

## Diagram A — Repository component architecture (observed)

```mermaid
flowchart TB
  subgraph BP["Barbarian Prince — dedicated"]
    BUI["Arcade TitleView / MainGameView"]
    BAPP["GameSession / SaveManager / autoplay"]
    BEN["GameEngine.apply / rules modules"]
    BDATA["data_loader / JSON map, tables, events"]
    BSTATE["GameState / CombatState / continuation"]
    BUI --> BAPP --> BEN
    BEN --> BSTATE
    BEN --> BDATA
  end
  subgraph SS["Star Smuggler — dedicated"]
    SUI["Arcade TitleView / MainGameView"]
    SAPP["GameSession / SaveManager / autoplay"]
    SEN["GameEngine.apply / sector, events, combat"]
    SDATA["data_loader / sector, tables, event catalog"]
    SSTATE["GameState / CombatState / TradeOffer"]
    SUI --> SAPP --> SEN
    SEN --> SSTATE
    SEN --> SDATA
  end
  subgraph GE["BoardEngine — parallel generic runtime"]
    GUI["GenericHostView / board adapters"]
    GSES["GenericSession"]
    GENG["GenericEngine"]
    VM["RuleVM"]
    PACK["load_pack / BDGL / compiled pack"]
    W["WorldState / Entity / Zone / Prompt"]
    GUI --> GSES --> GENG --> VM
    GENG --> W
    VM --> PACK
    PACK -. "complete runnable sample only" .-> ASH["packs/ashen_road"]
  end
  WEB["React/Vite overview (not a game client)"]
  BP -. "no engine import" .- SS
  BP -. "not migrated" .- GE
```

## Diagram B — Barbarian Prince turn execution (observed)

```mermaid
sequenceDiagram
  actor Player
  participant View as MainGameView
  participant Session as GameSession.submit
  participant Engine as GameEngine.apply
  participant Rules as actions/travel/events/combat/upkeep
  participant State as GameState
  Player->>View: select prompt option / map destination
  View->>Session: command dict
  Session->>State: snapshot for undo; append replay command
  Session->>Engine: apply(state, command)
  Engine->>Rules: dispatch by command type
  Rules->>State: mutate rules, RNG, logs, continuation/combat
  Engine->>Engine: _pump_state()
  Engine-->>Session: StepResult(state, prompt, new_logs)
  Session-->>View: prompt + state
  View-->>Player: redraw map, HUD, prompt and recap
  Note over Engine,State: Action -> post-action check -> upkeep -> deferred post-meal -> outcome/day advance
```

## Diagram C — Star Smuggler turn execution (observed)

```mermaid
sequenceDiagram
  actor Player
  participant View as MainGameView
  participant Session as GameSession.apply
  participant Engine as GameEngine.apply
  participant Data as GameData / tables
  participant State as GameState
  Player->>View: click map action or prompt option
  View->>Session: action_id
  Session->>Engine: apply(state, action_id)
  Engine->>State: restore DiceRoller(seed, rng_state_json)
  Engine->>Data: movement/contact/table/event lookup
  Engine->>State: mutate state, combat/trade/prompt, rolls and logs
  Engine->>State: save RNG state
  Engine-->>Session: StepResult(state, prompt, new_logs, rolls)
  Session-->>View: updated campaign state
  View-->>Player: redraw sector/system/surface map and event card
  Note over Engine,State: Exhausted hours/RRR invokes _advance_day; loans and terminal checks are phase-specific
```

## Diagram D — Game-state ownership (observed)

```mermaid
flowchart LR
  subgraph BP["BP ownership"]
    BDATA["load_game_data: JSON -> GameData"]
    BENG["GameEngine creates/mutates"]
    BST["GameState"]
    BSESS["GameSession snapshots, autosaves, replay"]
    BVIEW["Arcade reads and submits commands"]
    BDATA --> BENG --> BST
    BVIEW --> BSESS --> BENG
    BSESS --> BST
  end
  subgraph SS["SS ownership"]
    SDATA["load_game_data: JSON -> GameData"]
    SENG["GameEngine creates/mutates"]
    SST["GameState"]
    SESS["GameSession snapshots/autosaves"]
    SVIEW["Arcade reads and submits action IDs"]
    SDATA --> SENG --> SST
    SVIEW --> SESS --> SENG
    SESS --> SST
  end
  subgraph BoardEngine["BoardEngine ownership"]
    P["load_pack -> CompiledPack"]
    E["GenericEngine / RuleVM"]
    W["WorldState"]
    GS["GenericSession: undo/save/replay"]
    H["GenericHostView"]
    P --> E --> W
    H --> GS --> E
    GS --> W
  end
```

## Diagram E — Mystic Wood integration (proposed)

```mermaid
flowchart TB
  subgraph Proposed["PROPOSED — Mystic Wood on extended BoardEngine"]
    UI["Mystic Wood Arcade board/card view"]
    SESSION["GenericSession + seat-aware commands"]
    CORE["GenericEngine / RuleVM"]
    PACK["packs/mystic_wood: setup, rules, entities, locales, scenarios"]
    STATE["WorldState: seats, tile entities, encounters, statuses"]
    ROT["Proposed tile-rotation/path calculation"]
    TURN["Proposed active-seat transition + timing/expiry"]
    SNAP["Seat-filtered ViewSnapshot"]
    UI --> SESSION --> CORE
    CORE --> PACK
    CORE --> STATE
    PACK --> ROT
    PACK --> TURN
    STATE --> SNAP --> UI
  end
  EXT["Required BoardEngine extensions: active-seat progression; defined turn timing"]
  EXT -.-> CORE
  EXT -.-> SESSION
```

## Diagram F — Rule and event processing (observed + proposed)

```mermaid
flowchart LR
  subgraph ExistingBP["Observed BP"]
    TRAVEL["GameEngine / travel"]
    EVENT["trigger_event(event_id)"]
    MATRIX["JSON event matrix + Python rule resolver"]
    CONT["ContinuationFrame / Prompt"]
    COMBAT["start_combat / step_combat"]
    DEFER["DeferredEvent queue"]
    TRAVEL --> EVENT --> MATRIX
    MATRIX --> CONT
    MATRIX --> COMBAT
    EVENT --> DEFER
  end
  subgraph ExistingSS["Observed SS"]
    CONTACT["GameEngine contact / r233"]
    CATALOG["event catalog metadata"]
    DISPATCH["trigger_event / Python dispatcher"]
    FALLBACK["generic story/hazard roll fallback"]
    SPROMPT["Prompt / active_trade / CombatState"]
    CONTACT --> CATALOG --> DISPATCH
    DISPATCH --> FALLBACK
    DISPATCH --> SPROMPT
  end
  subgraph ExistingGE["Observed BoardEngine"]
    SOURCE[".bdgl / JSON pack"]
    COMPILE["compile_bdgl / load_pack"]
    VM["RuleVM frames / prompts / hooks"]
    QUEUE["ScheduledTrigger + explicit run_scheduled"]
    SOURCE --> COMPILE --> VM
    VM --> QUEUE
  end
  NEW["Proposed Mystic Wood: explicit encounter queue, seat owner and timed effects"]
  QUEUE -. "requires defined lifecycle" .-> NEW
```

## Diagram notes

- The BP and SS flows are separate code paths; diagrams do not imply they share a base class.
- Diagram A reflects README plus import/source inspection; the React overview is not an engine host.
- The BoardEngine pack boundary is real, but BP/SS directories are not complete validated packs in the checked-out tree.
- In Diagram F, the SS fallback is a source-code branch; it should not be mistaken for a rules-neutral event engine.
- Diagram E includes proposed components and proposed extensions only. The tile-rotation helper/turn manager do not exist today.
