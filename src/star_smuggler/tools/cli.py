"""Headless CLI and autoplay benchmark runner for Star Smuggler (ss-cli)."""

from __future__ import annotations

import argparse
import sys

from ..app.autoplay import STRATEGY_OPTIMIZED, STRATEGY_RANDOM, STRATEGY_V1, run_benchmark
from ..app.save_manager import SaveManager
from ..engine.config import DifficultyConfig
from ..engine.engine import GameEngine


def _cmd_play(args: argparse.Namespace) -> int:
    cfg = DifficultyConfig(connection_pattern=args.pattern, novice_mode=args.novice)
    eng = GameEngine()
    res = eng.new_game(seed=args.seed, config=cfg)
    state, prompt = res.state, res.prompt
    print("=== STAR SMUGGLER (CLI) ===")
    while state.outcome is None:
        print(f"\n[WK {state.week} D{state.day_of_week} · {state.hours_left}h] "
              f"Cash: {state.money_on_hand:,} S | Bank: {state.total_bank:,} S | Loan: {state.loan_principal:,} S | "
              f"END {state.duke.current_endurance}/{state.duke.max_endurance} | HC {state.ship.hypercharges}/6")
        print(f"--- {prompt.title} ---")
        print(prompt.body)
        enabled = [o for o in prompt.options if o.enabled]
        for idx, opt in enumerate(enabled, start=1):
            det = f" — {opt.detail}" if opt.detail else ""
            print(f"  {idx}. {opt.label}{det}")
        print("  q. Quit")
        try:
            raw = input("> ").strip().lower()
        except EOFError:
            break
        if raw in ("q", "quit", "exit"):
            break
        if not raw.isdigit() or not (1 <= int(raw) <= len(enabled)):
            print("Enter a valid option number.")
            continue
        res = eng.apply(state, enabled[int(raw) - 1].id)
        state, prompt = res.state, res.prompt
        for e in res.new_logs[-4:]:
            print(f"  * {e.message}")
    if state.outcome is not None:
        print("\n" + state.outcome_reason)
    return 0


def _cmd_autoplay(args: argparse.Namespace) -> int:
    cfg = DifficultyConfig(connection_pattern=args.pattern, novice_mode=args.novice)
    if args.watch:
        import random
        import time

        from ..app.autoplay import choose_bot_action

        eng = GameEngine()
        res = eng.new_game(seed=args.seed, config=cfg)
        state, prompt = res.state, res.prompt
        rng = random.Random(args.seed * 997)
        steps = 0
        print(f"=== STAR SMUGGLER HEADLESS AUTOPLAY WATCH ({args.strategy}, seed={args.seed}, novice={args.novice}) ===")
        while state.outcome is None and state.day <= args.max_days and steps < 2400:
            act = choose_bot_action(state, prompt, eng.data, strategy=args.strategy, rng=rng)
            res = eng.apply(state, act)
            state, prompt = res.state, res.prompt
            steps += 1
            for entry in res.new_logs:
                if entry.category != "dice":
                    ref = f"[{entry.ref_id}] " if entry.ref_id else ""
                    print(f"  D{entry.day:02d} {ref}{entry.message}")
            if args.delay > 0:
                time.sleep(args.delay)
        print(
            f"\n=== {(state.outcome or 'TIMEOUT').upper()} (Day {state.day}, "
            f"Wealth {state.total_wealth:,} S, Loan {state.loan_principal:,} S, Jumps {state.total_jumps}) ==="
        )
        if state.outcome_reason:
            print(state.outcome_reason)
        return 0

    stats = run_benchmark(
        games=args.games,
        strategy=args.strategy,
        base_seed=args.seed,
        max_days=args.max_days,
        config=cfg,
    )
    print(f"Strategy: {stats.strategy}")
    print(
        f"Games: {stats.games} | Wins: {stats.victories} ({stats.win_rate * 100:.1f}%) | "
        f"Defeats: {stats.defeats} | Timeouts: {stats.timeouts}"
    )
    print(
        f"Avg Days: {stats.avg_days:.1f} | Best Wealth: {stats.best_wealth:,} S | "
        f"Min Loan Left: {stats.min_loan_left:,} S"
    )
    if stats.failure_reasons:
        print("Top Failure Reasons:")
        for reason, cnt in sorted(stats.failure_reasons.items(), key=lambda kv: -kv[1])[:5]:
            print(f"  - {reason}: {cnt}")
    if args.save_stats:
        sm = SaveManager()
        all_stats = sm.load_bot_stats()
        all_stats.setdefault("strategies", {})[stats.strategy] = stats.to_dict()
        sm.save_bot_stats(all_stats)
        print(f"Saved bot stats to {sm.bot_stats_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ss-cli", description="Star Smuggler headless CLI & autoplay tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_play = sub.add_parser("play", help="Play Star Smuggler interactively in the terminal")
    p_play.add_argument("--seed", type=int, default=1982)
    p_play.add_argument("--pattern", default="1", choices=("1", "2", "3", "4", "5", "6", "random"))
    p_play.add_argument("--novice", action="store_true")
    p_play.set_defaults(func=_cmd_play)

    p_auto = sub.add_parser("autoplay", help="Run headless autoplay benchmark or watch mode")
    p_auto.add_argument("--games", type=int, default=25)
    p_auto.add_argument("--seed", type=int, default=1000)
    p_auto.add_argument("--max-days", type=int, default=80)
    p_auto.add_argument("--pattern", default="1", choices=("1", "2", "3", "4", "5", "6", "random"))
    p_auto.add_argument("--novice", action="store_true")
    p_auto.add_argument("--strategy", default=STRATEGY_OPTIMIZED, choices=(STRATEGY_OPTIMIZED, STRATEGY_V1, STRATEGY_RANDOM))
    p_auto.add_argument("--save-stats", action="store_true")
    p_auto.add_argument("--watch", action="store_true", help="Watch a single automated campaign log step-by-step")
    p_auto.add_argument("--delay", type=float, default=0.0, help="Delay (seconds) between watched autoplay steps")
    p_auto.set_defaults(func=_cmd_autoplay)

    args = parser.parse_args(argv)
    return int(args.func(args))


def main_autoplay(argv: list[str] | None = None) -> int:
    """Direct entrypoint for `uv run ss-autoplay`."""
    raw = list(sys.argv[1:] if argv is None else argv)
    return main(["autoplay", *raw])


def main_autoplay_novice(argv: list[str] | None = None) -> int:
    """Direct entrypoint for `uv run ss-autoplay-novice`."""
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--novice" not in raw:
        raw = ["--novice", *raw]
    return main(["autoplay", *raw])


if __name__ == "__main__":
    sys.exit(main())

