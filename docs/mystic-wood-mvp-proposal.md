# Mystic Wood Bespoke MVP Proposal

**Status:** Proposal  
**Implementation:** New Python rules engine and Arcade client; no BoardEngine dependency  
**Primary source of requirements:** the repository's [Mystic Wood rules and system notes](../Mystic_Wood_Rules_and_System_Design.md) and [agent design prompt](../Mystic_Wood_Agent_Design_Prompt.md)

> **Implementation update:** a playable development prototype is now available
> via `uv run mystic-wood` and `uv run mystic-wood --headless`. It does not yet
> satisfy the complete-MVP definition below: map topology uses a clearly
> provisional all-paths layout, and quest victories, exact spell/special-area
> effects, full encounter decisions, and save/replay are outstanding. See
> [mystic-wood-prototype.md](./mystic-wood-prototype.md) for what currently
> works and how to run it. The wireframe and test matrix remain the target.

## 1. Executive proposal

Build Mystic Wood as a self-contained, deterministic Python game with a headless rules engine, configurable automated players, and a local Arcade interface. Keep the rules engine independent of Arcade so exactly the same rules and state transitions run in desktop play, command-line games, autoplay, and tests.

The MVP is a **complete local playable game**, not a partial rules demo: 2–4 seats, all five Knight quests, the alternate King route, the verified role-card and spell catalog, persistent encounters, multiplayer interactions, and deterministic end conditions. The optional hidden-card variant, networking, online accounts, modding, custom artwork, and a card editor are outside the MVP.

No card effects or ambiguous rulings should be invented to meet a schedule. First verify catalog values and unresolved OCR/rule questions against the supplied source. A rules gap is a visible release blocker, not a success-shaped fallback.

This is a product-architecture decision for a new game. It intentionally supersedes the earlier, provisional BoardEngine adoption recommendation in [the architecture audit](./architecture-audit/10-recommended-integration.md); the audit's observations about the existing repository remain unchanged.

## 2. Product scope

### Included in the MVP

- Local hot-seat play for 2–4 players, with human and bot seats in any supported combination.
- Knight selection, initial order, board setup, hidden/revealed tile state, path-aware movement, and the specified tile rotations and mirrored transport.
- Ordered discovery and encounter resolution, challenge/approach decisions, combat that can persist between turns, and the applicable special-area/effect rules.
- Persistent card/entity ownership, companions, items, loose things, rescue obligations, statuses, and per-Knight quest progress.
- All five personal quest routes and the alternate King victory, including turn timing, interference, obligations, and loss conditions.
- JSON saves, state-version identification, command/event history, deterministic replay, and resume in pending-decision states.
- A headless runner, configurable automated players, complete bot-vs-bot games, seeded batch runs, and machine-readable results.
- A usable Arcade board view with legal actions, current prompt, encounters, inventory/companions, event log, and victory/obligation status.
- Source-verified card/rule catalog and automated acceptance tests for every implemented card and special tile.

### Excluded from the MVP

- Network play, remote matchmaking, accounts, spectators, or server authority.
- Optional hidden-card rules variant; the base game's hidden map behavior remains in scope.
- User-authored cards, scripting/modding API, visual rule editor, campaign editor, analytics service.
- Redistribution of scanned rulebook text, card faces, or original artwork. Use newly authored interface graphics and short labels; keep source references in development data only.
- Persistent cross-game profile progression or integration with the existing BP/SS engines.

“Complete game” refers to implemented, source-verified rules for the chosen base ruleset. The MVP may not be called complete while a required card's rule is unreadable or unresolved.

## 3. Architecture decision

### Core separation

```text
Arcade UI ──────┐
                ├── GameSession ── RulesEngine ── immutable GameState
Headless CLI ───┤                         │
                │                         ├── seeded RNG state
Bot runner ────┘                         ├── transition/event records
                                          └── verified card/rule catalog
```

