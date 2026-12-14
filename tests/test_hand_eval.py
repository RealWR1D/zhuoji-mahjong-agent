"""Unit tests for 108-tile Mahjong shanten, ukeire, and 14-tile hand evaluator."""

from __future__ import annotations

import unittest

from engine.hand_eval import (
    EXAMPLE_HANDS,
    TILE_TO_IDX,
    compute_route_metrics,
    compute_shanten,
    compute_ukeire,
    deal_random_hand,
    evaluate_hand_decision,
)
from engine.rules import RULE_PRESETS, WUGUJI, YAOJI


def _to_counts(tiles: list[str]) -> list[int]:
    c = [0] * 27
    for t in tiles:
        c[TILE_TO_IDX[t]] += 1
    return c


class TestShantenAndUkeire(unittest.TestCase):
    def test_standard_win_and_tenpai(self) -> None:
        win_14 = ["W1", "W1", "W1", "W2", "W3", "W4", "T5", "T6", "T7", "B8", "B8", "B8", "B9", "B9"]
        sh, form = compute_shanten(_to_counts(win_14))
        self.assertEqual(sh, -1)
        self.assertEqual(form, "standard")

        # 13-tile ryanmen tenpai waiting on W2 / W5
        tenpai_13 = ["W3", "W4", "T1", "T2", "T3", "T5", "T6", "T7", "B2", "B3", "B4", "B8", "B8"]
        uk = compute_ukeire(_to_counts(tenpai_13))
        self.assertEqual(uk["shanten"], 0)
        wait_codes = {t["code"] for t in uk["ukeire_tiles"]}
        self.assertEqual(wait_codes, {"W2", "W5"})
        self.assertEqual(uk["ukeire_total"], 8)

    def test_seven_pairs_and_dragon_seven_pairs(self) -> None:
        dragon_win = ["W1", "W1", "W1", "W1", "T3", "T3", "T5", "T5", "B2", "B2", "B7", "B7", "B9", "B9"]
        sh, form = compute_shanten(_to_counts(dragon_win))
        self.assertEqual(sh, -1)
        self.assertEqual(form, "seven_pairs")

        tenpai_7p = ["W1", "W1", "W4", "W4", "T2", "T2", "T8", "T8", "B3", "B3", "B6", "B6", "T1"]
        uk = compute_ukeire(_to_counts(tenpai_7p))
        self.assertEqual(uk["shanten"], 0)
        self.assertEqual({t["code"] for t in uk["ukeire_tiles"]}, {"T1"})
        self.assertEqual(uk["ukeire_total"], 3)


