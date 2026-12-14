"""Unit tests for universal Guizhou Zhuoji rules and exact probability engine."""

from __future__ import annotations

import math
import unittest

from engine.exact_prob import (
    analyze_flip_probabilities,
    analyze_rush_chicken,
    compare_fixed_chickens,
    sample_one_flip,
    simulate_rush_trials,
)
from engine.rules import (
    ALL_TILES,
    RULE_PRESETS,
    WUGUJI,
    YAOJI,
    ZhuojiRules,
    flip_chickens_for,
    is_gold_trigger,
    trigger_tiles_for,
)


class TestUniversalRules(unittest.TestCase):
    def test_tongren_vs_guiyang_flip_mapping(self) -> None:
        tr = RULE_PRESETS["tongren"]
        gy = RULE_PRESETS["guiyang"]

        # Tongren: cyclic +/-1
        self.assertEqual(flip_chickens_for("T9", tr), ("T8", "T1"))
        self.assertEqual(flip_chickens_for("T1", tr), ("T9", "T2"))
        self.assertEqual(trigger_tiles_for(YAOJI, tr), ("T9", "T2"))
        self.assertEqual(trigger_tiles_for(WUGUJI, tr), ("B7", "B9"))
        self.assertTrue(is_gold_trigger("T2", YAOJI, tr))
        self.assertTrue(is_gold_trigger("B7", WUGUJI, tr))

        # Guiyang: cyclic +1 only, Yaoji only
        self.assertEqual(flip_chickens_for("T9", gy), ("T1",))
        self.assertEqual(flip_chickens_for("T2", gy), ("T3",))
        self.assertEqual(trigger_tiles_for(YAOJI, gy), ("T9",))
        self.assertTrue(is_gold_trigger("T9", YAOJI, gy))
        self.assertFalse(is_gold_trigger("T2", YAOJI, gy))
        self.assertFalse(is_gold_trigger("B7", WUGUJI, gy))

    def test_non_wrapping_boundaries(self) -> None:
        r_no_wrap = ZhuojiRules(flip_mode="down_only", wrap_around=False)
        self.assertEqual(flip_chickens_for("T9", r_no_wrap), ())
        self.assertEqual(trigger_tiles_for("T1", r_no_wrap), ())
        self.assertEqual(trigger_tiles_for("T2", r_no_wrap), ("T1",))

        r_updown_nw = ZhuojiRules(flip_mode="up_down", wrap_around=False)
        self.assertEqual(trigger_tiles_for("T1", r_updown_nw), ("T2",))
        self.assertEqual(trigger_tiles_for("T9", r_updown_nw), ("T8",))

    def test_self_chicken_modes(self) -> None:
        r_sd = ZhuojiRules(flip_mode="self_down", wrap_around=True)
        self.assertEqual(flip_chickens_for("T9", r_sd), ("T9", "T1"))
        self.assertEqual(set(trigger_tiles_for("T1", r_sd)), {"T1", "T9"})

        r_sud = ZhuojiRules(flip_mode="self_up_down", wrap_around=True)
        self.assertEqual(set(trigger_tiles_for("T1", r_sud)), {"T9", "T1", "T2"})


