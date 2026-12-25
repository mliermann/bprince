"""Comprehensive tests for the generic boardengine, .bdgl compiler, pack loader, overlays, and VM."""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path

from boardengine import (
    GenericEngine,
    GenericSession,
    compile_bdgl,
    load_pack,
    validate_pack,
)
from boardengine.expr import EvalContext, eval_expr, parse_expr
from boardengine.state import Entity, WorldState, Zone
from boardengine.topology import NullTopology
from boardengine.types import (
    BDGLSyntaxError,
    GasLimitExceeded,
    HookDepthExceeded,
    ManifestError,
    RulesetMismatchError,
    ValidationError,
)


ASHEN_ROAD = Path(__file__).resolve().parents[1] / "packs" / "ashen_road"


class TestBDGLAndExpressions(unittest.TestCase):
    def test_expression_decimal_precision_and_zero_eval(self) -> None:
        state = WorldState(game_id="t", pack_version="1", ruleset_hash="h")
        ctx = EvalContext(state=state, topology=NullTopology(), tables={}, locales={}, locals={})
        # Exact Decimal arithmetic (no float drift for 0.5 increments)
        ast = parse_expr("decimal('0.5') + decimal('0.5') + decimal('0.5')")
        res = eval_expr(ast, ctx)
        self.assertIsInstance(res, Decimal)
        self.assertEqual(res, Decimal("1.5"))

        # Unknown builtins (like __import__ / eval) are strictly rejected
        with self.assertRaises(ValidationError):
            eval_expr(parse_expr("__import__('os')"), ctx)
        with self.assertRaises(ValidationError):
            eval_expr(parse_expr("eval('1+1')"), ctx)

    def test_bdgl_compiles_cleanly_and_reports_line_numbers_on_error(self) -> None:
        src = """
proc greet(who):
    let x = 1 + 2
    if x >= 3:
        log info "msg.hello" {"who": who}
    else:
        return 0
"""
        ir = compile_bdgl(src, source="sample.bdgl")
        self.assertIn("greet", ir["procs"])
        self.assertEqual(ir["procs"]["greet"]["params"], ["who"])
        self.assertEqual(len(ir["procs"]["greet"]["do"]), 2)

        bad_src = "proc broken():\n    not_a_real_stmt foo\n"
        with self.assertRaises(BDGLSyntaxError) as cm:
            compile_bdgl(bad_src, source="bad.bdgl")
        self.assertEqual(cm.exception.line, 2)
        self.assertIn("bad.bdgl:2", str(cm.exception))

    def test_bdgl_nested_call_return_and_recursion(self) -> None:
        src = """
phase start:
    call factorial(n=5) into ans
    set globals.answer = ans
    end_game victory reason "done"

proc factorial(n):
    if n <= 1:
        return 1
    call factorial(n=n - 1) into sub
    return n * sub
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "rules").mkdir()
            (p / "rules" / "fact.bdgl").write_text(src, encoding="utf-8")
            (p / "locales").mkdir()
            (p / "locales" / "en.json").write_text(json.dumps({"done": "Done"}), encoding="utf-8")
            (p / "manifest.json").write_text(
                json.dumps(
                    {
                        "id": "fact",
                        "title": "Fact",
                        "version": "1.0.0",
                        "engine_version": ">=0.1.0",
                        "entry_phase": "start",
                        "files": {"rules": ["rules/fact.bdgl"], "locales": ["locales/en.json"]},
                    }
                ),
                encoding="utf-8",
            )
            eng = GenericEngine.from_pack(p)
            res = eng.new_game(seed=1)
            self.assertTrue(res.finished)
            self.assertEqual(res.state.globals["answer"], 120)


class TestManifestAndPackaging(unittest.TestCase):
    def test_ashen_road_directory_pack_validates(self) -> None:
        rep = validate_pack(ASHEN_ROAD)
        self.assertTrue(rep.ok, msg=f"Errors: {rep.errors}")
        self.assertGreaterEqual(rep.checked_files, 7)
        self.assertEqual(rep.warnings, [])

    def test_zip_bgpack_loads_identically_to_directory(self) -> None:
        dir_pack = load_pack(ASHEN_ROAD)
        with tempfile.TemporaryDirectory() as tmp:
            zpath = Path(tmp) / "ashen_road.bgpack"
            with zipfile.ZipFile(zpath, "w") as zf:
                for f in ASHEN_ROAD.rglob("*"):
                    if f.is_file():
                        zf.write(f, f.relative_to(ASHEN_ROAD).as_posix())
            zip_pack = load_pack(zpath)
            self.assertEqual(dir_pack.ruleset_hash, zip_pack.ruleset_hash)
            self.assertEqual(dir_pack.license_text, zip_pack.license_text)

    def test_zip_path_traversal_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zpath = Path(tmp) / "evil.bgpack"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../escape.txt", "boom")
                zf.writestr("manifest.json", "{}")
            rep = validate_pack(zpath)
            self.assertFalse(rep.ok)
            self.assertTrue(any("traversal" in e.lower() for e in rep.errors))

    def test_preflight_catches_missing_manifest_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "manifest.json").write_text(
                json.dumps(
                    {
                        "id": "missing",
                        "title": "Missing",
                        "version": "1.0.0",
                        "engine_version": ">=0.1.0",
                        "entry_phase": "start",
                        "files": {"rules": ["rules/does_not_exist.bdgl"]},
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ManifestError):
                load_pack(p)

    def test_overlay_patches_table_and_changes_ruleset_hash(self) -> None:
        base = load_pack(ASHEN_ROAD)
        winter = load_pack(ASHEN_ROAD, overlays=["harsh_winter"])
        self.assertNotEqual(base.ruleset_hash, winter.ruleset_hash)
        self.assertEqual(base.globals_init["max_days"], 10)
        self.assertEqual(winter.globals_init["max_days"], 8)
        self.assertEqual(base.tables["ambush_damage"]["entries"]["fight"]["1..3"], 3)
        self.assertEqual(winter.tables["ambush_damage"]["entries"]["fight"]["1..3"], 4)


class TestVMRuntimeSafetyAndVisibility(unittest.TestCase):
    def test_zone_visibility_filters_hidden_and_other_owner_entities(self) -> None:
        eng = GenericEngine.from_pack(ASHEN_ROAD)
        res = eng.new_game(seed=1, seats=["p1", "p2"])
        st = res.state
        secret = Entity(id="secret_card", archetype="ward_amulet", zone_id="relic_deck")
        p2_item = Entity(id="p2_item", archetype="ward_amulet", zone_id="inventory_p2", owner_seat="p2")
        st.entities[secret.id] = secret
        st.entities[p2_item.id] = p2_item
        st.zones["relic_deck"].entity_ids.append(secret.id)
        st.zones["inventory_p2"].entity_ids.append(p2_item.id)

        snap_p1 = eng.apply(st, {"type": "choice", "choice_id": "travel"}, viewer_seat="p1").snapshot
        self.assertNotIn("secret_card", snap_p1.visible_entities)
        self.assertNotIn("p2_item", snap_p1.visible_entities)
        self.assertEqual(snap_p1.visible_zones["relic_deck"]["count"], 1)
        self.assertEqual(snap_p1.visible_zones["relic_deck"]["entity_ids"], [])

    def test_gas_limit_prevents_runaway_vm_loop(self) -> None:
        src = """
