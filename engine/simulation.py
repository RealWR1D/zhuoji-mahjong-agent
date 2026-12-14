"""Universal Monte Carlo simulation and statistical inference engine.

Uses only the Python standard library to simulate physical 108-tile without-
replacement dealing under any `ZhuojiRules` configuration (Tongren, Guiyang,
Zunyi, or custom local rules), and computes Chapter 5-7 statistics with calm,
plain-language summaries.
"""

from __future__ import annotations

import math
import random
from typing import Any

from .rules import (
    ALL_TILES,
    FLIP_MODE_LABELS,
    RULE_PRESETS,
    ZhuojiRules,
    active_fixed_chickens,
    flip_chickens_for,
)

STRATEGIES: dict[str, dict[str, str]] = {
    "aggressive": {
        "id": "aggressive",
        "name": "有鸡即冲",
        "short_name": "有鸡即冲（≥1 张）",
        "description": "持有 1 张及以上固定鸡即优先打出冲锋。",
    },
    "selective": {
        "id": "selective",
        "name": "双鸡才冲",
        "short_name": "双鸡才冲（≥2 张）",
        "description": "同种固定鸡持有 2 张及以上才打出冲锋，单张留手。",
    },
    "conservative": {
        "id": "conservative",
        "name": "始终留手",
        "short_name": "始终留手",
        "description": "不主动打冲锋鸡，仅保留手牌鸡分与自然翻牌鸡。",
    },
}


def _normal_pdf(z: float) -> float:
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _normal_quantile(p: float) -> float:
    if not (0.0 < p < 1.0):
        raise ValueError("分位数概率必须在 (0, 1) 内")
    if p == 0.5:
        return 0.0
    sign = 1.0 if p > 0.5 else -1.0
    target = p if p > 0.5 else 1.0 - p
    lo, hi = 0.0, 10.0
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if _normal_cdf(mid) < target:
            lo = mid
        else:
            hi = mid
    return sign * 0.5 * (lo + hi)


def _student_t_pdf(x: float, df: int) -> float:
    log_c = (
        math.lgamma(0.5 * (df + 1))
        - math.lgamma(0.5 * df)
        - 0.5 * math.log(df * math.pi)
    )
    return math.exp(log_c - 0.5 * (df + 1) * math.log1p((x * x) / df))


def _student_t_half_cdf(x: float, df: int, panels: int = 240) -> float:
    if x <= 0.0:
        return 0.0
    if panels % 2 == 1:
        panels += 1
    h = x / panels
    total = _student_t_pdf(0.0, df) + _student_t_pdf(x, df)
    for i in range(1, panels):
        weight = 4.0 if i % 2 == 1 else 2.0
        total += weight * _student_t_pdf(i * h, df)
    return total * h / 3.0


def t_critical(alpha_two_tailed: float, df: int) -> float:
    """Return upper (alpha/2) Student-t critical value using pure stdlib math."""
    if not (0.0 < alpha_two_tailed < 1.0):
        raise ValueError("显著性水平 alpha 必须在 (0, 1) 之间")
    if df < 1:
        raise ValueError("自由度 df 必须为正整数")

    p_upper = 1.0 - 0.5 * alpha_two_tailed
    if df >= 1000:
        z = _normal_quantile(p_upper)
        z2 = z * z
        return (
            z
            + (z * (z2 + 1.0)) / (4.0 * df)
            + (z * (5.0 * z2 * z2 + 16.0 * z2 + 3.0)) / (96.0 * df * df)
        )

    target_half = 0.5 * (1.0 - alpha_two_tailed)
    lo = 0.0
    hi = max(2.0, _normal_quantile(p_upper) * 1.5)
    while _student_t_half_cdf(hi, df) < target_half:
        hi *= 2.0
        if hi > 1e6:
            break

    for _ in range(55):
        mid = 0.5 * (lo + hi)
        if _student_t_half_cdf(mid, df) < target_half:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _build_deck() -> list[str]:
    deck: list[str] = []
    for tile in ALL_TILES:
        deck.extend((tile, tile, tile, tile))
    return deck


