"""Universal exact combinatorics, conditional probability, and expectation engine.

Adapts dynamically to any `ZhuojiRules` configuration (Tongren, Guiyang, Zunyi,
or custom flip modes, wrap-around, fixed chickens, and responsibility modes).
Produces both plain-language surface summaries and calm, textbook-aligned deep
explanations covering Chapters 2, 3, and 5.
"""

from __future__ import annotations

import math
import random
from typing import Any

from .rules import (
    ALL_TILES,
    FLIP_MODE_LABELS,
    RESPONSIBILITY_MODE_LABELS,
    RULE_PRESETS,
    WUGUJI,
    YAOJI,
    ZhuojiRules,
    active_fixed_chickens,
    flip_chickens_for,
    is_gold_trigger,
    parse_tile,
    tile_label,
    tile_short_label,
    trigger_tiles_for,
)


def _comb(n: int, k: int) -> int:
    if k < 0 or k > n:
        return 0
    return math.comb(n, k)


def _responsibility_extra_penalty(rules: ZhuojiRules) -> int:
    """Extra points paid to the Peng'ing opponent per unit multiplier M."""
    if rules.responsibility_mode == "sideways_one":
        return rules.fixed_rush
    if rules.responsibility_mode == "double_penalty":
        return 2 * rules.fixed_rush
    return 0