Only the presentation and session adapters know about Arcade, files, keyboard input, or the terminal. Rules code is ordinary Python and has no Arcade import. Bots receive a player-scoped observation and legal decision, never the private full state.

### Proposed package layout

```text
src/mystic_wood/
├── __init__.py
├── __main__.py                 # Desktop/CLI entry point
├── engine/
│   ├── model.py                # GameState, Board, Player, Entity, Encounter, Quest
│   ├── commands.py             # Validated player/bot intents
│   ├── engine.py               # State transition and phase coordination
│   ├── board.py                # Coordinates, path masks, rotation, transport mapping
│   ├── encounters.py           # Ordering, interruption, deferred resolution
│   ├── effects.py              # Typed card effects and lifecycle rules
│   ├── catalog.py              # Load and validate card/rule data
│   ├── observations.py         # Player-scoped public/private view
│   ├── rng.py                  # Versioned deterministic random stream
│   └── persistence.py          # Versioned save and replay format
├── bots/
│   ├── policy.py               # Bot interface and policy registry
│   ├── strategies.py           # Named behavior profiles
│   └── runner.py               # Headless full-game and batch runner
├── app/
│   └── session.py              # Save/undo/history boundary for frontends
└── ui/
    ├── arcade_app.py
    ├── board_view.py
    ├── decision_panel.py
    └── presentation.py         # Converts state/events into display text/icons

data/mystic_wood/
├── role_cards.json             # Stable IDs and verified mechanical data
├── spells.json
├── map_tiles.json              # Tile edge masks, rotation rules, special locations
└── rule_sources.json           # Internal page/card references and verification status

tests/
├── unit/test_mystic_wood_*.py
├── property/test_mystic_wood_*.py
├── integration/test_mystic_wood_*.py
└── scenarios/mystic_wood/*.json
```

Names and boundaries are proposed; implementation should follow the repository's packaging and test conventions. Do not create duplicate mechanics in Python and JSON: JSON owns verified card/map facts; Python owns the transition semantics for a small, typed effect vocabulary.

### Rules transition contract

The engine accepts a `Command` for the active player and returns a `Transition`:

```text
Transition = {
  state: new GameState,
  events: ordered tuple[GameEvent, ...],
  decision: optional DecisionPrompt,
  status: ongoing | won | lost
}
```

`apply_command(state, command)` must:

1. Reject wrong-seat, stale-prompt, malformed, or illegal commands with an explicit validation result and no partial state mutation.
2. Resolve applicable preconditions, deterministic random draws, effects, encounter ordering, and turn timing.
3. Return a new state (or a transactionally isolated replacement) plus ordered events describing rolls, choices and rule effects.
4. Preserve pending combat, tie, rescue, transport, and other interrupted resolutions as explicit state.

Prefer frozen dataclasses and tuples for value objects; where full immutability is impractical, make the transition transactional and ensure failed commands cannot leave partial changes. Randomness is an explicit input/output to transitions, not a module-global source. Persist the PRNG algorithm/version and state. Replay guarantees are for a declared engine/rules version, not silently assumed across future versions.

The event list is an audit/display/replay aid; it is not a substitute for authoritative state. Replay starts from the initial seed/setup and reapplies recorded commands, then compares deterministic state hashes at checkpoints.

## 4. Domain model and rule data

### Board and movement

- Model 45 stable board coordinates and fixed special locations; keep coordinate identity separate from tile identity.
- Setup shuffles tiles only within their allowed region and records the seed and tile-to-coordinate assignment.
- Store each physical tile once with a unique ID, printed path-edge mask, current 180-degree orientation where applicable, reveal state, and fixed/rotatable classification.
- Store the printed counterpart mapping explicitly. Do not derive mirrored transport from geometric reflection.
- Compute connectivity from neighboring coordinates and oriented edge masks. A failed hidden-tile entry leaves the tile hidden and the Knight in place; a valid entry reveals and moves in one committed transition.
- For player/bot input, provide legal movement options and the result of a peek only to the acting player. Public UI snapshots must not contain hidden tile identities or paths.

