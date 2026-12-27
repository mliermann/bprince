# Autoplay Mode & Automated Player Strategy

**Module:** `src/barbarian_prince/app/autoplay.py`  
**Persistent Stats:** `bot_stats.json` (managed by `SaveManager`, separate from human `profile.json`)  
**Default Strategy:** `heuristic_v2`
**Experimental Strategy:** `heuristic_v3_deadline` (opt-in; benchmark results are not yet conclusive)
**Exploration Strategy:** `heuristic_v4_explore_recruit` (opt-in; exploration/recruitment focused)
**Entry Points:** Title Screen (`AUTOPLAY WATCH (BOT)`), In-Game HUD (`Auto`/`Pause`, hotkey `B`, speed `[` / `]`), CLI (`--autoplay`, `--benchmark N`, `--strategy`, `--delay`, `--reset-bot-stats`)

---

## 1. Design Goals & Isolation

1. **Decoupled Pure Policy:** `choose_next_command(state, data, strategy, rng)` inspects only the immutable-by-convention `GameState` and `GameData` and returns a standard engine command dict (`action`, `move_hex`, `stop_travel`, `event_choice`, `combat`, `upkeep`). The headless `engine/` package remains completely unaware of autoplay.
2. **Strict Human/Bot Stat Separation:** Human campaign records and carryover Wit & Wiles live in `profile.json` (`PlayerProfile`). Automated runs write exclusively to `bot_stats.json` (`BotStats`), tracking:
   - `strategy_version`, `games_played`, `wins`, `losses`, `win_rate`
   - `total_days`, `avg_days`, `best_days_win`
   - `total_gold`, `avg_gold`, `best_gold`
   - `victories_by_reason`, `defeats_by_reason`
   - `recent_runs` (capped ring buffer of the last 25 runs)
   - `last_updated` (UTC ISO timestamp)
3. **Carryover Isolation:** Autoplay sessions disable `use_carryover_wit` so every benchmarked or watched run starts on the standard ruleset baseline. If a player enables `Auto` mid-campaign via `B` or the top-bar button, `session.autoplay_mode` switches to `True` so the bot-assisted outcome records to `bot_stats.json` rather than skewing the player's personal record or carryover W&W.

---

## 2. User Interfaces & Controls

### Arcade GUI
- **Title Screen (`title_view.py`):**
  - Displays the persistent bot record right beneath the human Campaign Record (`Autoplay Bot (heuristic_v2) — XW/YL (Z%) | Avg Gold: G gp | Best Win: Dd`).
  - Adds **`AUTOPLAY WATCH (BOT)`** to launch a seeded automated campaign immediately with `autoplay=True`.
- **Main Game View (`main_game_view.py`):**
  - Top-bar **`Auto` / `Pause`** button (hotkey **`B`**).
  - Step delay presets cycled via **`[`** (faster) and **`]`** (slower): `0.15s`, `0.45s` (default), `1.00s`.
  - Live crimson status badge (`AUTO 0.45s [B pause • [/] speed]`) drawn over the top-left map viewport when running.
  - Autoplay pauses automatically when an overlay (`Party`, `Log`, `Rules`, `Save`, `License`) is open, and stops automatically with a banner when the campaign ends.
  - Each automated step routes through `_submit_with_sfx()` and `_center_on_prince(snap=True)` so sound cues, event headlines, and the "WHAT JUST HAPPENED" outcome card update live.

### CLI (`src/barbarian_prince/tools/cli.py`)
- `--autoplay` — watch a single campaign step by step in the terminal (`--delay` controls pacing).
- `--benchmark N` — run `N` headless seeded campaigns and print aggregate win rate, day/gold stats, and victory/defeat reason breakdowns.
- `--strategy {heuristic_v2,heuristic_v3_deadline,heuristic_v4_explore_recruit,random_baseline}` — choose a strategy. `heuristic_v2` remains the default.
- `--reset-bot-stats` — clear persisted `bot_stats.json`.

---

## 3. `heuristic_v2` Decision Architecture & Rationale

*Barbarian Prince* is an unforgiving dice-driven hex-crawl where naive play dies quickly north of the Tragoth River or wastes days repeating low-EV actions. `heuristic_v2` optimizes for **survival-adjusted expected value per day** across five prompt types:

