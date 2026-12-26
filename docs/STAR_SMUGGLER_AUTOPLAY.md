# Star Smuggler Autoplay Strategy (`heuristic_v2` — "Daring Smuggler")

**Module:** `src/star_smuggler/app/autoplay.py`  
**Persistent Stats:** `bot_stats.json` (isolated from human `profile.json` and carryover Cunning via `SaveManager`)  
**Active Strategy:** `heuristic_v2` (benchmarked against `heuristic_v1` and `random_baseline`)  
**Entry Points:** Title Screen (`AUTOPLAY WATCH (BOT)`), In-Game HUD (`Auto` / `Pause`, hotkey `B`, speed `[` / `]`), CLI (`ss-cli autoplay --games N --strategy {heuristic_v2,heuristic_v1,random_baseline}`)

---

## 1. Design Philosophy: Profitable Victory Meets Rogue Narrative

*Star Smuggler* is at its best when Duke Springer lives up to his name: loading contraband across frontier worlds, dodging or bribing Imperial customs, gambling in back-room casinos, brawling with thugs, recruiting specialists, escaping broken drives, and pulling off white-knuckle hyperjumps across the Pavonis Sector to pay down his ship mortgage.

A purely timid or static bot produces flat, repetitive logs and still loses to weekly interest default or random street ambushes. **`heuristic_v2` ("Daring Smuggler")** is designed around two twin objectives:

1. **Exciting, Varied Story Beats:** Tour multiple star systems (`sys >= 3.7`), accept casino/syndicate wagers (`ev_wager`), build up a multi-role crew (`ev_hire`), take close-quarters `combat:brawl` risks, smuggle high-margin contraband (using both concealed secret bays and calculated exposed main-hold runs), bribe or shoot past inspections (`ev_bribe` / `ev_fight`), and pull emergency `Orbit`/`Space Station` hot-jumps when pursued.
2. **Real Winning Economics:** Match held goods to destination terrain demand (`trade_goods_by_area`), pair low-wealth supply sourcing (`wealth < 50`) with high-wealth buyer liquidation (`wealth >= 45`), maintain critical ship reserves (`HC`, `RU`, `LSU`), preserve a safe banking interest cushion before paying down principal, and finish off the mortgage cleanly.

---

## 2. Empirical Diagnosis of `heuristic_v1` (Baseline Bottlenecks)

Running `heuristic_v1` across 20 identical headless seeds (`1000..1019`, 100-day cap) revealed five severe flaws in both win performance and narrative variety:

1. **Regari Spaceport Stagnation Trap (`0.00` Jumps / `1.00` Systems):** `heuristic_v1` prioritized `action:contact` ahead of local travel whenever `hours_left >= 2`, keeping Duke planted on the starting `regari_p1R_spaceport` (`Wealth = 0`) fighting `e002` Repossession Teams (`167x`) and `e185` Holdup Men (`163x`) for dozens of days without ever launching into orbit.
2. **Micro-Margin & Blind Trading:** `v1` bought only at `<= 0.85x` base price regardless of system wealth, sold too conservatively (`>= 1.0x`), ignored item-to-terrain demand compatibility, and never carried `RU` (Repair Units) or `LSU` (Life Support) contingency stock.
3. **Zero Dramatic Risks:** `v1` never placed wagers (`0` wagers), never started hand-to-hand brawls (`0` brawls), never tested customs with exposed contraband or bluff bribes (`0` bribes, `0` initiated shootouts), and saw only **21–28 unique events** per 20-game batch.
4. **Brittle Self-Correction Loops:** Missing cash guards (e.g., triggering `action:medical` with `< 35 S` cash) and idle supply handling caused tactical stalls rather than coherent multi-system voyages.
5. **Zero Wins Even in Novice Mode:** Across all 20 Standard runs and 20 Novice runs (`25,000 S` loan), `heuristic_v1` recorded **0 / 20 victories**.

---

## 3. `heuristic_v2` Decision Architecture

### 3.1 Multi-System Smuggling & Buyer-Terrain Routing (`_matching_buyer_terrains`, `_wants_to_jump`)
- **Item-to-District Demand Matching:** `make_trade_offer` draws goods from `trade_goods_by_area[terrain]`. `heuristic_v2` computes the exact terrain types that buy Duke's current cargo and prefers hyperjump targets (`Imperia`, `New Karma`, `Nipna`, `Byzantium`, `Uruskop`) that actually contain a matching buyer terrain (`+85` score bonus).
- **Two-Stage Trade Loop:**
  - **Frontier Sourcing (`wealth < 50`):** Buy contraband into concealed bays (up to `max_secret_cu = 6`, buying up to `1.15x` base) and legal cargo (`<= 1.05x`), keeping `>= 300–500 S` operating cash. Once holding `>= 2` cargo units or `>= 800 S` cargo value with `>= 2 HC`, launch for a high-wealth buyer market.
  - **Exposed Contraband Thrills:** Once secret bays have cargo or Duke has `>= 2` crewmates, `heuristic_v2` will load up to 2 bargain illicit units (`<= 0.92x` base) in the exposed main hold—deliberately raising customs stakes so `ev_bribe` and `ev_fight` come into play.
  - **Rich-World Liquidation (`wealth >= 50`):** Route directly off orbit onto matching buyer hubs (`Palace`, `Gambling`, `City`, `Slums`, `Colony`, `Rural`) and sell all stacks whenever `sell_price >= base * 0.90` (or anywhere at `>= 1.15x` base). Once empty-handed with `>= 2 HC`, jump back to low-wealth systems to reload.
  - **Anti-Stall Spice Liquidation:** Starting `spices` only buy/sell on `Colony` and `Rural` terrains; selling them cleanly prevents 1 crate of spices from stranding the ship on systems without colonies.

