"""Exact 108-tile Mahjong full-hand decision engine (shanten, ukeire, routes, Gang & chickens).

Zero external dependencies. Evaluates ANY real 14-tile Guizhou Zhuoji Mahjong hand
(with or without fixed chickens) to provide:
1. Full-hand Top-4 candidate discard ranking (exact shanten, effective advancing
   tiles `ukeire`, estimated tenpai probability, and chicken/route impact).
2. Four-route structural analysis:
   - Standard hand (一般牌型 / 平胡)
   - Seven Pairs / Dragon Seven Pairs (小七对 / 龙七对)
   - Pure One Suit (清一色)
   - All Triplets (大对子)
3. Concealed Gang & Pinghu Pass detection (暗杠收三家杠分 + 平胡通行证).
4. Integrated fixed-chicken evaluation (冲锋 vs. 被碰责任鸡 vs. 未听包鸡) so
   small chicken bonuses never blindly override high-value Qingyise / 7-pairs routes.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache
from typing import Any

from .exact_prob import analyze_rush_chicken
from .rules import (
    ALL_TILES,
    RULE_PRESETS,
    SUIT_NAMES,
    SUITS,
    WUGUJI,
    YAOJI,
    ZhuojiRules,
    active_fixed_chickens,
    parse_tile,
    tile_label,
    tile_short_label,
    trigger_tiles_for,
)

TILE_TO_IDX: dict[str, int] = {code: idx for idx, code in enumerate(ALL_TILES)}

EXAMPLE_HANDS: dict[str, dict[str, Any]] = {
    "good_orphan": {
        "id": "good_orphan",
        "label": "孤张好听",
        "tiles": [
            "W2", "W3", "W4", "W6", "W7", "W9",
            "T1", "T4", "T5", "T6",
            "B3", "B4", "B7", "B7",
        ],
    },
    "bad_scattered": {
        "id": "bad_scattered",
        "label": "散牌",
        "tiles": [
            "W1", "W4", "W7", "W9",
            "T1", "T4", "T7", "T8",
            "B1", "B4", "B6", "B9", "B9", "W3",
        ],
    },
    "meld_break": {
        "id": "meld_break",
        "label": "成顺牌型",
        "tiles": [
            "W9",
            "T1", "T2", "T3", "T5", "T6", "T7",
            "B2", "B3", "B4", "B4", "B5", "B6", "B6",
        ],
    },
    "qingyise_gang": {
        "id": "qingyise_gang",
        "label": "清一色暗杠",
        "tiles": [
            "W2", "W2", "W2", "W2",
            "W3", "W4", "W5", "W6", "W7", "W8", "W8", "W9",
            "T1", "B5",
        ],
    },
    "dual_chicken": {
        "id": "dual_chicken",
        "label": "双鸡手牌",
        "tiles": [
            "W2", "W3", "W6", "W7",
            "T1", "T4", "T5", "T6",
            "B3", "B3", "B6", "B7", "B8", "B8",
        ],
    },
}


@lru_cache(maxsize=None)
def _suit_max_taatsu_by_melds(counts: tuple[int, ...]) -> tuple[int, int, int, int, int]:
    """Return tuple `res[m]` = max taatsu achievable with exactly `m` melds (-1 if unreachable)."""
    first = -1
    for i, c in enumerate(counts):
        if c > 0:
            first = i
            break
    if first == -1:
        return (0, -1, -1, -1, -1)

    best = [-1, -1, -1, -1, -1]
    arr = list(counts)

    def _merge(sub: tuple[int, int, int, int, int], dm: int, dt: int) -> None:
        for m in range(5 - dm):
            t_val = sub[m]
            if t_val >= 0:
                nm = m + dm
                nt = t_val + dt
                if nt > best[nm]:
                    best[nm] = nt

    if arr[first] >= 3:
        arr[first] -= 3
        _merge(_suit_max_taatsu_by_melds(tuple(arr)), 1, 0)
        arr[first] += 3

    if first <= 6 and arr[first + 1] >= 1 and arr[first + 2] >= 1:
        arr[first] -= 1
        arr[first + 1] -= 1
        arr[first + 2] -= 1
        _merge(_suit_max_taatsu_by_melds(tuple(arr)), 1, 0)
        arr[first] += 1
        arr[first + 1] += 1
        arr[first + 2] += 1

    if arr[first] >= 2:
        arr[first] -= 2
        _merge(_suit_max_taatsu_by_melds(tuple(arr)), 0, 1)
        arr[first] += 2

    if first <= 7 and arr[first + 1] >= 1:
        arr[first] -= 1
        arr[first + 1] -= 1
        _merge(_suit_max_taatsu_by_melds(tuple(arr)), 0, 1)
        arr[first] += 1
        arr[first + 1] += 1

    if first <= 6 and arr[first + 2] >= 1:
        arr[first] -= 1
        arr[first + 2] -= 1
        _merge(_suit_max_taatsu_by_melds(tuple(arr)), 0, 1)
        arr[first] += 1
        arr[first + 2] += 1

    arr[first] -= 1
    _merge(_suit_max_taatsu_by_melds(tuple(arr)), 0, 0)
    arr[first] += 1

    return (best[0], best[1], best[2], best[3], best[4])


def _best_score_three_suits(s0: tuple[int, ...], s1: tuple[int, ...], s2: tuple[int, ...]) -> int:
    """Compute max of m + min(m + t, 4) across 3 independent suits."""
    r0 = _suit_max_taatsu_by_melds(s0)
    r1 = _suit_max_taatsu_by_melds(s1)
    r2 = _suit_max_taatsu_by_melds(s2)

    best = 0
    for m0 in range(5):
        t0 = r0[m0]
        if t0 < 0:
            continue
        for m1 in range(5 - m0):
            t1 = r1[m1]
            if t1 < 0:
                continue
            for m2 in range(5 - m0 - m1):
                t2 = r2[m2]
                if t2 < 0:
                    continue
                m = m0 + m1 + m2
                t = t0 + t1 + t2
                score = m + min(m + t, 4)
                if score > best:
                    best = score
    return best


def _standard_shanten_only(counts: list[int] | tuple[int, ...]) -> int:
    s0 = tuple(counts[0:9])
    s1 = tuple(counts[9:18])
    s2 = tuple(counts[18:27])

    std_shanten = 8 - _best_score_three_suits(s0, s1, s2)
    arr = list(counts)
    for idx in range(27):
        if arr[idx] >= 2:
            arr[idx] -= 2
            score = _best_score_three_suits(
                tuple(arr[0:9]), tuple(arr[9:18]), tuple(arr[18:27])
            )
            cand = 7 - score
            if cand < std_shanten:
                std_shanten = cand
            arr[idx] += 2
    return std_shanten


def compute_shanten(counts: list[int] | tuple[int, ...]) -> tuple[int, str]:
    """Compute exact shanten for a 13- or 14-tile 108-tile Mahjong hand."""
    if len(counts) != 27:
        raise ValueError("counts 必须为长度 27 的牌数列表")

    std_shanten = _standard_shanten_only(counts)
    pairs = sum(c // 2 for c in counts)
    sp_shanten = 6 - pairs

    if sp_shanten < std_shanten:
        return sp_shanten, "seven_pairs"
    return std_shanten, "standard"


def compute_route_metrics(
    counts: list[int] | tuple[int, ...],
    rules: ZhuojiRules,
) -> dict[str, Any]:
    """Compute exact progress/shanten across Standard, 7-Pairs, Qingyise, Daduizi & Gang."""
    total = sum(counts)

    # 1. Standard hand
    std_sh = _standard_shanten_only(counts)

    # 2. Seven Pairs / Dragon Seven Pairs
    pairs = sum(c // 2 for c in counts)
    dragons = sum(1 for c in counts if c == 4)
    sp_sh = 6 - pairs
    if dragons >= 2:
        sp_name = "双龙七对"
        sp_score = rules.shuanglong_score
    elif dragons == 1:
        sp_name = "龙七对"
        sp_score = rules.longqidui_score
    else:
        sp_name = "小七对"
        sp_score = rules.qidui_score

    # 3. Qingyise (dominant suit)
    suit_totals = [sum(counts[0:9]), sum(counts[9:18]), sum(counts[18:27])]
    dom_idx = max(range(3), key=lambda i: suit_totals[i])
    dom_suit = SUITS[dom_idx]
    dom_count = suit_totals[dom_idx]
    dom_only = [0] * 27
    dom_only[dom_idx * 9 : (dom_idx + 1) * 9] = list(counts[dom_idx * 9 : (dom_idx + 1) * 9])
    dom_std_sh = _standard_shanten_only(dom_only)
    dom_sp_sh = 6 - sum(c // 2 for c in dom_only)
    dom_raw_sh = min(dom_std_sh, dom_sp_sh)
    if total >= 14 and dom_count == 14 and dom_raw_sh == -1:
        qys_sh = -1
    else:
        qys_sh = max(dom_raw_sh, max(0, 13 - dom_count))

    # 4. Daduizi (All Triplets)
    triplets = sum(1 for c in counts if c >= 3)
    pairs_only = sum(1 for c in counts if c == 2)
    ddz_sh = 8 - 2 * triplets - min(pairs_only, 4 - triplets) - (1 if pairs_only > (4 - triplets) else 0)

    # 5. Concealed Gang candidates (4 identical tiles in hand)
    gang_codes = [ALL_TILES[i] for i, c in enumerate(counts) if c == 4]

    return {
        "standard": {
            "id": "standard",
            "name": "一般牌型",
            "shanten": std_sh,
            "base_score": rules.pinghu_score,
            "summary": "已成胡" if std_sh == -1 else ("已听牌" if std_sh == 0 else f"{std_sh} 向听"),
            "note": f"平胡 {rules.pinghu_score} 分",
        },
        "seven_pairs": {
            "id": "seven_pairs",
            "name": sp_name,
            "shanten": sp_sh,
            "pairs": pairs,
            "dragons": dragons,
            "base_score": sp_score,
            "summary": "已成胡" if sp_sh == -1 else ("已听牌" if sp_sh == 0 else f"{sp_sh} 向听"),
            "note": f"已有 {pairs} 对 · {sp_score} 分",
        },
        "qingyise": {
            "id": "qingyise",
            "name": f"清一色（{SUIT_NAMES[dom_suit]}）",
            "suit": dom_suit,
            "suit_name": SUIT_NAMES[dom_suit],
            "suit_count": dom_count,
            "shanten": qys_sh,
            "base_score": rules.qingyise_score,
            "summary": "已成胡" if qys_sh == -1 else ("已听牌" if qys_sh == 0 else f"{qys_sh} 向听"),
            "note": f"{SUIT_NAMES[dom_suit]}字 {dom_count} 张 · {rules.qingyise_score} 分",
        },
        "daduizi": {
            "id": "daduizi",
            "name": "大对子",
            "triplets": triplets,
            "pairs_only": pairs_only,
            "shanten": ddz_sh,
            "base_score": rules.daduizi_score,
            "summary": "已成胡" if ddz_sh == -1 else ("已听牌" if ddz_sh == 0 else f"{ddz_sh} 向听"),
            "note": f"{triplets} 刻 {pairs_only} 对 · {rules.daduizi_score} 分",
        },
        "concealed_gangs": [
            {
                "code": g,
                "label": tile_short_label(g),
                "immediate_score": 3 * rules.gang_score,
                "gang_score_each": rules.gang_score,
                "dragon_note": sp_sh <= 1,
            }
            for g in gang_codes
        ],
    }


def compute_ukeire(
    counts_13: list[int],
    visible_extra: list[int] | None = None,
) -> dict[str, Any]:
    """Compute exact shanten and effective advancing tiles (有效进张) for a 13-tile hand."""
    shanten, form = compute_shanten(counts_13)
    vis = visible_extra if visible_extra is not None else [0] * 27

    advancing: list[dict[str, Any]] = []
    total_draws = 0
    arr = list(counts_13)

    for idx in range(27):
        rem = 4 - arr[idx] - vis[idx]
        if rem <= 0:
            continue
        arr[idx] += 1
        next_sh, _ = compute_shanten(arr)
        arr[idx] -= 1
        if next_sh < shanten:
            code = ALL_TILES[idx]
            advancing.append(
                {
                    "code": code,
                    "label": tile_short_label(code),
                    "remaining": rem,
                }
            )
            total_draws += rem

    return {
        "shanten": shanten,
        "form": form,
        "ukeire_total": total_draws,
        "ukeire_tiles": advancing,
    }


def estimate_tenpai_prob(
    shanten: int,
    ukeire_total: int,
    unseen_total: int = 94,
    draws_left: int | None = None,
) -> tuple[float, int]:
    """Estimate probability of reaching tenpai (0-shanten) within remaining self-draws."""
    n = max(14, int(unseen_total))
    d_est = (
        int(draws_left)
        if draws_left is not None
        else max(2, min(14, int(round((n - 39) / 4.2))))
    )
    if shanten <= 0:
        return 1.0, d_est
    u = max(0, min(n, int(ukeire_total)))
    if u == 0:
        return 0.0, d_est

    if shanten == 1:
        if d_est > n - u:
            return 1.0, d_est
        p_miss = math.comb(n - u, d_est) / math.comb(n, d_est)
        return max(0.0, min(1.0, 1.0 - p_miss)), d_est

    u_by_state: dict[int, float] = {shanten: float(u)}
    for k in range(1, shanten):
        if k == 1:
            u_by_state[k] = float(min(15, max(7, round(0.52 * u))))
        elif k == 2:
            u_by_state[k] = float(min(22, max(11, round(0.74 * u))))
        else:
            u_by_state[k] = float(min(28, max(14, round(0.85 * u))))

    dp = [0.0] * (shanten + 1)
    dp[shanten] = 1.0
    for step in range(d_est):
        pool = max(1, n - step)
        nxt = [0.0] * (shanten + 1)
        nxt[0] += dp[0]
        for k in range(1, shanten + 1):
            if dp[k] <= 0.0:
                continue
            p_adv = min(0.92, u_by_state[k] / pool)
            nxt[k - 1] += dp[k] * p_adv
            nxt[k] += dp[k] * (1.0 - p_adv)
        dp = nxt

    return max(0.0, min(1.0, dp[0])), d_est


def _clean_hand(tiles: list[str]) -> tuple[list[int], list[str]]:
    if not isinstance(tiles, list) or len(tiles) != 14:
        raise ValueError(f"请录入完整的 14 张手牌（当前为 {len(tiles) if isinstance(tiles, list) else 0} 张）")
    counts = [0] * 27
    for raw in tiles:
        suit, rank = parse_tile(raw)
        code = f"{suit}{rank}"
        idx = TILE_TO_IDX[code]
        counts[idx] += 1
        if counts[idx] > 4:
            raise ValueError(f"{tile_short_label(code)} 不能超过 4 张")
    sorted_tiles: list[str] = []
    for idx, cnt in enumerate(counts):
        sorted_tiles.extend([ALL_TILES[idx]] * cnt)
    return counts, sorted_tiles


def deal_random_hand(
    rules: ZhuojiRules | None = None,
    require_fixed: bool = True,
    seed: int | None = None,
) -> dict[str, Any]:
    """Deal a realistic 14-tile opening hand from a 108-tile deck."""
    r = rules or RULE_PRESETS["tongren"]
    rng = random.Random(seed) if seed is not None else random.Random()
    enabled = active_fixed_chickens(r)

    deck: list[str] = []
    for code in ALL_TILES:
        deck.extend([code] * 4)

    for _ in range(40):
        rng.shuffle(deck)
        hand = deck[:14]
        if (not require_fixed) or (not enabled) or any(c in enabled for c in hand):
            _, sorted_hand = _clean_hand(hand)
            return {"tiles": sorted_hand}

    fixed = enabled[0]
    rem_deck = [c for c in deck if c != fixed]
    rng.shuffle(rem_deck)
    _, sorted_hand = _clean_hand([fixed] + rem_deck[:13])
    return {"tiles": sorted_hand}


def evaluate_hand_decision(
    hand_tiles: list[str],
    visible_counts: dict[str, int] | None = None,
    unseen_total: int = 94,
    opp_call_prob: float = 0.75,
    opp_peng_prob: float = 1.0,
    rules: ZhuojiRules | None = None,
) -> dict[str, Any]:
    """Evaluate ANY real 14-tile hand across full-hand efficiency, 4 routes, Gang & chickens."""
    r = rules or RULE_PRESETS["tongren"]
    counts_14, sorted_hand = _clean_hand(hand_tiles)

    vis_extra = [0] * 27
    if visible_counts:
        for raw, cnt in visible_counts.items():
            suit, rank = parse_tile(raw)
            code = f"{suit}{rank}"
            idx = TILE_TO_IDX[code]
            c_int = int(cnt)
            if c_int < 0 or c_int + counts_14[idx] > 4:
                raise ValueError(f"{tile_short_label(code)} 手牌与已现牌总数超过 4 张")
            vis_extra[idx] = c_int

    sh_14, form_14 = compute_shanten(counts_14)
    routes_14 = compute_route_metrics(counts_14, r)
    enabled_fixed = set(active_fixed_chickens(r))

    # Dominant suit check for Qingyise priority
    qys_info_14 = routes_14["qingyise"]
    qys_viable = qys_info_14["suit_count"] >= 10 and qys_info_14["shanten"] <= 2
    dom_suit = qys_info_14["suit"]

    # Evaluate EVERY unique discard in the 14-tile hand
    discard_evals: dict[str, dict[str, Any]] = {}
    for idx in range(27):
        if counts_14[idx] <= 0:
            continue
        code = ALL_TILES[idx]
        counts_14[idx] -= 1
        uk = compute_ukeire(counts_14, vis_extra)
        sub_routes = compute_route_metrics(counts_14, r)
        counts_14[idx] += 1

        tp, draws_left = estimate_tenpai_prob(uk["shanten"], uk["ukeire_total"], unseen_total=unseen_total)
        discard_evals[code] = {
            "code": code,
            "label": tile_label(code, r),
            "short_label": tile_short_label(code),
            "suit": code[0],
            "is_fixed": code in enabled_fixed,
            "hand_copies": counts_14[idx],
            "shanten": uk["shanten"],
            "form": uk["form"],
            "ukeire_total": uk["ukeire_total"],
            "ukeire_tiles": uk["ukeire_tiles"],
            "tenpai_prob": tp,
            "draws_left": draws_left,
            "qys_shanten": sub_routes["qingyise"]["shanten"],
            "qys_count": sub_routes["qingyise"]["suit_count"],
            "sp_shanten": sub_routes["seven_pairs"]["shanten"],
            "ddz_shanten": sub_routes["daduizi"]["shanten"],
            "chicken_ev": None,
        }

    # Evaluate held fixed chickens with exact probability engine
    held_chickens = [c for c in (YAOJI, WUGUJI) if c in enabled_fixed and counts_14[TILE_TO_IDX[c]] > 0]
    rush_map: dict[str, dict[str, Any]] = {}
    in_hand_tr_map: dict[str, int] = {}

    for ck in held_chickens:
        ck_ev = discard_evals[ck]
        triggers = trigger_tiles_for(ck, r)
        other_triggers = [t for t in triggers if t != ck]
        in_hand_tr = sum(counts_14[TILE_TO_IDX[t]] + vis_extra[TILE_TO_IDX[t]] for t in other_triggers)
        vis_tr_clamped = min(in_hand_tr, 4 * len(other_triggers))
        vis_ck = vis_extra[TILE_TO_IDX[ck]]
        rush_res = analyze_rush_chicken(
            chicken_code=ck,
            hand_copies=ck_ev["hand_copies"],
            visible_chicken=vis_ck,
            visible_triggers=vis_tr_clamped,
            unseen_total=unseen_total,
            self_call_prob=ck_ev["tenpai_prob"],
            opp_call_prob=opp_call_prob,
            opp_peng_prob=opp_peng_prob,
            rules=r,
        )
        rush_map[ck] = rush_res
        in_hand_tr_map[ck] = vis_tr_clamped
        ck_ev["chicken_ev"] = rush_res["moments"]["expected_delta"]

    # Best pure-efficiency non-chicken discard (respecting Qingyise if dominant suit >= 10)
    def _efficiency_key(ev: dict[str, Any]) -> tuple[int, int, int, int]:
        _, rank = parse_tile(ev["code"])
        edge_pref = 0 if rank in (1, 9) else (1 if rank in (2, 8) else 2)
        keep_qys_pen = 1 if (qys_viable and ev["suit"] == dom_suit) else 0
        return (keep_qys_pen, ev["shanten"], -ev["ukeire_total"], edge_pref)

    all_by_eff = sorted(discard_evals.values(), key=_efficiency_key)
    non_chicken_eff = [e for e in all_by_eff if not e["is_fixed"]]
    best_keep = non_chicken_eff[0] if non_chicken_eff else all_by_eff[0]

    # Build unified Top-4 candidate discard ranking across ALL unique tiles in hand
    min_shanten_any = min(e["shanten"] for e in discard_evals.values())
    gang_set = {g["code"] for g in routes_14["concealed_gangs"]}

    ranked_candidates: list[dict[str, Any]] = []
    for ev in discard_evals.values():
        sh_diff = ev["shanten"] - min_shanten_any
        _, rank = parse_tile(ev["code"])
        edge_pref = 0 if rank in (1, 9) else (1 if rank in (2, 8) else 2)
        edge_bonus = 0.12 if edge_pref == 0 else (0.06 if edge_pref == 1 else 0.0)
        # Estimate target route score if playing this discard
        if qys_viable and ev["suit"] != dom_suit:
            route_val = float(r.qingyise_score)
            route_tag = f"保清一色（{SUIT_NAMES[dom_suit]}）"
        elif ev["sp_shanten"] <= ev["shanten"] and ev["sp_shanten"] <= 2:
            route_val = float(routes_14["seven_pairs"]["base_score"])
            route_tag = routes_14["seven_pairs"]["name"]
        elif ev["ddz_shanten"] <= ev["shanten"] and ev["ddz_shanten"] <= 2:
            route_val = float(r.daduizi_score)
            route_tag = "大对子"
        else:
            route_val = float(r.pinghu_score)
            route_tag = "标准牌效"

        # Composite score for ranking (efficiency & big-hand routes primary; chicken EV breaks/lifts non-destructive ties)
        qys_bonus = (0.45 * max(10.0, float(r.qingyise_score))) if (qys_viable and ev["suit"] != dom_suit) else 0.0
        gang_break_pen = -3.0 * max(2.0, float(r.gang_score)) if ev["code"] in gang_set else 0.0
        ck_ev_val = float(ev["chicken_ev"]) if ev["chicken_ev"] is not None else 0.0
        tenpai_break_pen = -6.0 if (min_shanten_any == 0 and sh_diff > 0) else 0.0
        shape_pen = -sh_diff * max(12.0, route_val * 0.65) + tenpai_break_pen
        composite = (
            ev["tenpai_prob"] * max(4.0, route_val * 0.5)
            + ev["ukeire_total"] * 0.15
            + edge_bonus
            + qys_bonus
            + ck_ev_val
            + shape_pen
            + gang_break_pen
        )

        notes: list[str] = []
        if ev["code"] in gang_set:
            notes.append("拆暗杠")
        if qys_viable and ev["suit"] != dom_suit:
            notes.append(f"保{SUIT_NAMES[dom_suit]}清一色")
        elif qys_viable and ev["suit"] == dom_suit:
            notes.append("伤清一色")
        if ev["is_fixed"] and ev["chicken_ev"] is not None:
            notes.append(f"冲锋 {ev['chicken_ev']:+.2f} 分")
        if sh_diff > 0:
            notes.append(f"退 {sh_diff} 向听")
        elif not notes:
            notes.append(route_tag)

        ranked_candidates.append(
            {
                "code": ev["code"],
                "label": ev["short_label"],
                "full_label": ev["label"],
                "is_fixed": ev["is_fixed"],
                "shanten": ev["shanten"],
                "shanten_label": "已听牌" if ev["shanten"] == 0 else f"{ev['shanten']} 向听",
                "ukeire_total": ev["ukeire_total"],
                "ukeire_preview": "、".join(t["label"] for t in ev["ukeire_tiles"][:5]) + (" 等" if len(ev["ukeire_tiles"]) > 5 else ""),
                "tenpai_prob": ev["tenpai_prob"],
                "chicken_ev": ev["chicken_ev"],
                "note": " · ".join(notes[:2]),
                "_score": composite,
                "_edge": edge_pref,
            }
        )

    ranked_candidates.sort(key=lambda c: (-round(c["_score"], 6), c["shanten"], -c["ukeire_total"], c["_edge"]))
    top_discards = [{k: v for k, v in item.items() if not k.startswith("_")} for item in ranked_candidates[:4]]

    # Case 0: Already a complete winning hand
    if sh_14 == -1:
        form_cn = routes_14["seven_pairs"]["name"] if form_14 == "seven_pairs" else (
            routes_14["qingyise"]["name"] if routes_14["qingyise"]["shanten"] == -1 else "标准牌型"
        )
        return {
            "status": "already_win",
            "hand_sorted": sorted_hand,
            "shanten_14": -1,
            "action": "win",
            "recommended_discard": None,
            "headline": f"当前手牌已满足胡牌条件（{form_cn}）",
            "detail": f"14 张已成完整胡牌结构，无需弃牌。",
            "routes": routes_14,
            "top_discards": top_discards,
            "best_keep": best_keep,
            "chicken_options": [],
            "primary_rush": None,
        }

    # Case 1: Hand contains NO enabled fixed chicken -> Pure full-hand efficiency / route decision!
    if not held_chickens:
        best_c = top_discards[0]
        gang_hint = (
            f" · 可暗杠{routes_14['concealed_gangs'][0]['label']}（+{routes_14['concealed_gangs'][0]['immediate_score']} 分并获通行证）"
            if routes_14["concealed_gangs"]
            else ""
        )
        return {
            "status": "no_chicken",
            "hand_sorted": sorted_hand,
            "shanten_14": sh_14,
            "action": "efficiency",
            "recommended_discard": best_c["code"],
            "headline": f"建议打出 {best_c['label']}（{best_c['note']}）",
            "detail": (
                f"{best_c['shanten_label']} · {best_c['ukeire_total']} 进张"
                f" · 听牌把握 {best_c['tenpai_prob'] * 100:.0f}%{gang_hint}"
            ),
            "routes": routes_14,
            "top_discards": top_discards,
            "best_keep": best_keep,
            "chicken_options": [],
            "primary_rush": None,
        }

    # Case 2: Hand has 1 or 2 enabled fixed chickens -> Integrate full-hand routes + chicken EV
    chicken_options: list[dict[str, Any]] = []
    for ck in held_chickens:
        ck_ev = discard_evals[ck]
        rush_res = rush_map[ck]
        shanten_diff = ck_ev["shanten"] - best_keep["shanten"]
        ukeire_diff = ck_ev["ukeire_total"] - best_keep["ukeire_total"]
        tenpai_drop = best_keep["tenpai_prob"] - ck_ev["tenpai_prob"]
        hurts_qys = qys_viable and ck_ev["suit"] == dom_suit and best_keep["suit"] != dom_suit
        breaks_shape = (
            hurts_qys
            or (shanten_diff > 0)
            or (shanten_diff == 0 and ukeire_diff <= -6 and tenpai_drop >= 0.12)
        )

        ev_delta = rush_res["moments"]["expected_delta"]
        should_rush = (not breaks_shape) and (ev_delta > 0.25)

        if hurts_qys:
            verdict_tag = f"伤{SUIT_NAMES[dom_suit]}清一色，建议留手"
        elif breaks_shape:
            verdict_tag = "会拆牌，建议留手"
        elif ev_delta < -0.25:
            verdict_tag = "边际期望为负，建议留手"
        elif ev_delta <= 0.25:
            verdict_tag = "期望接近零，建议留手"
        elif rush_res["probabilities"]["responsibility_chicken"] <= 0.06:
            verdict_tag = "风险较低，建议先打"
        else:
            verdict_tag = "期望为正，建议先打"

        chicken_options.append(
            {
                "chicken_code": ck,
                "chicken_label": tile_label(ck, r),
                "short_label": tile_short_label(ck),
                "hand_copies": ck_ev["hand_copies"],
                "in_hand_triggers": in_hand_tr_map[ck],
                "shanten_rush": ck_ev["shanten"],
                "ukeire_rush": ck_ev["ukeire_total"],
                "ukeire_tiles": ck_ev["ukeire_tiles"][:8],
                "tenpai_prob_rush": ck_ev["tenpai_prob"],
                "draws_left": ck_ev["draws_left"],
                "shanten_diff": shanten_diff,
                "ukeire_diff": ukeire_diff,
                "breaks_shape": breaks_shape,
                "hurts_qys": hurts_qys,
                "should_rush": should_rush,
                "verdict_tag": verdict_tag,
                "rush_analysis": rush_res,
            }
        )

    chicken_options.sort(
        key=lambda o: (
            0 if o["should_rush"] else 1,
            0 if not o["breaks_shape"] else 1,
            -o["rush_analysis"]["moments"]["expected_delta"],
        )
    )
    primary = chicken_options[0]
    p_res = primary["rush_analysis"]
    ev_p = p_res["moments"]["expected_delta"]
    sh_rush_txt = "已听牌" if primary["shanten_rush"] == 0 else f"{primary['shanten_rush']} 向听"
    sh_keep_txt = "已听牌" if best_keep["shanten"] == 0 else f"{best_keep['shanten']} 向听"
    be_p = p_res["moments"]["breakeven_self_call_prob"]
    be_part = f" · 临界线 {be_p * 100:.1f}%" if be_p is not None else ""
    gang_part = (
        f" · 可暗杠{routes_14['concealed_gangs'][0]['label']}（+{routes_14['concealed_gangs'][0]['immediate_score']} 分）"
        if routes_14["concealed_gangs"]
        else ""
    )

    if primary["should_rush"]:
        action = "rush"
        recommended_discard = primary["chicken_code"]
        if len(chicken_options) == 2:
            other = chicken_options[1]
            headline = f"建议先打 {primary['chicken_label']}（优于先打{other['short_label']}）"
        elif qys_viable and primary["chicken_code"][0] != dom_suit:
            headline = f"建议先打 {primary['chicken_label']}（兼顾{SUIT_NAMES[dom_suit]}清一色与冲锋）"
        else:
            headline = f"建议先打 {primary['chicken_label']}"
        detail = (
            f"{sh_rush_txt} · {primary['ukeire_rush']} 进张 · 听牌把握 {primary['tenpai_prob_rush']*100:.0f}%"
            f" · 边际期望 {ev_p:+.2f} 分{be_part}{gang_part}"
        )
    else:
        action = "hold"
        recommended_discard = best_keep["code"]
        headline = f"建议留住 {primary['chicken_label']}，改打 {best_keep['short_label']}"
        if primary["hurts_qys"]:
            detail = (
                f"保留{SUIT_NAMES[dom_suit]}清一色（{qys_info_14['suit_count']} 张，{r.qingyise_score} 分）"
                f" · 改打{best_keep['short_label']} {sh_keep_txt}{gang_part}"
            )
        elif primary["breaks_shape"]:
            if best_keep["shanten"] == 0:
                detail = (
                    f"改打{best_keep['short_label']}已听牌（{best_keep['ukeire_total']} 进张）"
                    f" · 拆{primary['short_label']}退回 {sh_rush_txt}{be_part}{gang_part}"
                )
            else:
                detail = (
                    f"改打{best_keep['short_label']}保持 {sh_keep_txt}（{best_keep['ukeire_total']} 进张）"
                    f" · 拆{primary['short_label']}为 {sh_rush_txt}（{primary['ukeire_rush']} 进张）{be_part}{gang_part}"
                )
        else:
            detail = (
                f"{sh_rush_txt} · {primary['ukeire_rush']} 进张 · 听牌把握 {primary['tenpai_prob_rush']*100:.0f}%"
                f" · 边际期望 {ev_p:+.2f} 分{be_part}{gang_part}"
            )

    return {
        "status": "evaluated",
        "hand_sorted": sorted_hand,
        "shanten_14": sh_14,
        "action": action,
        "recommended_discard": recommended_discard,
        "headline": headline,
        "detail": detail,
        "routes": routes_14,
        "top_discards": top_discards,
        "best_keep": best_keep,
        "chicken_options": chicken_options,
        "primary_rush": p_res,
    }