Board data must be verified against the supplied map cards before release. The conceptual mockup below is not a source for map layout or edge data.

### Cards, entities, and effects

Each card/entity receives a stable identifier and a typed definition. Suggested card data includes:

| Field | Purpose |
|---|---|
| `id`, `kind`, `source_ref`, `verification` | Stable identity, role/spell/tile category, internal citation, and verified/unresolved state |
| `stats` | Printed strength/prowess or other numeric attributes, when applicable |
| `approach_outcomes` | Verified roll ranges and effect IDs, without copying printed prose |
| `challenge_rule` | Which stats and modifiers apply, plus the resulting effect IDs |
| `timing` | Discovery, pre-turn, challenge, approach, end-turn, or other verified timing |
| `lifecycle` | Remains, moves, joins, is removed, becomes a trophy/object, or another explicit state |
| `effects` | Typed effect records: transport, rotate, acquire/lose, capture, rescue, status, or victory check |

Effect execution is a closed set of validated Python handlers. No `eval`, arbitrary Python expression, or silent “generic event” fallback. Each card gets a traceable rule citation and focused tests; an unresolved definition prevents the catalog from being marked release-ready.

### Turn and encounter state

Represent the lifecycle explicitly:

```text
PRE_TURN
  -> CHOOSE_ACTION
  -> MOVE_OR_SPECIAL_ACTION
  -> DISCOVERY
  -> OPTIONAL_WITHDRAWAL
  -> ORDERED_ENCOUNTERS
  -> EFFECTS_AND_LOOSE_THINGS
  -> END_TURN
  -> NEXT_PLAYER
```

The state must additionally track active player, prompt/decision owner, pending tie/combat, deferred encounters, transport that postpones discovery, temporary statuses and their exact expiry point, rescue obligations, and quest milestones. One turn counter means one completed eligible player turn—not one click or engine command.

Encode the source-defined priority order as data and test it pairwise. When a tied challenge suspends resolution, retain the current encounter index and defer subsequent encounters as specified. Do not use call-stack timing or UI navigation as implicit game state.

### Rule-source discipline

Before coding card values, produce a reviewed card-catalog checklist. For every card and special tile, record its source location, transcribed mechanics, verification status, and tests. The initial OCR review of the five Knights and 32 small-deck faces is in [mystic-wood-card-ocr-review.md](./mystic-wood-card-ocr-review.md); map-card path data remains a separate verification task. Resolve any remaining source questions before implementation. Do not bundle scans or card art in the application.

## 5. Headless game and autoplay

### Same engine, no graphics

The headless runner constructs the same `GameState`, calls the same transition function, obtains the same legal decisions, and invokes a `BotPolicy` for bot-controlled seats. It must not import Arcade, create a window, sleep for animation, or substitute simplified rules.

Headless output should include:

- Seed, rules/catalog version, player-to-Knight selection, strategy per seat.
- Ordered commands, decision prompts, dice records, and rule events.
- Final status and winner/quest route, total rounds/turns, and per-player summary.
- Explicit non-completion reason (`turn_limit`, repeated-state/stall guard, invalid bot decision, or engine error). A harness limit is **not** a game rule and must never be reported as a win.

Example interface (proposed):

```text
python -m mystic_wood --headless \
  --seed 4231 \
  --players quest,seeker,cautious,challenger \
  --max-turns 5000 \
  --record runs/seed-4231.jsonl \
  --result runs/seed-4231.json
```

The UI and CLI should also support mixed seats such as `human,cooperator,quest`. Exact flags and file formats can change during implementation; the engine contract must not.

### Autoplay controls

Expose controls at two levels:

