# Star Smuggler Autoplay Strategy (`heuristic_v2` — "Daring Smuggler")

**Module:** `src/star_smuggler/app/autoplay.py`  
**Persistent Stats:** `bot_stats.json` (isolated from human `profile.json` and carryover Cunning via `SaveManager`)  
**Active Strategy:** `heuristic_v2` (benchmarked against `heuristic_v1` and `random_baseline`)  
**Entry Points:** Title Screen (`AUTOPLAY WATCH (BOT)`), In-Game HUD (`Auto` / `Pause`, hotkey `B`, speed `[` / `]`), CLI (`ss-cli autoplay --games N --strategy {heuristic_v2,heuristic_v1,random_baseline}`)

---

## 1. Design Philosophy: Profitable Victory Meets Rogue Narrative

*Star Smuggler* is at its best when Duke Springer lives up to his name: loading contraband across frontier worlds, dodging or bribing Imperial customs, gambling in back-room casinos, brawling with thugs, recruiting specialists, escaping broken drives, and pulling off white-knuckle hyperjumps across the Pavonis Sector to pay down his ship mortgage.

A purely timid or static bot produces flat, repetitive logs and still loses to weekly interest default or random street ambushes. **`heuristic_v2` ("Daring Smuggler")** is designed around two twin objectives:

1. **Exciting, Broadly Explored Story Beats:** Tour across `6–7` star systems and `41–44` unique surface/orbital locations per campaign (`uSys=6.50`, `uNode=41.7` Standard), accept selective high-stakes syndicate/casino wagers (`ev_wager`, capped to avoid grinding loops), build up a multi-role crew (`ev_hire`), take close-quarters `combat:brawl` risks, smuggle high-margin contraband (using both concealed secret bays and calculated exposed main-hold runs), bribe or shoot past inspections (`ev_bribe` / `ev_fight`), stash emergency surface caches (`action:cache_500`), and execute tactical hyperjumps across the Pavonis Sector.
2. **Real Winning Economics:** Match held goods to destination terrain demand (`trade_goods_by_area`), pair low-wealth supply sourcing (`wealth < 50`) with high-wealth buyer liquidation (`wealth >= 45`), maintain critical ship reserves (`HC`, `RU`, `LSU`), repair hull hits before hyperjumping (`r212c`), consolidate bank funds cleanly, and pay off the ship mortgage.

---

## 2. Empirical Diagnosis of `heuristic_v1` (Baseline Bottlenecks)

Running `heuristic_v1` across 20 identical headless seeds (`1000..1019`, 100-day cap) revealed five severe flaws in both win performance and narrative variety:

1. **Regari Spaceport Stagnation Trap (`0.00` Jumps / `1.00` Systems):** `heuristic_v1` prioritized `action:contact` ahead of local travel whenever `hours_left >= 2`, keeping Duke planted on the starting `regari_p1R_spaceport` (`Wealth = 0`) fighting `e002` Repossession Teams (`167x`) and `e185` Holdup Men (`163x`) for dozens of days without ever launching into orbit.
2. **Micro-Margin & Blind Trading:** `v1` bought only at `<= 0.85x` base price regardless of system wealth, sold too conservatively (`>= 1.0x`), ignored item-to-terrain demand compatibility, and never carried `RU` (Repair Units) or `LSU` (Life Support) contingency stock.
3. **Zero Dramatic Risks:** `v1` never placed wagers (`0` wagers), never started hand-to-hand brawls (`0` brawls), never tested customs with exposed contraband or bluff bribes (`0` bribes, `0` initiated shootouts), and saw only **25–32 unique events** per 20-game batch.
4. **Brittle Self-Correction Loops:** Missing cash guards (e.g., triggering `action:medical` with `< 35 S` cash) and idle supply handling caused tactical stalls rather than coherent multi-system voyages.
5. **Zero Wins Even in Novice Mode:** Across all 20 Standard runs and 20 Novice runs (`25,000 S` loan), `heuristic_v1` recorded **0 / 20 victories**.

---

## 3. `heuristic_v2` Decision Architecture