### 3.1 Strategic Destination Planning (`_recent_hex_history`, `_strategic_goal_hexes` & `_score_hex`)
1. **Alternate Victory Sprints (highest priority):**
   - `true_heir_in_party` (`e144`) → target `1212` (Huldra Castle).
   - Holding Royal Helm (`e194`) → target `0101` / `1501` (Ogon / Weshor).
   - Holding `staff_of_command` or active `god_pledge_deadline_day` → target any hex north of the Tragoth River.
2. **Trophy Liquidation:** Carrying `trollskin` or `rocs_beak` routes immediately to the nearest settlement for guaranteed free sales.
3. **Anti-Camping, Dwell Cooldowns & Castle Routing:** `_recent_hex_history()` parses `state.log` cleanly (zero `GameState` mutation) to track per-hex stay duration, days since last visit, and per-stay action repetitions (`r208`–`r212`). `_strategic_goal_hexes()` excludes `state.current_hex` (unless cashing an active `offering_bonus_tomorrow > 0`), applies visit cooldowns (`5` days for Major Castles `1212`/`0323`/`1923`; `8` days for ordinary towns/temples/ruins) and cumulative visit caps (`18` / `10`), and stops the `1004 Cumry` boomerang loop. Unvisited southern settlements/ruins gain `+6.0` novelty; major castles gain `+10.0`.
4. **Tragoth River Avoidance:** Until holding a win condition, hexes north of the Tragoth carry a `-22.0` penalty (patrol risk & `e002` Mercenary Royal Guardsmen), while crossing south grants `+14.0`.
5. **Road & Lost-Risk Weighting:**
   - Roads receive `+6.5` (never get lost on a road, lower encounter frequency).
   - Safe foraging terrains get bonuses (`farmland +2.5`, `countryside +1.5`, `forest +0.2`).
   - Hazardous/high-lost-risk terrains are penalized unless on a road or guided/airborne: `hills -0.8`, `mountains -6.5` (`-4.0` road/guided), `swamp -9.0` (`-5.0` road/guided, avoiding `r205` 5+ trap), waterless `desert -8.0` when low on food (`-3.5` otherwise).
   - Banned hexes take `-15.0`; trivial backtracking to `prev_hex` takes `-10.0`.
6. **Cache Recovery & Zero-Step `stop_travel` Guard:** Stored caches receive `+18.0`. `_pump_state()` and `_choose_hex()` forbid `stop_travel` until `state.moved_today` is `True` (fixing 0-hex travel dead-days), while mid-travel halts on unvisited/cooled-down settlements (`gap >= 5`), caches, or ruins when `END >= 6`.

### 3.2 Daily Action Priority Ladder (`_choose_action`)
1. **Free Wins & Sales:** `depose_huldra`, `sell_trollskin`, `sell_rocs_beak`.
2. **Free Preparation Within Load Limits:** `buy_food` up to `max(6, daily_need * 3)` only when `used_load + 5 <= max_load` and `gold >= 5`; `buy_clothes` when `gold >= 15` and audiences are not banned.
3. **Wound Management:** Rest in settlements only when `END <= max_end - 3` and `stay_days <= 4` (prevents town camping over light scratches); rest in wilderness when `END <= 4`.
4. **Victory Sprint / Cache / Escape Tragoth:** Travel immediately using the fastest available mode (`airborne` → `mounted` → `foot` → `raft`).
5. **Temple Offering Priority:** Commit `offering_rich` / `offering` immediately on active `offering_bonus_tomorrow > 0` OR before `news`/`audience` at unimpure temples (up to `2` offerings per visit at `18 <= gold < 380` or `5 <= gold < 18`) to pursue `r212` roll `14+` (*Staff of Command*) and `100 gp` Priestess events.
6. **Per-Stay Capped Settlement & Ruins Actions (`max_stay` = `6` Castles / `4` Towns & Ruins):**
   - **Hire (`<= 2` tries/stay):** Target compact escort (`< 2` unless `gold >= 45` where cap is `3`, `gold >= 20`) to control daily wage drain.
   - **Audience (`<= 3` Castles / `<= 2` Towns):** Require `END >= 5`; prioritize `1212 Huldra`, `0323 Drogat`, `1923 Aeravir` for Noble Allies (`e152`) rather than spamming town mayors.
   - **Ruins (`<= 3` tries/stay):** Require `END >= 6`.
   - **News (`<= 2` tries/stay, `1` if `news_bonus` & `cheap_lodging` active):** Kept under `< 40 gp` and `day < 55` to guard against `r209` roll `8` cutpurses while eliminating multi-week town news loops.