| Mode | Behavior | Use |
|---|---|---|
| Manual | Human seats act; bots can be disabled | Ordinary local play |
| Suggest | A bot recommends an action but does not submit it | Learning/debugging policy behavior |
| Step | Submit one bot decision, then pause | Inspect one prompt/effect |
| Finish turn | Bot continues through its current turn and pauses before the next seat | Review encounter chains |
| Full game | Run consecutive bot seats until actual terminal state or an explicit harness guard | Bot-vs-bot demonstration |
| Batch | Run many seeded headless games and aggregate results | Balance/regression investigation |

Each seat chooses a human or bot controller independently. Autoplay may be toggled between turns; changing a controller must not rewrite the game state.

### Bot policy interface and information limits

```text
BotPolicy.choose(observation, legal_decision, policy_state) -> chosen_option
```

`observation` is the same seat-scoped view that a human seat may know. `legal_decision` contains enumerated legal choices and any disclosed roll/action metadata. The policy cannot read hidden tile identities, future cards, or another player's private state. Illegal bot output is rejected and logged; the runner may retry only via an explicit, deterministic safe-policy fallback and must count the fault.

For reproducibility, use either deterministic scoring/tie order or independent saved bot RNG streams derived from `(game_seed, seat_id, policy_id)`. Bot randomness must never consume or shift the rules engine's dice stream. Record policy ID/version and bot RNG state in the replay metadata.

### Included behavior profiles

All profiles use the same rules, legal-action list and visible information. Profiles differ only in preferences; they do not bypass constraints or receive hidden-state hints.

| Profile | Decision behavior |
|---|---|
| **Quest planner** | Prioritizes the current Knight's verified quest milestones, prerequisite objects/companions, and legal exit timing; avoids unrelated detours unless they unlock or protect the objective. |
| **Seeker** | Values revealing reachable unknown areas, visiting required special locations, and maintaining safe routes; takes measured risks for information. |
| **Cautious** | Avoids high-risk challenges and exposure when safer legal options exist; values preserving the Knight, companions, quest items and rescue obligations. |
| **Challenger** | More willing to initiate legal challenges and contest valuable encounters; weighs challenge odds and consequence but accepts greater risk. |
| **Cooperator** | Values assisting eligible allies, fulfilling rescue/trade opportunities and reducing shared danger; still pursues its own Knight's objective. |
| **Baseline random** | Uniformly chooses among legal options using its independent seeded stream; used as a benchmark, not as the only bot. |

The first five are intentionally interpretable heuristic profiles, not claims of optimal play. An initial policy scores legal options using visible features such as objective progress, expected risk category, required resources, exposed obligations, and action cost. Exact weights are configuration constants with unit tests. If a feature is not visible or a rule is uncertain, the policy must not infer it.

### Full bot games and batch reports

A full game alternates all configured seats, including non-random setup/selection decisions, until the engine returns a real terminal state. The runner detects repeated `(state_hash, active_seat, prompt)` cycles and enforces configurable turn/command limits only as safety guards. Guarded games are reported as incomplete and retain the trace for diagnosis.

Batch results should aggregate wins by quest/seat/profile, completion and incomplete rates, mean/median turns, action counts, challenge outcomes, rescue/quest failures, and invalid-policy decisions. Report sample size and seed range; do not treat bot win rates as rule correctness or human balance evidence.

## 6. Arcade UI concept mockup