### 3.1 Multi-System Smuggling, Exploration & Buyer Routing (`_exploration_profile`, `_matching_buyer_terrains`, `_wants_to_jump`)
- **Item-to-District Demand Matching:** `make_trade_offer` draws goods from `trade_goods_by_area[terrain]`. `heuristic_v2` computes the exact terrain types that buy Duke's current cargo and prefers hyperjump targets (`Imperia`, `New Karma`, `Nipna`, `Byzantium`, `Uruskop`) that actually contain a matching buyer terrain (`+80` score bonus).
- **Sector-Wide Exploration & Dwell Limits:** `_exploration_profile` parses `state.log` for visited systems and calculates `days_in_system` since the last hyperjump. Unvisited systems receive a `+65` jump bonus, and remaining in a system past `10` days triggers a planned rotation to keep campaigns moving across the sector.
- **Last-HC Reserve Guard & Safe Departure:** Normal `_wants_to_jump` requires `>= 3 HC` when affordable refueling is accessible (preserving a `>= 1 HC` arrival reserve via `-220` jump penalty on `cost >= hypercharges`) so jumps don't maroon Duke with `0 HC`, while keeping `1 HC` escape hops enabled when wanted.
- **Two-Stage Trade Loop:**
  - **Frontier Sourcing (`wealth < 50`):** Buy contraband into concealed bays (up to `max_secret_cu = 6`, buying up to `1.15x` base) and legal cargo (`<= 1.05x`), keeping `>= 300–500 S` operating cash.
  - **Exposed Contraband Thrills:** Once secret bays have cargo or Duke has `>= 2` crewmates, `heuristic_v2` will load up to 2 bargain illicit units (`<= 0.92x` base) in the exposed main hold—deliberately raising customs stakes so `ev_bribe` and `ev_fight` come into play.
  - **Rich-World Liquidation (`wealth >= 50`):** Route onto matching buyer hubs (`Palace`, `Gambling`, `City`, `Slums`, `Colony`, `Rural`) and sell all stacks whenever `sell_price >= base * 0.90` (or `spices >= 0.85x` / anywhere `>= 1.15x`).

### 3.2 Anti-Looping Navigation, Parked-Ship Reclaiming & No-Spaceport Refueling
- **District Sweep & Anti-Backtrack Scoring:** Unvisited habitable surface hubs (`City`, `Palace`, `Slums`, `Ruins`, `Rural`, `Industrial`, `Scientific`, `Colony`, `Mining`) earn a `+65` exploration bonus, while immediate backtracks to `prev_node_name` (`-80`), 4-move window repeats (`-26`), recent 5-day repeats (`-20 * recent`), cumulative visits (`-6 * visits`), and tapped `consecutive_contact_days` (`-12/day`) prevent 2-node oscillation (`Gambling <-> Slums` etc.). Empty `Asteroids` nodes are penalized (`-25`) so novelty bonuses never sweep vacant space rocks.
- **Parked-Ship Homing (`_ship_distances`):** Visiting `yellow`/`red` access districts parks `Antelope` at the prior white/purple surface tile. When preparing to hyperjump, ending the day, or stranded in `Orbit`/`Station` without the ship, `_choose_v2` blocks aimless `Orbit` shuttling (`-140`) and routes via shortest BFS hop path back to `ship_location` (`+185` / `+135`).
- **Surface Spaceports with Space Station Fallback:** On standard worlds with a `Spaceport`, surface `Spaceport` refueling (`+160`) is strongly preferred over orbital `Space Station` (`-35` non-jump penalty) to minimize space-combat hull damage. On frontier systems lacking a `Spaceport` (such as `Byzantium` and `Palatek`), `need_hc` dynamically promotes `Space Station` (`+185`) so Duke refuels cleanly instead of getting stranded.
- **Contact Before Departing Key Hubs:** When standing on an active refueling hub (`need_hc`), repair hub (`need_ru`), matching buyer hub, or un-contacted district with `action:contact` enabled (`hours_left >= 2`), Duke makes contact before moving on—ensuring an earlier encounter on the same day never skips `HC`/`RU`/cargo transactions.

### 3.3 Survival, Supplies, Repairs & Space Combat Escape
- **Essential Supply Discipline:**
  - **`HC` (Hypercharges):** Stock up to `5 HC` (or `6 HC` if `cash >= 2,500 S`) at `<= 620 S`.
  - **`RU` (Repair Units):** Maintain `2 RU` normally (`<= 190 S`), or buy up to `3 RU` (`<= 320 S`) whenever `broken_systems` or `hull_hits > 0`; route toward `Spaceport`/`Industrial`/`Mining`/`Space Station` when drives are broken with `0 RU`; execute `action:rrr` repairs immediately when `hull_hits >= 1` or any system is broken (so hyperjump `risk_factor` stays at `0` in `Deep Space`).
  - **`LSU` (Life Support):** Top up to `2 LSU` at `<= 220 S`.
- **Medical & Space Combat Guards:** Never trigger `action:medical` without `>= 35 S` cash; break away from space combat (`combat:escape`) if `hull_hits >= 2`, `hull_hits >= 1` vs `2+` ships, or outnumbered `3+`; escape personal combat at `END <= 2` (or `END <= 4` vs multiple foes).

### 3.4 Bounded Wagers, Rogue Choices, Caches & Financial Management
- **Gambling Loop Prevention (`ev_wager`):** An earlier iteration accepted every wager and yielded `+18/+44` Casino attractiveness, causing heavy multi-day loops (`~220` wagers/20g, up to `988` steps on `Gambling`). `heuristic_v2` now restricts gambling strictly:
  - Enforces a **career cap (`< 8` wagers)**, a **3-day wager cooldown** (`recent_wagers_3d == 0`), a **4-day loss cooldown** (`day - last_wager_lost_day >= 4`), and a strict **`cash >= 2 * bet + 500 S`** bankroll buffer (bypassed only as a desperate bailout during `loan_in_default`).
  - Removes `Gambling` terrain's persistent bonus and penalizes `Gambling` (`-45` on cooldown, `-4` off cooldown) and suppresses `action:contact` on `Gambling` while cooling down.