### 3.2 Anti-Camping Local Navigation & Space Station Safety
- **Daily Activity Budget:** After `1–2` events/contacts at a node (`today_activity`), or immediately when a node has no buyer/supply role (such as `Spaceport` without needing fuel, `Rough`, `Craters`, `Asteroids`), `_choose_v2` moves to a fresh district (`Gambling`, `Slums`, `Palace`, `Ruins`, `City`), heavily penalizing `nid == state.current_node` (`-60`) and already-tapped nodes (`-16 * consecutive_contact_days`).
- **Surface Spaceports over Orbital Space Stations:** Because `events.py` treats combat on `level == "system"` nodes (including `Space Station`) as **starship combat** (`hull_hits += 1` plus critical drive/hull-breach hits), `heuristic_v2` prefers surface `Spaceport` nodes (`level == "surface"`) for `HC`/`RU` resupply and descends promptly off `Orbit`/`Space Station` unless jumping out.

### 3.3 Survival, Supplies, Repairs & Space Combat Escape
- **Essential Supply Discipline:**
  - **`HC` (Hypercharges):** Stock up to `5 HC` (or `6 HC` if `cash >= 2,500 S`) at `<= 620 S`.
  - **`RU` (Repair Units):** Maintain `2 RU` normally (`<= 190 S`), or buy up to `3 RU` (`<= 320 S`) whenever `broken_systems` or `hull_hits > 0`; route toward `Spaceport`/`Industrial`/`Mining` when drives are broken with `0 RU`; execute `action:rrr` repairs immediately when `drive_broken` or `hull_hits >= 2`.
  - **`LSU` (Life Support):** Top up to `2 LSU` at `<= 220 S`.
- **Medical & Space Combat Guards:** Never trigger `action:medical` without `>= 35 S` cash; break away from space combat (`combat:escape`) if `hull_hits >= 2`, `hull_hits >= 1` vs `2+` ships, or outnumbered `3+`; escape personal combat at `END <= 2` (or `END <= 4` vs multiple foes).

### 3.4 High-Variance Rogue Choices & Financial Management
- **Wagers (`ev_wager`):** Accept casino and syndicate bets whenever remaining cash stays `>= 200 S` (or when desperate in loan default).
- **Close-Quarters Brawling (`combat:brawl`):** Switch to bare-knuckle brawling when enemies are softened (`END <= 3`) or 35% of the time when Duke is healthy (`END >= 7`) in ground skirmishes.
- **Inspections (`ev_bribe` / `ev_fight`):** When `wanted`, carrying exposed contraband, or holding forged papers, fight 40% of the time with strong crew/endurance or bribe authorities with Cunning; on lawless/low-wealth frontier worlds (`wealth <= 40`), occasionally flash a bluff bribe (25%) or draw iron (15%).
- **Crew Recruitment (`ev_hire`):** Hire up to 4 specialists once cash reaches `700+ S` to boost firepower and absorb hazards.
- **Desperate Hot-Jumps & Stasis Gambit:** Reserve risky `Orbit`/`Space Station` hot-jumps (`risk >= 4`) for genuine emergencies (wanted warrant, imminent loan default repossession, or high-value cargo run late in the day); if stuck in jail for `>= 4` days (`e023`), gamble on emergency stasis (`jail:stasis`).
- **Bank Reserve vs. Principal Paydown:** Deposit half into bank at `cash >= 4,500 S` until reaching a `5,000 S` interest/emergency buffer (`total_bank < 5,000`), then funnel surplus `6,000+ S` cash chunks directly into `action:pay_loan`, withdrawing full local balances the moment `cash + current_bank >= loan_principal`.

---

## 4. 20-Game Headless Benchmark Evaluation (`seeds 1000..1019`, `max_days=100`)

Measured headlessly via `GameEngine` and `choose_bot_action` using identical starting seeds `1000..1019`, comparing `random_baseline`, prior `heuristic_v1`, and updated `heuristic_v2`.

