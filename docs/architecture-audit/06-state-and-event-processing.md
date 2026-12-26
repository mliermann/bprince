# State, Events, Turns, and Randomness

## State-machine model

### Barbarian Prince — observed

The engine has explicit phase strings (`action`, `travel`, `event`, `combat`, `upkeep`, `ended`) but the phases are implemented as conditionals in `GameEngine.apply` and `_pump_state`, not as a transition table. Legal actions are mostly generated into typed prompts; travel additionally validates destinations. The mutable `GameState` records pending decisions and game-specific turn flags.

`ContinuationFrame(handler_id, step, locals)` preserves a suspended event choice; `DeferredEvent(when, event_id, payload)` supports deferred effects. `CombatState` survives individual command returns. Nested events can be called recursively with a depth cap. The demonstrated deferred timing is post-meal wolves (`e075`), not a generic event scheduler.

### Star Smuggler — observed

`phase` is a string (`action`, `event`, `combat`, `trade`, `jail`, `ended`) updated in the engine. `pending_prompt`, `combat`, and `active_trade` carry in-progress interactions. Event choice resolution is a dispatcher rather than a serialized continuation stack. No generic deferred-action queue is present in `GameState`.

### BoardEngine — observed

`WorldState` records `phase`, `active_seat`, prompt, `call_stack`, trigger queue, RNG and outcome. `Frame` serializes procedure ID, instruction pointer, locals, waiting variable, and inline block/loop state. `RuleVM.run_until_yield` runs until a prompt or completion. It supports nested procedures, prompt yields, hooks and scheduled procedure triggers; gas, stack and hook-depth guards bound execution.

The current VM/API has no opcode/assignment target for changing `WorldState.active_seat`: it initializes the seat list and reads active seat, but the inspected assignment dispatcher supports turn/phase/globals/seat resources/entities/locals, not active-seat mutation. A fully working multi-seat turn lifecycle is therefore **Not established from repository evidence.**

## Support assessment for requested mechanics

| Capability | BP | SS | BoardEngine evidence | Assessment |
|---|---|---|---|---|
| Encounter interrupted by another event | Recursive event calls and continuation stack; complex interleavings are handler-specific | Single active prompt/phase; no general continuation | Nested procedure frames and prompts; hooks are synchronous/non-yielding | BP partial; SS not established; BoardEngine partial, rules need implementation |
| Combat across turns | `CombatState` persists and each combat command advances one round | `CombatState` persists across action calls | Serializable entities/frames can carry it; no generic combat rules | BP/SS supported for their own combat; BoardEngine partial/custom |
| Transport during an encounter | Event handler directly mutates current hex; selected story cases demonstrate | Event resolution can update current node/system as implemented | `move_entity` hooks and mutable globals/entities; topology itself static | BP/SS scenario-specific; BoardEngine partially expressible |
| Several encounters sequentially | Nested `trigger_event`, continuation and deferred event patterns | One event flow at a time; no general queue | `schedule` + `run_scheduled`, but call sites define timing | BP supported for encoded cases; SS not established generally; BoardEngine partial |
| Temporary effects for turns | Many named counters/booleans, manually decremented at specific phases | A few explicit time counters; no shared status duration mechanism | `ScheduledTrigger` has time labels, but expiry is not automatic | All require game-specific lifecycle logic |
| Waiting for another human player's decision | No seats or multiplayer | No seats or multiplayer | Seat records and viewer-filtered snapshots exist; no active-seat transition/online handoff | Not supported in current games; BoardEngine partial data model only |
| Multiple players in same combat | Party is a single campaign party, not separate player-controlled sides | Duke + NPC crew vs enemies | Entity/seat ownership can model parties; no native combat rules | Custom rules/prompt flow required |
| Event cancellation | No generic event bus; choices and branches are hand-coded | No generic event bus; branches are hand-coded | Hooks can cancel selected operations through event data, not all queued effects | Narrow support only |
| Pending decision save/reload | `pending_prompt`, continuation, combat and deferred events serialized | `pending_prompt`, active combat/trade serialized | prompt + VM stack + trigger queue serialized | Supported for local serialized state; save migration is separate |

## Event and rule ownership

BP owns encounter selection in travel/action/day methods, then event handlers choose matrix/rule outcomes, mutate state and open prompts. Combat is a separate module but called directly by event handlers. SS similarly selects contacts in navigation/action handlers; event dispatch selects a trade/combat/inspection/hazard prompt and resolves in event/combat/economy modules. Neither has a formal domain event bus or immutable event log as source of truth.

BoardEngine is the only implementation with a generic hook bus and rule interpreter. Hooks can mutate event payloads and cancel certain operations; hook blocks are intentionally synchronous and exclude prompts. Scheduled triggers are stored in state and are executed only when a rule explicitly runs the matching trigger point.

## Randomness and reproducibility

- **BP:** One `DiceRoller` attached to state wraps `random.Random`. The seed and internal RNG state serialize; a bounded recent roll history is retained by `GameState`. Engine tests inject fixed rollers to exercise exact table outcomes. This supports deterministic continuation from a save and deterministic seeded tests.
- **SS:** State stores seed and serialized RNG-state JSON. `GameEngine._dice_for` reconstructs a local roller at each action and `_save_rng` stores it after. Roll records are returned for the step and a recent subset is saved. No command replay log was found, so end-to-end replay from user actions is not provided by the session layer.
- **BoardEngine:** `DiceRoller` owns a seeded `random.Random`, captures roll records, shuffle, and full JSON-serializable RNG state. `GenericSession` writes seed/game/hash plus commands to a JSONL replay log. Replaying the command sequence is available as stored evidence, but no general replay-verification command for saved sessions was established beyond pack golden scenarios.

No global unseeded RNG was found in the main rule resolution path for these games; autoplay selection uses separate RNGs. UI new-game seed selection can choose a random seed. Tests include fixed-result rollers and seeded fuzzing.

## Mystic Wood advice

Use an explicit turn/action lifecycle, active-seat transitions, and event timing semantics; do not infer these merely from BoardEngine's fields. Model an encounter as persistent state/entities and test interrupted, resumed and serialized boundaries. Make expiry a first-class tested transition (or a consciously documented game-pack phase convention). Define whether an event can interrupt another and how prompts are attributed to a seat before adding the first multiplayer mechanic.

## Evidence

- [BP turn pump](../../src/barbarian_prince/engine/engine.py#L199), [continuation/deferred types](../../src/barbarian_prince/engine/state.py#L298)
- [BP event dispatcher](../../src/barbarian_prince/engine/events/handlers.py#L362)
- [SS action flow](../../src/star_smuggler/engine/engine.py#L431), [SS state](../../src/star_smuggler/engine/state.py#L423)
- [BoardEngine VM frames and interpreter](../../src/boardengine/vm.py#L395), [assignment targets](../../src/boardengine/vm.py#L108)
- [BoardEngine scheduling and state](../../src/boardengine/state.py#L289), [DiceRoller](../../src/boardengine/dice.py#L35)