7. **Exploration Fallback:** Travel onward along the southern road network.

### 3.3 Encounter Choices (`_choose_event_choice`)
- **`e002` (Mercenary Royal Guardsmen):** Bribe when `gold >= 30` and wounded (`END <= 6`); otherwise negotiate, then evade.
- **`e008` (Halfling):** Talk only when `wit >= 5` and `day < 50`; otherwise pass.
- **`e009` (Farm):** Always prefer friendly; raid only when starving (`food == 0` and `gold < 3`).
- **`e028` (Cave Tombs):** Enter only when `END >= 7`.
- **`e034` (Spectre):** Mundane weapons cannot harm Spectres. Fight only if carrying magic weapon `e186`, a magic-user, a cleric, or an active poison weapon AND `END >= 6`; otherwise retreat immediately.
- **`e046` (Gateway):** Always `leave` (avoids abandoning the party).
- **`e148` / `e153` (Audience Bribes):** Pay when `gold >= 20` for the `+10` audience roll bonus.
- **General Encounters:** Use `use_charm` if available; otherwise scale avoidance vs. talk/negotiate by Prince endurance, party combat power, and effective Wit & Wiles.

### 3.4 Combat Tactics (`_choose_combat`)
- **Unkillable Spectre Check:** Escape immediately if facing a Spectre without magic/cleric/poison capability.
- **Consumable Discipline:** Deploy `nerve_gas` against 2+ foes or strong enemies (`enemy_pow >= 12`); deploy `hydras_teeth` when `enemy_pow >= party_pow * 0.85` or `END <= 6`.
- **Survival Escapes:** Escape at `END <= 3` (vs `enemy_pow >= 4`), at `END <= 5` when outmatched (`enemy_pow > party_pow * 1.35`), or when fighting solo against 4+ enemies. Surrender only at `END <= 2` if escape is unavailable.

### 3.5 Upkeep & Foraging (`_choose_upkeep`)
- **Potions First:** Use `use_cure_poison` immediately for poison wounds; use `use_healing_potion` when `END <= 4` or `normal_wounds >= 4`.
- **Farmland Hunting Trap (`v1 → v2` Fix):** On `r215c`, hunting in `farmland` triggers a mob (`e017`) on `5` or constabulary (`e050`) on `6` — a **33% risk of hostile encounters**. `heuristic_v2` skips hunting in farmland whenever `food >= total_need`, while continuing to hunt freely in `countryside`/`forest` when healthy (`END >= 5`).
- **Lodging & Stores:** Prefer `buy_meal_and_lodge` when `gold >= total_need + 4` to heal/rest safely, falling back to `eat_stores`, then `hunt_and_eat`.

---

## 4. Benchmark Results (500 Identical Seeds: `1..500`)

Measured headlessly via `run_benchmark(num_games=500, start_seed=1)` on the exact same ruleset and seed sequence:

