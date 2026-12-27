# Barbarian Prince: 200-Game No-Heuristic Analysis

## Executive findings

I ran 200 deterministic headless games with the existing `random_baseline` policy and compared them with the current `heuristic_v2` on the same seed range. I then tested two opt-in variants: the late-campaign `heuristic_v3_deadline` and the exploration/recruitment `heuristic_v4_explore_recruit`.

- The unscored baseline won **1/200 games (0.5%)**. The matched `heuristic_v2` won **9/200 (4.5%)**.
- Against the same seeds, `heuristic_v2` changed nine baseline defeats into wins; the baseline alone won one seed where `heuristic_v2` did not. 190 seeds were losses for both.
- `heuristic_v2` explores about three times as many unique hexes on average, and the baseline selected `stop_travel` before moving **267 times**. The optimized policy's existing zero-move guard reduced that count to zero.
- The strongest residual combat signal was the wolf-pack event: `heuristic_v2` started 49 unescapable `e075` combats; 45 ended in Prince death. In 37 of those 49 combats, the Prince was the only living party member.
- `heuristic_v2` timed out at Day 70 in 49 games. 28 of these ended with zero gold and none held a true-heir, Royal Helm, Staff of Command, or active-pledge victory state. The current survival/action priorities can consume the final turns without establishing a winning route.
- The new deadline policy reduced Day-70 timeouts from 49 to 44, but kept wins unchanged at 9 and raised combat deaths from 121 to 123. It is available for experiments but **is not the default**.
- The exploration/recruitment policy reached 20.48 unique hexes/game and issued 3.65 hire actions/game; `heuristic_v2` reached 17.01 and issued 0.78, respectively. Its mean maximum living party size was 1.86 versus 1.90 for `heuristic_v2`, so the extra attempts did not translate into a larger durable party. It won 7/200 games versus `heuristic_v2`'s 9, so it remains optional rather than a win-rate improvement.

The evidence supports keeping `heuristic_v2` as the default, retaining the random policy as a baseline, and treating deadline aggression as an experimental option. It does not yet support a claim that the new policy improves win probability.

## Experiment design

| Parameter | Value |
|---|---|
| Rules engine | `barbarian_prince.engine.engine.GameEngine` |
| Policy under test | `random_baseline` |
| Seeds | `1..200`, inclusive |
| Bot decision RNG | `random.Random(seed * 7919)`, matching `run_benchmark` |
| Maximum commands/game | 800 |
| Carryover/profile state | None; each campaign starts from `GameEngine.new_game(seed=seed)` |
| Persisted bot statistics | Not used; results were collected in a local run dataset |
| Comparator | `heuristic_v2` on seeds `1..200` using the same engine and bot RNG seed formula |
| Extra comparators | `heuristic_v3_deadline` and `heuristic_v4_explore_recruit` on seeds `1..200` |

The run uses the repository's current code and data at experiment time; it is not a claim about another version or ruleset. The raw baseline table has one row per seed in [AUTOPLAY_RANDOM_BASELINE_200.csv](./AUTOPLAY_RANDOM_BASELINE_200.csv).

### What “no heuristic” means here

The existing `random_baseline` assigns no strategic score to goals, health, events, or combat. It samples from enabled choices, with two safeguards already built into the policy:

- At an action prompt it excludes `buy_food` and `buy_clothes` when any other enabled action exists, to avoid free-purchase loops.
- During travel it chooses a legal hex 85% of the time when one is available, otherwise choosing `stop_travel`.
- Event, combat, and upkeep prompts choose uniformly from enabled options.

Consequently this is a **non-strategic random baseline**, not a uniform distribution across every possible engine command. The safeguards are part of the measured policy and are recorded here rather than described as a pure random agent.

## Results

### Aggregate outcomes

