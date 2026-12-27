"""Unit and integration tests for Autoplay agent, BotStats persistence, and session isolation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from barbarian_prince.app.autoplay import (
    STRATEGY_DEADLINE,
    STRATEGY_EXPLORE_RECRUIT,
    STRATEGY_OPTIMIZED,
    STRATEGY_RANDOM,
    choose_next_command,
    run_benchmark,
)
from barbarian_prince.app.save_manager import BotStats, SaveManager
from barbarian_prince.app.session import GameSession
from barbarian_prince.engine.engine import GameEngine
from barbarian_prince.engine.state import (
    CombatState,
    Character,
    EnemyUnit,
    Item,
    Prompt,
    PromptOption,
)


def _make_prompt(kind: str, options: list[str], ref_id: str = "", allowed_hexes: list[str] | None = None) -> Prompt:
    return Prompt(
        kind=kind,
        title="Test Prompt",
        text="Test text",
        ref_id=ref_id,
        options=[PromptOption(id=o, label=o, enabled=True) for o in options],
        allowed_hexes=allowed_hexes or [],
    )


class TestBotStatsAndPersistence(unittest.TestCase):
    def test_bot_stats_metrics_and_recent_cap(self) -> None:
        stats = BotStats()
        self.assertEqual(stats.win_rate, 0.0)
        self.assertEqual(stats.avg_days, 0.0)
        self.assertEqual(stats.avg_gold, 0.0)

        for i in range(30):
            if i % 10 == 0:
                stats.record_run(
                    seed=i,
                    outcome="victory",
                    days=20 + i,
                    final_gold=510.0,
                    final_hex="1212",
                    reason="500+ gold",
                    strategy=STRATEGY_OPTIMIZED,
                )
            else:
                stats.record_run(
                    seed=i,
                    outcome="defeat",
                    days=35,
                    final_gold=40.0,
                    final_hex="0505",
                    reason="slain",
                    strategy=STRATEGY_OPTIMIZED,
                )

        self.assertEqual(stats.games_played, 30)
        self.assertEqual(stats.wins, 3)
        self.assertEqual(stats.losses, 27)
        self.assertAlmostEqual(stats.win_rate, 10.0, places=3)
        self.assertEqual(stats.best_days_win, 20)
        self.assertEqual(stats.best_gold, 510.0)
        self.assertEqual(len(stats.recent_runs), 25)
        self.assertEqual(stats.victories_by_reason["500+ gold"], 3)
        self.assertEqual(stats.defeats_by_reason["slain"], 27)

        restored = BotStats.from_dict(stats.to_dict())
        self.assertEqual(restored.games_played, 30)
        self.assertEqual(restored.best_days_win, 20)
        self.assertEqual(len(restored.recent_runs), 25)

    def test_save_manager_keeps_bot_stats_separate_from_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            saves = SaveManager(save_dir=Path(tmp))
            profile = saves.load_profile()
            profile.record_outcome("victory", 4)
            saves.save_profile(profile)

            bot = BotStats()
            bot.record_run(seed=7, outcome="defeat", days=15, final_gold=12.0, final_hex="0101", reason="slain")
            saves.save_bot_stats(bot)

            self.assertTrue((Path(tmp) / "profile.json").exists())
            self.assertTrue((Path(tmp) / "bot_stats.json").exists())

            loaded_profile = saves.load_profile()
            loaded_bot = saves.load_bot_stats()
            self.assertEqual(loaded_profile.wins, 1)
            self.assertEqual(loaded_profile.losses, 0)
            self.assertEqual(loaded_bot.wins, 0)
            self.assertEqual(loaded_bot.losses, 1)

    def test_autoplay_session_does_not_pollute_human_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session = GameSession(save_dir=Path(tmp))
            session.profile.wins = 2
            session.profile.losses = 3
            session.profile.next_wit = 1  # impossible via normal max(2, 1d6) roll
            session.saves.save_profile(session.profile)

            state = session.new_game(seed=42, autoplay=True, strategy=STRATEGY_OPTIMIZED)
            self.assertTrue(session.autoplay_mode)
            self.assertGreaterEqual(state.wit_and_wiles, 2)  # carryover ignored in autoplay
            steps = 0
            while state.outcome is None and steps < 800:
                cmd = choose_next_command(state, session.engine.data, strategy=STRATEGY_OPTIMIZED)
                if cmd is None:
                    break
                session.submit(cmd)
                steps += 1

            self.assertIsNotNone(state.outcome)
            reloaded_profile = session.saves.load_profile()
            reloaded_bot = session.saves.load_bot_stats()
            self.assertEqual(reloaded_profile.wins, 2)
            self.assertEqual(reloaded_profile.losses, 3)
            self.assertEqual(reloaded_profile.next_wit, 1)
            self.assertEqual(reloaded_bot.games_played, 1)


class TestAutoplayTactics(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = GameEngine()
        self.data = self.engine.data

    def test_action_prioritizes_depose_huldra(self) -> None:
        state = self.engine.new_game(seed=1)
        state.pending_prompt = _make_prompt("action", ["travel:foot", "audience", "depose_huldra"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "depose_huldra"})

    def test_royal_helm_sprints_toward_weshor_or_ogon(self) -> None:
        state = self.engine.new_game(seed=1)
        state.current_hex = "1505"
        state.prince.items.append(Item(id="e194", name="Royal Helm", load=0, uses=None))
        state.pending_prompt = _make_prompt("action", ["audience", "search_ruins", "travel:foot"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "travel:foot"})

    def test_staff_of_command_sprints_north(self) -> None:
        state = self.engine.new_game(seed=1)
        state.current_hex = "1015"
        state.prince.items.append(Item(id="staff_of_command", name="Staff of Command", load=0, uses=None))
        state.pending_prompt = _make_prompt("action", ["offering_rich", "travel:mounted", "travel:foot"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "travel:mounted"})

    def test_temple_offering_cashes_in_stacked_bonus(self) -> None:
        state = self.engine.new_game(seed=1)
        state.current_hex = "1806"  # Temple of Zhor
        state.gold = 30.0
        state.memory("1806").offering_bonus_tomorrow = 3
        state.pending_prompt = _make_prompt("action", ["travel:foot", "offering_rich", "offering"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "offering_rich"})

    def test_news_skipped_when_gold_at_cutpurse_risk(self) -> None:
        state = self.engine.new_game(seed=1)
        state.current_hex = "1004"
        state.gold = 50.0
        state.pending_prompt = _make_prompt("action", ["news", "travel:foot"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "travel:foot"})

    def test_spectre_retreats_without_magic_and_fights_with_e186(self) -> None:
        state = self.engine.new_game(seed=1)
        state.pending_prompt = _make_prompt("choice", ["fight", "retreat"], ref_id="e034")
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "event_choice", "choice_id": "retreat"})

        state.prince.items.append(Item(id="e186", name="Magic Sword", load=0, uses=None))
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "event_choice", "choice_id": "fight"})

    def test_gateway_always_chooses_leave(self) -> None:
        state = self.engine.new_game(seed=1)
        state.pending_prompt = _make_prompt("choice", ["enter", "leave"], ref_id="e046")
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "event_choice", "choice_id": "leave"})

    def test_combat_uses_nerve_gas_against_multiple_foes(self) -> None:
        state = self.engine.new_game(seed=1)
        state.combat = CombatState(
            event_id="e015",
            enemies=[
                EnemyUnit(id="e1", name="Bandit 1", combat_skill=6, max_endurance=6),
                EnemyUnit(id="e2", name="Bandit 2", combat_skill=6, max_endurance=6),
            ],
        )
        state.pending_prompt = _make_prompt("combat", ["fight_round", "nerve_gas", "escape"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "combat", "choice_id": "nerve_gas"})

    def test_farmland_upkeep_skips_hunting_when_fed(self) -> None:
        state = self.engine.new_game(seed=1)
        # Find a farmland hex
        farm_hex = next(hid for hid, info in self.data.hex_map.hexes.items() if info.terrain == "farmland")
        state.current_hex = farm_hex
        state.food = 10
        state.gold = 1.0
        state.pending_prompt = _make_prompt("upkeep", ["hunt_and_eat", "eat_stores"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "upkeep", "choice_id": "eat_stores"})

    def test_spectre_combat_escapes_without_magic(self) -> None:
        state = self.engine.new_game(seed=1)
        state.combat = CombatState(
            event_id="e034",
            enemies=[EnemyUnit(id="sp1", name="Spectre", combat_skill=8, max_endurance=8, is_spectre=True)],
        )
        state.pending_prompt = _make_prompt("combat", ["fight_round", "escape"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "combat", "choice_id": "escape"})

    def test_deadline_strategy_searches_ruins_when_behind(self) -> None:
        state = self.engine.new_game(seed=1)
        state.day = 50
        state.gold = 100.0
        state.pending_prompt = _make_prompt("action", ["travel:foot", "search_ruins"])

        cmd = choose_next_command(state, self.data, strategy=STRATEGY_DEADLINE)

        self.assertEqual(cmd, {"type": "action", "action_id": "search_ruins"})

    def test_deadline_strategy_skips_nonurgent_rest_but_keeps_urgent_rest(self) -> None:
        state = self.engine.new_game(seed=1)
        state.day = 50
        state.gold = 0.0
        state.prince.normal_wounds = 3
        state.pending_prompt = _make_prompt("action", ["rest", "travel:foot"])

        cmd = choose_next_command(state, self.data, strategy=STRATEGY_DEADLINE)

        self.assertEqual(cmd, {"type": "action", "action_id": "travel:foot"})

        state.prince.normal_wounds = 6
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_DEADLINE)
        self.assertEqual(cmd, {"type": "action", "action_id": "rest"})

    def test_deadline_strategy_is_selectable_in_benchmark_cli(self) -> None:
        import contextlib
        import io
        from unittest.mock import patch
        from barbarian_prince.tools import cli as bp_cli

        with tempfile.TemporaryDirectory() as tmp:
            orig_init = GameSession.__init__

            def patched_init(self_sess: GameSession, save_dir: Path | None = None) -> None:
                orig_init(self_sess, save_dir=Path(tmp))

            with patch.object(GameSession, "__init__", patched_init):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    bp_cli.main_benchmark(["--games", "2", "--seed", "1", "--strategy", STRATEGY_DEADLINE])

        self.assertIn("AUTOPLAY BOT STATS (heuristic_v3_deadline)", output.getvalue())
        self.assertIn("Games: 2", output.getvalue())

    def test_explore_recruit_strategy_prefers_unvisited_hex(self) -> None:
        from barbarian_prince.engine.state import LogEntry

        state = self.engine.new_game(seed=1)
        state.current_hex = "1008"
        state.day = 3
        state.moved_today = True
        state.log = [
            LogEntry(day=1, category="info", message="Adventure begins near Briga.", ref_id="e001"),
            LogEntry(day=2, category="info", message="Traveled 1008 -> 1109 (farmland).", ref_id="r204"),
        ]
        state.pending_prompt = _make_prompt("hex_select", [], allowed_hexes=["1109", "1009"])

        cmd = choose_next_command(state, self.data, strategy=STRATEGY_EXPLORE_RECRUIT)

        self.assertEqual(cmd, {"type": "move_hex", "hex_id": "1009"})

    def test_explore_recruit_strategy_recruits_a_fourth_party_member(self) -> None:
        state = self.engine.new_game(seed=1)
        state.current_hex = "1009"
        state.day = 10
        state.gold = 100.0
        state.party.extend(
            [
                Character(id="hire-test-1", name="Guard A", combat_skill=3, max_endurance=4),
                Character(id="hire-test-2", name="Guard B", combat_skill=3, max_endurance=4),
            ]
        )
        state.pending_prompt = _make_prompt("action", ["travel:foot", "hire", "audience"])

        explore_cmd = choose_next_command(state, self.data, strategy=STRATEGY_EXPLORE_RECRUIT)
        optimized_cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)

        self.assertEqual(explore_cmd, {"type": "action", "action_id": "hire"})
        self.assertEqual(optimized_cmd, {"type": "action", "action_id": "audience"})

    def test_explore_recruit_strategy_tries_for_a_free_follower_before_leaving(self) -> None:
        from barbarian_prince.engine.state import LogEntry

        state = self.engine.new_game(seed=1)
        state.pending_prompt = _make_prompt("action", ["travel:foot", "hire"])

        explore_cmd = choose_next_command(state, self.data, strategy=STRATEGY_EXPLORE_RECRUIT)
        optimized_cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)

        self.assertEqual(explore_cmd, {"type": "action", "action_id": "hire"})
        self.assertEqual(optimized_cmd, {"type": "action", "action_id": "travel:foot"})

        state.log.append(LogEntry(day=state.day, category="event", message="No follower available.", ref_id="r210"))
        capped_cmd = choose_next_command(state, self.data, strategy=STRATEGY_EXPLORE_RECRUIT)
        self.assertEqual(capped_cmd, {"type": "action", "action_id": "travel:foot"})

    def test_explore_recruit_strategy_is_selectable_in_benchmark_cli(self) -> None:
        import contextlib
        import io
        from unittest.mock import patch
        from barbarian_prince.tools import cli as bp_cli

        with tempfile.TemporaryDirectory() as tmp:
            orig_init = GameSession.__init__

            def patched_init(self_sess: GameSession, save_dir: Path | None = None) -> None:
                orig_init(self_sess, save_dir=Path(tmp))

            with patch.object(GameSession, "__init__", patched_init):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    bp_cli.main_benchmark(
                        ["--games", "2", "--seed", "1", "--strategy", STRATEGY_EXPLORE_RECRUIT]
                    )

        self.assertIn("AUTOPLAY BOT STATS (heuristic_v4_explore_recruit)", output.getvalue())
        self.assertIn("Games: 2", output.getvalue())

    def test_benchmark_runs_cleanly_for_both_strategies(self) -> None:
        opt = run_benchmark(num_games=10, start_seed=100, strategy=STRATEGY_OPTIMIZED)
        rnd = run_benchmark(num_games=5, start_seed=100, strategy=STRATEGY_RANDOM)
        self.assertEqual(opt.games_played, 10)
        self.assertEqual(opt.wins + opt.losses, 10)
        self.assertEqual(rnd.games_played, 5)
        self.assertEqual(rnd.wins + rnd.losses, 5)

    def test_cli_autoplay_and_benchmark_entrypoints(self) -> None:
        import contextlib
        import io
        from unittest.mock import patch
        from barbarian_prince.tools import cli as bp_cli

        with tempfile.TemporaryDirectory() as tmp:
            orig_init = GameSession.__init__

            def patched_init(self_sess: GameSession, save_dir: Path | None = None) -> None:
                orig_init(self_sess, save_dir=Path(tmp))

            with patch.object(GameSession, "__init__", patched_init):
                buf_watch = io.StringIO()
                with contextlib.redirect_stdout(buf_watch):
                    bp_cli.main_autoplay(["--seed", "1981", "--strategy", STRATEGY_OPTIMIZED])
                self.assertIn("BARBARIAN PRINCE", buf_watch.getvalue())

                buf_bench = io.StringIO()
                with contextlib.redirect_stdout(buf_bench):
                    bp_cli.main_benchmark(["--games", "2", "--seed", "1", "--reset-bot-stats"])
                out = buf_bench.getvalue()
                self.assertIn("Games: 2", out)

    def test_step_zero_travel_never_offers_or_chooses_stop_travel(self) -> None:
        state = self.engine.new_game(seed=44)
        state.current_hex = "1004"  # Cumry
        state.moved_today = False
        self.engine.apply(state, {"type": "action", "action_id": "travel:foot"})
        self.assertIsNotNone(state.pending_prompt)
        self.assertEqual(state.pending_prompt.kind, "hex_select")
        option_ids = [o.id for o in state.pending_prompt.options]
        self.assertNotIn("stop", option_ids)

        # Even if a custom prompt accidentally included "stop", bot refuses stop_travel before moving
        state.pending_prompt.options.append(PromptOption(id="stop", label="Stop"))
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertIsNotNone(cmd)
        self.assertEqual(cmd["type"], "move_hex")

    def test_autoplay_caps_news_audience_and_ruins_repeats(self) -> None:
        from barbarian_prince.engine.state import LogEntry

        state = self.engine.new_game(seed=26)
        state.current_hex = "1004"
        state.gold = 20.0
        state.day = 12
        state.log = [
            LogEntry(day=10, category="info", message="Traveled 0904 -> 1004 (forest).", ref_id="r204"),
            LogEntry(day=10, category="event", message="Audience refused.", ref_id="r211"),
            LogEntry(day=11, category="event", message="Audience refused.", ref_id="r211"),
            LogEntry(day=11, category="event", message="Hired 1.", ref_id="r210"),
            LogEntry(day=12, category="event", message="Hired 2.", ref_id="r210"),
            LogEntry(day=11, category="event", message="No news.", ref_id="r209"),
            LogEntry(day=12, category="event", message="No news.", ref_id="r209"),
        ]
        state.pending_prompt = _make_prompt("action", ["travel:foot", "audience", "news", "hire"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "travel:foot"})

        # Ruins capped after 3 searches in same visit
        ruin_state = self.engine.new_game(seed=15)
        ruin_state.current_hex = "0207"
        ruin_state.day = 17
        ruin_state.log = [
            LogEntry(day=14, category="info", message="Traveled 0206 -> 0207 (desert).", ref_id="r204"),
            LogEntry(day=14, category="event", message="Search ruins 1.", ref_id="r208"),
            LogEntry(day=15, category="event", message="Search ruins 2.", ref_id="r208"),
            LogEntry(day=16, category="event", message="Search ruins 3.", ref_id="r208"),
        ]
        ruin_state.pending_prompt = _make_prompt("action", ["travel:foot", "search_ruins"])
        cmd2 = choose_next_command(ruin_state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd2, {"type": "action", "action_id": "travel:foot"})

    def test_autoplay_prioritizes_rich_temple_offering_before_news(self) -> None:
        state = self.engine.new_game(seed=28)
        state.current_hex = "1806"
        state.gold = 30.0
        state.day = 15
        state.pending_prompt = _make_prompt("action", ["travel:foot", "news", "audience", "offering_rich", "offering"])
        cmd = choose_next_command(state, self.data, strategy=STRATEGY_OPTIMIZED)
        self.assertEqual(cmd, {"type": "action", "action_id": "offering_rich"})

    def test_autoplay_cooldown_prevents_immediate_cumry_boomerang(self) -> None:
        from barbarian_prince.app.autoplay import _strategic_goal_hexes
        from barbarian_prince.engine.state import LogEntry

        state = self.engine.new_game(seed=39)
        state.day = 14
        state.current_hex = "0904"
        state.prev_hex = "1004"
        state.log = [
            LogEntry(day=10, category="info", message="Traveled 0904 -> 1004 (forest).", ref_id="r204"),
            LogEntry(day=13, category="info", message="Traveled 1004 -> 0904 (hills).", ref_id="r204"),
        ]
        goals = _strategic_goal_hexes(state, self.data)
        self.assertNotIn("1004", goals)

    def test_autoplay_50_runs_avoid_zero_stop_and_lingering(self) -> None:
        from collections import Counter

        uniq_total = 0
        max_single_total = 0
        stop_no_move = 0
        for seed in range(1, 51):
            s = self.engine.new_game(seed=seed)
            hex_days: Counter[str] = Counter()
            moved = False
            steps = 0
            while s.outcome is None and steps < 800:
                cmd = choose_next_command(s, self.data, strategy=STRATEGY_OPTIMIZED)
                if cmd is None:
                    break
                if cmd["type"] == "action":
                    hex_days[s.current_hex] += 1
                    if cmd["action_id"].startswith("travel:"):
                        moved = False
                elif cmd["type"] == "move_hex":
                    moved = True
                elif cmd["type"] == "stop_travel" and not moved:
                    stop_no_move += 1
                self.engine.apply(s, cmd)
                steps += 1
            uniq_total += len(hex_days)
            max_single_total += hex_days.most_common(1)[0][1] if hex_days else 0

        self.assertEqual(stop_no_move, 0)
        self.assertGreaterEqual(uniq_total / 50.0, 12.0)
        self.assertLessEqual(max_single_total / 50.0, 10.0)


if __name__ == "__main__":
    unittest.main()

