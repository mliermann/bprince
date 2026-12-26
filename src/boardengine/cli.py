"""CLI tooling for boardengine: validate, compile-bdgl, test-pack, and interactive play."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from .autoplay import STRATEGY_HEURISTIC, STRATEGY_RANDOM, run_benchmark
from .bdgl import compile_bdgl
from .engine import GenericEngine
from .pack import load_pack, validate_pack


def _run_golden_and_fuzz(pack_path: str, fuzz_count: int) -> int:
    pack = load_pack(pack_path)
    engine = GenericEngine(pack)
    failures = 0

    for sc in pack.golden_scenarios:
        name = sc.get("name", "<unnamed>")
        seed = int(sc.get("seed", 1))
        overlays = sc.get("overlays")
        sc_eng = GenericEngine.from_pack(pack_path, overlays=overlays) if overlays is not None else engine
        res = sc_eng.new_game(seed=seed)
        for cmd in sc.get("commands", []):
            if res.finished:
                break
            res = sc_eng.apply(res.state, cmd)
        exp_outcome = sc.get("expect_outcome")
        if exp_outcome is not None:
            actual = res.state.outcome.status if res.state.outcome else None
            if actual != exp_outcome:
                print(f"FAIL golden '{name}': expected outcome {exp_outcome!r}, got {actual!r}")
                failures += 1
                continue
        for gkey, gval in sc.get("expect_globals", {}).items():
            if res.state.globals.get(gkey) != gval:
                print(f"FAIL golden '{name}': globals[{gkey!r}] expected {gval!r}, got {res.state.globals.get(gkey)!r}")
                failures += 1
                break
        else:
            print(f"PASS golden '{name}' (turn={res.state.turn}, outcome={res.state.outcome.status if res.state.outcome else 'ongoing'})")

    if fuzz_count > 0:
        wins = losses = draws = 0
        for s in range(1, fuzz_count + 1):
            rng = random.Random(s * 997)
            res = engine.new_game(seed=s)
            steps = 0
            while not res.finished and res.prompt is not None and steps < 200:
                p = res.prompt
                if p.kind == "choice":
                    opts = [o.id for o in p.options if o.enabled]
                    if not opts:
                        break
                    cmd = {"type": "choice", "choice_id": rng.choice(opts)}
                elif p.kind == "node_select":
                    if not p.allowed_nodes:
                        break
                    cmd = {"type": "node_select", "node_id": rng.choice(p.allowed_nodes)}
                elif p.kind == "entity_select":
                    if not p.candidates:
                        break
                    cmd = {"type": "entity_select", "entity_id": rng.choice(p.candidates)}
                elif p.kind == "amount":
                    cmd = {"type": "amount", "amount": rng.randint(p.min_amount, p.max_amount)}
                else:
                    break
                res = engine.apply(res.state, cmd)
                steps += 1
            if res.state.outcome:
                if res.state.outcome.status == "victory":
                    wins += 1
                elif res.state.outcome.status == "defeat":
                    losses += 1
                else:
                    draws += 1
        print(f"FUZZ {fuzz_count} seeds completed: {wins}W / {losses}L / {draws}D")

    return 1 if failures else 0


def _play_cli(pack_path: str, seed: int, overlays: list[str] | None) -> int:
    engine = GenericEngine.from_pack(pack_path, overlays=overlays)
    if engine.pack.manifest.get("license", {}).get("display_required") and engine.pack.license_text:
        print("=== LICENSE NOTICE ===")
        print(engine.pack.license_text.strip()[:400])
        print("======================\n")
    res = engine.new_game(seed=seed)
    while not res.finished and res.prompt is not None:
        for ev in res.new_logs:
            print(f"  [{ev.category}] {ev.message}")
        p = res.prompt
        print(f"\n== {p.title} ==")
        if p.text:
            print(p.text)
        if p.kind in ("choice", "node_select", "entity_select"):
            for i, o in enumerate(p.options, start=1):
                mark = "" if o.enabled else " (disabled)"
                print(f"  {i}. {o.label}{mark}")
            raw = input("> ").strip()
            try:
                idx = int(raw) - 1
                chosen = p.options[idx].id
            except (ValueError, IndexError):
                chosen = raw
            if p.kind == "choice":
                res = engine.apply(res.state, {"type": "choice", "choice_id": chosen})
            elif p.kind == "node_select":
                res = engine.apply(res.state, {"type": "node_select", "node_id": chosen})
            else:
                res = engine.apply(res.state, {"type": "entity_select", "entity_id": chosen})
        elif p.kind == "amount":
            val = int(input(f"Amount [{p.min_amount}..{p.max_amount}]: ").strip())
            res = engine.apply(res.state, {"type": "amount", "amount": val})
        else:
            break
    for ev in res.new_logs:
        print(f"  [{ev.category}] {ev.message}")
    if res.state.outcome:
        print(f"\nRESULT: {res.state.outcome.status.upper()} — {res.state.outcome.reason}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="boardengine", description="Generic data- & .bdgl-driven board game engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Pre-flight manifest check and static validation of a game pack")
    p_val.add_argument("path")

    p_cmp = sub.add_parser("compile-bdgl", help="Compile a .bdgl source file into canonical JSON IR")
    p_cmp.add_argument("input")
    p_cmp.add_argument("output", nargs="?")

    p_tst = sub.add_parser("test-pack", help="Run golden scenarios and optional seeded fuzzing")
    p_tst.add_argument("path")
    p_tst.add_argument("--fuzz", type=int, default=0)

    p_ply = sub.add_parser("play", help="Interactively play a game pack in the terminal")
    p_ply.add_argument("path")
    p_ply.add_argument("--seed", type=int, default=1)
    p_ply.add_argument("--overlay", action="append", default=None)

    p_auto = sub.add_parser("autoplay", help="Run automated benchmark games against a game pack")
    p_auto.add_argument("path")
    p_auto.add_argument("--games", type=int, default=20)
    p_auto.add_argument("--seed", type=int, default=1)
    p_auto.add_argument("--strategy", choices=[STRATEGY_HEURISTIC, STRATEGY_RANDOM], default=STRATEGY_HEURISTIC)
    p_auto.add_argument("--overlay", action="append", default=None)
    p_auto.add_argument("--max-steps", type=int, default=600)
    p_auto.add_argument("--save-stats", action="store_true")

    p_ui = sub.add_parser("ui", help="Launch the generic Arcade 3.3 desktop UI (pack launcher or direct pack)")
    p_ui.add_argument("path", nargs="?")
    p_ui.add_argument("--seed", type=int, default=1)
    p_ui.add_argument("--overlay", action="append", default=None)
    p_ui.add_argument("--autoplay", action="store_true")

    args = parser.parse_args(argv)
    if args.cmd == "validate":
        rep = validate_pack(args.path)
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.ok else 1
    if args.cmd == "compile-bdgl":
        in_p = Path(args.input)
        ir = compile_bdgl(in_p.read_text(encoding="utf-8"), source=str(in_p))
        text = json.dumps(ir, indent=2) + "\n"
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
        else:
            print(text, end="")
        return 0
    if args.cmd == "test-pack":
        return _run_golden_and_fuzz(args.path, args.fuzz)
    if args.cmd == "play":
        return _play_cli(args.path, args.seed, args.overlay)
    if args.cmd == "autoplay":
        stats = run_benchmark(
            args.path,
            num_games=args.games,
            start_seed=args.seed,
            strategy=args.strategy,
            max_steps=args.max_steps,
            overlays=args.overlay,
            save_stats=args.save_stats,
        )
        print(json.dumps(stats.to_dict(), indent=2))
        return 0
    if args.cmd == "ui":
        from .ui.app import launch_ui

        return launch_ui(
            pack_path=args.path,
            seed=args.seed,
            overlays=args.overlay,
            autoplay=args.autoplay,
        )
    return 1


def main_autoplay(argv: list[str] | None = None) -> int:
    """Direct entrypoint for `uv run boardengine-autoplay`."""
    import sys

    raw = list(sys.argv[1:] if argv is None else argv)
    value_flags = {"--games", "--seed", "--strategy", "--overlay", "--max-steps"}
    has_pack = False
    skip_next = False
    for token in raw:
        if skip_next:
            skip_next = False
            continue
        if token in value_flags:
            skip_next = True
            continue
        if token.startswith("-"):
            continue
        has_pack = True
        break
    if not has_pack:
        raw = ["packs/ashen_road", *raw]
    return main(["autoplay", *raw])


if __name__ == "__main__":
    raise SystemExit(main())