class TestExactRushProbability(unittest.TestCase):
    def test_tongren_opening_exact_values(self) -> None:
        tr = RULE_PRESETS["tongren"]
        res = analyze_rush_chicken(chicken_code=YAOJI, hand_copies=1, rules=tr)
        probs = res["probabilities"]
        expected_p_single = (
            3 * math.comb(91, 11) + math.comb(91, 10)
        ) / math.comb(94, 13)
        self.assertAlmostEqual(probs["single_opponent_peng"], expected_p_single, places=12)
        self.assertAlmostEqual(probs["any_opponent_can_peng"], 3 * expected_p_single, places=12)
        self.assertAlmostEqual(probs["any_opponent_can_peng"], 0.14780221, places=6)
        self.assertAlmostEqual(probs["gold_total_prob_check"], 8 / 94, places=12)
        self.assertEqual(res["moments"]["best_case_delta"], 24)
        self.assertEqual(res["moments"]["worst_case_delta"], -40)

    def test_guiyang_preset_recomputes_triggers_and_scores(self) -> None:
        gy = RULE_PRESETS["guiyang"]
        res = analyze_rush_chicken(chicken_code=YAOJI, hand_copies=1, rules=gy)
        # Only T9 triggers gold Yaoji -> 4/94
        self.assertAlmostEqual(res["probabilities"]["gold_prior"], 4 / 94, places=12)
        self.assertAlmostEqual(res["probabilities"]["gold_total_prob_check"], 4 / 94, places=12)
        # Guiyang: rush=2, hold=1, gold x2 -> best +3*(2-1)*2=+6, worst -(3*1+2)*2=-10
        self.assertEqual(res["moments"]["best_case_delta"], 6)
        self.assertEqual(res["moments"]["worst_case_delta"], -10)
        # Wuguji disabled in Guiyang
        with self.assertRaises(ValueError):
            analyze_rush_chicken(chicken_code=WUGUJI, hand_copies=1, rules=gy)

    def test_total_probability_holds_across_all_flip_and_wrap_modes(self) -> None:
        for mode in ("down_only", "up_down", "self_down", "self_up_down"):
            for wrap in (True, False):
                r = ZhuojiRules(flip_mode=mode, wrap_around=wrap)
                for k in (1, 2, 3):
                    res = analyze_rush_chicken(chicken_code=YAOJI, hand_copies=k, rules=r)
                    probs = res["probabilities"]
                    self.assertAlmostEqual(
                        probs["gold_total_prob_check"],
                        probs["gold_prior"],
                        places=12,
                        msg=f"Failed total prob check for mode={mode}, wrap={wrap}, k={k}",
                    )

    def test_responsibility_modes_change_downside_correctly(self) -> None:
        r_side = ZhuojiRules(responsibility_mode="sideways_one")
        r_dbl = ZhuojiRules(responsibility_mode="double_penalty")
        r_none = ZhuojiRules(responsibility_mode="none")
        res_s = analyze_rush_chicken(hand_copies=1, rules=r_side)
        res_d = analyze_rush_chicken(hand_copies=1, rules=r_dbl)
        res_n = analyze_rush_chicken(hand_copies=1, rules=r_none)
        self.assertEqual(res_s["moments"]["worst_case_delta"], -40)
        self.assertEqual(res_d["moments"]["worst_case_delta"], -56)
        self.assertEqual(res_n["moments"]["worst_case_delta"], -24)
        self.assertGreater(res_n["moments"]["expected_delta"], res_s["moments"]["expected_delta"])
        self.assertGreater(res_s["moments"]["expected_delta"], res_d["moments"]["expected_delta"])

    def test_dual_chicken_compare_respects_rules(self) -> None:
        cmp_res = compare_fixed_chickens(yaoji_hand=1, wuguji_hand=2, rules=RULE_PRESETS["tongren"])
        self.assertEqual(cmp_res["preferred"], WUGUJI)
        with self.assertRaises(ValueError):
            compare_fixed_chickens(yaoji_hand=1, wuguji_hand=2, rules=RULE_PRESETS["guiyang"])


