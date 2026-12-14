"""Natural-language tool-calling router for universal Guizhou Zhuoji Mahjong.

Detects regional rule mentions (Tongren / Guiyang / Zunyi / 本鸡 / 不循环),
supports cross-rule comparisons as well as single-rule calculations, and writes
calm, plain, mathematically faithful replies.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from .exact_prob import (
    analyze_flip_probabilities,
    analyze_rush_chicken,
    compare_fixed_chickens,
)
from .rules import (
    RULE_PRESETS,
    WUGUJI,
    YAOJI,
    ZhuojiRules,
    active_fixed_chickens,
    tile_label,
)
from .simulation import STRATEGIES, run_strategy_experiment

CN_DIGIT_MAP: dict[str, int] = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "俩": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}

SUIT_ALIAS_MAP: dict[str, str] = {
    "万": "W",
    "萬": "W",
    "条": "T",
    "索": "T",
    "筒": "B",
    "饼": "B",
}


def parse_cn_int(token: str) -> int | None:
    s = token.strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s in CN_DIGIT_MAP:
        return CN_DIGIT_MAP[s]

    total = 0
    current = 0
    units = {"十": 10, "百": 100, "千": 1000, "万": 10000}
    matched_any = False
    for ch in s:
        if ch in CN_DIGIT_MAP:
            current = CN_DIGIT_MAP[ch]
            matched_any = True
        elif ch in units:
            u = units[ch]
            if current == 0:
                current = 1
            total += current * u
            current = 0
            matched_any = True
        else:
            return None
    if not matched_any:
        return None
    return total + current


def _extract_count_near(text: str, keywords: tuple[str, ...]) -> int | None:
    num_pat = r"(\d+|[零〇一二两俩三四五六七八九十]+)"
    kw_pat = "|".join(re.escape(k) for k in keywords)
    m1 = re.search(rf"{num_pat}\s*(?:张|个|只)?\s*(?:{kw_pat})", text)
    if m1:
        val = parse_cn_int(m1.group(1))
        if val is not None:
            return val
    m2 = re.search(
        rf"(?:{kw_pat})\s*(?:有|手里有|手上有|出了|现了|见了|打了|显露|剩|剩余|共|为|=|:)?\s*{num_pat}\s*(?:张|个|只)",
        text,
    )
    if m2:
        val = parse_cn_int(m2.group(1))
        if val is not None:
            return val
    return None


def _extract_visible_tile_counts(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    num_pat = r"(\d+|[零〇一二两俩三四五六七八九])"
    tile_pat = r"([1-9一二三四五六七八九])\s*([万萬条索筒饼])"

    for m in re.finditer(
        rf"{tile_pat}\s*(?:已经)?(?:出了|现了|打了|见了|显露|出现|可见|桌面有|有)?\s*{num_pat}\s*(?:张|个)",
        text,
    ):
        rank = parse_cn_int(m.group(1))
        suit = SUIT_ALIAS_MAP.get(m.group(2))
        cnt = parse_cn_int(m.group(3))
        if rank and suit and cnt is not None:
            out[f"{suit}{rank}"] = cnt

    for m in re.finditer(
        rf"(?:出了|现了|打了|见了|显露|出现)\s*{num_pat}\s*(?:张|个)?\s*{tile_pat}",
        text,
    ):
        cnt = parse_cn_int(m.group(1))
        rank = parse_cn_int(m.group(2))
        suit = SUIT_ALIAS_MAP.get(m.group(3))
        if rank and suit and cnt is not None:
            out[f"{suit}{rank}"] = cnt

    if re.search(r"(?:没见过|未现|没出|没出现).{0,10}(?:9条|九条|2条|二条)", text):
        out.setdefault("T9", 0)
        out.setdefault("T2", 0)
    if re.search(r"(?:没见过|未现|没出|没出现).{0,10}(?:7筒|七筒|9筒|九筒)", text):
        out.setdefault("B7", 0)
        out.setdefault("B9", 0)
    return out


def _extract_unseen_total(text: str) -> int | None:
    m = re.search(
        r"(?:剩|剩余|未知|牌墙|外面还有|还有)\s*(\d+|[一二两三四五六七八九十百]+)\s*张(?:未知牌|牌|未翻)?",
        text,
    )
    if m:
        return parse_cn_int(m.group(1))
    return None


def _extract_rounds(text: str) -> int | None:
    m = re.search(r"(\d+|[一二两三四五六七八九十百千万]+)\s*(?:局|把|场|次)", text)
    if m:
        return parse_cn_int(m.group(1))
    return None


def _extract_call_prob(text: str) -> float | None:
    m = re.search(r"(?:听牌|有叫|叫牌)[^0-9%]{0,8}(\d+(?:\.\d+)?)\s*%", text)
    if m:
        return float(m.group(1)) / 100.0
    m2 = re.search(r"(?:听牌|有叫|叫牌)[^0-9]{0,8}(0?\.\d+)", text)
    if m2:
        return float(m2.group(1))
    return None


def _resolve_rules_from_text(text: str, base_rules: ZhuojiRules) -> ZhuojiRules:
    """Allow natural queries to temporarily target a named regional ruleset."""
    r = base_rules
    if "贵阳" in text and "铜仁" not in text:
        r = RULE_PRESETS["guiyang"]
    elif "遵义" in text and "铜仁" not in text and "贵阳" not in text:
        r = RULE_PRESETS["zunyi"]
    elif "铜仁" in text and "贵阳" not in text:
        r = RULE_PRESETS["tongren"]

    if "本鸡" in text and "上下" in text:
        r = replace(r, flip_mode="self_up_down", preset_id="custom", preset_name="自定义（本鸡+上下鸡）")
    elif "本鸡" in text:
        r = replace(r, flip_mode="self_down", preset_id="custom", preset_name="自定义（本鸡+下鸡）")
    elif any(k in text for k in ("仅下鸡", "只翻下鸡", "只算下鸡")):
        r = replace(r, flip_mode="down_only", preset_id="custom", preset_name="自定义（仅下鸡）")

    if "不循环" in text:
        r = replace(r, wrap_around=False, preset_id="custom", preset_name=f"{r.preset_name}（不循环）")
    if any(k in text for k in ("不包鸡", "无包鸡", "取消包鸡")):
        r = replace(r, uncalled_baoji=False, preset_id="custom", preset_name=f"{r.preset_name}（不包鸡）")
    return r


def _out_of_scope_response(reason: str) -> dict[str, Any]:
    return {
        "intent": "boundary",
        "tool_used": "boundary_guard",
        "chapter_refs": ["适用范围说明"],
        "headline": "这个问题不在计算范围内",
        "answer": reason,
        "steps": [
            "这里只根据 108 张牌规则做概率计算和洗牌模拟，不能预测下一张一定会摸到什么牌，也不能接受超出 4 张上限的牌数。",
        ],
        "assumptions_and_limits": [
            "可以这样问：'手里有 1 张幺鸡和 2 张乌骨鸡先打哪张'、'铜仁和贵阳规则下金幺鸡概率差多少'、'模拟 500 局看看两张才冲稳不稳'。",
        ],
        "metrics": [],
        "sync_action": None,
    }


def _concept_response(text: str, r: ZhuojiRules) -> dict[str, Any]:
    if any(k in text for k in ("包鸡", "烧鸡", "无叫", "未听")):
        res_good = analyze_rush_chicken(YAOJI, hand_copies=1, self_call_prob=1.0, rules=r)
        res_bad = analyze_rush_chicken(YAOJI, hand_copies=1, self_call_prob=0.5, rules=r)
        be = res_good["moments"]["breakeven_self_call_prob"]
        be_str = f"{be * 100:.1f}%" if be is not None else "始终偏负"
        return {
            "intent": "concept_explain",
            "tool_used": "explain_uncalled_baoji",
            "chapter_refs": ["第 2 章：条件概率与二项分布", "第 5 章：期望收益拐点"],
            "headline": f"未听包鸡怎么影响冲锋决策？（{r.preset_name}）",
            "answer": (
                f"按未听包鸡规则，打出去的冲锋鸡如果最后自己没听牌，要向场上每位已听牌的对手倒赔冲锋分"
                f"（{r.preset_name}常态每家 {r.fixed_rush} 分、金鸡 ×{r.gold_multiplier} 每家 {r.fixed_rush * r.gold_multiplier} 分），"
                f"而留手里没打的鸡未听只是作废（0 分不倒赔）。"
                f"因此以手里 1 张幺鸡为例，如果必听（100%）冲锋期望是 {res_good['moments']['expected_delta']:+.2f} 分，"
                f"但牌烂到听牌把握只有 50% 时，冲锋期望会跌到 {res_bad['moments']['expected_delta']:+.2f} 分，"
                f"盈亏平衡线大约在听牌把握 {be_str} 附近。"
            ),
            "steps": [
                f"没被碰且自己未听牌时，设三家里有 K ~ B(3, q_o) 家听牌，打出比留手少拿 -K × {r.fixed_rush}M。",
                f"在三家均听牌（q_o = 1）下，1 张幺鸡冲锋盈亏平衡听牌率为 {be_str}；低于该把握更适合留手里。",
            ],
            "assumptions_and_limits": [
                "仅对打出去的明鸡/冲锋鸡计未听包鸡，留手鸡仅作废不倒赔；如当地不计包鸡，可在顶部“自定义…”中关闭开关。",
            ],
            "metrics": [
                {"label": "必听 (100%) 期望", "value": f"{res_good['moments']['expected_delta']:+.2f} 分"},
                {"label": "烂牌 (50%) 期望", "value": f"{res_bad['moments']['expected_delta']:+.2f} 分"},
                {"label": "盈亏平衡听牌率", "value": be_str},
            ],
            "sync_action": {
                "tab": "rush",
                "params": {"chicken_code": YAOJI, "hand_copies": 1, "self_call_prob": 0.5},
            },
        }

    if any(k in text for k in ("独立", "互斥", "互不相容")):
        return {
            "intent": "concept_explain",
            "tool_used": "explain_course_concept",
            "chapter_refs": ["第 2 章：互不相容与独立性"],
            "headline": "三家能碰幺鸡，为什么是“互不相容”而不是“独立”？",
            "answer": (
                "当你手里已经拿了至少 1 张幺鸡时，外面最多只剩 3 张。"
                "别人想碰，手里至少得有 2 张。因为 2 + 2 = 4 超过了 3，另外三家不可能同时有两家都凑齐对子，"
                "所以三家各自能碰的事件不能同时发生（互不相容）。"
                "在概率论里，两个正概率事件如果互不相容，就不可能相互独立（同时发生的概率是 0，不等于各自概率相乘）。"
                "因此三家合起来的概率可以直接相加：3 × 4.93% = 14.78%，如果误按独立去算 1 - (1 - 0.0493)³ 会偏低成 14.06%。"
            ),
            "steps": [
                "设 E₁、E₂、E₃ 分别表示另外三家暗手里至少有 2 张幺鸡。",
                "因为牌外最多剩 3 张，任意两家不可能同时持有 ≥ 2 张，所以 EᵢEⱼ = ∅（互不相容）。",
                "互不相容事件并集的概率直接相加：P(E₁ ∪ E₂ ∪ E₃) = 3 P(E₁) = 14.78%。",
            ],
            "assumptions_and_limits": [
                "这个性质前提是你手里至少已有 1 张。如果讨论的是手里 0 张、牌外有 4 张的牌，那两家各拿 2 张是可能同时发生的，就需要用容斥公式减去重叠部分。",
            ],
            "metrics": [
                {"label": "精确互斥相加", "value": "14.78%"},
                {"label": "误按独立近似", "value": "14.06%"},
                {"label": "相差", "value": "0.72 个百分点"},
            ],
            "sync_action": {
                "tab": "rush",
                "params": {"chicken_code": YAOJI, "hand_copies": 1, "visible_triggers": 0},
            },
        }

    if any(k in text for k in ("置信区间", "95%", "区间估计", "覆盖")):
        return {
            "intent": "concept_explain",
            "tool_used": "explain_course_concept",
            "chapter_refs": ["第 7 章：置信区间与区间解释"],
            "headline": "怎么看待模拟出来的 95% 置信区间？",
            "answer": (
                "两种打法在长期来看有一个固定但未知的平均收益差，而每次模拟抽样算出来的区间是会随随机洗牌摆动的。"
                "95% 的置信水平表示：按同样方法重复做很多次独立模拟，大约有 95% 的区间会把真实的平均收益差包进去。"
                "如果当前算出的区间跨过了 0，说明这个局数下的手气起伏比策略差异更大，还不能据此断定哪一种打法更占优。"
            ),
            "steps": [
                "使用两总体均值差 t 区间：(X̄ - Ȳ) ± t_{α/2}(n₁ + n₂ - 2) · S_w √(1/n₁ + 1/n₂)。",
                "想让区间宽度缩到原来的一半，样本局数需要扩大到原来的 4 倍。",
            ],
            "assumptions_and_limits": [
                "两总体合并方差区间依赖大样本下的中心极限定理近似与方差相近假设；局数太少时（如 20–30 局），厚尾分布会让覆盖精度略有波动。",
            ],
            "metrics": [
                {"label": "t 临界值 (df=20)", "value": "2.086"},
                {"label": "大样本临界值", "value": "1.960"},
            ],
            "sync_action": {
                "tab": "simulate",
                "params": {"strategy_a": "aggressive", "strategy_b": "selective", "n_rounds": 500},
            },
        }

    return {
        "intent": "concept_explain",
        "tool_used": "explain_course_concept",
        "chapter_refs": ["第 5 章：大数定律与方差波动", "第 7 章：样本量与估计精度"],
        "headline": "为什么打一晚上（几十局）很难看出打法差距？",
        "answer": (
            f"在{r.preset_name}规则下，平常局输赢往往只有几分到十几分，但偶尔撞上金鸡 ×{r.gold_multiplier} 或大番牌型，"
            "单局输赢会拉大到几十分甚至上百分，所以单局方差很大。"
            "按大数定律，场均收益虽然最终会稳定到真实期望，但误差限与 1/√n 成正比。"
            "只打几十局时，几把大输赢的随机波动很容易盖过两种打法每局几分的平均差距，通常需要几百上千局才能把差距稳稳看出来。"
        ),
        "steps": [
            "样本均值标准误 SE(X̄) = σ / √n。",
            "局数扩大 4 倍，估计误差范围才缩小一半。",
        ],
        "assumptions_and_limits": [
            "真实牌桌上还有读牌、拆搭和对手风格差异；模拟器把这些因素固定下来，只观察规则本身的随机波动。",
        ],
        "metrics": [
            {"label": "当前规则", "value": r.preset_name},
            {"label": "金鸡倍率", "value": f"×{r.gold_multiplier}"},
        ],
        "sync_action": {
            "tab": "simulate",
            "params": {"strategy_a": "aggressive", "strategy_b": "selective", "n_rounds": 100},
        },
    }


def _cross_rule_compare(text: str) -> dict[str, Any]:
    """Compare Tongren vs. Guiyang presets directly on opening 1-Yaoji rush & gold probability."""
    k = _extract_count_near(text, ("幺鸡", "小鸡", "一条", "1条")) or 1
    if not (1 <= k <= 4):
        return _out_of_scope_response("手里持有的幺鸡张数应在 1 到 4 之间。")

    tr = RULE_PRESETS["tongren"]
    gy = RULE_PRESETS["guiyang"]
    res_tr = analyze_rush_chicken(YAOJI, hand_copies=k, rules=tr)
    res_gy = analyze_rush_chicken(YAOJI, hand_copies=k, rules=gy)

    tr_g = res_tr["probabilities"]["gold_prior"] * 100
    gy_g = res_gy["probabilities"]["gold_prior"] * 100
    tr_std = res_tr["moments"]["std_delta"]
    gy_std = res_gy["moments"]["std_delta"]

    return {
        "intent": "rule_compare",
        "tool_used": "compare_rules",
        "chapter_refs": ["第 2 章：条件概率与样本空间", "第 5 章：期望与方差对比"],
        "headline": f"铜仁捉鸡 vs 贵阳捉鸡（手里 {k} 张幺鸡）",
        "answer": (
            f"两种规则下，手里 {k} 张幺鸡被碰成责任鸡的概率完全一样（都是 {res_tr['probabilities']['responsibility_chicken']*100:.2f}%，只取决于 108 张牌分配）。"
            f"差别在于翻鸡与金鸡倍率：铜仁是上下鸡（九条、二条都算金幺鸡，概率 {tr_g:.2f}%）且金鸡 ×4、冲 4 留 2，"
            f"单张冲锋波动标准差达到 {tr_std:.2f} 分（极端差 {abs(res_tr['moments']['worst_case_delta'])} 分）；"
            f"贵阳只翻下鸡（只有九条算金鸡，概率 {gy_g:.2f}%）且金鸡 ×2、冲 2 留 1，标准差只有 {gy_std:.2f} 分（极端差 {abs(res_gy['moments']['worst_case_delta'])} 分）。"
        ),
        "steps": [
            f"铜仁捉鸡（上下鸡 ±1，冲 4 留 2，金鸡 ×4）：金幺鸡率 {tr_g:.2f}%，边际期望 {res_tr['moments']['expected_delta']:+.2f} 分，标准差 {tr_std:.2f} 分。",
            f"贵阳捉鸡（仅下鸡 +1，冲 2 留 1，金鸡 ×2）：金幺鸡率 {gy_g:.2f}%，边际期望 {res_gy['moments']['expected_delta']:+.2f} 分，标准差 {gy_std:.2f} 分。",
            "此外铜仁还带乌骨鸡（八筒），整局至少出一只金鸡的开局先验概率为 16/108 = 14.81%，贵阳为 4/108 = 3.70%。",
        ],
        "assumptions_and_limits": [
            "两套规则均按开局 94 张未知牌、默认听牌有效进行比较；你可以在顶栏“规则”里一键切换，亲自对比所有图表变化。",
        ],
        "metrics": [
            {"label": "金幺鸡率（铜仁 / 贵阳）", "value": f"{tr_g:.2f}% / {gy_g:.2f}%"},
            {"label": "期望差（铜仁 / 贵阳）", "value": f"{res_tr['moments']['expected_delta']:+.2f} / {res_gy['moments']['expected_delta']:+.2f}"},
            {"label": "波动 σ（铜仁 / 贵阳）", "value": f"{tr_std:.2f} / {gy_std:.2f} 分"},
        ],
        "sync_action": {
            "tab": "rush",
            "params": {"chicken_code": YAOJI, "hand_copies": k, "visible_triggers": 0},
        },
    }


def handle_query(message: str, rules: ZhuojiRules | None = None) -> dict[str, Any]:
    """Parse a Chinese Zhuoji Mahjong probability question and dispatch tools."""
    base_r = rules or RULE_PRESETS["tongren"]
    text = (message or "").strip()
    if not text:
        return _out_of_scope_response("可以直接问具体牌面，比如“手里有 2 张幺鸡该不该打”或“铜仁和贵阳规则下金鸡概率差多少”。")

    if any(k in text for k in ("下一张摸什么", "必赢", "出老千", "透视", "算命", "手气玄学")):
        return _out_of_scope_response(
            "洗牌后牌墙里每一张未知牌在当前信息下都是等可能的，概率模型只能算出各种情况的可能与平均盈亏，无法预测下一张一定会摸到什么牌。"
        )

    # Cross-rule comparison ("铜仁和贵阳...")
    if "铜仁" in text and "贵阳" in text:
        return _cross_rule_compare(text)

    r = _resolve_rules_from_text(text, base_r)

    has_yaoji = any(k in text for k in ("幺鸡", "小鸡", "一条", "1条", "T1", "t1"))
    has_wuguji = any(k in text for k in ("乌骨鸡", "八筒", "8筒", "八饼", "8饼", "B8", "b8"))
    is_sim = any(k in text for k in ("模拟", "蒙特卡洛", "大数", "中心极限", "多少局", "策略对比", "显著"))
    is_flip = any(k in text for k in ("翻鸡", "上下鸡", "下鸡", "金幺鸡", "金乌骨鸡", "金鸡概率", "断鸡", "剩", "翻牌"))
    is_rush = any(k in text for k in ("冲锋", "责任鸡", "该不该打", "先打", "先冲", "留手", "被碰"))
    is_concept = any(k in text for k in ("为什么", "为何", "怎么理解", "解释一下", "是不是独立", "置信区间", "互不相容", "包鸡", "未听包鸡"))

    # 1. Dual fixed-chicken comparison
    if has_yaoji and has_wuguji and (is_rush or "哪" in text or "对比" in text or "先" in text):
        k_t1 = _extract_count_near(text, ("幺鸡", "小鸡", "一条", "1条"))
        k_b8 = _extract_count_near(text, ("乌骨鸡", "八筒", "8筒", "八饼", "8饼"))
        k_t1 = 1 if k_t1 is None else k_t1
        k_b8 = 1 if k_b8 is None else k_b8
        call_p = _extract_call_prob(text)
        try:
            cmp = compare_fixed_chickens(
                yaoji_hand=k_t1,
                wuguji_hand=k_b8,
                self_call_prob=1.0 if call_p is None else call_p,
                rules=r,
            )
        except ValueError as exc:
            return _out_of_scope_response(str(exc))

        t1_r = cmp["yaoji"]
        b8_r = cmp["wuguji"]
        return {
            "intent": "dual_chicken_compare",
            "tool_used": "compare_fixed_chickens",
            "chapter_refs": t1_r["chapter_refs"],
            "headline": f"先打幺鸡还是乌骨鸡（{r.preset_name}：幺鸡 {k_t1} 张 vs 乌骨鸡 {k_b8} 张）",
            "answer": cmp["summary"],
            "steps": [
                f"幺鸡（持 {k_t1} 张）：被碰可能 {t1_r['probabilities']['responsibility_chicken']*100:.2f}%，平均多赚 {t1_r['moments']['expected_delta']:+.2f} 分，波动标准差 {t1_r['moments']['std_delta']:.2f} 分。",
                f"乌骨鸡（持 {k_b8} 张）：被碰可能 {b8_r['probabilities']['responsibility_chicken']*100:.2f}%，平均多赚 {b8_r['moments']['expected_delta']:+.2f} 分，波动标准差 {b8_r['moments']['std_delta']:.2f} 分。",
            ],
            "assumptions_and_limits": [
                "按起手未知 94 张牌、对手有对子就碰来算，没有考虑拆牌对听牌速度的影响。",
            ],
            "metrics": [
                {"label": "幺鸡被碰可能", "value": f"{t1_r['probabilities']['responsibility_chicken']*100:.2f}%"},
                {"label": "乌骨鸡被碰可能", "value": f"{b8_r['probabilities']['responsibility_chicken']*100:.2f}%"},
                {"label": "建议先打", "value": cmp["preferred_label"]},
            ],
            "sync_action": {
                "tab": "rush",
                "rules": r.to_dict(),
                "params": {
                    "chicken_code": WUGUJI if cmp["preferred"] == WUGUJI else YAOJI,
                    "hand_copies": k_b8 if cmp["preferred"] == WUGUJI else k_t1,
                    "visible_triggers": 0,
                },
            },
        }

    extracted_vis = _extract_visible_tile_counts(text)
    extracted_rounds = _extract_rounds(text)

    if is_concept and not extracted_vis and extracted_rounds is None and not (is_rush and (has_yaoji or has_wuguji)):
        return _concept_response(text, r)

    # 3. Monte Carlo strategy simulation
    if is_sim or (extracted_rounds is not None and extracted_rounds >= 20):
        n_rounds = extracted_rounds if extracted_rounds is not None else 500
        if n_rounds < 20 or n_rounds > 10000:
            return _out_of_scope_response(f"模拟局数需要在 20 到 10000 局之间，当前输入为 {n_rounds} 局。")
        strat_a = "aggressive"
        strat_b = "conservative" if ("全程" in text or "不冲" in text) else "selective"
        metric = "total" if any(k in text for k in ("整局", "总分", "大番", "全盘")) else "chicken"
        res = run_strategy_experiment(
            strategy_a=strat_a,
            strategy_b=strat_b,
            n_rounds=n_rounds,
            confidence=0.95,
            seed=2026,
            metric=metric,
            rules=r,
        )
        comp = res["comparison"]
        st_a = res["strategy_a"]["stats"]
        st_b = res["strategy_b"]["stats"]
        return {
            "intent": "strategy_simulation",
            "tool_used": "run_strategy_experiment",
            "chapter_refs": res["chapter_refs"],
            "headline": f"模拟 {n_rounds} 局对比（{r.preset_name} · {res['metric_label']}）",
            "answer": comp["interpretation"],
            "steps": [
                f"口径：108 张物理洗牌模拟，每组独立 {n_rounds} 局（seed = 2026，模拟数据）。",
                f"{STRATEGIES[strat_a]['name']}：场均 {st_a['mean']:+.2f} 分，标准差 {st_a['std']:.2f} 分。",
                f"{STRATEGIES[strat_b]['name']}：场均 {st_b['mean']:+.2f} 分，标准差 {st_b['std']:.2f} 分。",
                f"均值差 {comp['diff_mean']:+.2f} 分，95% t 置信区间为 ({comp['ci_low']:+.2f}, {comp['ci_high']:+.2f})。",
            ],
            "assumptions_and_limits": [
                comp["ci_caution"],
                "以上为蒙特卡洛模拟结果，用来观察统计规律，不代表真实牌桌实测。",
            ],
            "metrics": [
                {"label": "模拟局数", "value": f"{n_rounds} 局"},
                {"label": "场均差值", "value": f"{comp['diff_mean']:+.2f} 分"},
                {"label": "95% 区间", "value": f"({comp['ci_low']:+.2f}, {comp['ci_high']:+.2f})"},
            ],
            "sync_action": {
                "tab": "simulate",
                "rules": r.to_dict(),
                "params": {
                    "strategy_a": strat_a,
                    "strategy_b": strat_b,
                    "n_rounds": n_rounds,
                    "metric": metric,
                    "seed": 2026,
                },
            },
        }

    # 4. Flip probability update
    if is_flip or (extracted_vis and not is_rush):
        vis_counts = dict(extracted_vis)
        unseen_req = _extract_unseen_total(text)
        if unseen_req is not None:
            if unseen_req <= 0 or unseen_req > 108:
                return _out_of_scope_response(f"剩余未知牌数应在 1 到 108 之间，收到 {unseen_req}。")
            needed_vis = 108 - unseen_req
            cur_vis = sum(vis_counts.values())
            if cur_vis > needed_vis:
                return _out_of_scope_response(f"已指定的显露牌总数 ({cur_vis}) 超过了 108 - {unseen_req} = {needed_vis}。")
            pad = needed_vis - cur_vis
            for pad_code in ("W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9", "T4", "T5", "T6", "B3", "B4", "B5", "B6", "T3", "T7", "B1", "B2"):
                if pad <= 0:
                    break
                avail = 4 - vis_counts.get(pad_code, 0)
                take = min(avail, pad)
                if take > 0:
                    vis_counts[pad_code] = vis_counts.get(pad_code, 0) + take
                    pad -= take

        try:
            res = analyze_flip_probabilities(visible_counts=vis_counts, rules=r)
        except ValueError as exc:
            return _out_of_scope_response(str(exc))

        gp = res["gold_probabilities"]
        parts = []
        metrics = []
        if gp["gold_yaoji"] is not None:
            parts.append(
                f"金幺鸡（触发牌 {'/'.join(gp['yaoji_trigger_labels'])} 剩 {gp['yaoji_remaining_triggers']} 张）概率为 {gp['gold_yaoji']*100:.2f}%"
            )
            metrics.append({"label": "金幺鸡概率", "value": f"{gp['gold_yaoji']*100:.2f}%"})
        if gp["gold_wuguji"] is not None:
            parts.append(
                f"金乌骨鸡（触发牌 {'/'.join(gp['wuguji_trigger_labels'])} 剩 {gp['wuguji_remaining_triggers']} 张）概率为 {gp['gold_wuguji']*100:.2f}%"
            )
            metrics.append({"label": "金乌骨鸡概率", "value": f"{gp['gold_wuguji']*100:.2f}%"})
        metrics.append({"label": "至少出金鸡", "value": f"{gp['any_gold']*100:.2f}%"})

        dead_str = "、".join(d["label"] for d in res["dead_tiles"]) if res["dead_tiles"] else "暂无"
        return {
            "intent": "flip_update",
            "tool_used": "analyze_flip_probabilities",
            "chapter_refs": res["chapter_refs"],
            "headline": f"翻鸡概率更新（{r.preset_name} · 剩 {res['unseen_total']} 张未知牌）",
            "answer": f"按{r.preset_name}规则，当前{'；'.join(parts)}。至少翻出一只金鸡的可能为 {gp['any_gold']*100:.2f}%。",
            "steps": [
                res["deep_explanation"],
                f"当前已不可能成鸡的牌（绝张断鸡）：{dead_str}。",
            ],
            "assumptions_and_limits": [
                "默认未显露的牌在当前视角下等可能被翻出，不包含对对手手牌偏好的主观推测。",
            ],
            "metrics": metrics,
            "sync_action": {
                "tab": "flip",
                "rules": r.to_dict(),
                "params": {"visible_counts": vis_counts},
            },
        }

    # 5. Single fixed-chicken rush vs hold decision
    enabled = active_fixed_chickens(r)
    if not enabled:
        return _out_of_scope_response("当前规则未开启任何固定鸡，请在规则设置中开启幺鸡或乌骨鸡。")

    chicken_code = WUGUJI if (has_wuguji and not has_yaoji) else enabled[0]
    kw = ("乌骨鸡", "八筒", "8筒", "八饼", "8饼") if chicken_code == WUGUJI else ("幺鸡", "小鸡", "一条", "1条")
    hand_k = _extract_count_near(text, kw)
    if hand_k is None:
        hand_k = 1

    # Count only visible external triggers matching the active rule
    ext_triggers = ("B7", "B9") if chicken_code == WUGUJI else ("T9", "T2")
    vis_tr = sum(extracted_vis.get(t, 0) for t in ext_triggers)
    unseen_total = _extract_unseen_total(text) or 94
    call_p = _extract_call_prob(text)
    self_call_prob = 1.0 if call_p is None else call_p

    try:
        # Cap vis_tr cleanly if current rule only has 1 external trigger (e.g. Guiyang)
        res = analyze_rush_chicken(
            chicken_code=chicken_code,
            hand_copies=hand_k,
            visible_triggers=vis_tr,
            unseen_total=unseen_total,
            self_call_prob=self_call_prob,
            rules=r,
        )
    except ValueError as exc:
        return _out_of_scope_response(str(exc))

    probs = res["probabilities"]
    mom = res["moments"]
    return {
        "intent": "rush_decision",
        "tool_used": "analyze_rush_chicken",
        "chapter_refs": res["chapter_refs"],
        "headline": f"{tile_label(chicken_code, r)}持 {hand_k} 张（{r.preset_name}）",
        "answer": res["plain_summary"],
        "steps": res["derivation_steps"],
        "assumptions_and_limits": [
            f"当前按未知总牌 {res['inputs']['unseen_total']} 张、听牌把握 {self_call_prob*100:.0f}%、对手有对子就碰来算。",
            "未考虑打出这张牌对做顺子或听牌速度的影响。",
        ],
        "metrics": [
            {"label": "被碰可能", "value": f"{probs['responsibility_chicken']*100:.2f}%"},
            {"label": "平均差值", "value": f"{mom['expected_delta']:+.2f} 分"},
            {"label": "金鸡最大差", "value": f"+{mom['best_case_delta']} / {mom['worst_case_delta']} 分"},
        ],
        "sync_action": {
            "tab": "rush",
            "rules": r.to_dict(),
            "params": {
                "chicken_code": chicken_code,
                "hand_copies": hand_k,
                "visible_triggers": vis_tr,
                "unseen_total": unseen_total,
                "self_call_prob": self_call_prob,
            },
        },
    }