### 4.1 Outcome, Financial & Navigational Metrics

| Strategy | Mode | W / D / T (20g) | Win Rate | Avg Days | Avg Final Wealth (Max) | Avg Loan Left (Min) | Avg Systems | Avg Jumps | Avg Trades |
| --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_baseline` | Standard (120k) | 0 / 20 / 0 | 0.0% | 13.8 | 432 S (1,500) | 119,389 S (117,975) | 2.00 | 1.70 | 1.05 |
| `heuristic_v1` | Standard (120k) | 0 / 11 / 9 | 0.0% | 64.0 | 1,587 S (3,740) | 119,698 S (113,960) | 1.00 | 0.00 | 6.45 |
| **`heuristic_v2`** | **Standard (120k)** | **0 / 6 / 14** | **0.0%** | **88.2** | **6,462 S (13,624)** | **106,937 S (78,367)** | **3.80** | **3.85** | **21.20** |
| `random_baseline` | Novice (25k) | 0 / 20 / 0 | 0.0% | 23.0 | 847 S (3,500) | 22,981 S (20,760) | 2.25 | 1.80 | 1.55 |
| `heuristic_v1` | Novice (25k) | 0 / 12 / 8 | 0.0% | 71.7 | 2,480 S (5,320) | 19,664 S (11,800) | 1.00 | 0.00 | 13.20 |
| **`heuristic_v2`** | **Novice (25k)** | **6 / 6 / 8** | **30.0%** | **74.8** | **6,298 S (16,081)** | **10,508 S (0)** | **3.70** | **3.45** | **12.70** |

*Note on Standard 120,000 S loan horizon:* Paying off `120,000 S` principal plus weekly interest generally exceeds 100 days at typical Star Smuggler cargo margins; across a 300-day horizon (`seeds 1000..1019`), `heuristic_v1` suffers **20 / 20 defeats** (avg 112.5d, avg loan remaining `117,139 S`), while `heuristic_v2` cuts defeats to **12 / 20** with 8 surviving captains and pays down principal to **93,954 S avg (`61,481 S` best)**.

### 4.2 Narrative Excitement & Combat Telemetry (Totals Across 20 Games)

| Strategy | Mode | Unique Events | Fights W / L | Brawls | Wagers | Bribes | Shootouts Init | Hot-Jumps | Crew Hired |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_baseline` | Standard | 65 | 2 / 41 (4.7%) | 45 | 2 | 1 | 6 | 14 | 2 |
| `heuristic_v1` | Standard | 21 | 206 / 27 (88.4%) | 0 | 0 | 0 | 0 | 0 | 7 |
| **`heuristic_v2`** | **Standard** | **120** | **1,295 / 6 (99.5%)** | **2,258** | **220** | **15** | **2** | **3** | **60** |
| `random_baseline` | Novice | 79 | 4 / 61 (6.2%) | 51 | 3 | 0 | 9 | 17 | 2 |
| `heuristic_v1` | Novice | 28 | 592 / 20 (96.7%) | 0 | 0 | 0 | 0 | 0 | 25 |
| **`heuristic_v2`** | **Novice** | **112** | **1,098 / 7 (99.4%)** | **2,027** | **151** | **13** | **3** | **5** | **59** |

### 4.3 Key Improvements Summary
- **Novice Win Rate:** `0.0% → 30.0%` (`0/20 → 6/20` wins within 100 days); average remaining loan nearly halved (`19,664 S → 10,508 S`).
- **Standard Wealth & Survival:** `4.1×` higher average wealth (`1,587 S → 6,462 S`), `10×` more principal paid off inside 100 days (`302 S → 13,063 S` avg), and early defeats cut nearly in half (`11 → 6`).
- **Story Variety:** `4.0×–5.7×` more unique events triggered per 20-game batch (`21 → 120` Standard; `28 → 112` Novice), transforming runs from single-node grinding into multi-system smuggling sagas packed with wagers, crew recruitment, customs bribes, brawls, and hyperjumps.

---

## 5. Known Limitations & Future Improvements

1. **Multi-Hop Path Planning for Distant Bank Balances:** If Duke builds a `> 5,000 S` balance across multiple systems, routing explicitly back to the system holding the largest frozen/liquid bank account when `total_wealth >= loan_principal` would convert more near-wins (such as `20,000+ S` net worth runs) into immediate loan payoffs.
2. **Dynamic Endgame Risk Shift:** In Standard mode past Day 100 when behind on loan principal, shifting further into high-stakes contraband smuggling and `forged_papers` black-market flips could push `120,000 S` runs past the payoff finish line.
3. **Emergency Broke Recovery:** Occasionally a captain whose ship loses hull/cash while stuck on a single system can fall into loan default (`1` Novice, `1` Standard default in 100d); caching `500 S` (`action:cache_500`) before risky wanted runs or intentionally gambling small stakes when broke can further reduce defaults.