- **Close-Quarters Brawling (`combat:brawl`):** Switch to bare-knuckle brawling when enemies are softened (`END <= 3`) or 35% of the time when Duke is healthy (`END >= 7`) in ground skirmishes.
- **Inspections (`ev_bribe` / `ev_fight`):** When `wanted`, carrying exposed contraband, or holding forged papers, fight 40% of the time with strong crew/endurance or bribe authorities with Cunning; on lawless/low-wealth frontier worlds (`wealth <= 40`), occasionally flash a bluff bribe (25%) or draw iron (15%).
- **Crew, Stashes & Desperate Moves:** Hire up to 4 crewmates (`cash >= 700 S`); place one emergency `500 S` cache (`action:cache_500`) on low-discovery surface nodes (`factor <= 2`, `cash >= 5,500 S`, `day <= 70`) and recover it on subsequent days when short on cash (`< 4,500 S`); reserve risky `Orbit`/`Space Station` hot-jumps exclusively for wanted warrants or imminent default (`<= 6` days left); use `jail:stasis` after `>= 4` days imprisoned.
- **Disjoint Bank & Principal Paydown:** Deposit half once per day when `cash >= 5,500 S`, `total_bank < 4,500 S`, and not in loan default; withdraw cleanly whenever consolidating to finish `loan_principal`, during loan default, or when `cash < 1,000 S`; prioritize full-payoff (`pay_amt >= loan_principal`) wins immediately and jump toward systems holding `>= 1,500 S` bank reserves when ready to pay down the ship.

---

## 4. 20-Game Headless Benchmark Evaluation (`seeds 1000..1019`, `max_days=100`, `max_steps=2400`)

Measured headlessly via `GameEngine` and `choose_bot_action` using identical starting seeds `1000..1019`, comparing `random_baseline`, legacy `heuristic_v1`, and updated `heuristic_v2`.

### 4.1 Outcome, Exploration & Economic Metrics

| Strategy | Mode | W / D / T (20g) | Win Rate | Avg Days | Avg Wealth (Max) | Unique Nodes / Game | Unique Systems / Game | Avg Jumps | Avg Trades |
| --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_baseline` | Standard (120k) | 0 / 20 / 0 | 0.0% | 13.8 | 432 S (1,500) | 5.9 | 2.00 | 1.7 | 1.1 |
| `heuristic_v1` | Standard (120k) | 0 / 11 / 9 | 0.0% | 64.0 | 1,587 S (3,740) | 1.1 | 1.00 | 0.0 | 6.5 |
| **`heuristic_v2`** | **Standard (120k)** | **0 / 11 / 9** | **0.0%** | **75.0** | **6,313 S (23,999)** | **41.7** | **6.50** | **8.4** | **30.5** |
| `heuristic_v1` | Novice (25k) | 0 / 12 / 8 | 0.0% | 71.7 | 2,480 S (5,320) | 1.4 | 1.00 | 0.0 | 13.2 |
| **`heuristic_v2`** | **Novice (25k)** | **4 / 7 / 9** | **20.0%** | **72.2** | **8,996 S (21,492)** | **43.5** | **6.55** | **8.8** | **33.1** |

### 4.2 Narrative Excitement & Gambling Reduction (Totals Across 20 Games)

| Strategy | Mode | Unique Event Refs | Wagers (vs. Prior v2) | Bribes | Shootouts Init | Max Steps on Any Single Node |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `random_baseline` | Standard | 70 | 2 | 1 | 6 | 64 |
| `heuristic_v1` | Standard | 25 | 0 | 0 | 0 | 468 (`regari_p1R_spaceport`) |
| **`heuristic_v2`** | **Standard** | **137** | **65** *(down from 220, -70%)* | **13** | **14** | **236 (`imperia_p1R_spaceport`)** |
| `heuristic_v1` | Novice | 32 | 0 | 0 | 0 | 484 (`regari_p1R_spaceport`) |
| **`heuristic_v2`** | **Novice** | **140** | **77** *(down from 151, -49%)* | **38** | **19** | **276 (`imperia_p1R_spaceport`)** |

### 4.3 Key Improvements Summary
- **Novice Performance & Wealth:** `20.0%` Novice wins (`4 / 20`) with `8,996 S` avg / `21,492 S` peak wealth (and `6,313 S` avg / `23,999 S` peak wealth in Standard) vs `0 / 20` wins and `1,587 S` avg in `heuristic_v1`.
- **Broad Exploration & Zero Gambling Loops:** Expanded coverage from `1.1–1.4` nodes across `1.00` system (`heuristic_v1`) to **`41.7` unique nodes / `6.50` systems** (Standard) and **`43.5` nodes / `6.55` systems** (Novice), while slashing gambling loops by **49–70%** (`65`/`77` wagers) and eliminating `Gambling` from all top-visited nodes (`max single-node steps <= 276` across all 40 runs).
- **Rich Narrative & Trade Throughput:** **`137` / `140` distinct event refs** triggered per 20-game run with active bribery (`13`–`38`), initiated shootouts (`14`–`19`), and `30–33` market trades per campaign.

