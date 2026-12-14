"""Unit tests for universal Monte Carlo simulator and statistical inference."""

from __future__ import annotations

import unittest

from engine.rules import RULE_PRESETS
from engine.simulation import run_strategy_experiment, t_critical


class TestTCritical(unittest.TestCase):
    def test_matches_course_chapter7_slide_values(self) -> None:
        self.assertAlmostEqual(t_critical(0.01, 7), 3.4995, places=3)
        self.assertAlmostEqual(t_critical(0.05, 20), 2.0860, places=3)
        self.assertAlmostEqual(t_critical(0.05, 5000), 1.9604, places=3)

    def test_invalid_t_params_raise(self) -> None:
        with self.assertRaises(ValueError):
            t_critical(1.2, 10)
        with self.assertRaises(ValueError):
            t_critical(0.05, 0)


class TestSimulationEngine(unittest.TestCase):
    def test_same_seed_is_strictly_reproducible(self) -> None:
        res1 = run_strategy_experiment(n_rounds=120, seed=2026, rules=RULE_PRESETS["tongren"])
        res2 = run_strategy_experiment(n_rounds=120, seed=2026, rules=RULE_PRESETS["tongren"])
        self.assertEqual(res1["data_source"], "simulation")
        self.assertEqual(res1["strategy_a"]["stats"]["mean"], res2["strategy_a"]["stats"]["mean"])
        self.assertEqual(res1["comparison"]["ci_low"], res2["comparison"]["ci_low"])

    def test_tongren_has_higher_variance_than_guiyang(self) -> None:
        tr = run_strategy_experiment(n_rounds=400, seed=2026, metric="chicken", rules=RULE_PRESETS["tongren"])
        gy = run_strategy_experiment(n_rounds=400, seed=2026, metric="chicken", rules=RULE_PRESETS["guiyang"])
        # Tongren has +/-1 flip, dual fixed chickens, rush=4/hold=2, gold x4 -> much higher std than Guiyang
        self.assertGreater(tr["strategy_a"]["stats"]["std"], gy["strategy_a"]["stats"]["std"] * 2.0)
        self.assertGreater(tr["strategy_a"]["gold_rate"], gy["strategy_a"]["gold_rate"])

    def test_histogram_area_and_ecdf_end(self) -> None:
        res = run_strategy_experiment(n_rounds=200, seed=42, metric="total")
        hist = res["strategy_a"]["histogram"]
        area = sum(bar["density"] * hist["bin_width"] for bar in hist["bars"])
        self.assertAlmostEqual(area, 1.0, places=9)
        self.assertAlmostEqual(res["strategy_a"]["ecdf"][-1]["fn"], 1.0, places=9)

    def test_uncalled_baoji_reduces_aggressive_chicken_mean(self) -> None:
        from engine.rules import ZhuojiRules

        r_on = RULE_PRESETS["tongren"]
        r_off = ZhuojiRules.from_dict({"preset_id": "tongren", "uncalled_baoji": False})
        sim_on = run_strategy_experiment(n_rounds=500, seed=2026, metric="chicken", rules=r_on)
        sim_off = run_strategy_experiment(n_rounds=500, seed=2026, metric="chicken", rules=r_off)
        self.assertGreater(sim_on["strategy_a"]["baoji_rate"], 0.05)
        self.assertEqual(sim_off["strategy_a"]["baoji_rate"], 0.0)
        self.assertLess(sim_on["strategy_a"]["stats"]["mean"], sim_off["strategy_a"]["stats"]["mean"])


if __name__ == "__main__":
    unittest.main()