def analyze_rush_chicken(
    chicken_code: str = YAOJI,
    hand_copies: int = 1,
    visible_chicken: int = 0,
    visible_triggers: int = 0,
    unseen_total: int = 94,
    opponent_hand_size: int = 13,
    self_call_prob: float = 1.0,
    opp_call_prob: float = 1.0,
    opp_peng_prob: float = 1.0,
    rules: ZhuojiRules | None = None,
) -> dict[str, Any]:
    """Compute exact Rush Chicken vs. Hold metrics under any `ZhuojiRules`."""
    r = rules or RULE_PRESETS["tongren"]
    c_code = chicken_code.strip().upper()
    enabled = active_fixed_chickens(r)
    if not enabled:
        raise ValueError("当前规则未启用任何固定鸡（幺鸡或乌骨鸡），请在规则设置中至少开启一种")
    if c_code not in enabled:
        raise ValueError(
            f"当前规则（{r.preset_name}）未启用{tile_short_label(c_code)}作为固定鸡，可在规则设置中开启或切换规则"
        )

    if not isinstance(hand_copies, int) or not (1 <= hand_copies <= 4):
        raise ValueError("手里持有的张数应为 1 到 4 张")
    if not isinstance(visible_chicken, int) or visible_chicken < 0:
        raise ValueError("桌面已现张数不能为负数")
    if hand_copies + visible_chicken > 4:
        raise ValueError(
            f"手牌 {hand_copies} 张加上桌面已现 {visible_chicken} 张超过了 4 张上限"
        )

    triggers = trigger_tiles_for(c_code, r)
    self_is_trigger = c_code in triggers
    other_triggers = tuple(t for t in triggers if t != c_code)
    max_other_triggers = 4 * len(other_triggers)

    if not isinstance(visible_triggers, int) or not (0 <= visible_triggers <= max_other_triggers):
        raise ValueError(
            f"金鸡触发牌已现张数应在 0 到 {max_other_triggers} 张之间（当前规则有 {len(other_triggers)} 种外部触发牌）"
        )
    if not isinstance(opponent_hand_size, int) or not (1 <= opponent_hand_size <= 13):
        raise ValueError("对手暗手张数应在 1 到 13 之间")
    if not isinstance(unseen_total, int) or unseen_total < 3 * opponent_hand_size + 1:
        raise ValueError(
            f"未知总牌数至少应为 {3 * opponent_hand_size + 1} 张（三家暗手共 {3 * opponent_hand_size} 张 + 至少 1 张翻牌）"
        )
    if unseen_total > r.total_tiles - hand_copies - visible_chicken:
        raise ValueError(
            f"未知总牌数 {unseen_total} 超出了剩余物理牌数 {r.total_tiles - hand_copies - visible_chicken}"
        )

    for name, prob in (
        ("自己听牌把握", self_call_prob),
        ("对手听牌把握", opp_call_prob),
        ("对手碰牌意愿", opp_peng_prob),
    ):
        if not (0.0 <= float(prob) <= 1.0):
            raise ValueError(f"{name}应在 0 到 1 之间")

    r_ck = 4 - hand_copies - visible_chicken
    r_other_tr = max_other_triggers - visible_triggers
    r_total_tr = r_other_tr + (r_ck if self_is_trigger else 0)

    if r_ck + r_other_tr > unseen_total:
        raise ValueError(
            f"未知固定鸡({r_ck})与未知外部金鸡触发牌({r_other_tr})之和超过了未知总牌数({unseen_total})"
        )

    h = opponent_hand_size
    wall_size = unseen_total - 3 * h
    denom_all = _comb(unseen_total, r_ck)

    p_single_opp = (
        sum(
            _comb(r_ck, m) * _comb(unseen_total - r_ck, h - m)
            for m in range(2, r_ck + 1)
        )
        / _comb(unseen_total, h)
        if r_ck >= 2
        else 0.0
    )

    p_e_and_g = 0.0
    p_e_and_not_g = 0.0
    p_not_e_and_g = 0.0
    p_not_e_and_not_g = 0.0
    non_ck_unseen = unseen_total - r_ck

    for c1 in range(r_ck + 1):
        for c2 in range(r_ck - c1 + 1):
            for c3 in range(r_ck - c1 - c2 + 1):
                cw = r_ck - c1 - c2 - c3
                ways = _comb(h, c1) * _comb(h, c2) * _comb(h, c3) * _comb(wall_size, cw)
                if ways == 0:
                    continue
                prob_tuple = ways / denom_all
                p_self_wall = (cw / wall_size) if self_is_trigger else 0.0
                p_other_wall = (
                    ((wall_size - cw) / wall_size) * (r_other_tr / non_ck_unseen)
                    if non_ck_unseen > 0
                    else 0.0
                )
                p_g_given_cw = p_self_wall + p_other_wall
                if max(c1, c2, c3) >= 2:
                    p_e_and_g += prob_tuple * p_g_given_cw
                    p_e_and_not_g += prob_tuple * (1.0 - p_g_given_cw)
                else:
                    p_not_e_and_g += prob_tuple * p_g_given_cw
                    p_not_e_and_not_g += prob_tuple * (1.0 - p_g_given_cw)

    p_can_peng = p_e_and_g + p_e_and_not_g
    p_no_peng_hand = p_not_e_and_g + p_not_e_and_not_g
    p_gold_prior = r_total_tr / unseen_total
    p_gold_from_total_prob = p_e_and_g + p_not_e_and_g
    p_gold_given_e = (p_e_and_g / p_can_peng) if p_can_peng > 0 else 0.0
    p_gold_given_not_e = (p_not_e_and_g / p_no_peng_hand) if p_no_peng_hand > 0 else 0.0
    p_naive_indep = 1.0 - (1.0 - p_single_opp) ** 3

    p_r_g = opp_peng_prob * p_e_and_g
    p_r_ng = opp_peng_prob * p_e_and_not_g
    p_nr_g = p_not_e_and_g + (1.0 - opp_peng_prob) * p_e_and_g
    p_nr_ng = p_not_e_and_not_g + (1.0 - opp_peng_prob) * p_e_and_not_g
    p_resp = p_r_g + p_r_ng

    q_s = float(self_call_prob) if r.require_call_for_chicken else 1.0
    q_o = float(opp_call_prob) if r.require_call_for_chicken else 1.0

    a = r.fixed_rush
    b = r.fixed_hold
    g_mult = r.gold_multiplier
    extra_pen = _responsibility_extra_penalty(r)
    baoji_active = bool(r.require_call_for_chicken and r.uncalled_baoji)

    dist_map: dict[int, float] = {}

    def _add_mass(val: int, prob: float) -> None:
        if prob <= 0.0:
            return
        dist_map[val] = dist_map.get(val, 0.0) + prob

    for mult, p_nr, p_r in ((1, p_nr_ng, p_r_ng), (g_mult, p_nr_g, p_r_g)):
        _add_mass(3 * (a - b) * mult, p_nr * q_s)
        if baoji_active:
            # Uncalled Baoji: discarded chicken reverse-pays a*mult to each of K~Binomial(3, q_o) called opponents
            # while a held chicken merely expires (0 pts).
            for k_opp in range(4):
                p_k = _comb(3, k_opp) * (q_o ** k_opp) * ((1.0 - q_o) ** (3 - k_opp))
                _add_mass(-k_opp * a * mult, p_nr * (1.0 - q_s) * p_k)
        else:
            _add_mass(0, p_nr * (1.0 - q_s))

        _add_mass(-(3 * b + extra_pen) * mult, p_r * q_s * q_o)
        _add_mass(-(3 * b) * mult, p_r * q_s * (1.0 - q_o))
        _add_mass(-extra_pen * mult, p_r * (1.0 - q_s) * q_o)
        _add_mass(0, p_r * (1.0 - q_s) * (1.0 - q_o))

    expected_delta = sum(v * p for v, p in dist_map.items())
    second_moment = sum((v * v) * p for v, p in dist_map.items())
    variance_delta = max(0.0, second_moment - expected_delta * expected_delta)
    std_delta = math.sqrt(variance_delta)

    # Break-even self call probability (exact linear solution of E[Delta X] = 0)
    em_nr = p_nr_ng * 1.0 + p_nr_g * g_mult
    em_r = p_r_ng * 1.0 + p_r_g * g_mult
    exp_baoji_unit = (3.0 * q_o * a) if baoji_active else 0.0
    coeff_s = (3 * (a - b) + exp_baoji_unit) * em_nr - 3 * b * em_r
    const_o = exp_baoji_unit * em_nr + q_o * extra_pen * em_r
    if not r.require_call_for_chicken:
        breakeven_self_call: float | None = 0.0
    elif coeff_s > 1e-12:
        breakeven_self_call = const_o / coeff_s
    else:
        breakeven_self_call = None

    rush_normal_gain = 3 * (a - b)
    rush_gold_gain = rush_normal_gain * g_mult
    resp_normal_loss = -(3 * b + extra_pen)
    resp_gold_loss = resp_normal_loss * g_mult
    peng_pay_normal = extra_pen + 2 * b
    peng_pay_gold = peng_pay_normal * g_mult
    baoji_normal_exp = -round(3.0 * q_o * a, 2) if baoji_active else 0.0
    baoji_gold_exp = -round(3.0 * q_o * a * g_mult, 2) if baoji_active else 0.0
    baoji_normal_max = -(3 * a) if baoji_active else 0
    baoji_gold_max = -(3 * a * g_mult) if baoji_active else 0
    p_baoji_total = (p_nr_ng + p_nr_g) * (1.0 - q_s) if baoji_active and q_o > 0 else 0.0

    scenarios: list[dict[str, Any]] = [
        {
            "key": "rush_gold",
            "label": "冲锋成功，翻中金鸡",
            "probability": p_nr_g * q_s,
            "marginal_score": rush_gold_gain,
            "rush_net_vs_all": 3 * a * g_mult,
            "hold_net_vs_all": 3 * b * g_mult,
            "tone": "gold",
        },
        {
            "key": "rush_normal",
            "label": "冲锋成功，未中金鸡",
            "probability": p_nr_ng * q_s,
            "marginal_score": rush_normal_gain,
            "rush_net_vs_all": 3 * a,
            "hold_net_vs_all": 3 * b,
            "tone": "celadon",
        },
    ]

    if (1.0 - q_s) > 1e-9:
        if baoji_active and q_o > 0:
            scenarios.append(
                {
                    "key": "baoji_normal",
                    "label": "未听牌包鸡（非金鸡）",
                    "probability": p_nr_ng * (1.0 - q_s),
                    "marginal_score": int(round(baoji_normal_exp)) if abs(baoji_normal_exp - round(baoji_normal_exp)) < 1e-6 else baoji_normal_exp,
                    "rush_net_vs_all": baoji_normal_exp,
                    "hold_net_vs_all": 0,
                    "tone": "plum",
                }
            )
            scenarios.append(
                {
                    "key": "baoji_gold",
                    "label": "未听牌包鸡 + 翻中金鸡",
                    "probability": p_nr_g * (1.0 - q_s),
                    "marginal_score": int(round(baoji_gold_exp)) if abs(baoji_gold_exp - round(baoji_gold_exp)) < 1e-6 else baoji_gold_exp,
                    "rush_net_vs_all": baoji_gold_exp,
                    "hold_net_vs_all": 0,
                    "tone": "plum_deep",
                }
            )
        else:
            scenarios.append(
                {
                    "key": "no_call_void",
                    "label": "未听牌（鸡分作废）",
                    "probability": (p_nr_ng + p_nr_g) * (1.0 - q_s),
                    "marginal_score": 0,
                    "rush_net_vs_all": 0,
                    "hold_net_vs_all": 0,
                    "tone": "neutral",
                }
            )

    scenarios.extend(
        [
            {
                "key": "resp_normal",
                "label": "被碰走，未中金鸡",
                "probability": p_r_ng,
                "marginal_score": resp_normal_loss,
                "rush_net_vs_all": -peng_pay_normal,
                "hold_net_vs_all": 3 * b - 2 * b,
                "tone": "vermilion",
            },
            {
                "key": "resp_gold",
                "label": "被碰走，且翻中金鸡",
                "probability": p_r_g,
                "marginal_score": resp_gold_loss,
                "rush_net_vs_all": -peng_pay_gold,
                "hold_net_vs_all": (3 * b - 2 * b) * g_mult,
                "tone": "vermilion_deep",
            },
        ]
    )

    ck_name = tile_label(c_code, r)
    if expected_delta < -0.25:
        recommendation = "更适合先留手里"
        if p_baoji_total > 0.05:
            plain_summary = (
                f"按当前 {q_s * 100:.0f}% 听牌把握，打出冲锋鸡有 {p_baoji_total * 100:.1f}% 的可能未听牌触发包鸡"
                f"（向已听牌对手倒赔，三家全听时亏 {abs(baoji_normal_max)} 分、金鸡亏 {abs(baoji_gold_max)} 分），"
                f"整体平均比留手少拿 {abs(expected_delta):.2f} 分，留手里大不了作废不倒赔。"
            )
        else:
            plain_summary = (
                f"按现在的听牌把握和桌面情况，先打出去平均会比留手少拿 {abs(expected_delta):.2f} 分，"
                f"而且有 {p_resp * 100:.2f}% 的可能被碰走，稳妥留手更划算。"
            )
    elif p_resp == 0.0:
        recommendation = "可以放心先打"
        if p_baoji_total > 0.01:
            plain_summary = (
                f"手里有 {hand_copies} 张{ck_name}别人碰不到；按当前 {q_s * 100:.0f}% 听牌把握，"
                f"计入未听包鸡风险后平均仍比留手多赚 {expected_delta:+.2f} 分。"
            )
        else:
            plain_summary = (
                f"你手里已经有 {hand_copies} 张{ck_name}，外面最多剩 {r_ck} 张，别人凑不出对子来碰。"
                f"先打一张冲锋，常态多拿 {rush_normal_gain} 分，翻中金鸡多拿 {rush_gold_gain} 分。"
            )
    elif p_resp <= 0.06:
        recommendation = "偏向先打出去"
        plain_summary = (
            f"手里有 {hand_copies} 张{ck_name}，被别人碰走的可能只有 {p_resp * 100:.2f}%。"
            f"按长期平均算，先打比留手多赚 {expected_delta:+.2f} 分，风险不大。"
        )
    else:
        approx_one_in = max(2, int(round(1.0 / p_resp)))
        baoji_tail = (
            f"；若未能听牌还会触发未听包鸡（{p_baoji_total * 100:.1f}%），向听牌对手倒赔。"
            if p_baoji_total > 0.01
            else "。"
        )
        plain_summary = (
            f"手里只有 {hand_copies} 张{ck_name}，大约每 {approx_one_in} 局会有 1 局被别人碰走（{p_resp * 100:.2f}%）。"
            f"拉长看打出去平均仍多赚 {expected_delta:+.2f} 分，但如果正好撞上金鸡被碰，单局和留手比会差出 {abs(resp_gold_loss)} 分{baoji_tail}"
        )
        recommendation = "长期划算，但单局起伏大"

    other_tr_labels = [tile_short_label(t) for t in other_triggers]
    all_tr_labels = [tile_short_label(t) for t in triggers]
    trigger_desc = "、".join(all_tr_labels) if all_tr_labels else "无（当前不循环边界不可触发）"

    derivation_steps = [
        f"牌数统计：牌外还剩 {r_ck} 张未知{ck_name}，未知总牌 {unseen_total} 张（三家暗手共 {3*h} 张，牌墙 {wall_size} 张）。",
        f"单家能碰的概率：按不放回超几何抽样，某一家 13 张暗牌里至少摸到 2 张的概率为 P(E₁) = {p_single_opp*100:.2f}%。",
        (
            f"三家合起来的概率：因为你手里至少有 1 张，外面最多剩 3 张，不可能同时有两家都拿到对子。"
            f"这三个事件互不相容（不能同时发生），所以直接相加得到 P(E) = 3 × P(E₁) = {p_can_peng*100:.2f}%；"
            f"如果误按独立事件去算 1 - (1 - P(E₁))³，结果会偏低一点，变成 {p_naive_indep*100:.2f}%。"
        ),
        (
            f"金鸡触发核验：当前规则（{r.preset_name}，{FLIP_MODE_LABELS[r.flip_mode]}）下触发金鸡的牌为{trigger_desc}，"
            f"未知共 {r_total_tr} 张。由全概率公式核验 P(G) = P(E)P(G|E) + P(Ē)P(G|Ē) = {p_gold_from_total_prob*100:.2f}% = {r_total_tr}/{unseen_total}。"
        ),
        (
            f"期望与波动：按当前责任鸡规则（{RESPONSIBILITY_MODE_LABELS[r.responsibility_mode]}）"
            + (
                f"及未听包鸡规则（打出的鸡未听牌时向已听牌对手每家倒赔 {a} 分 / 金鸡 {a * g_mult} 分，留手鸡仅作废不倒赔），"
                if baoji_active
                else "（未开启未听包鸡，未听牌仅作废记 0 分），"
            )
            + f"没被碰且听牌比留手多 {rush_normal_gain} 分（金鸡 {rush_gold_gain} 分），被碰比留手少 {abs(resp_normal_loss)} 分（金鸡少 {abs(resp_gold_loss)} 分）。"
            + f"加权求得期望 E(ΔX) = {expected_delta:+.2f} 分，标准差 σ(ΔX) = {std_delta:.2f} 分。"
        ),
    ]

    vignette = {
        "responsibility_mode": r.responsibility_mode,
        "uncalled_baoji": baoji_active,
        "rush_collect_each_normal": a,
        "rush_collect_total_normal": 3 * a,
        "rush_collect_total_gold": 3 * a * g_mult,
        "hold_collect_total_normal": 3 * b,
        "peng_sideways_to_discarder": extra_pen,
        "peng_sideways_to_others": b if r.responsibility_mode != "none" else 0,
        "peng_upright_two": 2 * b,
        "peng_total_pay_normal": peng_pay_normal,
        "peng_total_pay_gold": peng_pay_gold,
        "marginal_gain_normal": rush_normal_gain,
        "marginal_gain_gold": rush_gold_gain,
        "marginal_loss_normal": resp_normal_loss,
        "marginal_loss_gold": resp_gold_loss,
        "baoji_pay_each_normal": a if baoji_active else 0,
        "baoji_pay_each_gold": (a * g_mult) if baoji_active else 0,
        "baoji_max_normal": baoji_normal_max,
        "baoji_max_gold": baoji_gold_max,
        "baoji_prob": p_baoji_total,
    }

    worst_case_delta = min(dist_map.keys()) if dist_map else resp_gold_loss

    return {
        "rules_summary": {
            "preset_id": r.preset_id,
            "preset_name": r.preset_name,
            "flip_mode": r.flip_mode,
            "flip_mode_label": FLIP_MODE_LABELS[r.flip_mode],
            "wrap_around": r.wrap_around,
            "responsibility_mode": r.responsibility_mode,
            "responsibility_label": RESPONSIBILITY_MODE_LABELS[r.responsibility_mode],
            "fixed_rush": a,
            "fixed_hold": b,
            "gold_multiplier": g_mult,
            "uncalled_baoji": baoji_active,
        },
        "chicken_code": c_code,
        "chicken_label": ck_name,
        "trigger_codes": list(triggers),
        "trigger_labels": all_tr_labels,
        "other_trigger_codes": list(other_triggers),
        "other_trigger_labels": other_tr_labels,
        "max_other_triggers": max_other_triggers,
        "self_is_trigger": self_is_trigger,
        "inputs": {
            "hand_copies": hand_copies,
            "visible_chicken": visible_chicken,
            "visible_triggers": visible_triggers,
            "unseen_total": unseen_total,
            "opponent_hand_size": h,
            "wall_size": wall_size,
            "unseen_chicken": r_ck,
            "unseen_triggers": r_total_tr,
            "self_call_prob": q_s,
            "opp_call_prob": q_o,
            "opp_peng_prob": opp_peng_prob,
        },
        "probabilities": {
            "single_opponent_peng": p_single_opp,
            "any_opponent_can_peng": p_can_peng,
            "naive_independence_approx": p_naive_indep,
            "independence_error": p_can_peng - p_naive_indep,
            "responsibility_chicken": p_resp,
            "uncalled_baoji": p_baoji_total,
            "gold_prior": p_gold_prior,
            "gold_total_prob_check": p_gold_from_total_prob,
            "gold_given_can_peng": p_gold_given_e,
            "gold_given_no_peng": p_gold_given_not_e,
            "responsibility_and_gold": p_r_g,
        },
        "moments": {
            "expected_delta": expected_delta,
            "variance_delta": variance_delta,
            "std_delta": std_delta,
            "best_case_delta": rush_gold_gain,
            "worst_case_delta": worst_case_delta,
            "breakeven_self_call_prob": breakeven_self_call,
        },
        "vignette": vignette,
        "scenarios": scenarios,
        "distribution": [
            {"delta_score": k, "probability": round(v, 8)}
            for k, v in sorted(dist_map.items())
        ],
        "recommendation": recommendation,
        "plain_summary": plain_summary,
        "rationale": plain_summary,
        "derivation_steps": derivation_steps,
        "chapter_refs": [
            "第 2 章：条件概率、互不相容与独立性、全概率公式",
            "第 3 章：离散型随机变量分布列",
            "第 5 章：数学期望与方差",
        ],
    }


