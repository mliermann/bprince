# Testing and Quality

## Test infrastructure

Tests are written with `unittest` and organized by behavior:

- `test_combat.py`, `test_economy_and_loads.py`, `test_hexgrid.py`, `test_upkeep_and_victory.py`
- `test_star_smuggler.py`
- `test_save_and_fuzz.py`, `test_autoplay.py`, `test_audio_and_events.py`
- `test_boardengine.py`, `test_boardengine_packs.py`, `test_autoplay_and_ui_adapters.py`

`pyproject.toml` configures `tests/` and `src` import paths and also lists pytest as an optional `dev` dependency. Some tests directly use fixed-roll `DiceRoller` subclasses; other tests use deterministic seeds and scripted random selection. Temporary directories isolate save/load tests. No coverage tool/configuration was found, so line/branch coverage is **Not established from repository evidence.**

## Measured test execution

The documented standard-library suite was run with bytecode generation disabled:

```text
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
Ran 95 tests in 5.834s
FAILED (failures=4)
```

**91 tests passed; 4 failed.**

1. `test_sound_manager_degrades_gracefully_without_audio_backend`: the test assumes the environment lacks an audio backend, but `SoundManager.play("ui_click")` returned `True`. This is environment-sensitive; it does not by itself establish an engine defect.
2. `test_discover_packs`: expected `barbarian_prince` but only `ashen_road` was discovered.
3. `test_barbarian_prince_pack`: failed because `packs/barbarian_prince/manifest.json` is absent.
4. `test_star_smuggler_pack`: failed because `packs/star_smuggler/manifest.json` is absent.

The last three corroborate the conflict between `packs/README.md` and the checked-out pack directories. They are particularly relevant to a future BoardEngine-based Mystic Wood workflow: validate and exercise the pack boundary before relying on claims that existing game packs are operational.

The dedicated game suites include a 200-seed BP run checking no crash/stuck prompt and a 150-seed SS campaign benchmark/fuzz test. The BoardEngine tests cover BDGL compilation, safe expression evaluation, pack validation, zip path traversal, overlays, deterministic prompt behavior, hidden-zone projection, recursion/gas limits, and mid-prompt save/load/undo. These are useful focused behavior checks; they do not constitute measured code coverage.

No `.github/workflows/` directory was present. Automated CI execution is **Not established from repository evidence.** The initial pytest invocation could not run because pytest was absent from the local `.venv`; the documented unittest suite was run instead. No dependencies were installed.

## Rule verification and quality gaps

- BP has targeted tests for key rules, exact combat table limits, item effects, victory timing, post-meal event progression, geometry and long deterministic fuzz.
- SS has tests for data counts, graph reachability, movement modes, hyperjump cost/risk, loans, trade, combat, stasis, persistence and autoplay.
- BoardEngine has focused VM/compiler/security-boundary tests and a sample-pack golden/fuzz path.
- No test suite systematically proves complete rules/event parity with the published game rules.
- No test establishes save migration across schema/code releases.
- Mystic Wood-specific mechanics have no implementation or tests.
- The missing pack manifests mean the current pack discovery/validation tests do not pass as checked out.

## Technical risks

| Severity | Risk and evidence | Mystic Wood impact | Mitigation |
|---|---|---|---|
| **High** | SS's event catalog dispatcher falls back to a generic roll-based windfall/hazard for many catalog entries; it is not event-specific behavior. | A port that copies the fallback would lose rules fidelity across a large encounter surface. | Give every in-scope event an explicit rule outcome and test each category/path deterministically. |
| **High** | `WorldState.active_seat` is initialized and read, but the VM has no assignment/turn-advance mechanism for it. | Multiplayer cannot be assumed just because seat fields and viewer filtering exist. | Add and test a turn/seat transition API or opcode before building multiplayer logic. |
| **High** | Pack tests expect BP and SS cartridges, but both manifests are missing and discovery test fails. | Pack-loader reuse and validation gates are not currently proven outside `ashen_road`. | Make a small valid Mystic Wood proof pack and keep validation/golden tests passing. |
| **Medium** | BP and SS each duplicate session/state/save/UI and rule concepts with divergent APIs. | A third dedicated engine would extend parallelism and increase maintenance burden. | Use BoardEngine for the new game only, with a short extension list; do not refactor the old games. |
| **Medium** | Save format compatibility is incomplete: BP stores a schema version without migration; SS has no state schema version and broad load fallbacks; BoardEngine has pack hash checks but no state migration. | A new game with persistent multi-turn quests and encounters may strand saves on upgrades. | Version state/pack schemas and add explicit migration and resume fixtures before release. |
| **Medium** | No CI workflow was found; four tests fail locally (one environment-sensitive, three pack/discovery failures). | Regressions in the new pack/runtime may not be caught automatically. | Establish a non-GPU deterministic CI suite and restore pack test consistency. |

The first three are implementation/proof gaps, not speculative claims about future architecture. The local audio failure is reported as a test-environment mismatch, not attributed to game logic.

## Evidence

- [pyproject test configuration](../../pyproject.toml), [test suite](../../tests/)
- [pack tests](../../tests/test_boardengine_packs.py#L11), [save/fuzz tests](../../tests/test_save_and_fuzz.py#L107)
- [SS event fallback](../../src/star_smuggler/engine/events.py#L245)
- [VM assignment dispatcher](../../src/boardengine/vm.py#L108)
