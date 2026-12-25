# Ruleset Evaluation Against `boardengine` (`ADR-011`)

This document evaluates the source rules and content data of **Barbarian Prince** (Heritage USA / Arnold Hendrick, 1981) and **Star Smuggler** (Heritage USA / B. Dennis Sustare, 1982; OCR v1.1 by Eric Hanuise & Alastair Shewan) against `src/boardengine/`.

---

## 1. Engine & Pack Architecture Gaps Identified (and Fixed in Core)

1. **`HexOddQTopology.distance` parity off-by-one (`src/boardengine/topology.py`)**
   - *Finding*: `HexOddQTopology` uses 1-indexed hex coordinates (`"0101"`..`"2023"`) matching *Barbarian Prince* where odd-numbered columns (`01`, `03`, ...) are shifted up and even columns (`02`, `04`, ...) are shifted down. Previously `distance()` passed 1-indexed `(col, row)` directly into RedBlobGames' 0-indexed `_odd_q_to_cube`, causing `distance("1017", "1118")` to return `2` instead of `1`.
   - *Fix*: Subtract `1` from both `col` and `row` before `_odd_q_to_cube(c - 1, r - 1)`, bringing `HexOddQTopology.distance` into exact agreement with neighbor offsets and `barbarian_prince.engine.hexgrid.hex_distance`.

2. **Serialization gap in `WorldState` (`src/boardengine/state.py`)**
   - *Finding*: `WorldState._fired_once_keys` (used by `hook ... once:`) was omitted from `to_dict()` / `from_dict()`. Reloading a mid-event save could re-fire `once_per_event` hooks.
   - *Fix*: Persist and restore `_fired_once_keys` inside `WorldState`.

3. **Unimplemented `ScheduledTrigger` drainer (`src/boardengine/vm.py`, `bdgl.py`, `pack.py`)**
   - *Finding*: `schedule` appended triggers to `state.trigger_queue`, but no opcode drained and pushed scheduled frames (`post_action`, `end_of_turn`, loan-due counters, etc.).
   - *Fix*: Added `run_scheduled <when_expr>` opcode + BDGL statement (`run_scheduled "end_of_day"`) sorted stably by `-priority`, and added optional `priority` on `schedule`.

4. **Dynamic prompt labels, parameter interpolation, and nested map flags (`vm.py`, `bdgl.py`, `expr.py`, `tables.py`)**
   - *Finding*:
     - *Barbarian Prince* requires dynamic per-hex flags (`visited[hex_id]`, `audience_banned[hex_id]`, `caches[hex_id]`), matrix-2d combat row clamping (`r220c`), and interpolated prompt bodies.
     - *Star Smuggler* requires dynamic shop/market option lists (`r241`), cargo/hireling selection with readable names (`ent.data.name`), `Decimal` 0.1-hour / 0.5-gold precision, `elif` branching, and nested path writes (`ship.data.hull.damage`).
   - *Fix*:
     - Added nested path assignment (`_assign_nested`), `set_key <target>, <key_expr>, <value_expr>`, and `elif <cond>:` chains.
     - Added optional `params`, `meta`, and dynamic `options <expr>` to `prompt_choice`, plus `params`/`meta` and readable node/entity option labels to `prompt_select_node` and `prompt_select_entity`.
     - Added safe pure helpers in `expr.py` (`keys`, `values`, `get`, `filter_tag`, `count_tag`, `sort_by`, `slice`, `join`, `range`, `concat`, `id_of`, `node_has_tag`, `nodes_with_tag`, `edge_exists`, `table_has`, `locale_has`, `format_num`).
     - Added `"_"` default fallback in exact tables and row clamping for `matrix_2d` tables under `"bounds_policy": "clamp"`.
     - Included `ui_layout` inside the RFC 6902 overlay-patched `merged_doc` in `pack.py`.

---

## 2. Game 1: *Barbarian Prince* Evaluation