def compare_fixed_chickens(
    yaoji_hand: int = 1,
    wuguji_hand: int = 2,
    yaoji_visible: int = 0,
    wuguji_visible: int = 0,
    yaoji_visible_triggers: int = 0,
    wuguji_visible_triggers: int = 0,
    unseen_total: int = 94,
    self_call_prob: float = 1.0,
    opp_call_prob: float = 1.0,
    rules: ZhuojiRules | None = None,
) -> dict[str, Any]:
    """Compare rushing Yaoji (T1) vs. Wuguji (B8) when both are enabled."""
    r = rules or RULE_PRESETS["tongren"]
    if not (r.enable_yaoji and r.enable_wuguji):
        raise ValueError(f"当前规则（{r.preset_name}）未同时启用幺鸡和乌骨鸡，无法做双固定鸡对比")
    if yaoji_hand + wuguji_hand > 8:
        raise ValueError("幺鸡与乌骨鸡合计持有张数不能超过 8 张")

    res_t1 = analyze_rush_chicken(
        chicken_code=YAOJI,
        hand_copies=yaoji_hand,
        visible_chicken=yaoji_visible,
        visible_triggers=yaoji_visible_triggers,
        unseen_total=unseen_total,
        self_call_prob=self_call_prob,
        opp_call_prob=opp_call_prob,
        rules=r,
    )
    res_b8 = analyze_rush_chicken(
        chicken_code=WUGUJI,
        hand_copies=wuguji_hand,
        visible_chicken=wuguji_visible,
        visible_triggers=wuguji_visible_triggers,
        unseen_total=unseen_total,
        self_call_prob=self_call_prob,
        opp_call_prob=opp_call_prob,
        rules=r,
    )

    ev_t1 = res_t1["moments"]["expected_delta"]
    ev_b8 = res_b8["moments"]["expected_delta"]
    p_t1 = res_t1["probabilities"]["responsibility_chicken"]
    p_b8 = res_b8["probabilities"]["responsibility_chicken"]

    if ev_b8 > ev_t1 + 0.05:
        preferred = WUGUJI
        preferred_label = tile_label(WUGUJI, r)
        summary = (
            f"更适合先打{preferred_label}：被碰走的可能只有 {p_b8*100:.2f}%（幺鸡是 {p_t1*100:.2f}%），"
            f"平均多赚 {ev_b8:+.2f} 分，比先打幺鸡（{ev_t1:+.2f} 分）更稳。"
        )
    elif ev_t1 > ev_b8 + 0.05:
        preferred = YAOJI
        preferred_label = tile_label(YAOJI, r)
        summary = (
            f"更适合先打{preferred_label}：被碰走的可能只有 {p_t1*100:.2f}%（乌骨鸡是 {p_b8*100:.2f}%），"
            f"平均多赚 {ev_t1:+.2f} 分，比先打乌骨鸡（{ev_b8:+.2f} 分）更稳。"
        )
    else:
        preferred = "TIE"
        preferred_label = "两张差不多"
        summary = (
            f"两张被碰的可能（{p_t1*100:.2f}% 与 {p_b8*100:.2f}%）和平均收益（{ev_t1:+.2f} 与 {ev_b8:+.2f} 分）接近，"
            "按自己手牌好不好搭顺子来决定先打哪张就行。"
        )

    return {
        "yaoji": res_t1,
        "wuguji": res_b8,
        "preferred": preferred,
        "preferred_label": preferred_label,
        "summary": summary,
    }


