"""Zero-dependency local web server for the universal Guizhou Zhuoji Mahjong tool.

Usage:
    python app.py
    python app.py --port 8765 --no-browser
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from engine.agent import handle_query
from engine.exact_prob import (
    analyze_flip_probabilities,
    analyze_rush_chicken,
    compare_fixed_chickens,
    sample_one_flip,
    simulate_rush_trials,
)
from engine.hand_eval import (
    EXAMPLE_HANDS,
    deal_random_hand,
    evaluate_hand_decision,
)
from engine.rules import (
    ALL_TILES,
    FLIP_MODE_LABELS,
    RESPONSIBILITY_MODE_LABELS,
    RULE_PRESETS,
    ZhuojiRules,
    active_fixed_chickens,
    tile_label,
    tile_short_label,
)
from engine.simulation import STRATEGIES, run_strategy_experiment

WEB_DIR = Path(__file__).resolve().parent / "web"

MIME_OVERRIDES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".png": "image/png",
}


def _read_json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length_raw = handler.headers.get("Content-Length", "0")
    try:
        length = int(length_raw)
    except ValueError as exc:
        raise ValueError("非法的 Content-Length 请求头") from exc
    if length < 0 or length > 1_000_000:
        raise ValueError("请求体大小超出限制")
    if length == 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("请求体不是合法的 UTF-8 JSON 格式") from exc
    if not isinstance(parsed, dict):
        raise ValueError("JSON 请求体必须为对象")
    return parsed


def _send_json(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _send_static(handler: BaseHTTPRequestHandler, rel_path: str) -> None:
    target = (WEB_DIR / rel_path.lstrip("/")).resolve()
    try:
        target.relative_to(WEB_DIR.resolve())
    except ValueError:
        _send_json(handler, HTTPStatus.FORBIDDEN, {"error": "禁止访问目录外文件"})
        return

    if not target.is_file():
        _send_json(handler, HTTPStatus.NOT_FOUND, {"error": f"资源不存在: {rel_path}"})
        return

    content = target.read_bytes()
    ctype = (
        MIME_OVERRIDES.get(target.suffix.lower())
        or mimetypes.guess_type(str(target))[0]
        or "application/octet-stream"
    )
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(content)))
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    handler.wfile.write(content)


class ZhuojiRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static assets and universal Zhuoji probability APIs."""

    server_version = "GuizhouZhuojiAgent/2.0"

    def log_message(self, format: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            super().log_message(format, *args)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/rules":
            default_rules = RULE_PRESETS["guiyang"]
            _send_json(
                self,
                HTTPStatus.OK,
                {
                    "rules": default_rules.to_dict(),
                    "presets": {k: v.to_dict() for k, v in RULE_PRESETS.items()},
                    "flip_modes": [
                        {"id": k, "label": v} for k, v in FLIP_MODE_LABELS.items()
                    ],
                    "responsibility_modes": [
                        {"id": k, "label": v} for k, v in RESPONSIBILITY_MODE_LABELS.items()
                    ],
                    "tiles": [
                        {
                            "code": code,
                            "short_label": tile_short_label(code),
                            "label": tile_label(code, default_rules),
                            "is_fixed": code in active_fixed_chickens(default_rules),
                        }
                        for code in ALL_TILES
                    ],
                    "strategies": list(STRATEGIES.values()),
                    "example_hands": list(EXAMPLE_HANDS.values()),
                },
            )
            return

        if path == "/api/health":
            _send_json(self, HTTPStatus.OK, {"status": "ok"})
            return

        if path == "/" or path == "":
            _send_static(self, "index.html")
            return

        if path.startswith("/api/"):
            _send_json(self, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "该接口请使用 POST 方法"})
            return

        _send_static(self, path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = _read_json_body(self)
            rules = ZhuojiRules.from_dict(body.get("rules"))

            if path == "/api/rush":
                result = analyze_rush_chicken(
                    chicken_code=str(body.get("chicken_code", "T1")),
                    hand_copies=int(body.get("hand_copies", 1)),
                    visible_chicken=int(body.get("visible_chicken", 0)),
                    visible_triggers=int(body.get("visible_triggers", 0)),
                    unseen_total=int(body.get("unseen_total", 94)),
                    opponent_hand_size=int(body.get("opponent_hand_size", 13)),
                    self_call_prob=float(body.get("self_call_prob", 1.0)),
                    opp_call_prob=float(body.get("opp_call_prob", 1.0)),
                    opp_peng_prob=float(body.get("opp_peng_prob", 1.0)),
                    rules=rules,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/rush/trial":
                seed_raw = body.get("seed")
                seed_val = int(seed_raw) if seed_raw is not None else None
                result = simulate_rush_trials(
                    chicken_code=str(body.get("chicken_code", "T1")),
                    hand_copies=int(body.get("hand_copies", 1)),
                    visible_chicken=int(body.get("visible_chicken", 0)),
                    visible_triggers=int(body.get("visible_triggers", 0)),
                    unseen_total=int(body.get("unseen_total", 94)),
                    opponent_hand_size=int(body.get("opponent_hand_size", 13)),
                    self_call_prob=float(body.get("self_call_prob", 1.0)),
                    opp_call_prob=float(body.get("opp_call_prob", 1.0)),
                    opp_peng_prob=float(body.get("opp_peng_prob", 1.0)),
                    count=int(body.get("count", 1)),
                    rules=rules,
                    seed=seed_val,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/compare":
                result = compare_fixed_chickens(
                    yaoji_hand=int(body.get("yaoji_hand", 1)),
                    wuguji_hand=int(body.get("wuguji_hand", 2)),
                    yaoji_visible=int(body.get("yaoji_visible", 0)),
                    wuguji_visible=int(body.get("wuguji_visible", 0)),
                    yaoji_visible_triggers=int(body.get("yaoji_visible_triggers", 0)),
                    wuguji_visible_triggers=int(body.get("wuguji_visible_triggers", 0)),
                    unseen_total=int(body.get("unseen_total", 94)),
                    self_call_prob=float(body.get("self_call_prob", 1.0)),
                    opp_call_prob=float(body.get("opp_call_prob", 1.0)),
                    rules=rules,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/flip":
                result = analyze_flip_probabilities(
                    visible_counts=body.get("visible_counts"),
                    held_counts=body.get("held_counts"),
                    rushed_codes=body.get("rushed_codes"),
                    rules=rules,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/flip/draw":
                seed_raw = body.get("seed")
                seed_val = int(seed_raw) if seed_raw is not None else None
                result = sample_one_flip(
                    visible_counts=body.get("visible_counts"),
                    rules=rules,
                    seed=seed_val,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/hand/evaluate":
                result = evaluate_hand_decision(
                    hand_tiles=body.get("hand_tiles", []),
                    visible_counts=body.get("visible_counts"),
                    unseen_total=int(body.get("unseen_total", 94)),
                    opp_call_prob=float(body.get("opp_call_prob", 0.75)),
                    opp_peng_prob=float(body.get("opp_peng_prob", 1.0)),
                    rules=rules,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/hand/deal":
                seed_raw = body.get("seed")
                seed_val = int(seed_raw) if seed_raw is not None else None
                result = deal_random_hand(
                    rules=rules,
                    require_fixed=bool(body.get("require_fixed", True)),
                    seed=seed_val,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/simulate":
                result = run_strategy_experiment(
                    strategy_a=str(body.get("strategy_a", "aggressive")),
                    strategy_b=str(body.get("strategy_b", "selective")),
                    n_rounds=int(body.get("n_rounds", 500)),
                    confidence=float(body.get("confidence", 0.95)),
                    seed=int(body.get("seed", 2026)),
                    metric=str(body.get("metric", "chicken")),
                    rules=rules,
                )
                _send_json(self, HTTPStatus.OK, result)
                return

            if path == "/api/chat":
                message = str(body.get("message", ""))
                result = handle_query(message, rules=rules)
                _send_json(self, HTTPStatus.OK, result)
                return

            _send_json(self, HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
        except (ValueError, TypeError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover
            _send_json(self, HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"内部计算错误: {exc}"})


def create_server(host: str = "127.0.0.1", port: int = 8765, verbose: bool = False) -> ThreadingHTTPServer:
    if port == 0:
        srv = ThreadingHTTPServer((host, 0), ZhuojiRequestHandler)
        setattr(srv, "verbose", verbose)
        return srv

    last_err: OSError | None = None
    for candidate in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer((host, candidate), ZhuojiRequestHandler)
            setattr(srv, "verbose", verbose)
            return srv
        except OSError as exc:
            last_err = exc
    raise OSError(f"无法绑定端口 {port}-{port + 19}: {last_err}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="贵州捉鸡麻将概率计算本地服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（默认 8765）")
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动打开浏览器")
    parser.add_argument("--verbose", action="store_true", help="输出每条 HTTP 请求日志")
    args = parser.parse_args(argv)

    server = create_server(args.host, args.port, verbose=args.verbose)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}"
    print(f"贵州捉鸡麻将概率计算工具已启动：{url}")
    print("按 Ctrl+C 停止服务。")

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已安全停止。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
