# Mystic Wood Compatibility Assessment

## Basis

This is an architecture-fit assessment only. It does not specify Mystic Wood's complete rules. The inspected implementations provide fixed-map BP, graph/sector SS, and the generic `boardengine` runtime. “Existing support” below means code evidence, not a claim that the game rules have been implemented.

## Board and exploration

| Requirement | Existing support and evidence | Required extension / risk | Recommended direction |
|---|---|---|---|
| 2–4 players | BoardEngine `WorldState.seats` and seat-filtered zone snapshots; BP/SS are solo. No active-seat turn transition in VM. | High: current generic engine cannot demonstrate an actual turn handoff. | Add an explicit active-seat/round manager and test 2–4 seat command cycles. |
| Five selectable Knights | BP/SS model individual characters but with game-specific fields; BoardEngine archetypes/entities can represent candidates. | Character selection UI and validation are new. | Model Knight archetypes and per-player selected entity in pack/state; make setup a resumable prompt. |
| 45 tiles in 9×5 layout | BP has 460 fixed hexes; BoardEngine odd-q and graph topology are static data. SS has structured node graph. | No native square-tile grid model or configurable 45-tile setup. | Represent 45 board cells and tile entities explicitly; add a grid renderer/layout. |
| Hidden tiles | BoardEngine zones have public/owner/hidden visibility, and `ViewSnapshot` masks entities in hidden zones. Static topology nodes remain pack-visible. | Partial: hidden zone cards can be hidden, but unrevealed board locations and adjacency are not first-class. | Separate tile identity from public cell state; expose only revealed tile data to player snapshot. |
| Path-based movement | BP checks hex-neighbor movement; SS checks typed graph edges; BoardEngine supports graph/hex neighbors. | Rules for movement through tile edges are not present. | Store tile connector orientation and calculate legal exits in game-specific rule logic. |
| Rotatable map tiles | No existing engine mutates topology edges or rotates a tile. | Core feature unsupported natively; dynamic edge connectivity and atomic rotate/move validation are needed. | Keep fixed cell coordinates; represent rotation in tile entity state and compute exits from orientation. Add pure function + property tests. |
| Two interconnected regions | SS models 10 systems and graph patterns; BoardEngine graph topology can represent a fixed connected graph. | Region membership and portals are new game rules. | Store region/location tags and explicit transport links; validate connected destinations. |
| Magical transport between corresponding locations | BP can change current hex in event code; SS hyperjumps select system destination. No general paired-location primitive. | Transport must preserve encounter/player state and interact with turn timing. | Implement as a domain action resolving a paired destination; keep transport independent from tile rotation. |
| Special locations | BP `HexInfo` structures and SS `NodeInfo` metadata; BoardEngine `NodeData` tags/attrs. | Mystic Wood location meaning and effects are new. | Use per-tile/location archetypes and explicit tags/data in pack, with rules separate from renderer. |

## Encounters

| Requirement | Existing support and evidence | Required extension / risk | Recommended direction |
|---|---|---|---|
| Persistent encounter cards | BoardEngine `Entity`/`Zone` and JSON serialization; BP has continuation/combat persistence; SS stores active prompt/combat. | No existing card lifecycle, retention or encounter ordering policy. | Represent cards as entities in location/player zones; persist active resolution pointer and card status. |
| Multiple entities at a location | BoardEngine entity `location_id`; BP enemy arrays and party; SS node can be shared by crew/state. | No game-neutral location occupancy/interaction API. | Define entity ownership/location invariants and use VM/game rules to enumerate occupants. |
| Ordered encounter resolution | BoardEngine zones have `ordered`; BP event/deferred order; SS one active event. | Ordering/interrupt policy is not built-in. | Maintain an explicit ordered queue with current index, persisted across prompts. |
| Combat and noncombat | Both dedicated games include both, but combat semantics are incompatible; BoardEngine allows custom pack procedures. | Need Mystic Wood-specific combat and noncombat interactions. | Put resolver in Mystic Wood rules/procedures; retain the shared prompt/state contract. |
| Encounters spanning multiple turns | BP `CombatState`, BoardEngine serialized frames/entities; SS `CombatState`. | BoardEngine does not ship a combat subsystem; ensure turn-boundary resume and player attribution. | Persist encounter phase/round/participants and require commands to match active decision. |
| Temporary combat locks | BP has special flags and special event state, not generic locks. | No reusable “cannot leave/act for N turns” policy. | Store lock duration/owner/reason as explicit status entity/data and decrement at a defined timing hook. |
| Companion acquisition/loss | BP party list; SS crew list; BoardEngine entities/ownership. | Game-specific party capacity, companion turns and loss triggers. | Use entity ownership/zone transfer and test consistency when player or companion moves. |
| Items/equipment | BP character items, SS cargo/equipment, BoardEngine entity stats/data/zones. | Rules and equipment modifiers are new. | Prefer generic item entities + declarative properties; keep effect resolver explicit. |
| Temporary/permanent modifiers | Existing dedicated games use explicit flags/counters; BoardEngine supports stats/tags/globals and scheduled triggers. | Scheduled expiration is not automatic and can be missed. | Define lifecycle phases, effect scope and stack/replace rules; test save/reload around expiry. |