def _sample_hand_base_score(
    rng: random.Random, has_gang: bool, is_self_draw: bool, is_repao: bool, rules: ZhuojiRules
) -> tuple[int, str]:
    u = rng.random()
    if not has_gang and not is_self_draw and not is_repao:
        if u < 0.50:
            return rules.daduizi_score, "大对子"
        if u < 0.72:
            return rules.qingyise_score, "清一色"
        if u < 0.90:
            return rules.qidui_score, "小七对"
        if u < 0.985:
            return rules.longqidui_score, "地龙/龙七对"
        return rules.shuanglong_score, "双龙"

    if u < 0.72:
        return rules.pinghu_score, "平胡"
    if u < 0.85:
        return rules.daduizi_score, "大对子"
    if u < 0.92:
        return rules.qingyise_score, "清一色"
    if u < 0.975:
        return rules.qidui_score, "小七对"
    if u < 0.996:
        return rules.longqidui_score, "地龙/龙七对"
    return rules.shuanglong_score, "双龙"


def _resp_extra_unit(rules: ZhuojiRules) -> int:
    if rules.responsibility_mode == "sideways_one":
        return rules.fixed_rush
    if rules.responsibility_mode == "double_penalty":
        return 2 * rules.fixed_rush
    return 0


def simulate_single_round(
    strategy: str,
    rng: random.Random,
    rules: ZhuojiRules,
    base_deck: list[str],
    call_prob: float = 0.78,
) -> dict[str, Any]:
    """Simulate one physical 108-tile round for Seat 0 under `rules`."""
    deck = base_deck.copy()
    rng.shuffle(deck)

    hands: list[list[str]] = [
        deck[0:14],
        deck[14:27],
        deck[27:40],
        deck[40:53],
    ]
    flipped_tile = deck[53]
    flip_set = set(flip_chickens_for(flipped_tile, rules))
    enabled_fixed = active_fixed_chickens(rules)
    gold_flags = {fx: (fx in flip_set) for fx in enabled_fixed}

    is_draw = rng.random() < 0.10
    winner = -1 if is_draw else rng.randrange(4)
    has_call = [
        True if (not is_draw and seat == winner) else (rng.random() < call_prob)
        for seat in range(4)
    ]

    gang_net = 0
    seat_has_gang = [False, False, False, False]
    for seat in range(4):
        if rng.random() < 0.18:
            seat_has_gang[seat] = True
            if rng.random() < 0.50:
                victim = (seat + rng.randint(1, 3)) % 4
                if seat == 0:
                    gang_net += rules.gang_score
                elif victim == 0:
                    gang_net -= rules.gang_score
            else:
                if seat == 0:
                    gang_net += 3 * rules.gang_score
                else:
                    gang_net -= rules.gang_score

    hand_net = 0
    hand_type = "黄庄"
    if not is_draw:
        is_self_draw = rng.random() < 0.42
        is_repao = (not is_self_draw) and (rng.random() < 0.06)
        base_pts, hand_type = _sample_hand_base_score(
            rng, seat_has_gang[winner], is_self_draw, is_repao, rules
        )
        baoting_extra = rules.baoting_bonus if (rules.baoting_bonus > 0 and rng.random() < 0.06) else 0
        win_pts = base_pts + baoting_extra

        if is_self_draw:
            if winner == 0:
                hand_net += 3 * win_pts
            else:
                hand_net -= win_pts
        else:
            loser = (winner + rng.randint(1, 3)) % 4
            if winner == 0:
                hand_net += win_pts
            elif loser == 0:
                hand_net -= win_pts

    chicken_net = 0
    resp_triggered = False
    baoji_triggered = False
    extra_pen = _resp_extra_unit(rules)
    baoji_active = bool(rules.require_call_for_chicken and rules.uncalled_baoji)

    for fixed in enabled_fixed:
        counts = [hand.count(fixed) for hand in hands]
        mult = rules.gold_multiplier if gold_flags[fixed] else 1

        seat0_rushes = (
            (strategy == "aggressive" and counts[0] >= 1)
            or (strategy == "selective" and counts[0] >= 2)
        )

        peng_seat: int | None = None
        if seat0_rushes:
            for opp in (1, 2, 3):
                if counts[opp] >= 2:
                    peng_seat = opp
                    break

        if seat0_rushes and peng_seat is not None:
            resp_triggered = True
            counts[0] -= 1
            if (not rules.require_call_for_chicken) or has_call[peng_seat]:
                chicken_net -= (extra_pen + 2 * rules.fixed_hold) * mult
            if counts[0] > 0 and ((not rules.require_call_for_chicken) or has_call[0]):
                chicken_net += 3 * counts[0] * rules.fixed_hold * mult
            for opp in (1, 2, 3):
                if opp == peng_seat:
                    continue
                if counts[opp] > 0 and ((not rules.require_call_for_chicken) or has_call[opp]):
                    chicken_net -= counts[opp] * rules.fixed_hold * mult
        elif seat0_rushes and peng_seat is None:
            if (not rules.require_call_for_chicken) or has_call[0]:
                chicken_net += 3 * (rules.fixed_rush + (counts[0] - 1) * rules.fixed_hold) * mult
            elif baoji_active:
                # Uncalled Baoji: discarded rush copy reverse-pays fixed_rush*mult to each called opponent;
                # remaining held copies simply expire (0 pts).
                called_opps = sum(1 for opp in (1, 2, 3) if has_call[opp])
                if called_opps > 0:
                    baoji_triggered = True
                    chicken_net -= called_opps * rules.fixed_rush * mult
            for opp in (1, 2, 3):
                if counts[opp] > 0 and ((not rules.require_call_for_chicken) or has_call[opp]):
                    chicken_net -= counts[opp] * rules.fixed_hold * mult
        else:
            opp_rusher: int | None = None
            for opp in (1, 2, 3):
                if counts[opp] >= 1 and rng.random() < 0.60:
                    opp_rusher = opp
                    break

            if opp_rusher is not None:
                if counts[0] >= 2:
                    counts[opp_rusher] -= 1
                    if (not rules.require_call_for_chicken) or has_call[0]:
                        sideways_other = rules.fixed_hold if rules.responsibility_mode != "none" else 0
                        chicken_net += (
                            (extra_pen + 2 * rules.fixed_hold)
                            + 2 * (sideways_other + 2 * rules.fixed_hold)
                        ) * mult
                        if counts[0] > 2:
                            chicken_net += 3 * (counts[0] - 2) * rules.fixed_hold * mult
                    for opp in (1, 2, 3):
                        if counts[opp] > 0 and ((not rules.require_call_for_chicken) or has_call[opp]):
                            chicken_net -= counts[opp] * rules.fixed_hold * mult
                else:
                    other_penger: int | None = None
                    for opp in (1, 2, 3):
                        if opp != opp_rusher and counts[opp] >= 2:
                            other_penger = opp
                            break
                    if (not rules.require_call_for_chicken) or has_call[0]:
                        chicken_net += 3 * counts[0] * rules.fixed_hold * mult
                    if other_penger is not None:
                        counts[opp_rusher] -= 1
                        if (not rules.require_call_for_chicken) or has_call[other_penger]:
                            sideways_other = rules.fixed_hold if rules.responsibility_mode != "none" else 0
                            chicken_net -= (sideways_other + 2 * rules.fixed_hold) * mult
                        for opp in (1, 2, 3):
                            if opp != other_penger and counts[opp] > 0:
                                if (not rules.require_call_for_chicken) or has_call[opp]:
                                    chicken_net -= counts[opp] * rules.fixed_hold * mult
                    else:
                        if (not rules.require_call_for_chicken) or has_call[opp_rusher]:
                            chicken_net -= (rules.fixed_rush + (counts[opp_rusher] - 1) * rules.fixed_hold) * mult
                        elif baoji_active and has_call[0]:
                            # Symmetric Baoji: uncalled opponent who rushed pays seat 0 if seat 0 called
                            chicken_net += rules.fixed_rush * mult
                        for opp in (1, 2, 3):
                            if opp != opp_rusher and counts[opp] > 0:
                                if (not rules.require_call_for_chicken) or has_call[opp]:
                                    chicken_net -= counts[opp] * rules.fixed_hold * mult
            else:
                if (not rules.require_call_for_chicken) or has_call[0]:
                    chicken_net += 3 * counts[0] * rules.fixed_hold * mult
                for opp in (1, 2, 3):
                    if counts[opp] > 0 and ((not rules.require_call_for_chicken) or has_call[opp]):
                        chicken_net -= counts[opp] * rules.fixed_hold * mult

    if not is_draw:
        enabled_set = set(enabled_fixed)
        for ck_tile in flip_set:
            if ck_tile in enabled_set:
                continue
            c0 = hands[0].count(ck_tile)
            if c0 > 0 and ((not rules.require_call_for_chicken) or has_call[0]):
                chicken_net += 3 * c0 * rules.plain_chicken
            for opp in (1, 2, 3):
                co = hands[opp].count(ck_tile)
                if co > 0 and ((not rules.require_call_for_chicken) or has_call[opp]):
                    chicken_net -= co * rules.plain_chicken

    total_net = hand_net + gang_net + chicken_net
    return {
        "total_net": total_net,
        "chicken_net": chicken_net,
        "hand_net": hand_net,
        "gang_net": gang_net,
        "any_gold": any(gold_flags.values()),
        "resp_triggered": resp_triggered,
        "baoji_triggered": baoji_triggered,
        "hand_type": hand_type,
    }


