# Autoplay Mode & Automated Player Strategy

**Module:** `src/barbarian_prince/app/autoplay.py`  
**Persistent Stats:** `bot_stats.json` (managed by `SaveManager`, separate from human `profile.json`)  
**Active Strategy:** `heuristic_v2` (compared against `random_baseline` and prior `heuristic_v1`)  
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
- `--strategy {heuristic_v2,random_baseline}` — choose between the optimized heuristic agent and the unoptimized baseline.
- `--reset-bot-stats` — clear persisted `bot_stats.json`.

---

## 3. `heuristic_v2` Decision Architecture & Rationale

*Barbarian Prince* is an unforgiving dice-driven hex-crawl where naive play dies quickly north of the Tragoth River or wastes days repeating low-EV actions. `heuristic_v2` optimizes for **survival-adjusted expected value per day** across five prompt types:

### 3.1 Strategic Destination Planning (`_strategic_goal_hexes` & `_score_hex`)
1. **Alternate Victory Sprints (highest priority):**
   - `true_heir_in_party` (`e144`) → target `1212` (Huldra Castle).
   - Holding Royal Helm (`e194`) → target `0101` / `1501` (Ogon / Weshor).
   - Holding `staff_of_command` or active `god_pledge_deadline_day` → target any hex north of the Tragoth River.
2. **Trophy Liquidation:** Carrying `trollskin` or `rocs_beak` routes immediately to the nearest settlement for guaranteed free sales.
3. **Anti-Camping Rule (Key `v1 → v2` Fix):** In `heuristic_v1`, leaving the current hex in the target list produced `min_dist == 0`, causing the bot to stall indefinitely on `1004` (Cumry) and `1806` (Temple of Zhor). `heuristic_v2` excludes `state.current_hex` from `goals` **unless** the party is cashing in an active `offering_bonus_tomorrow > 0` at an unimpure temple.
4. **Tragoth River Avoidance:** Until holding a win condition, hexes north of the Tragoth carry a `-22.0` penalty (patrol risk & `e002` Mercenary Royal Guardsmen), while crossing south grants `+14.0`.
5. **Road & Terrain Risk Weighting:**
   - Roads receive `+5.0` (never get lost on a road, lower encounter frequency).
   - Safe foraging terrains get bonuses (`farmland +2.5`, `countryside +1.5`, `forest +0.2`).
   - Hazardous/slowing terrains are penalized (`hills -0.8`, `mountains -4.0`, `swamp -5.0`, waterless `desert -8.0` when low on food or `-3.5` otherwise).
   - Banned hexes take `-15.0`; trivial backtracking to `prev_hex` takes `-8.0`.
6. **Cache Recovery & Mid-Travel Stops:** Stored caches receive `+18.0`, and `_choose_hex()` halts mid-day (`stop_travel`) if the party lands on a cache, an unbanned settlement with an available audience, or ruins while healthy (`END >= 6`).

### 3.2 Daily Action Priority Ladder (`_choose_action`)
1. **Free Wins & Sales:** `depose_huldra`, `sell_trollskin`, `sell_rocs_beak`.
2. **Free Preparation Within Load Limits:** `buy_food` up to `max(6, daily_need * 3)` only when `used_load + 5 <= max_load` and `gold >= 5`; `buy_clothes` when `gold >= 15` and audiences are not banned.
3. **Wound Management:** Rest in settlements at `END <= max_end - 2`; rest in the wilderness only when critical (`END <= 4`) to avoid burning too many of the 70 days.
4. **Victory Sprint / Cache / Escape Tragoth:** Travel immediately using the fastest available mode (`airborne` → `mounted` → `foot` → `raft`).
5. **Temple Offering Exploitation (Key `v1 → v2` Fix):** Whenever standing in an unimpure temple with `offering_bonus_tomorrow > 0`, immediately commit `offering_rich` (or `offering`) to chase `r212` roll `14+` (*Staff of Command*) and high-gold/true-love outcomes. (`v1` mistakenly gated offerings behind `offering_bonus_tomorrow == 0`, wasting the stacked `+1`/`+3` bonus.)
6. **Compact Escort Hiring:** Keep party size under 3 living members when `gold >= 18`. Small escorts buffer lethal damage and shield the Prince from targeted hazards (notably `e082` Spectre astral-plane banishment) without ballooning daily wages or food loads.
7. **Cutpurse-Protected `news` (`v1 → v2` Fix):** `r209` roll `8` (5/36 = 13.9%) triggers a cutpurse stealing **half of all carried gold**. `heuristic_v2` restricts `news` to `gold < 40` and `day < 55`.
8. **Ruins & Audiences:** Search ruins when `END >= 6`; take audiences when `END >= 5` (major source of gold and noble allies).
9. **Speculative Temple Offerings:** When `25 <= gold < 350` and `day < 52`, invest in `offering_rich`; at `10 <= gold < 25` and `day < 45`, use standard `offering`.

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
| `heuristic_v2` | **19** | **3.8%** | **19.0×** | 42.8 | **13d** | **44.0 gp** | 598 gp |

### `heuristic_v2` Outcome Breakdown (500 Games)
- **Victories (19):**
  - 12× accumulated `500+ gp`
  - 6× Noble Ally castle victories
  - 1× Royal Helm (`e194`) returned to Weshor (`1501`)
- **Defeats (481):**
  - 233× slain in combat
  - 188× Day 70 time limit expired
  - 32× Spectre astral plane banishment (`e082`)
  - 26× executed by headsman (`e061`)
  - 1× marsh gas
  - 1× witch

### Key Takeaways
- Fixing temple bonus cash-ins, anti-camping goal selection, the `r209` cutpurse gold guard, and the `r215c` farmland hunting hazard nearly **doubled** win rate (`2.0% → 3.8%`) and raised average final gold by **75%** (`25.1 → 44.0 gp`) while cutting Day 70 timeouts from `223` to `188`.

---

## 5. Known Limitations & Future Improvements

1. **Expectimax / Monte Carlo Rollouts:** Single-turn greedy heuristics miss multi-day value chains (such as deliberately saving cash for a castle audience bribe right before Week 9 or taking calculated risks when behind schedule).
2. **Dynamic Deadline Aggression:** Around Day 50+, a bot far below `500 gp` should shift toward higher-variance ruin/temple plays rather than conservative healing.
3. **Follower Composition & Wage Optimization:** Current hiring caps party size at 3 without evaluating role synergy (e.g., prioritizing guides, clerics, magic users, or mounts over generic guardsmen) or dismissing expensive low-value followers when broke.
4. **Spectre / Headsman Mitigation:** `e082` (32 defeats) and `e061` (26 defeats) account for ~12% of all losses; routing away from known law/constabulary triggers when wanted and carrying cheap sacrificial followers or magic counters would further lift win rate.