def _clean_counts(
    visible_counts: dict[str, int] | None,
    held_counts: dict[str, int] | None,
) -> tuple[dict[str, int], dict[str, int]]:
    clean_vis: dict[str, int] = {t: 0 for t in ALL_TILES}
    clean_held: dict[str, int] = {t: 0 for t in ALL_TILES}

    for code, count in (visible_counts or {}).items():
        suit, rank = parse_tile(code)
        norm = f"{suit}{rank}"
        c_int = int(count)
        if not (0 <= c_int <= 4):
            raise ValueError(f"{tile_short_label(norm)}的已现张数应在 0 到 4 之间")
        clean_vis[norm] = c_int

    for code, count in (held_counts or {}).items():
        suit, rank = parse_tile(code)
        norm = f"{suit}{rank}"
        c_int = int(count)
        if not (0 <= c_int <= 4):
            raise ValueError(f"{tile_short_label(norm)}的持有张数应在 0 到 4 之间")
        clean_held[norm] = c_int
        if c_int > clean_vis[norm]:
            clean_vis[norm] = c_int

    return clean_vis, clean_held


def analyze_flip_probabilities(
    visible_counts: dict[str, int] | None = None,
    held_counts: dict[str, int] | None = None,
    rushed_codes: list[str] | None = None,
    rules: ZhuojiRules | None = None,
) -> dict[str, Any]:
    """Compute conditional flip-chicken probabilities for all 27 tiles under `rules`."""
    r = rules or RULE_PRESETS["tongren"]
    enabled_fixed = set(active_fixed_chickens(r))
    rushed_set = {
        c.strip().upper()
        for c in (rushed_codes or [])
        if c.strip().upper() in enabled_fixed
    }
    clean_vis, clean_held = _clean_counts(visible_counts, held_counts)

    total_visible = sum(clean_vis.values())
    unseen_total = r.total_tiles - total_visible
    if unseen_total <= 0:
        raise ValueError("108 张牌已经全部显露，牌墙里没有剩余的牌可翻了")

    tile_entries: list[dict[str, Any]] = []
    dead_tiles: list[str] = []

    for code in ALL_TILES:
        triggers = trigger_tiles_for(code, r)
        rem_triggers = sum(4 - clean_vis[tr] for tr in triggers)
        prior_prob = (4 * len(triggers)) / r.total_tiles
        cond_prob = rem_triggers / unseen_total
        if rem_triggers == 0:
            dead_tiles.append(code)

        tile_entries.append(
            {
                "code": code,
                "label": tile_short_label(code),
                "full_label": tile_label(code, r),
                "suit": code[0],
                "rank": int(code[1]),
                "is_fixed": code in enabled_fixed,
                "visible_count": clean_vis[code],
                "held_count": clean_held[code],
                "trigger_codes": list(triggers),
                "trigger_labels": [tile_short_label(tr) for tr in triggers],
                "remaining_triggers": rem_triggers,
                "prior_prob": prior_prob,
                "conditional_prob": cond_prob,
                "delta_prob": cond_prob - prior_prob,
                "is_dead": rem_triggers == 0,
            }
        )

    by_code = {item["code"]: item for item in tile_entries}

    # Exact union of gold trigger tiles across enabled fixed chickens (deduplicated)
    gold_trigger_union: set[str] = set()
    for fx in enabled_fixed:
        gold_trigger_union.update(trigger_tiles_for(fx, r))
    rem_any_gold = sum(4 - clean_vis[tr] for tr in gold_trigger_union)
    prior_any_gold = (4 * len(gold_trigger_union)) / r.total_tiles

    p_gold_yaoji = by_code[YAOJI]["conditional_prob"] if YAOJI in enabled_fixed else None
    p_gold_wuguji = by_code[WUGUJI]["conditional_prob"] if WUGUJI in enabled_fixed else None
    p_any_gold = rem_any_gold / unseen_total if enabled_fixed else 0.0

    # Reference interior tile prior (e.g., W5) for horizontal reference line
    ref_prior = by_code["W5"]["prior_prob"]

    # Held tile chicken expectation
    held_score_dist: dict[int, float] = {}
    for flipped in ALL_TILES:
        rem_flipped = 4 - clean_vis[flipped]
        if rem_flipped <= 0:
            continue
        p_flip = rem_flipped / unseen_total
        hit_set = set(flip_chickens_for(flipped, r))

        per_opp = 0
        for t_code, h_cnt in clean_held.items():
            if h_cnt <= 0:
                continue
            if t_code in enabled_fixed:
                mult = r.gold_multiplier if (t_code in hit_set) else 1
                if t_code in rushed_set:
                    per_opp += (r.fixed_rush + (h_cnt - 1) * r.fixed_hold) * mult
                else:
                    per_opp += h_cnt * r.fixed_hold * mult
            elif t_code in hit_set:
                per_opp += h_cnt * r.plain_chicken

        total_against_three = 3 * per_opp
        held_score_dist[total_against_three] = held_score_dist.get(total_against_three, 0.0) + p_flip

    exp_held_score = sum(s * p for s, p in held_score_dist.items())
    var_held_score = max(
        0.0,
        sum((s * s) * p for s, p in held_score_dist.items()) - exp_held_score * exp_held_score,
    )

    deep_explanation = (
        f"现在牌桌上一共已经看到 {total_visible} 张牌，未知牌池缩小到 {unseen_total} 张。"
        f"按第 2 章的抽签公平性来看，在不知道对手暗牌内容时，这 {unseen_total} 张未知牌里每一张被翻出来的可能都是 1/{unseen_total}。"
        f"当前规则采用“{FLIP_MODE_LABELS[r.flip_mode]}”（{'1 与 9 循环' if r.wrap_around else '首尾不循环'}），"
        "所以某张牌能不能成鸡，只看它对应的触发牌在未知牌里还剩几张；如果触发牌全部已经出现在桌面，它成鸡的可能就归零。"
    )

    return {
        "rules_summary": {
            "preset_id": r.preset_id,
            "preset_name": r.preset_name,
            "flip_mode": r.flip_mode,
            "flip_mode_label": FLIP_MODE_LABELS[r.flip_mode],
            "wrap_around": r.wrap_around,
            "enable_yaoji": r.enable_yaoji,
            "enable_wuguji": r.enable_wuguji,
            "gold_multiplier": r.gold_multiplier,
        },
        "total_visible": total_visible,
        "unseen_total": unseen_total,
        "prior_single_prob": ref_prior,
        "prior_any_gold_prob": prior_any_gold,
        "gold_probabilities": {
            "gold_yaoji": p_gold_yaoji,
            "gold_wuguji": p_gold_wuguji,
            "any_gold": p_any_gold,
            "yaoji_remaining_triggers": by_code[YAOJI]["remaining_triggers"] if YAOJI in enabled_fixed else 0,
            "yaoji_trigger_labels": by_code[YAOJI]["trigger_labels"] if YAOJI in enabled_fixed else [],
            "wuguji_remaining_triggers": by_code[WUGUJI]["remaining_triggers"] if WUGUJI in enabled_fixed else 0,
            "wuguji_trigger_labels": by_code[WUGUJI]["trigger_labels"] if WUGUJI in enabled_fixed else [],
        },
        "dead_tiles": [{"code": c, "label": tile_short_label(c)} for c in dead_tiles],
        "held_summary": {
            "total_held_tiles": sum(clean_held.values()),
            "expected_chicken_score_vs_three": exp_held_score,
            "std_chicken_score_vs_three": math.sqrt(var_held_score),
            "max_possible_chicken_score": max(held_score_dist.keys()) if held_score_dist else 0,
            "min_possible_chicken_score": min(held_score_dist.keys()) if held_score_dist else 0,
        },
        "tiles": tile_entries,
        "deep_explanation": deep_explanation,
        "chapter_refs": [
            "第 2 章：条件概率（样本空间缩小）、抽签公平性、并事件加法",
            "第 5 章：条件期望与得分波动",
        ],
    }


