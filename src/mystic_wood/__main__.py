"""Command-line entry point for Mystic Wood."""

from __future__ import annotations

import argparse
import json

from .bots import PolicyProfile
from .bots.runner import run_batch, run_game


def main() -> None:
    parser = argparse.ArgumentParser(description="Play or simulate the Mystic Wood prototype.")
    parser.add_argument("--headless", action="store_true", help="run bot games without opening Arcade")
    parser.add_argument("--seed", type=int, default=0, help="seed for a single game")
    parser.add_argument("--games", type=int, default=1, help="number of seeded games in headless mode")
    parser.add_argument("--players", type=int, default=2, choices=(2, 3, 4))
    parser.add_argument(
        "--profile",
        choices=tuple(profile.value for profile in PolicyProfile),
        default=PolicyProfile.QUEST.value,
    )
    parser.add_argument("--max-turns", type=int, default=250, help="turn cap per game")
    parser.add_argument("--human-seats", type=int, default=1, help="human seats in Arcade setup")
    args = parser.parse_args()

    if args.headless:
        if args.games == 1:
            result = run_game(
                seed=args.seed,
                players=args.players,
                profile=args.profile,
                max_turns=args.max_turns,
            )
            print(json.dumps(result.summary(), indent=2))
        else:
            results = run_batch(
                games=args.games,
                first_seed=args.seed,
                players=args.players,
                profile=args.profile,
                max_turns=args.max_turns,
            )
            print(json.dumps([result.summary() for result in results], indent=2))
        return

    from .ui import run_arcade

    if not 0 <= args.human_seats <= args.players:
        parser.error("--human-seats must be between zero and --players.")
    run_arcade(
        seed=args.seed,
        players=args.players,
        human_seats=args.human_seats,
        profile=args.profile,
    )


if __name__ == "__main__":
    main()