def _summarize_sample(values: list[float], confidence: float) -> dict[str, Any]:
    n = len(values)
    mean = sum(values) / n
    sq_dev = sum((x - mean) ** 2 for x in values)
    s2_unbiased = sq_dev / (n - 1) if n > 1 else 0.0
    s2_mle = sq_dev / n
    s_unbiased = math.sqrt(s2_unbiased)

    sorted_vals = sorted(values)
    mid = n // 2
    median = (
        sorted_vals[mid]
        if n % 2 == 1
        else 0.5 * (sorted_vals[mid - 1] + sorted_vals[mid])
    )
    sample_range = sorted_vals[-1] - sorted_vals[0]

    if s_unbiased > 1e-12:
        m3 = sum((x - mean) ** 3 for x in values) / n
        skewness = m3 / (s_unbiased ** 3)
    else:
        skewness = 0.0

    alpha = 1.0 - confidence
    t_crit = t_critical(alpha, n - 1)
    se = s_unbiased / math.sqrt(n)
    half_width = t_crit * se

    return {
        "n": n,
        "mean": mean,
        "variance_unbiased": s2_unbiased,
        "variance_mle": s2_mle,
        "std": s_unbiased,
        "median": median,
        "min": sorted_vals[0],
        "max": sorted_vals[-1],
        "range": sample_range,
        "skewness": skewness,
        "se": se,
        "t_critical": t_crit,
        "ci_low": mean - half_width,
        "ci_high": mean + half_width,
        "ci_half_width": half_width,
    }