## Player interaction

| Requirement | Existing support and evidence | Required extension / risk | Recommended direction |
|---|---|---|---|
| Player-versus-player combat | Neither game supports player seats. BoardEngine entity/seat schemas are only foundations. | Need target selection, ownership, attack priority and outcome application. | Use explicit participant IDs and seat-aware prompts; do not reuse BP combat directly. |
| Cooperative combat | BP party combat is an NPC companion party, not multiple humans. | Need shared encounter and multiple-player decisions/turn ordering. | Persist combat participants and prompt actor; test cooperation and interruption paths. |
| Trading | SS has market offers between player and NPC; no player-to-player trade. | Need atomic offer/accept/cancel and item/ownership transfer constraints. | Implement a pending trade object with both seats and validated transfers. |
| Shared encounters | BP party shares a campaign state; no multiple players. | Need shared vs private encounter ownership and visibility. | Store encounter location and participants separately; project state per viewer. |
| Player-specific quests | BP has individual/global narrative flags but single player; BoardEngine globals/entity data can represent quest progress. | Need per-seat quest ownership and save-safe progress. | Store quest state on owning seat/player entity, not a global flag. |
| Rescue obligations | No equivalent general obligation system found. | Requires player/target link and timing/expiry semantics. | Model as a quest/status entity with issuer, target, deadline and explicit resolution. |
| Multiple victory mechanisms | BP has multiple victories; SS has loan/death/repo rules; BoardEngine `Outcome` supports status/winner. | Winner attribution and simultaneous/several terminal rules must be defined. | Keep condition checks as named game rules; first specify precedence/ties and test each. |

## Time-dependent mechanics

| Requirement | Existing support and evidence | Required extension / risk | Recommended direction |
|---|---|---|---|
| Effects lasting several turns | BP/SS counters; BoardEngine `ScheduledTrigger` can carry `turn:N`, but expiry requires explicit scheduling/dispatch. | Timing off-by-one and reload bugs. | Centralize turn advancement and process status expiry once at a documented boundary. |
| Delayed encounters | BP deferred queue demonstrates post-meal effects; BoardEngine schedule/run_scheduled is a foundation. | No universal scheduler automatically drains every timing class. | Use a tested timing enum and trigger processing point for each phase. |
| Imprisonment | BP has e061–e063 day modes; SS has jail days and attempts. | Their solo-specific rules are not reusable for a multi-player game. | Implement Mystic Wood detention as status and decision phases with seat-specific progression. |
| Escape attempts | BP/SS implement escape rolls in different contexts. | Need an escape prompt/action and failure consequence owned by the player/encounter. | Use deterministic action + seeded dice and preserve state for retries. |
| Quest progress counters | BP has named counters and deadlines; BoardEngine globals/entity stats persist. | Global state can conflate player-specific progress. | Keep counters on quest entities/owner seat and validate transitions. |
| Victory requiring an additional turn | BP checks different outcomes at location/end-of-day; SS checks after actions/day. | Checkpoint ordering and “survive next turn” semantics are not native. | Express a staged victory state and add an explicit next-turn completion check. |

## Summary

The strongest reusable foundation is BoardEngine's entity/zone/state persistence, deterministic RNG, serializable continuation VM, graph/hex abstractions and pack validation. BP contributes concrete patterns for event continuation, post-meal deferred effects and multi-turn combat; SS contributes hierarchy/edge movement, location modes and map hit testing. Neither game is multiplayer; neither supports rotating/hiding map tiles as a dynamic board; no existing game renderer meets the Mystic Wood map requirement.

**Compatibility verdict:** feasible on BoardEngine with a small set of foundational extensions and a new presentation layer. Not turnkey. In particular, verify active-seat progression, dynamic tile connectivity, hidden-location snapshots, scheduler semantics, and pack completeness before implementing game rules.

## Evidence

- [BoardEngine seats and visibility](../../src/boardengine/state.py#L289), [GenericEngine command gate](../../src/boardengine/engine.py#L116)
- [Static topology interfaces](../../src/boardengine/topology.py#L30), [trigger queue](../../src/boardengine/state.py#L117)
- [BP continuation and deferred data](../../src/barbarian_prince/engine/state.py#L298)
- [BP victory checks](../../src/barbarian_prince/engine/victory.py#L128)
- [SS sector graph and movement](../../src/star_smuggler/engine/sector.py)
