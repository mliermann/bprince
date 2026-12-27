"""Playable terminal CLI and headless autoplay benchmark tool for Barbarian Prince."""

from __future__ import annotations

import argparse
import time

from ..app.autoplay import (
    STRATEGY_DEADLINE,
    STRATEGY_EXPLORE_RECRUIT,
    STRATEGY_OPTIMIZED,
    STRATEGY_RANDOM,
    choose_next_command,
    run_benchmark,
)
from ..app.save_manager import BotStats
from ..app.session import GameSession


def _print_bot_stats(stats: BotStats) -> None:
    print(f"\n=== AUTOPLAY BOT STATS ({stats.strategy_version}) ===")
    print(
        f"Games: {stats.games_played} | Wins: {stats.wins} ({stats.win_rate:.1f}%) | Losses: {stats.losses}\n"
        f"Avg Days: {stats.avg_days:.1f} | Fastest Win: {stats.best_days_win if stats.best_days_win is not None else '-'}d | "
        f"Avg Gold: {stats.avg_gold:.1f} gp | Best Gold: {stats.best_gold:.0f} gp"
    )
    if stats.victories_by_reason:
        print("Victories:")
        for reason, count in sorted(stats.victories_by_reason.items(), key=lambda kv: -kv[1])[:8]:
            print(f"  {count:3d}x  {reason}")
    if stats.defeats_by_reason:
        print("Defeats:")
        for reason, count in sorted(stats.defeats_by_reason.items(), key=lambda kv: -kv[1])[:8]:
            print(f"  {count:3d}x  {reason}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Play Barbarian Prince (headless CLI & Autoplay)")
    parser.add_argument("--seed", type=int, default=1981, help="RNG seed")
    parser.add_argument("--autoplay", action="store_true", help="Watch a single automated campaign")
    parser.add_argument(
        "--benchmark",
        "--games",
        dest="benchmark",
        type=int,
        default=0,
        help="Run N headless autoplay campaigns and record stats",
    )
    parser.add_argument(
        "--strategy",
        choices=(STRATEGY_OPTIMIZED, STRATEGY_DEADLINE, STRATEGY_EXPLORE_RECRUIT, STRATEGY_RANDOM),
        default=STRATEGY_OPTIMIZED,
        help="Autoplay decision strategy",
    )
    parser.add_argument("--delay", type=float, default=0.0, help="Delay (seconds) between autoplay steps")
    parser.add_argument("--reset-bot-stats", action="store_true", help="Clear stored bot stats before running")
    args = parser.parse_args(argv)

    session = GameSession()
    if args.reset_bot_stats:
        session.bot_stats = BotStats(strategy_version=args.strategy)
        session.saves.save_bot_stats(session.bot_stats)

    if args.benchmark > 0:
        stats = run_benchmark(
            num_games=args.benchmark,
            start_seed=args.seed,
            strategy=args.strategy,
            stats=session.bot_stats,
        )
        session.saves.save_bot_stats(stats)
        _print_bot_stats(stats)
        print(f"Saved bot stats to: {session.saves.save_dir / 'bot_stats.json'}")
        return

    state = session.new_game(seed=args.seed, autoplay=args.autoplay, strategy=args.strategy)
    print("=== BARBARIAN PRINCE (CLI) ===")
    print("Copyright Reaper Miniatures — Dwarfstar Distribution Agreement (docs/DWARFSTAR_AGREEMENT.txt)\n")

    if args.autoplay:
        steps = 0
        while state.outcome is None and steps < 800:
            cmd = choose_next_command(state, session.engine.data, strategy=args.strategy)
            if cmd is None:
                break
            res = session.submit(cmd)
            steps += 1
            for entry in res.new_logs:
                if entry.category != "dice":
                    ref = f"[{entry.ref_id}] " if entry.ref_id else ""
                    print(f"  D{entry.day:02d} {ref}{entry.message}")
            if args.delay > 0:
                time.sleep(args.delay)
            state = res.state
        print(f"\n=== {(state.outcome or 'ENDED').upper()} (Day {state.day}, {state.gold:g} gp, Hex {state.current_hex}) ===")
        print(state.outcome_reason or "")
        _print_bot_stats(session.bot_stats)
        return

    while state.outcome is None:
        prompt = state.pending_prompt
        if prompt is None:
            break
        p = state.prince
        print(
            f"\n[Day {state.day} | Wk {state.week} D{state.day_of_week} | Hex {state.current_hex} | "
            f"Gold {state.gold:g}/500 | Food {state.food} | END {p.current_endurance}/{p.effective_endurance} | W&W {state.effective_wit()}]"
        )
        print(f"== {prompt.title} ==")
        print(prompt.text)
        for idx, opt in enumerate(prompt.options, start=1):
            flag = "" if opt.enabled else " (disabled)"
            print(f"  {idx}. {opt.label}{flag}")
        if session.can_undo():
            print("  u. Undo last move")
        print("  q. Save & Quit")

        raw = input("> ").strip().lower()
        if raw == "q":
            path = session.save_manual(1)
            print(f"Saved to {path}")
            return
        if raw == "u" and session.undo():
            state = session.state  # type: ignore[assignment]
            continue
        if not raw.isdigit():
            continue
        idx = int(raw) - 1
        if not (0 <= idx < len(prompt.options)) or not prompt.options[idx].enabled:
            continue
        opt_id = prompt.options[idx].id
        if prompt.kind == "action":
            session.submit({"type": "action", "action_id": opt_id})
        elif prompt.kind == "hex_select":
            if opt_id == "stop":
                session.submit({"type": "stop_travel"})
            else:
                session.submit({"type": "move_hex", "hex_id": opt_id})
        elif prompt.kind == "choice":
            session.submit({"type": "event_choice", "choice_id": opt_id})
        elif prompt.kind == "combat":
            session.submit({"type": "combat", "choice_id": opt_id})
        elif prompt.kind == "upkeep":
            session.submit({"type": "upkeep", "choice_id": opt_id})
        state = session.state  # type: ignore[assignment]

    print(f"\n=== {state.outcome.upper() if state.outcome else 'ENDED'} ===")
    print(state.outcome_reason or "")


def main_autoplay(argv: list[str] | None = None) -> None:
    """Direct entrypoint for `uv run bp-autoplay` (defaults to `--autoplay` watch mode)."""
    import sys

    raw = list(sys.argv[1:] if argv is None else argv)
    if "--benchmark" not in raw and "--games" not in raw and "--autoplay" not in raw:
        raw = ["--autoplay", *raw]
    main(raw)


def main_benchmark(argv: list[str] | None = None) -> None:
    """Direct entrypoint for `uv run bp-benchmark` (defaults to `--benchmark 25`)."""
    import sys

    raw = list(sys.argv[1:] if argv is None else argv)
    if "--benchmark" not in raw and "--games" not in raw:
        raw = ["--benchmark", "25", *raw]
    main(raw)


if __name__ == "__main__":
    main()