def _build_histogram(values: list[float], bins: int = 16) -> dict[str, Any]:
    n = len(values)
    lo = min(values)
    hi = max(values)
    if hi - lo < 1e-9:
        lo -= 1.0
        hi += 1.0
    a = math.floor(lo - 0.5)
    b = math.ceil(hi + 0.5)
    width = (b - a) / bins
    counts = [0] * bins
    for x in values:
        idx = int((x - a) / width)
        idx = max(0, min(bins - 1, idx))
        counts[idx] += 1

    bars = []
    for i, cnt in enumerate(counts):
        left = a + i * width
        right = left + width
        bars.append(
            {
                "left": left,
                "right": right,
                "mid": 0.5 * (left + right),
                "count": cnt,
                "frequency": cnt / n,
                "density": cnt / (n * width),
            }
        )
    return {"min": a, "max": b, "bin_width": width, "bars": bars}


def _build_ecdf(values: list[float], max_points: int = 80) -> list[dict[str, float]]:
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    unique_steps: list[tuple[float, float]] = []
    i = 0
    while i < n:
        v = sorted_vals[i]
        j = i + 1
        while j < n and sorted_vals[j] == v:
            j += 1
        unique_steps.append((v, j / n))
        i = j

    if len(unique_steps) <= max_points:
        return [{"x": x, "fn": fn} for x, fn in unique_steps]

    stride = len(unique_steps) / max_points
    sampled = [unique_steps[int(k * stride)] for k in range(max_points - 1)]
    sampled.append(unique_steps[-1])
    return [{"x": x, "fn": fn} for x, fn in sampled]