class TestHandDecisionEvaluator(unittest.TestCase):
    def test_four_example_hands_produce_distinct_accurate_decisions(self) -> None:
        tr = RULE_PRESETS["tongren"]

        # 1. Good orphan Yaoji -> 1-shanten, 16 draws -> rush T1
        r_good = evaluate_hand_decision(EXAMPLE_HANDS["good_orphan"]["tiles"], rules=tr)
        self.assertEqual(r_good["action"], "rush")
        self.assertEqual(r_good["recommended_discard"], YAOJI)
        self.assertGreater(r_good["chicken_options"][0]["tenpai_prob_rush"], 0.85)

        # 2. Scattered bad hand -> hold T1 to avoid uncalled baoji
        r_bad = evaluate_hand_decision(EXAMPLE_HANDS["bad_scattered"]["tiles"], rules=tr)
        self.assertEqual(r_bad["action"], "hold")
        self.assertNotEqual(r_bad["recommended_discard"], YAOJI)
        self.assertLess(r_bad["chicken_options"][0]["tenpai_prob_rush"], 0.50)

        # 3. Completed sequence T1-T2-T3 -> breaking T1 drops tenpai; keep T1 and discard W9
        r_meld = evaluate_hand_decision(EXAMPLE_HANDS["meld_break"]["tiles"], rules=tr)
        self.assertEqual(r_meld["action"], "hold")
        self.assertEqual(r_meld["recommended_discard"], "W9")
        self.assertTrue(r_meld["chicken_options"][0]["breaks_shape"])

        # 4. Dual chicken (1 T1 + 2 B8) -> prefers rushing B8 (higher ukeire + 5.35% peng)
        r_dual = evaluate_hand_decision(EXAMPLE_HANDS["dual_chicken"]["tiles"], rules=tr)
        self.assertEqual(r_dual["action"], "rush")
        self.assertEqual(r_dual["recommended_discard"], WUGUJI)

    def test_random_deal_respects_rules_and_14_tiles(self) -> None:
        dealt = deal_random_hand(rules=RULE_PRESETS["guiyang"], require_fixed=True, seed=2026)
        self.assertEqual(len(dealt["tiles"]), 14)
        self.assertIn(YAOJI, dealt["tiles"])

    def test_qingyise_gang_example_and_rule_dependent_gang_score(self) -> None:
        gy = RULE_PRESETS["guiyang"]
        tr = RULE_PRESETS["tongren"]

        res_gy = evaluate_hand_decision(EXAMPLE_HANDS["qingyise_gang"]["tiles"], rules=gy)
        self.assertEqual(res_gy["status"], "evaluated")
        self.assertEqual(res_gy["action"], "rush")
        self.assertEqual(res_gy["recommended_discard"], YAOJI)
        self.assertEqual(res_gy["routes"]["qingyise"]["suit"], "W")
        self.assertEqual(res_gy["routes"]["qingyise"]["suit_count"], 12)
        self.assertEqual(res_gy["routes"]["qingyise"]["shanten"], 1)
        self.assertEqual(len(res_gy["routes"]["concealed_gangs"]), 1)
        self.assertEqual(res_gy["routes"]["concealed_gangs"][0]["code"], "W2")
        self.assertEqual(res_gy["routes"]["concealed_gangs"][0]["immediate_score"], 3 * gy.gang_score)
        self.assertEqual(len(res_gy["top_discards"]), 4)
        self.assertEqual(res_gy["top_discards"][0]["code"], YAOJI)

        res_tr = evaluate_hand_decision(EXAMPLE_HANDS["qingyise_gang"]["tiles"], rules=tr)
        self.assertEqual(res_tr["routes"]["concealed_gangs"][0]["immediate_score"], 3 * tr.gang_score)

    def test_qingyise_protects_in_suit_chicken_from_being_rushed(self) -> None:
        # 12 Tiao tiles (including T1 Yaoji) + 2 off-suit tiles -> MUST keep T1 to protect Qingyise
        hand = [
            "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9",
            "T5", "T6", "T7", "W2", "B8",
        ]
        gy = RULE_PRESETS["guiyang"]  # Only T1 is fixed chicken
        res = evaluate_hand_decision(hand, rules=gy)
        self.assertEqual(res["action"], "hold")
        self.assertIn(res["recommended_discard"], {"W2", "B8"})
        self.assertTrue(res["chicken_options"][0]["hurts_qys"])
        self.assertIn(res["top_discards"][0]["code"], {"W2", "B8"})

    def test_no_chicken_hand_still_returns_full_routes_and_top4(self) -> None:
        # Zero fixed chickens under Guiyang (no T1)
        hand = [
            "W2", "W3", "W4", "W6", "W7", "W8",
            "B2", "B3", "B4", "B5", "B5", "B7", "T4", "T9",
        ]
        res = evaluate_hand_decision(hand, rules=RULE_PRESETS["guiyang"])
        self.assertEqual(res["status"], "no_chicken")
        self.assertEqual(res["action"], "efficiency")
        self.assertIsNotNone(res["recommended_discard"])
        self.assertEqual(len(res["top_discards"]), 4)
        self.assertIn("standard", res["routes"])
        self.assertIn("seven_pairs", res["routes"])
        self.assertIn("qingyise", res["routes"])
        self.assertIn("daduizi", res["routes"])

    def test_daduizi_and_dragon_seven_pairs_route_metrics(self) -> None:
        tr = RULE_PRESETS["tongren"]
        # 3 triplets + 2 pairs + 1 single = 0-shanten Daduizi
        ddz_hand = [
            "W1", "W1", "W1", "W4", "W4", "W4",
            "T5", "T5", "T5", "B2", "B2", "B7", "B7", "B9",
        ]
        rm_ddz = compute_route_metrics(_to_counts(ddz_hand), tr)
        self.assertEqual(rm_ddz["daduizi"]["shanten"], 0)
        self.assertEqual(rm_ddz["daduizi"]["base_score"], tr.daduizi_score)

        # 1 quad + 4 pairs + 2 singles = 1-shanten Dragon 7-Pairs -> dragon_note True
        lqd_hand = [
            "W3", "W3", "W3", "W3", "W6", "W6",
            "T2", "T2", "T8", "T8", "B4", "B4", "B9", "T5",
        ]
        rm_lqd = compute_route_metrics(_to_counts(lqd_hand), tr)
        self.assertEqual(rm_lqd["seven_pairs"]["name"], "龙七对")
        self.assertEqual(rm_lqd["seven_pairs"]["shanten"], 0)
        self.assertTrue(rm_lqd["concealed_gangs"][0]["dragon_note"])


if __name__ == "__main__":
    unittest.main()