class TestFlipAndDraw(unittest.TestCase):
    def test_prior_adapts_to_preset(self) -> None:
        res_tr = analyze_flip_probabilities(rules=RULE_PRESETS["tongren"])
        res_gy = analyze_flip_probabilities(rules=RULE_PRESETS["guiyang"])
        self.assertAlmostEqual(res_tr["prior_single_prob"], 8 / 108, places=12)
        self.assertAlmostEqual(res_tr["gold_probabilities"]["any_gold"], 16 / 108, places=12)
        self.assertAlmostEqual(res_gy["prior_single_prob"], 4 / 108, places=12)
        self.assertAlmostEqual(res_gy["gold_probabilities"]["any_gold"], 4 / 108, places=12)
        self.assertIsNone(res_gy["gold_probabilities"]["gold_wuguji"])

    def test_sample_one_flip_never_draws_depleted_tile(self) -> None:
        vis = {t: 4 for t in ALL_TILES if t != "T9"}
        drawn = sample_one_flip(visible_counts=vis, rules=RULE_PRESETS["tongren"], seed=7)
        self.assertEqual(drawn["flipped_code"], "T9")
        self.assertTrue(drawn["has_gold"])
        self.assertEqual(drawn["unseen_pool_size"], 4)

    def test_simulate_rush_trials_reproducible_and_respects_3_copies_safe(self) -> None:
        batch_a = simulate_rush_trials(
            chicken_code=YAOJI, hand_copies=1, count=10, rules=RULE_PRESETS["tongren"], seed=2026
        )
        batch_b = simulate_rush_trials(
            chicken_code=YAOJI, hand_copies=1, count=10, rules=RULE_PRESETS["tongren"], seed=2026
        )
        self.assertTrue(batch_a["is_simulated"])
        self.assertEqual(batch_a["trials"], batch_b["trials"])
        self.assertEqual(batch_a["batch_summary"]["count"], 10)

        # Holding 3 copies leaves only 1 unseen copy -> impossible to be Peng'd
        safe = simulate_rush_trials(
            chicken_code=YAOJI, hand_copies=3, count=20, rules=RULE_PRESETS["tongren"], seed=99
        )
        self.assertEqual(safe["batch_summary"]["peng_count"], 0)
        for tr in safe["trials"]:
            self.assertIsNone(tr["peng_by"])
            self.assertIn(tr["marginal_score"], (6, 24))

    def test_uncalled_baoji_exact_math_and_breakeven(self) -> None:
        tr_baoji = RULE_PRESETS["tongren"]
        tr_no_baoji = ZhuojiRules.from_dict({"preset_id": "tongren", "uncalled_baoji": False})

        # At 50% self-call prob, uncalled baoji flips 1-Yaoji rush from positive to clearly negative
        with_bj = analyze_rush_chicken(YAOJI, hand_copies=1, self_call_prob=0.5, opp_call_prob=1.0, rules=tr_baoji)
        no_bj = analyze_rush_chicken(YAOJI, hand_copies=1, self_call_prob=0.5, opp_call_prob=1.0, rules=tr_no_baoji)
        self.assertLess(with_bj["moments"]["expected_delta"], -2.0)
        self.assertGreater(no_bj["moments"]["expected_delta"], 0.0)
        self.assertEqual(with_bj["moments"]["worst_case_delta"], -48)

        # Scenario probabilities must sum to 1.0 exactly
        self.assertAlmostEqual(sum(s["probability"] for s in with_bj["scenarios"]), 1.0, places=12)

        # Exact break-even check: E[Delta X] at breakeven_self_call_prob == 0.0
        be = with_bj["moments"]["breakeven_self_call_prob"]
        self.assertIsNotNone(be)
        at_be = analyze_rush_chicken(YAOJI, hand_copies=1, self_call_prob=be, opp_call_prob=1.0, rules=tr_baoji)
        self.assertAlmostEqual(at_be["moments"]["expected_delta"], 0.0, places=10)

        # Even with 3 copies (0% Peng), 0% self-call with baoji incurs -12 / -48 loss in trials
        trials_bad = simulate_rush_trials(
            chicken_code=YAOJI, hand_copies=3, self_call_prob=0.0, opp_call_prob=1.0, count=10, rules=tr_baoji, seed=5
        )
        self.assertEqual(trials_bad["batch_summary"]["baoji_count"], 10)
        for tr in trials_bad["trials"]:
            self.assertTrue(tr["baoji_hit"])
            self.assertIn(tr["marginal_score"], (-12, -48))


if __name__ == "__main__":
    unittest.main()