The following is a **new text wireframe**, not a reproduction of the board, cards, or artwork. Tile positions and connecting paths are schematic.

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ MYSTIC WOOD      Round 08 / Turn 31       Active: PERCEVAL     Seed: 4231    │
├───────────────────────────────────────────────┬──────────────────────────────┤
│                                               │ PERCEVAL                     │
│                EXPLORATION MAP               │ Quest: Grail route            │
│                                               │ Prowess  4   Strength  3      │
│       ┌─────┐ ┌─────┐ ┌─────┐                │ Items:  ● Holy Grail           │
│       │  ?  │─│  ?  │ │  ?  │                │ Allies: 1     Obligations: 0   │
│       └─────┘ └─────┘ └─────┘                │ Status: —                     │
│          │           │                       ├──────────────────────────────┤
│       ┌─────┐ ┌─────┐ ┌─────┐                │ ENCOUNTER                    │
│       │  ?  │─│ P   │─│  ?  │                │ A denizen remains in this area│
│       └─────┘ └─────┘ └─────┘                │ Choose: Challenge / Approach  │
│                  │                           │         Withdraw / Inspect    │
│       ┌─────┐ ┌─────┐ ┌─────┐                ├──────────────────────────────┤
│       │  ?  │─│  ?  │─│  ?  │                │ LEGAL ACTIONS                 │
│       └─────┘ └─────┘ └─────┘                │ [Move] [Special] [End turn]   │
│                                               │                              │
├───────────────────────────────────────────────┴──────────────────────────────┤
│ LOG: Perceval entered a revealed area. A challenge is pending.               │
│ Roll detail: 1d6 + applicable prowess/strength; modifiers shown before roll. │
└──────────────────────────────────────────────────────────────────────────────┘
```

### UI behavior

- The board displays the full map with fixed landmarks, revealed tile identity, path orientation, tokens, visible encounters and loose things. Hidden cells use a neutral back; no hidden tile edges or identity appear in tooltips.
- Legal destinations are highlighted from the engine's legal-action query. A failed path peek is explained without revealing the tile.
- The right panel changes with the prompt: challenge/approach, combat resume, trade, rescue, escape, cave/island entry, or special action. It lists only currently legal options.
- Before a roll, show the applicable stats/modifiers and who is assisting. Afterward, show the dice result and the rule/event explanation in concise original wording.
- An encounter queue panel shows current and deferred entities in resolution order. It must distinguish a companion from a carried thing and a rescue obligation.
- The top bar shows active seat, round/turn, status, save indicator, and a clearly marked autoplay mode. When a bot acts, display its profile and selected action; provide pause/step/finish-turn/full-game controls.
- Human input, bot suggestion, and autoplay submit the same command schema. The UI cannot mutate game state directly.

### Accessibility and usability baseline

Keyboard navigation and visible focus, text alternatives for icons, scalable UI, color-independent path/ownership indicators, readable roll explanations, and a persistent event/obligation log are MVP requirements. Do not rely on card art or color alone to communicate legal state.

## 7. Test plan

Tests use the same headless engine as the UI and bots. Every random test records a seed and emits a minimal reproducible command trace on failure. Unit tests use injected deterministic rolls; property tests use bounded generated state and seeds; integration tests replay complete prompts/commands. Test count is not the release criterion—coverage of verified rule branches is.

### Test layers and release gates

| Layer | Scope | Release gate |
|---|---|---|
| Catalog/data validation | IDs, types, source references, ranges, legal effect schemas, duplicate detection | Every in-scope card/tile has verified data; no unresolved catalog entry |
| Unit | State transitions, board geometry, rules, effects, prompts and validation | Every rule branch and effect type has focused tests |
| Property | Global invariants across random boards/commands | No duplicate physical card ownership, invalid crossing, impossible location or unbounded transport cycle |
| Integration | Full turns, interruption/resume, save/load and multi-seat interaction | Reproducible fixtures cover every phase boundary |
| End-to-end | Five personal quests, King route, human/bot mixes and bot-only games | Each win route has success and blocked/failure scenarios; full-game traces are deterministic |
| UI contract | Rendering inputs, legal option activation, no hidden-state leakage | Arcade adapter dispatches commands only; headless tests do not import Arcade |
| Batch/fuzz | Many seeded legal-action games and policy combinations | No crash, illegal state, silent fallback, or unclassified incomplete run |

### Detailed test matrix

| Area | Required examples and assertions |
|---|---|
| Setup and roster | 2, 3, and 4 seats; exactly one eligible Knight per player; dice-based selection order and reverse play order; initial positions; no duplicate unique entity IDs; invalid player count/duplicate selection rejected. |
| Board construction | Exactly 45 coordinate slots; fixed Tower/Gates; tile pool partitioned correctly; each seed produces a valid arrangement; mirrored transport pairs are reciprocal and stable; the same seed/config yields identical setup. |
| Tile paths and reveal | Matching hidden exit reveals and enters atomically; mismatch leaves tile and Knight unchanged; no path is inferred from hidden information; rotation changes only specified edges; repeated rotation returns the expected orientation; fixed tiles cannot rotate. |
| Movement and transport | Adjacent connected movement only; no ordinary movement dice; special action legality; counterpart transport maps exactly and preserves carried entities/companions as specified; deferred discovery occurs at the correct later turn; loops terminate. |
| Turn lifecycle | Pre-turn powers/captivity/storm/tie ordering; one action choice where required; discovery; optional withdrawal; encounter priority; effects and loose things; end turn; next seat; full-turn counters; interruption/resume without duplicate resolution. |
| Encounter/card catalog | Parameterized tests for **every** role card and spell: all printed roll ranges, applicable stats/modifiers, effect, owner/location transition, remains/transport/friendship/removal lifecycle, and timing. Assert registry verification and source references. |
| Challenge and approach | Relevant stat only; one-/two-stat cases; eligible assistance; area modifiers; exact tie persistence; winner/loss consequence; explicit allowed approach bonuses; retry restrictions and card-specific result. |
| Ordered encounters | Test every adjacent pair in the priority ordering; newly arriving entities; tie deferral; allowed ally join; unrelated player movement blocked/unblocked exactly as specified; loose things occur after required encounters. |
| Ownership and lifecycle | Unique card/object/location invariant; companions versus carried items; all printed exceptions; items retained/lost on capture; friend/enemy transitions; rescued person versus obligation; no entity simultaneously independent and companion. |
| Special locations and effects | Palace draw count; Cave/Island pass-through versus entry; Fountain roll destination; Tower prison/sanctuary/key/escape; Chapel/Grove/Castle modifiers only on eligible targets; storm duration and legal departure; Fog/Wand/Horn/Wind scope. |
| Multiplayer interactions | Valid and invalid challenge assistance; cooperative combat participation; trade offer/accept/cancel as applicable; target seat/ownership checks; shared location versus private quest; no action from inactive seat; stale prompt rejected. |
| Quests and terminal states | Success and blocked/failure traces for each of five Knight routes; rescue obligation blocks exit; delayed exit check; King route and required Castle occupancy; prohibited Knight route; Dragon solo attribution; tie/contest/interference cases; no terminal result before its required timing. |
| State and persistence | Round-trip every phase, pending prompt, tie, combat, transport, status, obligation and quest state; save version check; atomic save failure leaves prior save valid; load rejects corrupt/unsupported schema explicitly; migration tests for each supported prior schema. |
| Replay and randomness | Same seed + commands + engine/catalog version gives byte-equivalent normalized events and state hashes; command tampering/stale state detected; roll logs identify reason/inputs; bot RNG does not affect game RNG; resumed replay matches uninterrupted execution. |
| Bot policy contract | Each policy selects only from legal options; respects seat-scoped observation; handles every prompt category; uses deterministic policy version; fallback faults are counted; no repeated no-op cycle without an incomplete-run result. |
| Full autoplay | Full games with 2/3/4 bots, every profile represented, and mixed profiles; same seed gives same trace; distinct seeds yield valid but not necessarily different outcomes; command/turn guards are reported as incomplete rather than wins. |
| UI adapter | Every prompt option has a visible/accessibility label; selecting an option submits the expected command; hidden tiles never expose paths via text/hover; dialog/animation cannot bypass engine validation; autoplay pause/step/resume works. |

### Explicit acceptance scenarios from the supplied design notes

Keep named acceptance cases as readable integration fixtures, including: failed hidden entry; rotation changing a traversable exit; tied challenge preserving the encounter; ally joining only when eligible; loss/capture with companion and item exceptions; approach-only modifier not leaking into combat; terrain modifiers applying only to eligible actors; each transport's different carried-state behavior; rescue blocking an exit; quest-specific Dragon/King/exit timing. The exact data and expected outcomes must be checked against the source before these fixtures are frozen.

### Test tooling

Use the repository's existing `unittest` convention for deterministic unit/integration tests. Add Hypothesis only if it is already available in the development environment or approved as a dependency change; otherwise use seeded standard-library generators. Keep the core suite headless and runnable without Arcade/audio/display services. UI tests can use narrow adapter tests plus a small manual Arcade smoke checklist; do not make GPU/audio availability a prerequisite for rules tests.

## 8. Delivery sequence and definition of done

### Milestones

1. **Rule/data readiness:** Build card/map verification checklist, resolve OCR ambiguities, define all IDs/effect schemas, and approve the exact base ruleset. No game implementation proceeds on invented card details.
2. **Headless vertical slice:** Setup, board graph/path checks, one complete turn, typed prompt/command, seeded rolls, deterministic state transition, and save/replay round-trip.
3. **Complete rules engine:** All encounter/effect lifecycles, multiplayer interactions, timing, quests, victory routes, and exhaustive catalog tests.
4. **Bots and batch runner:** Public observations, legal-action policy interface, behavior profiles, full-game and batch modes, reports, and reproducible traces.
5. **Arcade client:** Board view, decisions, encounter queue, inventory/quest panels, accessibility, and autoplay controls using the existing engine contract.
6. **Release gate:** Run full deterministic test suite and seeded bot matrix, resolve every unresolved-rule marker, verify save migration, and complete one manual multi-human smoke game.

### Definition of done

- All 2–4 player local modes work with any supported human/bot mix.
- Every role card, spell, special tile and named mechanic in the selected ruleset has verified source data and a focused test.
- All five personal quest routes and the King route have successful and unsuccessful end-to-end scenarios.
- Save/load, undo if included in the session, and replay preserve pending and completed game state.
- Every bot profile can complete the same full rules game through the headless runner without Arcade.
- Repeated runs with the same seed, rules version and bot profiles produce identical normalized traces.
- The UI only renders observations and submits validated commands; no UI-only rules exist.
- All rules tests pass without audio/display hardware; incomplete batch runs and bot faults are explicit.
- No copyrighted card text, scan, or original art is redistributed without cleared rights.

## 9. Risks and open decisions

| Risk/question | Proposal response |
|---|---|
| Card scan OCR or ambiguous effect text | Block final catalog verification; manually verify source and log the resolution. Never use a generic placeholder effect. |
| Different eligible-player timing for effects and victories | Encode timing as named phases; settle all cases before tests are treated as authoritative. |
| Hidden map information leaking to bots/UI | Introduce player-scoped observations early; test serialized and rendered views for hidden-state access. |
| Long or stalemated full bot games | Harness limits and repeated-state diagnostics return `incomplete`; they do not invent an outcome. |
| Heuristic bots appear to favor a quest/profile | Report profile/seed distributions and retain a random baseline; bot metrics do not replace rule tests. |
| Save changes invalidate replays | Store engine, rules, catalog and RNG versions; provide explicit migrations or reject with a clear compatibility error. |
| User expects the prior generic-engine plan | This document records the selected bespoke direction; prior audit diagrams remain historical analysis, not implementation constraints. |

## 10. Related evidence

- [Mystic Wood requirements and source-confidence notes](../Mystic_Wood_Agent_Design_Prompt.md)
- [Map, phase, card lifecycle, quests, and verification notes](../Mystic_Wood_Rules_and_System_Design.md)
- [Prior architecture compatibility assessment](./architecture-audit/09-mystic-wood-compatibility.md)
- [Prior repository architecture diagrams](./architecture-audit/11-architecture-diagrams.md)