def sample_one_flip(
    visible_counts: dict[str, int] | None = None,
    rules: ZhuojiRules | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Randomly draw 1 flip tile uniformly from the remaining unseen deck."""
    r = rules or RULE_PRESETS["tongren"]
    clean_vis, _ = _clean_counts(visible_counts, None)
    pool: list[str] = []
    for code in ALL_TILES:
        rem = 4 - clean_vis[code]
        if rem > 0:
            pool.extend([code] * rem)
    if not pool:
        raise ValueError("剩余牌墙为空，无法试翻")

    rng = random.Random(seed) if seed is not None else random.Random()
    flipped = rng.choice(pool)
    chickens = flip_chickens_for(flipped, r)
    enabled = set(active_fixed_chickens(r))

    chicken_items = []
    gold_hits = []
    for ck in chickens:
        is_gold = ck in enabled
        if is_gold:
            gold_hits.append(tile_label(ck, r))
        chicken_items.append(
            {
                "code": ck,
                "label": tile_label(ck, r),
                "short_label": tile_short_label(ck),
                "is_gold": is_gold,
                "score_note": (
                    f"金鸡 ×{r.gold_multiplier}（冲 {r.fixed_rush * r.gold_multiplier} / 留 {r.fixed_hold * r.gold_multiplier}）"
                    if is_gold
                    else f"普通翻牌鸡 {r.plain_chicken} 分"
                ),
            }
        )

    if not chicken_items:
        summary = f"翻出 {tile_short_label(flipped)}，当前不循环规则下未产生翻牌鸡。"
    elif gold_hits:
        summary = (
            f"翻出 {tile_short_label(flipped)}，命中 {'、'.join(gold_hits)} 升为金鸡（×{r.gold_multiplier}）。"
        )
    else:
        summary = (
            f"翻出 {tile_short_label(flipped)}，翻牌鸡为 {'、'.join(c['short_label'] for c in chicken_items)}（每张 {r.plain_chicken} 分）。"
        )

    return {
        "flipped_code": flipped,
        "flipped_label": tile_short_label(flipped),
        "unseen_pool_size": len(pool),
        "chickens": chicken_items,
        "has_gold": bool(gold_hits),
        "summary": summary,
    }


def simulate_rush_trials(
    chicken_code: str = YAOJI,
    hand_copies: int = 1,
    visible_chicken: int = 0,
    visible_triggers: int = 0,
    unseen_total: int = 94,
    opponent_hand_size: int = 13,
    self_call_prob: float = 1.0,
    opp_call_prob: float = 1.0,
    opp_peng_prob: float = 1.0,
    count: int = 1,
    rules: ZhuojiRules | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Run 1 to 50 real physical-shuffle single-hand rush trials matching active rules.

    Deals real hidden hands of size `opponent_hand_size` to three opponents and
    draws 1 flip tile from the remaining unseen wall so users can experience
    responsibility-chicken risk and gold-chicken tail swings concretely.
    """
    if not isinstance(count, int) or count < 1 or count > 50:
        raise ValueError("试打局数 count 须为 1–50 之间的整数")

    r = rules or RULE_PRESETS["tongren"]
    exact = analyze_rush_chicken(
        chicken_code=chicken_code,
        hand_copies=hand_copies,
        visible_chicken=visible_chicken,
        visible_triggers=visible_triggers,
        unseen_total=unseen_total,
        opponent_hand_size=opponent_hand_size,
        self_call_prob=self_call_prob,
        opp_call_prob=opp_call_prob,
        opp_peng_prob=opp_peng_prob,
        rules=r,
    )

    c_code = exact["chicken_code"]
    other_triggers = tuple(exact["other_trigger_codes"])
    r_ck = int(exact["inputs"]["unseen_chicken"])
    r_other_tr = max(0, len(other_triggers) * 4 - visible_triggers)
    h = int(exact["inputs"]["opponent_hand_size"])
    q_s = float(exact["inputs"]["self_call_prob"])
    q_o = float(exact["inputs"]["opp_call_prob"])

    a = r.fixed_rush
    b = r.fixed_hold
    g_mult = r.gold_multiplier
    extra_pen = _responsibility_extra_penalty(r)

    # Build deterministic base pool of trigger tiles (interleaved across trigger codes)
    trigger_pool: list[str] = []
    if other_triggers and r_other_tr > 0:
        for i in range(r_other_tr):
            trigger_pool.append(other_triggers[i % len(other_triggers)])

    excluded = {c_code, *other_triggers}
    all_neutral: list[str] = []
    for tile in ALL_TILES:
        if tile not in excluded:
            all_neutral.extend([tile] * 4)

    neutral_needed = unseen_total - r_ck - len(trigger_pool)
    rng = random.Random(seed) if seed is not None else random.Random()
    opp_names = ("下家", "对家", "上家")
    ck_short = tile_short_label(c_code)

    trials: list[dict[str, Any]] = []
    peng_count = 0
    baoji_count = 0
    gold_count = 0
    total_delta = 0
    baoji_active = bool(r.require_call_for_chicken and r.uncalled_baoji)

    for idx in range(1, count + 1):
        neutral_sample = rng.sample(all_neutral, neutral_needed)
        deck = [c_code] * r_ck + trigger_pool + neutral_sample
        rng.shuffle(deck)

        opp_hands = [deck[i * h : (i + 1) * h] for i in range(3)]
        flipped = deck[3 * h]
        flipped_label = tile_short_label(flipped)
        triggered = list(flip_chickens_for(flipped, r))
        gold_hit = is_gold_trigger(flipped, c_code, r)

        peng_by: str | None = None
        peng_copies = 0
        for opp_i, hand in enumerate(opp_hands):
            cnt = hand.count(c_code)
            if cnt >= 2:
                if rng.random() < opp_peng_prob:
                    peng_by = opp_names[opp_i]
                    peng_copies = cnt
                break

        self_called = True if not r.require_call_for_chicken else (rng.random() < q_s)
        opp_called_flags = [
            True if not r.require_call_for_chicken else (rng.random() < q_o)
            for _ in range(3)
        ]
        opp_called_count = sum(1 for f in opp_called_flags if f)
        opp_called = opp_called_flags[0]
        mult = g_mult if gold_hit else 1
        baoji_hit = False

        if peng_by is None:
            if self_called:
                delta = 3 * (a - b) * mult
            elif baoji_active and opp_called_count > 0:
                baoji_hit = True
                baoji_count += 1
                delta = -opp_called_count * a * mult
            else:
                delta = 0
        else:
            peng_count += 1
            if self_called and opp_called:
                delta = -(3 * b + extra_pen) * mult
            elif self_called:
                delta = -(3 * b) * mult
            elif opp_called:
                delta = -extra_pen * mult
            else:
                delta = 0

        if gold_hit:
            gold_count += 1
        total_delta += delta

        if peng_by is None:
            if baoji_hit:
                tone = "plum_deep" if gold_hit else "plum"
                if gold_hit:
                    summary = (
                        f"未听包鸡且中金鸡：翻出 {flipped_label}（×{g_mult}），"
                        f"{opp_called_count} 家已听牌，较留手净差 -{abs(delta)} 分。"
                    )
                else:
                    summary = (
                        f"未听包鸡：翻出 {flipped_label}，"
                        f"向 {opp_called_count} 家已听牌对手各赔 {a} 分，较留手净差 -{abs(delta)} 分。"
                    )
            else:
                tone = "gold" if gold_hit and delta > 0 else ("celadon" if delta > 0 else "neutral")
                if not self_called:
                    summary = f"未被碰，翻出 {flipped_label}；本局未听牌，按当前规则净差 0 分。"
                elif gold_hit:
                    summary = f"冲锋成功且中金鸡：翻出 {flipped_label}（×{g_mult}），较留手净差 +{delta} 分。"
                else:
                    summary = f"冲锋成功：翻出 {flipped_label}，较留手净差 +{delta} 分。"
        else:
            tone = "vermilion_deep" if gold_hit else "vermilion"
            if gold_hit:
                summary = (
                    f"被碰且中金鸡：{peng_by}持 {peng_copies} 张{ck_short}碰出，"
                    f"翻出 {flipped_label}（×{g_mult}），较留手净差 -{abs(delta)} 分。"
                )
            elif delta == 0:
                summary = f"被{peng_by}碰出，双方均未听牌，净差 0 分。"
            else:
                summary = (
                    f"被碰责任鸡：{peng_by}持 {peng_copies} 张{ck_short}碰出，"
                    f"翻出 {flipped_label}，较留手净差 -{abs(delta)} 分。"
                )

        trials.append(
            {
                "index": idx,
                "peng_by": peng_by,
                "peng_copies": peng_copies,
                "baoji_hit": baoji_hit,
                "opp_called_count": opp_called_count,
                "is_gold": gold_hit,
                "flipped_code": flipped,
                "flipped_label": flipped_label,
                "triggered_codes": triggered,
                "marginal_score": delta,
                "outcome_tone": tone,
                "summary": summary,
            }
        )

    return {
        "is_simulated": True,
        "chicken_code": c_code,
        "chicken_label": exact["chicken_label"],
        "rules_summary": exact["rules_summary"],
        "trials": trials,
        "batch_summary": {
            "count": count,
            "peng_count": peng_count,
            "baoji_count": baoji_count,
            "gold_count": gold_count,
            "total_delta": total_delta,
            "mean_delta": total_delta / count,
        },
    }
