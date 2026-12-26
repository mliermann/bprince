"""Comprehensive unit and headless fuzz tests for src/star_smuggler/."""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from star_smuggler.app.autoplay import (
    STRATEGY_OPTIMIZED,
    STRATEGY_RANDOM,
    STRATEGY_V1,
    choose_bot_action,
    run_benchmark,
)
from star_smuggler.app.save_manager import SaveManager
from star_smuggler.app.session import GameSession
from star_smuggler.engine.combat import apply_starship_crit, resolve_combat_round, start_combat
from star_smuggler.engine.config import DifficultyConfig
from star_smuggler.engine.data_loader import load_game_data
from star_smuggler.engine.dice import DiceRoller
from star_smuggler.engine.economy import (
    deposit_bank,
    execute_buy,
    execute_sell,
    heal_duke_medical,
    make_trade_offer,
    pay_loan_principal,
    place_cache,
    process_weekly_loan,
    recover_caches_here,
    withdraw_bank,
)
from star_smuggler.engine.engine import GameEngine
from star_smuggler.engine.events import lookup_r233, resolve_stasis_recovery
from star_smuggler.engine.sector import (
    hyperjump_cost,
    hyperjump_distances,
    hyperjump_risk_factor,
    legal_local_moves,
    node_access_allowed,
)
from star_smuggler.engine.state import EnemyUnit, GameState
from star_smuggler.engine.victory import build_campaign_summary, check_victory_or_defeat, next_campaign_cunning
from star_smuggler.ui.audio import SoundManager, classify_step_sound
from star_smuggler.ui.map_renderer import compute_map_hits