def _build_lln_series(values: list[float], max_points: int = 120) -> list[dict[str, float]]:
    n = len(values)
    if n <= max_points:
        indices = list(range(1, n + 1))
    else:
        indices = sorted(
            {
                1,
                n,
                *[max(1, min(n, int(round(1 + (n - 1) * (k / (max_points - 1)))))) for k in range(max_points)],
            }
        )

    running = 0.0
    out: list[dict[str, float]] = []
    idx_pos = 0
    for step, x in enumerate(values, start=1):
        running += x
        if idx_pos < len(indices) and step == indices[idx_pos]:
            out.append({"k": step, "cum_mean": running / step})
            idx_pos += 1
    return out


def _build_clt_demo(
    population_sample: list[float],
    rng: random.Random,
    replications: int = 300,
) -> dict[str, Any]:
    pop_n = len(population_sample)
    mu = sum(population_sample) / pop_n
    var = sum((x - mu) ** 2 for x in population_sample) / pop_n
    sigma = math.sqrt(var) if var > 1e-12 else 1.0

    bins = 14
    z_min, z_max = -3.5, 3.5
    width = (z_max - z_min) / bins

    def _run_size(m: int) -> list[dict[str, float]]:
        counts = [0] * bins
        for _ in range(replications):
            s = sum(population_sample[rng.randrange(pop_n)] for _ in range(m)) / m
            z = (s - mu) / (sigma / math.sqrt(m))
            if z_min <= z < z_max:
                idx = int((z - z_min) / width)
                counts[idx] += 1
        out = []
        for i, c in enumerate(counts):
            left = z_min + i * width
            right = left + width
            mid = 0.5 * (left + right)
            out.append(
                {
                    "left": left,
                    "right": right,
                    "mid": mid,
                    "density": c / (replications * width),
                    "normal_pdf": _normal_pdf(mid),
                }
            )
        return out

    return {
        "replications": replications,
        "z_min": z_min,
        "z_max": z_max,
        "bin_width": width,
        "n10_bars": _run_size(10),
        "n50_bars": _run_size(50),
    }


