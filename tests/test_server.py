"""Integration tests for the universal local HTTP server and JSON APIs."""

from __future__ import annotations

import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import create_server


class TestLocalServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8")
        req = Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_get_rules_returns_presets_and_modes(self) -> None:
        with urlopen(f"{self.base_url}/api/rules", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("tongren", data["presets"])
            self.assertIn("guiyang", data["presets"])
            self.assertIn("zunyi", data["presets"])
            self.assertEqual(len(data["flip_modes"]), 4)
            self.assertEqual(len(data["responsibility_modes"]), 3)

    def test_universal_rule_override_over_http(self) -> None:
        st, rush_tr = self._post_json(
            "/api/rush",
            {
                "chicken_code": "T1",
                "hand_copies": 1,
                "rules": {"preset_id": "tongren"},
            },
        )
        self.assertEqual(st, 200)
        self.assertIn("plain_summary", rush_tr)
        self.assertIn("vignette", rush_tr)
        self.assertEqual(rush_tr["moments"]["worst_case_delta"], -40)

        st, rush_gy = self._post_json(
            "/api/rush",
            {
                "chicken_code": "T1",
                "hand_copies": 1,
                "rules": {"preset_id": "guiyang"},
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(rush_gy["moments"]["worst_case_delta"], -10)
        self.assertAlmostEqual(rush_gy["probabilities"]["gold_prior"], 4 / 94, places=6)

        st, draw = self._post_json(
            "/api/flip/draw",
            {
                "visible_counts": {"T9": 4},
                "seed": 42,
                "rules": {"preset_id": "tongren"},
            },
        )
        self.assertEqual(st, 200)
        self.assertNotEqual(draw["flipped_code"], "T9")
        self.assertEqual(draw["unseen_pool_size"], 104)

        st, trial = self._post_json(
            "/api/rush/trial",
            {
                "chicken_code": "T1",
                "hand_copies": 1,
                "count": 10,
                "seed": 2026,
                "rules": {"preset_id": "tongren"},
            },
        )
        self.assertEqual(st, 200)
        self.assertTrue(trial["is_simulated"])
        self.assertEqual(len(trial["trials"]), 10)

        st, dealt = self._post_json("/api/hand/deal", {"seed": 2026, "rules": {"preset_id": "tongren"}})
        self.assertEqual(st, 200)
        self.assertEqual(len(dealt["tiles"]), 14)

        st, eval_res = self._post_json(
            "/api/hand/evaluate",
            {"hand_tiles": dealt["tiles"], "rules": {"preset_id": "tongren"}},
        )
        self.assertEqual(st, 200)
        self.assertIn(eval_res["status"], ("evaluated", "already_win", "no_chicken"))

    def test_static_assets_and_traversal_guard(self) -> None:
        for asset in ("/", "/styles.css", "/tiles.js", "/charts.js", "/app.js"):
            with urlopen(f"{self.base_url}{asset}", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")
                self.assertGreater(len(body), 100)
                if asset == "/":
                    self.assertIn("id=\"hand-entry-panel\"", body)
                    self.assertIn("id=\"hand-rack-tray\"", body)
                    self.assertIn("id=\"outcome-bar\"", body)
                    self.assertIn("id=\"btn-trial-1\"", body)
                    self.assertIn("id=\"panel-flip\"", body)
                    self.assertIn("id=\"panel-sim\"", body)
                    self.assertIn("id=\"panel-ask\"", body)

        try:
            with urlopen(f"{self.base_url}/../app.py", timeout=5) as resp:
                self.fail(f"Expected 403/404 for traversal, got {resp.status}")
        except HTTPError as err:
            self.assertIn(err.code, (403, 404))

    def test_invalid_payload_returns_400(self) -> None:
        st, err = self._post_json("/api/rush", {"chicken_code": "B8", "rules": {"preset_id": "guiyang"}})
        self.assertEqual(st, 400)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