| Strategy | Wins | Win rate | Defeats | Mean days | Mean final gold | Mean commands | Mean hex moves | Mean unique hexes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `random_baseline` | 1 | 0.5% | 199 | 18.40 | 10.70 gp | 58.28 | 7.12 | 5.76 |
| `heuristic_v2` | 9 | 4.5% | 191 | 40.13 | 29.66 gp | 120.56 | 26.09 | 17.01 |
| `heuristic_v3_deadline` | 9 | 4.5% | 191 | 39.84 | 31.28 gp | 119.76 | 26.41 | 17.02 |
| `heuristic_v4_explore_recruit` | 7 | 3.5% | 193 | 37.92 | 18.55 gp | 120.47 | 27.95 | 20.48 |

The matched-seed outcome pairs for random versus `heuristic_v2` were: 190 losses for both, 9 random losses converted to heuristic wins, and 1 random win where the heuristic lost. The policies diverge after they choose different commands, so matching seed IDs controls the initial seed sequence but does not force identical later die rolls.

### Defeat reasons

| Terminal reason | Random baseline | `heuristic_v2` | `heuristic_v3_deadline` | `heuristic_v4_explore_recruit` |
|---|---:|---:|---:|---:|
| Prince slain | 181 | 121 | 123 | 130 |
| Day-70 deadline | 9 | 49 | 44 | 48 |
| Spectre astral-plane loss (`e082`) | 6 | 13 | 15 | 10 |
| Headsman execution (`e061`) | 1 | 7 | 8 | 4 |
| Marsh gas (`e097`) | 2 | 1 | 1 | 1 |
| Other | 0 | 0 | 0 | 0 |
| Wins | 1 | 9 | 9 | 7 |

The nine `heuristic_v2` victories were five Noble Ally routes, one Count Drogat route, two wealth-victory routes (ending at 600 and 616 gp), and one Royal Helm return. It therefore already makes meaningful use of alternatives to accumulating 500 gp.

The seven `heuristic_v4_explore_recruit` victories were four Noble Ally routes, one Royal Helm return, and two wealth victories (500 and 888 gp). It retained the main alternative-win opportunities, but did not recover `heuristic_v2`'s win count in this sample.

### Baseline behavior and existing heuristic wins

The random baseline chose `rest` 1,636 times and `travel:foot` 1,601 times across 200 games. It averaged only 5.76 unique hexes, with an average longest same-hex streak of 5.6 daily starts and a maximum observed streak of 34. It attempted to stop before moving 267 times (1.34 per game).

`heuristic_v2` selected `travel:foot` 4,929 times, `rest` 946 times, `audience` 795 times, and `search_ruins` 196 times. It made 26.09 hex moves per game on average and never selected a zero-move stop. These observations support the value of the existing destination planning, action caps, and no-zero-step guard; they do not justify replacing those features.

### Residual unescapable combat

On the same 200 `heuristic_v2` games:

- 49 `e075` wolf-pack combats began.
- 45 of those games ended with the Prince slain during a combat round.
- 37/49 wolf combats began with the Prince as the only living party member.
- The rules implementation marks this combat `can_escape=False`; once it starts, the bot cannot choose a retreat.

The current heuristic's generic terrain scores and major-location goals do not sufficiently prevent this exposure. A simple route-risk scoring prototype was also tested: low weights did not reduce wolf encounters, while high weights restricted exploration and reduced the win count. That prototype was rejected; a better risk model must account for the actual travel-table chain, destination shelter, party readiness, and the cost of delaying objectives before it can be considered for implementation.

### Late-campaign timeouts

Among the 49 `heuristic_v2` Day-70 timeouts:

- 28 ended with no gold; 10 more had under 50 gp.
- None held the true heir, Royal Helm, Staff of Command, or an unexpired divine pledge.
- They issued 143 `rest` actions from Day 50 onward. In 41 of those decisions, current endurance was at least 6; the rest threshold in `heuristic_v2` allows resting at that health when wounds are present.
- The remaining late actions were mostly travel (601 commands across foot/mounted travel), audiences (129), and hire actions (32); `search_ruins` occurred only 10 times.