def run_strategy_experiment(
    strategy_a: str = "aggressive",
    strategy_b: str = "selective",
    n_rounds: int = 500,
    confidence: float = 0.95,
    seed: int = 2026,
    metric: str = "chicken",
    rules: ZhuojiRules | None = None,
) -> dict[str, Any]:
    """Run reproducible A/B Monte Carlo simulation under any `ZhuojiRules`."""
    r = rules or RULE_PRESETS["tongren"]
    if strategy_a not in STRATEGIES or strategy_b not in STRATEGIES:
        raise ValueError(f"打法名称须属于 {list(STRATEGIES.keys())}")
    if not isinstance(n_rounds, int) or not (20 <= n_rounds <= 10000):
        raise ValueError("模拟局数应在 20 到 10000 局之间")
    if not (0.50 <= float(confidence) <= 0.999):
        raise ValueError("置信水平应在 0.50 到 0.999 之间")
    if metric not in ("chicken", "total"):
        raise ValueError("统计口径仅支持 'chicken'（仅看鸡分）或 'total'（整局总分）")

    rng_a = random.Random(int(seed))
    rng_b = random.Random(int(seed) + 100003)
    rng_clt = random.Random(int(seed) + 200009)
    base_deck = _build_deck()

    key = "chicken_net" if metric == "chicken" else "total_net"

    rounds_a = [simulate_single_round(strategy_a, rng_a, r, base_deck) for _ in range(n_rounds)]
    rounds_b = [simulate_single_round(strategy_b, rng_b, r, base_deck) for _ in range(n_rounds)]

    vals_a = [float(item[key]) for item in rounds_a]
    vals_b = [float(item[key]) for item in rounds_b]

    stats_a = _summarize_sample(vals_a, confidence)
    stats_b = _summarize_sample(vals_b, confidence)

    diff_mean = stats_a["mean"] - stats_b["mean"]
    df_pooled = 2 * n_rounds - 2
    s_w = math.sqrt(
        ((n_rounds - 1) * stats_a["variance_unbiased"] + (n_rounds - 1) * stats_b["variance_unbiased"])
        / df_pooled
    )
    se_diff = s_w * math.sqrt(2.0 / n_rounds)
    alpha = 1.0 - confidence
    t_crit_diff = t_critical(alpha, df_pooled)
    diff_half = t_crit_diff * se_diff
    diff_low = diff_mean - diff_half
    diff_high = diff_mean + diff_half
    contains_zero = diff_low <= 0.0 <= diff_high

    var_ratio = (
        stats_a["variance_unbiased"] / stats_b["variance_unbiased"]
        if stats_b["variance_unbiased"] > 1e-12
        else 1.0
    )

    gold_rate_a = sum(1 for item in rounds_a if item["any_gold"]) / n_rounds
    resp_rate_a = sum(1 for item in rounds_a if item["resp_triggered"]) / n_rounds
    resp_rate_b = sum(1 for item in rounds_b if item["resp_triggered"]) / n_rounds
    baoji_rate_a = sum(1 for item in rounds_a if item["baoji_triggered"]) / n_rounds
    baoji_rate_b = sum(1 for item in rounds_b if item["baoji_triggered"]) / n_rounds

    if contains_zero:
        plain_conclusion = (
            f"在{r.preset_name}规则下各模拟 {n_rounds} 局，两种打法场均差 {diff_mean:+.2f} 分，"
            f"95% 置信区间（{diff_low:+.2f} 到 {diff_high:+.2f}）跨过了 0。"
            "说明这个局数里随机起伏仍然盖过了打法差异，暂时看不出谁更占优。"
        )
    else:
        winner_name = (
            STRATEGIES[strategy_a]["name"]
            if diff_mean > 0
            else STRATEGIES[strategy_b]["name"]
        )
        plain_conclusion = (
            f"在{r.preset_name}规则下各模拟 {n_rounds} 局，两种打法场均差 {diff_mean:+.2f} 分，"
            f"95% 置信区间（{diff_low:+.2f} 到 {diff_high:+.2f}）没有跨过 0，“{winner_name}”表现出较稳定的平均优势。"
        )

    ci_caution = (
        f"这里的 {int(round(confidence*100))}% 置信区间是指：按同样方式反复做很多次独立模拟，"
        f"大约有 {int(round(confidence*100))}% 的区间会包含真实的平均收益差（随机的是每次抽样算出的区间，真实差值本身是固定的）。"
    )

    return {
        "data_source": "simulation",
        "data_source_label": f"模拟数据（{r.preset_name} · {FLIP_MODE_LABELS[r.flip_mode]} · seed = {seed}）",
        "rules_name": r.preset_name,
        "metric": metric,
        "metric_label": "仅看鸡分（分/局）" if metric == "chicken" else "整局总分（含大番与杠）",
        "n_rounds": n_rounds,
        "confidence": confidence,
        "seed": seed,
        "strategy_a": {
            **STRATEGIES[strategy_a],
            "stats": stats_a,
            "gold_rate": gold_rate_a,
            "resp_rate": resp_rate_a,
            "baoji_rate": baoji_rate_a,
            "histogram": _build_histogram(vals_a, bins=16),
            "ecdf": _build_ecdf(vals_a),
            "lln_series": _build_lln_series(vals_a),
        },
        "strategy_b": {
            **STRATEGIES[strategy_b],
            "stats": stats_b,
            "resp_rate": resp_rate_b,
            "baoji_rate": baoji_rate_b,
            "lln_series": _build_lln_series(vals_b),
        },
        "comparison": {
            "diff_mean": diff_mean,
            "pooled_std": s_w,
            "se_diff": se_diff,
            "df": df_pooled,
            "t_critical": t_crit_diff,
            "ci_low": diff_low,
            "ci_high": diff_high,
            "contains_zero": contains_zero,
            "variance_ratio": var_ratio,
            "interpretation": plain_conclusion,
            "ci_caution": ci_caution,
        },
        "clt_demo": _build_clt_demo(vals_a, rng_clt, replications=300),
        "chapter_refs": [
            "第 5 章：大数定律与中心极限定理",
            "第 6 章：密度直方图与经验分布函数",
            "第 7 章：点估计（无偏 s² 与矩估计 s*²）与两总体均值差 t 置信区间",
        ],
    }
