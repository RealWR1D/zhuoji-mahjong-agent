"""Unit tests for the universal natural-language agent router."""

from __future__ import annotations

import unittest

from engine.agent import handle_query, parse_cn_int
from engine.rules import RULE_PRESETS


class TestAgentRouter(unittest.TestCase):
    def test_chinese_numeral_parsing(self) -> None:
        self.assertEqual(parse_cn_int("两"), 2)
        self.assertEqual(parse_cn_int("五百"), 500)

    def test_rush_decision_switches_rule_when_guiyang_mentioned(self) -> None:
        res = handle_query("按贵阳规则，我手里有1张幺鸡该不该打冲锋鸡？", rules=RULE_PRESETS["tongren"])
        self.assertEqual(res["intent"], "rush_decision")
        self.assertIn("贵阳捉鸡", res["headline"])
        self.assertIn("+6 / -10", res["metrics"][2]["value"])

    def test_cross_rule_comparison_tongren_vs_guiyang(self) -> None:
        res = handle_query("铜仁规则和贵阳规则下，手里1张幺鸡冲锋和金鸡概率差多少？")
        self.assertEqual(res["intent"], "rule_compare")
        self.assertIn("8.51%", res["metrics"][0]["value"])
        self.assertIn("4.26%", res["metrics"][0]["value"])

    def test_dual_chicken_query(self) -> None:
        res = handle_query("手里有1张幺鸡和2张乌骨鸡，先打哪张更稳？")
        self.assertEqual(res["intent"], "dual_chicken_compare")
        self.assertIn("乌骨鸡", res["answer"])

    def test_flip_update_query(self) -> None:
        res = handle_query("桌面剩40张未知牌，9条出了3张，2条出了2张，金幺鸡概率还剩多少？")
        self.assertEqual(res["intent"], "flip_update")
        self.assertIn("7.50%", res["metrics"][0]["value"])

    def test_simulation_query(self) -> None:
        res = handle_query("帮我模拟500局对比有鸡就冲和两张才冲")
        self.assertEqual(res["intent"], "strategy_simulation")
        self.assertEqual(res["sync_action"]["params"]["n_rounds"], 500)

    def test_boundary_rejection(self) -> None:
        res = handle_query("我手里有5张幺鸡该不该打？")
        self.assertEqual(res["intent"], "boundary")
        res2 = handle_query("帮我算一下下一张摸什么牌")
        self.assertEqual(res2["intent"], "boundary")


if __name__ == "__main__":
    unittest.main()