| Subsystem | Rules / Reference Source | `boardengine` Pack Mapping (`packs/barbarian_prince/`) |
| :--- | :--- | :--- |
| **Board Topology** | `data/map_hexes.json` (460 hexes, 20×23 flat-top odd-q), `data/map_edges.json` (rivers, bridges, roads) | `boards/northlands.json` (`kind: "hex_flat_odd_q"`, `tags` include `town`/`castle`/`temple`/`ruins`/`oasis`/`north_of_tragoth`/`royal_city`, edges encode `river`, `road`, `bridge`). |
| **Resources & Precision** | Gold in `0.5` gp increments (porters cost `½` gp/day per `r210` roll 12), Food, 70-day Time Track | `seat.resources.gold` stored as exact `Decimal` (`decimal('0.5')`), `turn` 1..70 (Week `(turn - 1) // 7 + 1`, Day `(turn - 1) % 7 + 1`). |
| **Party, Mounts, Loads & Relics** | `r201`, `r206`, `e180`–`e195` | `party`, `items`, `enemies`, `stash` zones; `prince` + hirelings/mounts + items `e180`–`e195` (with declarative `hooks` such as Resistance Ring / Shield of Light / Nerve Gas / Healing Potion). |
| **Tables** | `data/travel_tables.json`, `action_tables.json`, `combat_table.json` (`r220c`), `treasure_table.json` (`r226`, `e195`) | `tables/rules_tables.json` using `exact`, `range`, `matrix_2d` (`bounds_policy: "clamp"` on `r220c`), and `weighted`/`range` event tables (`r207`, `r208`–`r212`, `r227`, `r230`, `r231`–`r280`, `r330`, `r341`, `r342`). |
| **Narrative Events (`e001`–`e195`)** | `data/events_catalog.json` (182 events) + `src/barbarian_prince/engine/events/handlers.py` (165 handlers) | Full narrative copy stored in `locales/en.json` under `ev.<id>.title` / `ev.<id>.body`; interactive branching events (`e002` Royal Patrol, `e008` Halfling, `e009` Farm, `e028` Cave Tombs, `e034` Spectre, `e046` Gateway, `e052` Deserters, `e053` Wolves, `e068a` Wizard Tower, `e143`–`e166` Secret/Quest encounters, `r219`/`r330` generic encounters) implemented in `rules/main.bdgl` and structured outcome table `event_outcomes` for instant-effect flavor cards. |
| **Overlays & Errata** | `src/barbarian_prince/engine/errata.py` + Replay W&W toggle | `overlays/strict_print.patch.json` (pre-errata raw print variations) and `overlays/high_wit_start.patch.json`. |
| **Licensing** | `docs/DWARFSTAR_AGREEMENT.txt` (Reaper Miniatures, Apr 21, 2003) | `licenses/DWARFSTAR_AGREEMENT.txt` with `"display_required": true`. |

---

## 3. Game 2: *Star Smuggler* Evaluation