class TestStarSmugglerDataAndSector(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()

    def test_loaded_sector_counts(self) -> None:
        self.assertEqual(len(self.data.systems), 10)
        self.assertEqual(sum(len(s.planets) for s in self.data.systems.values()), 15)
        self.assertEqual(sum(1 for s in self.data.systems.values() if s.has_asteroids), 4)
        self.assertEqual(len(self.data.patterns), 6)
        self.assertGreaterEqual(len(self.data.nodes), 190)
        self.assertGreaterEqual(len(self.data.events), 200)
        self.assertIn("e016", self.data.events)
        self.assertIn("e019", self.data.events)
        self.assertIn("e023", self.data.events)
        self.assertIn("e025", self.data.events)

    def test_all_six_connection_patterns_reachable(self) -> None:
        for pat in ("1", "2", "3", "4", "5", "6"):
            dists = hyperjump_distances(self.data, pat, "regari")
            self.assertEqual(dists["regari"], 0)
            self.assertTrue(any(v == 1 for v in dists.values()), f"pattern {pat} has no 1-jump neighbor")
            self.assertTrue(all(1 <= v <= 3 for k, v in dists.items() if k != "regari"))

    def test_hyperjump_costs_and_risk_factor(self) -> None:
        self.assertEqual(hyperjump_cost(1), 1)
        self.assertEqual(hyperjump_cost(2), 3)
        self.assertEqual(hyperjump_cost(3), 5)
        self.assertIsNone(hyperjump_cost(4))

        eng = GameEngine(self.data)
        st = eng.new_game(seed=10).state
        # Start on planet surface -> +5 risk
        self.assertEqual(hyperjump_risk_factor(st, self.data), 5)
        st.current_node = "regari_p1_orbit"
        self.assertEqual(hyperjump_risk_factor(st, self.data), 4)
        st.current_node = "regari_deep_space"
        self.assertEqual(hyperjump_risk_factor(st, self.data), 0)
        st.ship.hull_hits = 2
        self.assertEqual(hyperjump_risk_factor(st, self.data), 2)

    def test_surface_access_rules_r204g(self) -> None:
        white = next(n for n in self.data.nodes.values() if n.level == "surface" and n.access == "white")
        yellow = next(n for n in self.data.nodes.values() if n.level == "surface" and n.access == "yellow")
        red = next(n for n in self.data.nodes.values() if n.level == "surface" and n.access == "red")
        purple = next(n for n in self.data.nodes.values() if n.level == "surface" and n.access == "purple")

        self.assertTrue(node_access_allowed(white, "starship"))
        self.assertFalse(node_access_allowed(yellow, "starship"))
        self.assertTrue(node_access_allowed(yellow, "commercial"))
        self.assertFalse(node_access_allowed(red, "skimmer"))
        self.assertTrue(node_access_allowed(red, "foot"))
        self.assertFalse(node_access_allowed(purple, "foot"))
        self.assertTrue(node_access_allowed(purple, "starship"))

    def test_map_hit_testing_all_tabs(self) -> None:
        from star_smuggler.ui.map_renderer import _circle_intersects_rect, _rects_overlap

        eng = GameEngine(self.data)
        rect = (12.0, 12.0, 742.0, 606.0)
        for sid, sinfo in self.data.systems.items():
            st = eng.new_game(seed=7).state
            st.current_system = sid
            st.current_node = f"{sid}_deep_space"
            for tab in ("sector", "system"):
                hits, edges = compute_map_hits(st, self.data, tab, rect)
                self.assertGreater(len(hits), 0, f"{sid}/{tab} produced no hits")
                self.assertGreater(len(edges), 0, f"{sid}/{tab} produced no edges")
                for i, a in enumerate(hits):
                    ba = a.label_bbox()
                    for j, b in enumerate(hits):
                        if i < j:
                            self.assertFalse(_rects_overlap(ba, b.label_bbox()), f"{sid}/{tab} overlap: {a.label} vs {b.label}")
                        self.assertFalse(_circle_intersects_rect(b.screen_x, b.screen_y, b.radius, ba), f"{sid}/{tab} circle/label overlap: {a.label} vs {b.label}")
            for p in sinfo.planets:
                pnodes = self.data.surface_nodes_for_planet(sid, p["idx"])
                st.current_node = pnodes[0].id
                hits, edges = compute_map_hits(st, self.data, "surface", rect)
                self.assertEqual(len(hits), len(pnodes))
                self.assertGreater(len(edges), 0)
                for i, a in enumerate(hits):
                    ba = a.label_bbox()
                    for j, b in enumerate(hits):
                        if i < j:
                            self.assertFalse(_rects_overlap(ba, b.label_bbox()), f"{sid}/p{p['idx']} overlap: {a.label} vs {b.label}")
                        self.assertFalse(_circle_intersects_rect(b.screen_x, b.screen_y, b.radius, ba), f"{sid}/p{p['idx']} circle/label overlap: {a.label} vs {b.label}")
            if sinfo.has_asteroids:
                anodes = self.data.asteroid_nodes_for_system(sid)
                st.current_node = anodes[0].id
                hits, _edges = compute_map_hits(st, self.data, "surface", rect)
                self.assertEqual(len(hits), len(anodes))
                for i, a in enumerate(hits):
                    ba = a.label_bbox()
                    for j, b in enumerate(hits):
                        if i < j:
                            self.assertFalse(_rects_overlap(ba, b.label_bbox()), f"{sid}/ast overlap: {a.label} vs {b.label}")


class TestStarSmugglerMechanics(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_game_data()
        cls.engine = GameEngine(cls.data)

    def test_loan_interest_default_and_payoff_victory(self) -> None:
        st = self.engine.new_game(seed=1, config=DifficultyConfig(starting_loan=2000, starting_cash=200)).state
        # Miss weekly interest -> triggers default
        paid, msg = process_weekly_loan(st, self.data)
        self.assertFalse(paid)
        self.assertTrue(st.loan_in_default)
        self.assertEqual(st.loan_default_days_left, 30)
        self.assertIn("DEFAULT", msg)

        # Countdown hits zero -> defeat
        st.loan_default_days_left = 0
        self.assertTrue(check_victory_or_defeat(st, self.data))
        self.assertEqual(st.outcome, "defeat")

        # Pay off full loan -> victory + rich narrative summary
        st2 = self.engine.new_game(seed=2, config=DifficultyConfig(starting_loan=2000, starting_cash=2500)).state
        st2.record_event_seen("e016")
        ok, _ = pay_loan_principal(st2, 2000)
        self.assertTrue(ok)
        self.assertTrue(check_victory_or_defeat(st2, self.data))
        self.assertEqual(st2.outcome, "victory")
        self.assertIn("VICTORY ACHIEVED", st2.outcome_reason)
        self.assertIn("e016", st2.outcome_reason)
        self.assertIn(self.data.event_title("e016"), st2.outcome_reason)
        self.assertEqual(next_campaign_cunning(4, "victory"), 3)
        self.assertEqual(next_campaign_cunning(4, "defeat"), 5)

    def test_banking_forged_papers_and_caches(self) -> None:
        st = self.engine.new_game(seed=3, config=DifficultyConfig(starting_cash=1000)).state
        ok, _ = deposit_bank(st, self.data, 600)
        self.assertTrue(ok)
        self.assertEqual(st.current_bank_balance, 600)

        # Forged papers check
        st.papers_type = "forged"
        st.cunning = 0  # Guaranteed fail on 1d6
        dice = DiceRoller.from_seed(99)
        ok, msg = withdraw_bank(st, self.data, dice, 600)
        self.assertFalse(ok)
        self.assertTrue(st.is_wanted_here)
        self.assertIn("WANTED", msg)

        # Cache placement and recovery
        ok_c, _ = place_cache(st, self.data, 200)
        self.assertTrue(ok_c)
        self.assertEqual(len(st.caches), 1)
        msgs = recover_caches_here(st, self.data, DiceRoller.from_seed(5))
        self.assertEqual(len(msgs), 1)
        self.assertEqual(len(st.caches), 0)

    def test_trade_and_medical_healing(self) -> None:
        st = self.engine.new_game(seed=4, config=DifficultyConfig(starting_cash=5000)).state
        before_brandy = st.ship.secret_holds.get("brandy", 0)
        dice = DiceRoller.from_seed(42)
        offer = make_trade_offer(st, self.data, dice, "e016", "Kroyxan Brandy", forced_item="brandy")
        self.assertLess(offer.sell_price, offer.buy_price)
        ok_b, _ = execute_buy(st, self.data, offer, qty=1, secret=True)
        self.assertTrue(ok_b)
        self.assertEqual(st.ship.secret_holds.get("brandy"), before_brandy + 1)
        ok_s, _ = execute_sell(st, offer, qty=1)
        self.assertTrue(ok_s)
        self.assertEqual(st.ship.total_cargo_items("brandy"), before_brandy)

        # Move to a medical node (City) and heal
        med_node = next(n for n in self.data.nodes.values() if n.medical and n.sys_id == "regari")
        st.current_node = med_node.id
        st.duke.wounds = 3
        ok_m, _ = heal_duke_medical(st, self.data)
        self.assertTrue(ok_m)
        self.assertLess(st.duke.wounds, 3)

    def test_combat_and_starship_crit(self) -> None:
        st = self.engine.new_game(seed=5).state
        start_combat(
            st,
            source_event="e017",
            title="Police Patrol",
            enemies=[EnemyUnit(name="Officer", marksmanship=4, hand_to_hand=3, max_endurance=2, reward=50)],
            is_space=False,
            surrender_jail=True,
        )
        ended = False
        dice = DiceRoller.from_seed(11)
        for _ in range(12):
            ended, _ = resolve_combat_round(st, self.data, dice, "shoot")
            if ended:
                break
        self.assertTrue(ended)
        msg = apply_starship_crit(st, self.data, DiceRoller.from_seed(12))
        self.assertIn("CRITICAL HIT", msg)

    def test_r233_lookup_and_stasis_recovery(self) -> None:
        st = self.engine.new_game(seed=6).state
        dice = DiceRoller.from_seed(13)
        for terrain in ("City", "Spaceport", "Space Station", "Ruins", "Mining"):
            code, _ = lookup_r233(st, self.data, dice, terrain, is_entry=True)
            self.assertTrue(bool(code))
        st_txt = resolve_stasis_recovery(st, self.data, DiceRoller.from_seed(2))
        self.assertTrue(len(st_txt) > 0)
        self.assertEqual(st.times_in_stasis, 1)

    def test_state_json_roundtrip_and_summary(self) -> None:
        st = self.engine.new_game(seed=77).state
        st.record_event_seen("e025")
        st.record_enemy("Pirate", 2)
        raw = st.to_json()
        restored = GameState.from_json(raw)
        self.assertEqual(restored.seed, st.seed)
        self.assertEqual(restored.current_node, st.current_node)
        self.assertEqual(restored.ship.hypercharges, st.ship.hypercharges)
        summary = build_campaign_summary(restored, "victory", "Paid off loan.", data=self.data)
        self.assertIn("e025", summary)
        self.assertIn("Pirate (x2)", summary)

    def test_save_manager_and_separate_bot_stats(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sm = SaveManager(base_dir=Path(td))
            sess = GameSession(data=self.data, saves=sm)
            sess.start_new(seed=88, config=DifficultyConfig(starting_loan=1000, starting_cash=1500), is_bot_run=False)
            self.assertTrue(sess.save_slot("slot1"))
            self.assertTrue(sess.load_slot("slot1"))
            # Human victory updates profile carryover Cunning
            before_c = sess.state.cunning
            sess.apply("action:pay_loan:1000")
            self.assertEqual(sess.state.outcome, "victory")
            self.assertEqual(sm.load_profile().victories, 1)
            self.assertEqual(sm.load_profile().carryover_cunning, next_campaign_cunning(before_c, "victory"))
            # Bot run records ONLY in bot_stats.json, never human profile
            sess.start_new(seed=89, config=DifficultyConfig(starting_loan=1000, starting_cash=1500), is_bot_run=True)
            sess.apply("action:pay_loan:1000")
            self.assertEqual(sm.load_profile().victories, 1)
            self.assertEqual(sm.load_bot_stats()["strategies"][STRATEGY_OPTIMIZED]["victories"], 1)

    def test_audio_classifier_and_headless_fallback(self) -> None:
        cue = classify_step_sound([], "action", "combat", "a", "a", None, 100, 100, 0, 0)
        self.assertEqual(cue, "combat_start")
        self.assertEqual(classify_step_sound([], "action", "action", "a", "a", "victory", 100, 100, 0, 0), "victory")
        snd = SoundManager(enabled=False)
        snd.play("ui_click")  # Safe no-op

    def test_legal_moves_exist_from_start(self) -> None:
        st = self.engine.new_game(seed=1982).state
        moves = legal_local_moves(st, self.data)
        self.assertGreater(len(moves), 0)

    def test_heuristic_v2_daring_smuggler_and_guards(self) -> None:
        # Medical action guard when broke prevents infinite cash=0 loop
        st = self.engine.new_game(seed=1016).state
        st.current_node = "talitar_p1L_city"
        st.duke.wounds = 3
        st.money_on_hand = 0
        pr = self.engine.build_prompt(st)
        act = choose_bot_action(st, pr, self.data, strategy=STRATEGY_OPTIMIZED, rng=random.Random(1))
        self.assertNotEqual(act, "action:medical")

        # Space combat hull damage guard breaks away cleanly before destruction
        st2 = self.engine.new_game(seed=1000).state
        st2.current_node = "imperia_p1_station"
        st2.ship.hull_hits = 2
        start_combat(
            st2,
            source_event="e159",
            title="Test Space Ambush",
            enemies=[EnemyUnit(name="Thugs", marksmanship=4, hand_to_hand=4, max_endurance=6)],
            is_space=True,
        )
        pr2 = self.engine.build_prompt(st2)
        self.assertEqual(choose_bot_action(st2, pr2, self.data, strategy=STRATEGY_OPTIMIZED), "combat:escape")

        # Daring Smuggler takes syndicate wagers when bankrolled whereas heuristic_v1 declines
        from star_smuggler.engine.state import Prompt, PromptOption
        st3 = self.engine.new_game(seed=42).state
        st3.money_on_hand = 1500
        wager_prompt = Prompt(
            kind="choice",
            title="r334: High-Stakes Syndicate Dice",
            body="Double or nothing.",
            options=[
                PromptOption(id="ev_wager:r334:300", label="Bet 300 S"),
                PromptOption(id="ev_skip:r334", label="Walk away"),
            ],
        )
        self.assertEqual(choose_bot_action(st3, wager_prompt, self.data, strategy=STRATEGY_OPTIMIZED), "ev_wager:r334:300")
        self.assertEqual(choose_bot_action(st3, wager_prompt, self.data, strategy=STRATEGY_V1), "ev_skip:r334")

    def test_autoplay_benchmark_and_150_fuzz_campaigns(self) -> None:
        bench_opt = run_benchmark(games=15, strategy=STRATEGY_OPTIMIZED, base_seed=2000, max_days=30, config=DifficultyConfig(novice_mode=True))
        bench_v1 = run_benchmark(games=5, strategy=STRATEGY_V1, base_seed=2050, max_days=20)
        bench_rnd = run_benchmark(games=10, strategy=STRATEGY_RANDOM, base_seed=2100, max_days=20)
        self.assertEqual(bench_opt.games, 15)
        self.assertEqual(bench_v1.games, 5)
        self.assertEqual(bench_rnd.games, 10)
        self.assertGreater(bench_opt.total_jumps, 0)

        # 150 seeded headless fuzz campaigns checking zero crashes and valid prompts
        for seed in range(1, 151):
            cfg = DifficultyConfig(connection_pattern="random" if seed % 3 == 0 else str((seed % 6) + 1), novice_mode=(seed % 5 == 0))
            res = self.engine.new_game(seed=seed, config=cfg)
            st, pr = res.state, res.prompt
            rng = random.Random(seed * 31)
            for _ in range(90):
                if st.outcome is not None:
                    break
                strat = STRATEGY_OPTIMIZED if seed % 2 == 0 else STRATEGY_RANDOM
                act = choose_bot_action(st, pr, self.data, strategy=strat, rng=rng)
                res = self.engine.apply(st, act)
                st, pr = res.state, res.prompt
                self.assertIsNotNone(pr)
                self.assertTrue(len(pr.options) > 0)
            self.assertGreaterEqual(st.day, 1)

    def test_heuristic_v2_gambling_limits_exploration_and_refuel_guards(self) -> None:
        from star_smuggler.engine.state import Prompt, PromptOption

        # 1. Gambling cap & cooldown skips repeated ev_wager prompts unless in loan default
        st = self.engine.new_game(seed=77).state
        st.day = 10
        st.money_on_hand = 2000
        st.add_log("Won the wager! +300 S.", category="event", ref_id="r334")
        wager_prompt = Prompt(
            kind="choice",
            title="r334: Syndicate Dice",
            body="Roll again?",
            options=[
                PromptOption(id="ev_wager:r334:300", label="Bet 300 S"),
                PromptOption(id="ev_skip:r334", label="Decline"),
            ],
        )
        # Recent wager within 3 days -> must decline
        self.assertEqual(choose_bot_action(st, wager_prompt, self.data, strategy=STRATEGY_OPTIMIZED), "ev_skip:r334")
        # Loss cooldown (4 days) -> must also decline
        st.log.clear()
        st.day = 12
        st.add_log("Lost the wager (-300 S).", category="event", ref_id="r334")
        st.day = 14
        self.assertEqual(choose_bot_action(st, wager_prompt, self.data, strategy=STRATEGY_OPTIMIZED), "ev_skip:r334")
        # Career cap of 8 wagers -> decline even weeks later
        st.log.clear()
        st.day = 1
        for d in range(1, 9):
            st.day = d
            st.add_log("Won the wager! +300 S.", category="event", ref_id="r334")
        st.day = 40
        self.assertEqual(choose_bot_action(st, wager_prompt, self.data, strategy=STRATEGY_OPTIMIZED), "ev_skip:r334")

        # 2. Unvisited novelty & anti-backtrack steers away from previous/repeated Casino loop nodes
        st_exp = self.engine.new_game(seed=91).state
        st_exp.current_system = "byzantium"
        st_exp.current_node = "byzantium_p1L_slum_s"
        st_exp.ship_location = "byzantium_p1L_slum_s"
        st_exp.ship.hypercharges = 5
        st_exp.day = 5
        g_name = self.data.node_meta("byzantium_p1L_gambling").name
        s_name = self.data.node_meta("byzantium_p1L_slum_s").name
        st_exp.add_log(f"Traveled to {g_name} (1h by starship).", category="travel", ref_id="r212g")
        st_exp.add_log(f"Traveled to {s_name} (1h by starship).", category="travel", ref_id="r212g")
        move_prompt = Prompt(
            kind="node_select",
            title="Select Destination",
            body="Choose next node",
            options=[
                PromptOption(id="move:byzantium_p1L_gambling", label="Gambling", metadata={"node_id": "byzantium_p1L_gambling", "hours": 1}),
                PromptOption(id="move:byzantium_p1L_city", label="City", metadata={"node_id": "byzantium_p1L_city", "hours": 1}),
            ],
        )
        self.assertEqual(
            choose_bot_action(st_exp, move_prompt, self.data, strategy=STRATEGY_OPTIMIZED, rng=random.Random(3)),
            "move:byzantium_p1L_city",
        )

        # 3. On systems without a Spaceport (e.g., Byzantium), Space Station is chosen for HC refueling
        st_byz = self.engine.new_game(seed=92).state
        st_byz.current_system = "byzantium"
        st_byz.current_node = "byzantium_p1_orbit"
        st_byz.ship_location = "byzantium_p1_orbit"
        st_byz.ship.hypercharges = 1
        st_byz.money_on_hand = 2000
        byz_move = Prompt(
            kind="node_select",
            title="Select Destination",
            body="Byzantium Orbit",
            options=[
                PromptOption(id="move:byzantium_p1_station", label="Space Station", metadata={"node_id": "byzantium_p1_station", "hours": 1}),
                PromptOption(id="move:byzantium_p1L_slum_n", label="Slums North", metadata={"node_id": "byzantium_p1L_slum_n", "hours": 1}),
            ],
        )
        self.assertEqual(
            choose_bot_action(st_byz, byz_move, self.data, strategy=STRATEGY_OPTIMIZED, rng=random.Random(5)),
            "move:byzantium_p1_station",
        )

    def test_ss_autoplay_cli_entrypoints(self) -> None:
        import contextlib
        import io
        from star_smuggler.tools import cli as ss_cli

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc1 = ss_cli.main_autoplay(["--games", "2", "--max-days", "15", "--seed", "1000"])
            rc2 = ss_cli.main_autoplay_novice(["--games", "2", "--max-days", "15", "--seed", "1000"])
            rc3 = ss_cli.main_autoplay(["--watch", "--max-days", "5", "--seed", "1982"])
        self.assertEqual(rc1, 0)
        self.assertEqual(rc2, 0)
        self.assertEqual(rc3, 0)
        out = buf.getvalue()
        self.assertIn("Strategy: heuristic_v2", out)
        self.assertIn("STAR SMUGGLER HEADLESS AUTOPLAY WATCH", out)


if __name__ == "__main__":
    unittest.main()


