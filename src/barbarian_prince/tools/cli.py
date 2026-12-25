"""Playable terminal CLI frontend for testing the headless Barbarian Prince engine."""

from __future__ import annotations

import argparse

from ..app.session import GameSession


def main() -> None:
    parser = argparse.ArgumentParser(description="Play Barbarian Prince (headless CLI)")
    parser.add_argument("--seed", type=int, default=1981, help="RNG seed")
    args = parser.parse_args()

    session = GameSession()
    state = session.new_game(seed=args.seed)
    print("=== BARBARIAN PRINCE (CLI) ===")
    print("Copyright Reaper Miniatures — Dwarfstar Distribution Agreement (docs/DWARFSTAR_AGREEMENT.txt)\n")

    while state.outcome is None:
        prompt = state.pending_prompt
        if prompt is None:
            break
        p = state.prince
        print(f"\n[Day {state.day} | Wk {state.week} D{state.day_of_week} | Hex {state.current_hex} | "
              f"Gold {state.gold:g}/500 | Food {state.food} | END {p.current_endurance}/{p.effective_endurance} | W&W {state.effective_wit()}]")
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


if __name__ == "__main__":
    main()