| Subsystem | Rules / Reference Source | `boardengine` Pack Mapping (`packs/star_smuggler/`) |
| :--- | :--- | :--- |
| **3-Tier Board Graph** | `r204`, `r234` (Patterns 1–6 across 10 star systems), `maptile_a.jpg`..`maptile_l_ast.jpg` (15 planets + Asteroid Belt L + Space Stations + Orbits) | `boards/pavonis_sector.json` (`kind: "graph_p2p"`). Each node includes `attrs.level` (`"sector"`, `"system"`, `"surface"`), `attrs.group` (star system / planet ID), coordinates `(x, y)`, and tags (`white_air`, `black_air`, `color_white`/`yellow`/`red`/`purple`, `spaceport`, `bank`, `med_center`, `colony`, `slum`, `palace`, `ruins`, `mining`, `scientific`, `military`, `prison`, `gambling`, `industrial`, `rural`, `city`). Edges carry `step_cost` (for dotted paths), `edge_class` (`touching`, `stepped`, `orbit`, `interplanetary`, `hyperjump`), `gravity`, and `color_limit`. |
| **Time & Debt Clock** | `r203`, `r208`, `r212` (10.0 hours/day, 7 days/week, 10-day loan interest cycles) | `globals.hours_left` tracked via exact `Decimal` (`10.0` down to `0.0`); `globals.loan` (`120000` Sees starting debt at 10% every 10 days, double interest on first missed payment, Repossession on second), `globals.gold` (cash Sees) + `globals.bank` (`r240` interest). |
| **Characters, Health & Tech** | `r202` Duke + `r221` Hirelings, 3 wounds tracks (Energy `E`, Mechanical `M`, Heat `H`), Cunning (`C`), Tech Level (`TL`), Air supply | `duke`, `ship` (`antelope`), `boat` (`hopper`), `skimmer`, hirelings, robots (`GM`, `U`, `PS`), weapons (`T1`–`T6`), suits (`SU1`–`SU3`), Stasis Units, FU/RU/LSU, and 6 numbered `Antelope` Cargo Holds + 6 Secret Holds (`1 CU` each). |
| **Movement, Hazards & Patrols** | `r204`–`r205` (foot, skimmer, boat, hopper, commercial, orbital shuttle, ship), `r205p` Breakdowns, `r218`/`r219` RRR, `r225` Entry Checks, `r206` Dissipation & Stasis | `rules/main.bdgl` calculates vehicle speed/steps, applies planetary gravity to orbit liftoff fuel, handles foot/vehicle break checks, planetary entry detection (`r225`) with Wanted level + Forged IDs, and interplanetary hyperspace fuel & LSU checks. |
| **Market, Buying, Selling & Smuggling** | `r207`, `r215`, `r241`, `r242` (`B/R` prices across 15+ goods, Black Market, Legitimate, Equipment, Luxury) | `tables/rules_tables.json` holds `r241_items`, `r242_market`, and price adjustment tables (`r240`, `r242`). `prompt_choice ... options <expr>` renders dynamic buy/sell/stash menus cleanly. |
| **Ranged & H2H 2-Zone Combat** | `r230`, `r207g` (Close vs Long range, Aimed vs Rapid Fire, Energy/Mechanical/Heat penetration) | Implemented as a multi-round interactive procedure in `rules/main.bdgl` tracking range (`long`/`close`), firing mode, suit armor reduction, `E/M/H` wound overflow, robot/companion absorption, surrender/bribe/escape. |
| **222 Narrative Events (`e001`–`e431`)** | `starsmuggler_eh_events_11.odt` (`e001`–`e431` + `r300`–`r339`) | Complete event text & titles extracted cleanly into `locales/en.json` under `ev.<id>.title` / `ev.<id>.body`, wired through `tables/rules_tables.json` (`r233` w/ `r205a` planet-match rule + SYST fallback, `r235`, `r236`, `r237`, `r238`) and `.bdgl` event handlers/outcome cards. |
| **Hyperjump Map Overlays** | `r234` Patterns 1–6 | Default board uses Pattern 1; `overlays/pattern_2.patch.json` .. `pattern_6.patch.json` swap `/board/edges` hyperjump links cleanly via RFC 6902! |

---

## 4. Generic UI & Autoplay Integration

- **`ui/layout.json` Contract**: Each pack declares `hud.tracks` (evaluated against snapshot globals/entities via `expr` without hardcoded stat names), `board.renderer` (`"hex_flat_odd_q"`, `"graph_p2p"`, `"track_linear"`), terrain/node colors, `board.levels` for multi-tier navigation (`Sector | System | Surface` in *Star Smuggler*), and `autoplay` policy hints (`goal_tags`, `avoid_tags`, `preferred_choices`, `flee_hp_threshold`, etc.).
- **No Game-Specific Code in `src/boardengine/`**: Neither `RuleVM` nor `src/boardengine/ui/` nor `src/boardengine/autoplay.py` checks `game_id` or hardcodes game entity IDs.