phase start:
    while true max 5000:
        add globals.x += 1
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "rules").mkdir()
            (p / "rules" / "spin.bdgl").write_text(src, encoding="utf-8")
            (p / "manifest.json").write_text(
                json.dumps(
                    {
                        "id": "spin",
                        "title": "Spin",
                        "version": "1.0.0",
                        "engine_version": ">=0.1.0",
                        "entry_phase": "start",
                        "files": {"rules": ["rules/spin.bdgl"]},
                    }
                ),
                encoding="utf-8",
            )
            eng = GenericEngine.from_pack(p, gas_budget=200)
            with self.assertRaises(GasLimitExceeded):
                eng.new_game(seed=1)

    def test_hook_depth_guard_stops_infinite_recursion(self) -> None:
        src = """
phase start:
    fire "ping" with {"n": 0}

hook ping:
    fire "ping" with {"n": event.n + 1}
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "rules").mkdir()
            (p / "rules" / "hookloop.bdgl").write_text(src, encoding="utf-8")
            (p / "manifest.json").write_text(
                json.dumps(
                    {
                        "id": "hookloop",
                        "title": "HookLoop",
                        "version": "1.0.0",
                        "engine_version": ">=0.1.0",
                        "entry_phase": "start",
                        "files": {"rules": ["rules/hookloop.bdgl"]},
                    }
                ),
                encoding="utf-8",
            )
            eng = GenericEngine.from_pack(p)
            with self.assertRaises(HookDepthExceeded):
                eng.new_game(seed=1)

    def test_mid_prompt_save_load_undo_and_hash_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eng = GenericEngine.from_pack(ASHEN_ROAD)
            sess = GenericSession(eng, Path(tmp))
            res0 = sess.new_game(seed=5)
            self.assertEqual(res0.prompt.kind, "choice")  # type: ignore[union-attr]

            res1 = sess.apply({"type": "choice", "choice_id": "travel"})
            self.assertEqual(res1.prompt.kind, "node_select")  # type: ignore[union-attr]
            sess.save_slot("mid_move")

            # Undo rewinds cleanly to action prompt
            self.assertTrue(sess.undo())
            self.assertEqual(sess.state.pending_prompt.kind, "choice")  # type: ignore[union-attr]

            # Reloading mid-move save resumes right at node_select
            sess.load_slot("mid_move", strict_hash=True)
            self.assertEqual(sess.state.pending_prompt.kind, "node_select")  # type: ignore[union-attr]

            # Loading against an overlay-modified pack detects ruleset_hash mismatch
            winter_eng = GenericEngine.from_pack(ASHEN_ROAD, overlays=["harsh_winter"])
            winter_sess = GenericSession(winter_eng, Path(tmp))
            with self.assertRaises(RulesetMismatchError):
                winter_sess.load_slot("mid_move", strict_hash=True)

            winter_sess.load_slot("mid_move", strict_hash=False)
            self.assertEqual(len(winter_sess.warnings), 1)


if __name__ == "__main__":
    unittest.main()