This is the basis for the experimental deadline policy: avoid routine healing when the Prince is not near death and take available high-variance wealth/alternative-win actions in the final 20 days when below 250 gp with no active alternate-victory condition.

## Heuristic comparison and proposed implementation

### Current strategies

- **`random_baseline`:** Non-strategic legal-choice sampler; useful as a floor, not a gameplay-quality target.
- **`heuristic_v2`:** Default. Its goal routing, travel safety/anti-lingering, action caps, event-specific choices, combat escape policy, and upkeep choices materially improve exploration and wins on this run.
- **`heuristic_v3_deadline`:** New opt-in action policy for the last 20 days. It applies only when gold is below 250 gp and no alternate victory condition is active. It prioritizes available ruin searches at END 5+, permits eligible temple offerings until two days before the deadline, and suppresses non-urgent resting above END 3 when another action is available. Other prompt types continue to use the `heuristic_v2` logic.
- **`heuristic_v4_explore_recruit`:** New opt-in policy that routes toward unexplored southern towns/castles and then ruins, adds a modest novelty bonus to other unseen southern hexes, and recruits up to four living party members subject to treasury/wage buffers. It made 730 hire attempts (3.65/game) across 172 games and averaged 20.48 unique hexes, but its mean maximum living party size was 1.86 and it won 7/200; this exploration/recruitment trade-off is not promoted to default.

Neither experimental option is promoted to default. The deadline policy changed five timeouts into other outcomes without adding wins; the exploration/recruitment policy added 3.47 unique hexes/game and 2.87 hire attempts/game over `heuristic_v2`, but scored two fewer wins. These 200-game samples do not establish a statistically reliable win-rate difference.

Try it explicitly:

```bash
uv run bp-benchmark --games 200 --seed 1 --strategy heuristic_v3_deadline
uv run bp-autoplay --seed 1 --strategy heuristic_v3_deadline --delay 0.1
uv run bp-benchmark --games 200 --seed 1 --strategy heuristic_v4_explore_recruit
uv run bp-autoplay --seed 1 --strategy heuristic_v4_explore_recruit --delay 0.1
```

### Rejected risk-routing experiment

Because wolf combats dominate a distinct set of losses, a temporary score penalty was applied to hex choices based on the travel tables' probability of severe events. Low weighting produced 11 wins versus 9 for `heuristic_v2`, but did not reduce observed wolf events; this is too small and noisy to count as an improvement. A stronger penalty suppressed exploration and resulted in 7 wins, and an extreme penalty resulted in no wins. No such risk scorer was added to the code.

## Data and reproducibility notes

- Dataset: [AUTOPLAY_RANDOM_BASELINE_200.csv](./AUTOPLAY_RANDOM_BASELINE_200.csv), 200 rows ordered by seed.
- Each row records outcome/reason, days, final gold, commands/moves, unique-hex count, daily stay and north-of-river summaries, zero-move stop count, final location, terminal log context, and per-game action/event-reference counts.
- Comparator aggregates were collected by replaying the same seed range under the other strategy constants; the analysis does not use persistent profile or bot-stat files.
- The bounded runner treats a missing command or 800-command limit as an incomplete game during measurement. No incomplete games occurred in these four 200-game runs.
- The 200-game result differs from the historical 500-game result in `AUTOPLAY_STRATEGY.md`; do not combine those sample counts or infer statistical significance from a few wins.

## Follow-up recommendation

Keep `heuristic_v2` as the default and run larger, versioned comparisons before promoting either experiment. `heuristic_v4_explore_recruit` does demonstrate more map coverage and substantially more recruitment attempts, but its reduced wins and low ending gold show the cost of those priorities. Add a separate wolf-risk experiment only after it has a validated travel-event probability model and an evaluation that measures both fatal encounters and full-game win rates. The current data favors targeted prevention over reacting to `e075` once combat has begun, since the rules prohibit escape during that combat.