| Strategy | Wins / 500 | Win Rate | vs Baseline | Avg Days | Best Win | Avg Final Gold | Best Gold |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_baseline` | 1 | **0.2%** | 1.0× | 18.3 | 56d | 8.7 gp | 501 gp |
| `heuristic_v1` | 10 | **2.0%** | 10.0× | 43.9 | 13d | 25.1 gp | 737 gp |
| `heuristic_v2` *(prior)* | 19 | **3.8%** | 19.0× | 42.8 | 13d | **44.0 gp** | 598 gp |
| `heuristic_v2` *(anti-lingering)* | **24** | **4.8%** | **24.0×** | 38.2 | **13d** | 26.1 gp | **636 gp** |

### `heuristic_v2` Outcome Breakdown (500 Games)
- **Victories (24):**
  - 14× Noble Ally castle victories (`13×` Lord/Baron army pledges, `1×` Count Drogat)
  - 8× amassed `500+ gp` (`best: 636 gp`)
  - 2× Royal Helm (`e194`) returned
- **Defeats (476):**
  - 320× slain in combat
  - 107× Day 70 time limit expired *(down from `223` in `v1` and `188` in prior `v2`)*
  - 28× Spectre astral plane banishment (`e082`)
  - 18× executed by headsman (`e061`)
  - 2× turned into a frog by a witch
  - 1× marsh gas

### Key Takeaways
- Preventing 0-hex `stop_travel` stalls, capping `news`/`audience`/`ruins`/`hire` repeats per stay, prioritizing temples & major castles (`1212`/`0323`/`1923`), and adding visit cooldowns raised unique hexes explored from `9.4 → 15.1` (+61%), cut max single-hex dwell time from `24.5 → 7.4` days (-70%), dropped Day-70 timeouts from `188 → 107`, and lifted win rate to **`4.8%` (24.0× baseline)**.

---

## 5. Known Limitations & Future Improvements

1. **Expectimax / Monte Carlo Rollouts:** Single-turn greedy heuristics miss multi-day value chains (such as deliberately saving cash for a castle audience bribe right before Week 9 or taking calculated risks when behind schedule).
2. **Dynamic Deadline Aggression:** An opt-in prototype, `heuristic_v3_deadline`, applies a last-20-days risk-taking policy when the bot has less than 250 gp and no active alternate-victory route. Its matched 200-seed comparison did not improve win count, so it is experimental rather than the default.
3. **Follower Composition & Wage Optimization:** Current hiring caps party size at 3 without evaluating role synergy (e.g., prioritizing guides, clerics, magic users, or mounts over generic guardsmen) or dismissing expensive low-value followers when broke.
4. **Spectre / Headsman Mitigation:** `e082` (32 defeats) and `e061` (26 defeats) account for ~12% of all losses; routing away from known law/constabulary triggers when wanted and carrying cheap sacrificial followers or magic counters would further lift win rate.
5. **Exploration & Recruitment:** The opt-in `heuristic_v4_explore_recruit` targets unexplored southern settlements/castles (then ruins), favors novel safe hexes, and recruits up to four living party members when the treasury can support the wage burden. It retains emergency, cache, and victory priorities but is not the default.

## 6. 200-Seed No-Heuristic Experiment

A fresh matched-seed experiment ran `random_baseline` for seeds `1..200`, then compared `heuristic_v2` and the experimental deadline policy on the same seed range. The no-heuristic policy achieved 1/200 wins (0.5%); `heuristic_v2` achieved 9/200 (4.5%). The experiment also found that 45 of 49 `heuristic_v2` wolf-pack combats (`e075`) ended in Prince death, while 49 games timed out at Day 70; 28 of those timeouts ended with no gold.

The random policy is unscored, but not a mathematically uniform draw over all commands: it excludes `buy_food`/`buy_clothes` in action prompts and chooses a legal move 85% of the time when movement is available. Full setup, outcomes, policy comparison, and limitations are documented in [AUTOPLAY_ANALYSIS_200.md](./AUTOPLAY_ANALYSIS_200.md); the per-seed random-baseline data is [AUTOPLAY_RANDOM_BASELINE_200.csv](./AUTOPLAY_RANDOM_BASELINE_200.csv).

## 7. Exploration & Recruitment Strategy

`heuristic_v4_explore_recruit` is an opt-in variant using the same event, combat, upkeep, and terrain-risk policies as `heuristic_v2`.

- **Explore new territory:** Derive visited hexes from the start event and every logged road/foot travel step, including intermediate hexes. Prefer unexplored southern towns/castles as goals, then unexplored ruins; otherwise fall back to the existing strategic goals. Unexplored southern move candidates also receive a modest novelty bonus, while existing Tragoth, road, terrain, and banned-hex scoring remains in force.
- **Recruit deliberately:** Preserve free sales, food, urgent healing, cache recovery, special-victory routes, and active temple bonuses. At a hire-enabled location, recruit before optional local actions while below a party target of 2 by default, 3 once gold and current wages provide a buffer, or 4 at higher reserves. A broke party may try once per stop because the hire table includes no-cost followers; funded parties may try twice. Recruitment stops in the final 15 days.
- **Avoid settlement camping:** After recruitment, allow one eligible temple offering, one castle audience, or one ruins search before traveling on. Routine news, clothes purchases, and repeat local actions are skipped to keep exploration moving.

The 200-seed matched comparison and limitations are recorded in [AUTOPLAY_ANALYSIS_200.md](./AUTOPLAY_ANALYSIS_200.md). Run it explicitly with:

```bash
uv run bp-benchmark --games 200 --seed 1 --strategy heuristic_v4_explore_recruit
uv run bp-autoplay --seed 1 --strategy heuristic_v4_explore_recruit --delay 0.1
```
