"""Universal Guizhou Zhuoji Mahjong ruleset definitions and local presets.

Supports switching freely between regional Guizhou variants (Tongren, Guiyang,
Zunyi) or customizing any probability-relevant structural rule:
- flip_mode: 'down_only' (+1), 'up_down' (-1/+1), 'self_down' (0/+1), 'self_up_down' (-1/0/+1)
- wrap_around: whether rank 1 and 9 wrap cyclically within the same suit
- fixed chickens: enable/disable Yaoji (T1) and Wuguji (B8) independently
- responsibility_mode: 'sideways_one' (横1竖2), 'double_penalty' (双倍包赔), 'none'
- configurable scores for plain/fixed/gold chickens, Gang, hand types, and Baoting
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

SUITS: tuple[str, ...] = ("W", "T", "B")
SUIT_NAMES: dict[str, str] = {"W": "万", "T": "条", "B": "筒"}
RANK_CN: dict[int, str] = {
    1: "一",
    2: "二",
    3: "三",
    4: "四",
    5: "五",
    6: "六",
    7: "七",
    8: "八",
    9: "九",
}

ALL_TILES: tuple[str, ...] = tuple(
    f"{suit}{rank}" for suit in SUITS for rank in range(1, 10)
)
TILE_SET: frozenset[str] = frozenset(ALL_TILES)

YAOJI: str = "T1"
WUGUJI: str = "B8"
FIXED_CHICKENS: tuple[str, ...] = (YAOJI, WUGUJI)

FLIP_MODE_OFFSETS: dict[str, tuple[int, ...]] = {
    "down_only": (1,),
    "up_down": (-1, 1),
    "self_down": (0, 1),
    "self_up_down": (-1, 0, 1),
}

FLIP_MODE_LABELS: dict[str, str] = {
    "down_only": "仅下鸡（+1 位）",
    "up_down": "上下鸡（-1 / +1 位）",
    "self_down": "本鸡 + 下鸡（0 / +1 位）",
    "self_up_down": "本鸡 + 上下鸡（-1 / 0 / +1 位）",
}

RESPONSIBILITY_MODE_LABELS: dict[str, str] = {
    "sideways_one": "横 1 竖 2（横牌对打出者按冲锋分，对余家按留手分）",
    "double_penalty": "双倍包赔（打出者承担双倍冲锋责任分）",
    "none": "不计责任鸡（仅失去自身鸡牌）",
}


def parse_tile(code: str) -> tuple[str, int]:
    """Parse and validate a tile code like 'T1', 'B8', or 'W5'."""
    if not isinstance(code, str):
        raise ValueError(f"无效的牌面编码类型: {type(code).__name__}")
    normalized = code.strip().upper()
    if normalized not in TILE_SET:
        raise ValueError(f"无效的麻将牌编码: {code!r}（有效范围 W1-W9, T1-T9, B1-B9）")
    return normalized[0], int(normalized[1])


def tile_short_label(code: str) -> str:
    """Return short Chinese label such as '一条' or '八筒'."""
    suit, rank = parse_tile(code)
    return f"{RANK_CN[rank]}{SUIT_NAMES[suit]}"


def tile_label(code: str, rules: "ZhuojiRules | None" = None) -> str:
    """Return descriptive Chinese label highlighting enabled fixed chickens."""
    suit, rank = parse_tile(code)
    normalized = f"{suit}{rank}"
    base = f"{RANK_CN[rank]}{SUIT_NAMES[suit]}"
    r = rules or ZhuojiRules()
    if normalized == YAOJI and r.enable_yaoji:
        return f"幺鸡（{base}）"
    if normalized == WUGUJI and r.enable_wuguji:
        return f"乌骨鸡（{base}）"
    return base


@dataclass(frozen=True)
class ZhuojiRules:
    """Universal configurable Guizhou Zhuoji Mahjong ruleset."""

    preset_id: str = "tongren"
    preset_name: str = "铜仁捉鸡"
    total_tiles: int = 108
    copies_per_tile: int = 4
    flip_mode: str = "up_down"
    wrap_around: bool = True
    enable_yaoji: bool = True
    enable_wuguji: bool = True
    plain_chicken: int = 1
    fixed_rush: int = 4
    fixed_hold: int = 2
    gold_multiplier: int = 4
    responsibility_mode: str = "sideways_one"
    gang_score: int = 5
    pinghu_score: int = 5
    daduizi_score: int = 30
    qingyise_score: int = 50
    qidui_score: int = 50
    longqidui_score: int = 100
    shuanglong_score: int = 200
    baoting_bonus: int = 20
    require_call_for_chicken: bool = True
    uncalled_baoji: bool = True

    def __post_init__(self) -> None:
        if self.total_tiles != 108 or self.copies_per_tile != 4:
            raise ValueError("捉鸡麻将牌库固定为 108 张（万条筒 27 种各 4 张）")
        if self.flip_mode not in FLIP_MODE_OFFSETS:
            raise ValueError(f"不支持的翻鸡方式: {self.flip_mode!r}")
        if self.responsibility_mode not in RESPONSIBILITY_MODE_LABELS:
            raise ValueError(f"不支持的责任鸡规则: {self.responsibility_mode!r}")
        for field_name in (
            "plain_chicken",
            "fixed_rush",
            "fixed_hold",
            "gold_multiplier",
            "gang_score",
            "pinghu_score",
            "daduizi_score",
            "qingyise_score",
            "qidui_score",
            "longqidui_score",
            "shuanglong_score",
        ):
            val = getattr(self, field_name)
            if not isinstance(val, int) or val <= 0:
                raise ValueError(f"规则参数 {field_name} 必须为正整数，当前为 {val!r}")
        if not isinstance(self.baoting_bonus, int) or self.baoting_bonus < 0:
            raise ValueError(f"报听加分必须为非负整数，当前为 {self.baoting_bonus!r}")
        if self.fixed_rush < self.fixed_hold:
            raise ValueError("冲锋鸡分值不能低于留手分值")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ZhuojiRules":
        if not data:
            return RULE_PRESETS["tongren"]
        preset_id = str(data.get("preset_id", "")).strip().lower()
        base = RULE_PRESETS.get(preset_id, RULE_PRESETS["tongren"]).to_dict()

        bool_fields = {
            "wrap_around",
            "enable_yaoji",
            "enable_wuguji",
            "require_call_for_chicken",
            "uncalled_baoji",
        }
        str_fields = {"preset_id", "preset_name", "flip_mode", "responsibility_mode"}
        int_fields = {
            "plain_chicken",
            "fixed_rush",
            "fixed_hold",
            "gold_multiplier",
            "gang_score",
            "pinghu_score",
            "daduizi_score",
            "qingyise_score",
            "qidui_score",
            "longqidui_score",
            "shuanglong_score",
            "baoting_bonus",
        }

        for key, val in data.items():
            if key in bool_fields:
                base[key] = bool(val)
            elif key in str_fields:
                base[key] = str(val).strip()
            elif key in int_fields:
                try:
                    base[key] = int(val)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"规则参数 {key} 需要整数，收到 {val!r}") from exc

        return cls(**base)


# Backwards-compatible alias
TongrenRules = ZhuojiRules

RULE_PRESETS: dict[str, ZhuojiRules] = {
    "guiyang": ZhuojiRules(
        preset_id="guiyang",
        preset_name="贵阳捉鸡",
        flip_mode="down_only",
        wrap_around=True,
        enable_yaoji=True,
        enable_wuguji=False,
        plain_chicken=1,
        fixed_rush=2,
        fixed_hold=1,
        gold_multiplier=2,
        responsibility_mode="sideways_one",
        gang_score=2,
        pinghu_score=1,
        daduizi_score=5,
        qingyise_score=10,
        qidui_score=7,
        longqidui_score=10,
        shuanglong_score=20,
        baoting_bonus=10,
        require_call_for_chicken=True,
        uncalled_baoji=True,
    ),
    "tongren": ZhuojiRules(
        preset_id="tongren",
        preset_name="铜仁捉鸡",
        flip_mode="up_down",
        wrap_around=True,
        enable_yaoji=True,
        enable_wuguji=True,
        plain_chicken=1,
        fixed_rush=4,
        fixed_hold=2,
        gold_multiplier=4,
        responsibility_mode="sideways_one",
        gang_score=5,
        pinghu_score=5,
        daduizi_score=30,
        qingyise_score=50,
        qidui_score=50,
        longqidui_score=100,
        shuanglong_score=200,
        baoting_bonus=20,
        require_call_for_chicken=True,
        uncalled_baoji=True,
    ),
    "zunyi": ZhuojiRules(
        preset_id="zunyi",
        preset_name="遵义摇摆鸡",
        flip_mode="up_down",
        wrap_around=True,
        enable_yaoji=True,
        enable_wuguji=True,
        plain_chicken=1,
        fixed_rush=2,
        fixed_hold=1,
        gold_multiplier=2,
        responsibility_mode="sideways_one",
        gang_score=2,
        pinghu_score=1,
        daduizi_score=5,
        qingyise_score=10,
        qidui_score=8,
        longqidui_score=12,
        shuanglong_score=20,
        baoting_bonus=10,
        require_call_for_chicken=True,
        uncalled_baoji=True,
    ),
}


def active_fixed_chickens(rules: ZhuojiRules | None = None) -> tuple[str, ...]:
    """Return tuple of currently enabled fixed chicken codes."""
    r = rules or RULE_PRESETS["tongren"]
    out: list[str] = []
    if r.enable_yaoji:
        out.append(YAOJI)
    if r.enable_wuguji:
        out.append(WUGUJI)
    return tuple(out)


def flip_chickens_for(
    flipped_code: str, rules: ZhuojiRules | None = None
) -> tuple[str, ...]:
    """Return the chicken tile(s) produced when `flipped_code` is flipped."""
    r = rules or RULE_PRESETS["tongren"]
    suit, rank = parse_tile(flipped_code)
    offsets = FLIP_MODE_OFFSETS[r.flip_mode]
    out: list[str] = []
    for off in offsets:
        nr = rank + off
        if r.wrap_around:
            nr = ((nr - 1) % 9) + 1
            code = f"{suit}{nr}"
            if code not in out:
                out.append(code)
        elif 1 <= nr <= 9:
            code = f"{suit}{nr}"
            if code not in out:
                out.append(code)
    return tuple(out)


def trigger_tiles_for(
    target_code: str, rules: ZhuojiRules | None = None
) -> tuple[str, ...]:
    """Return flipped tile(s) that make `target_code` a flip chicken under `rules`."""
    r = rules or RULE_PRESETS["tongren"]
    suit, rank = parse_tile(target_code)
    offsets = FLIP_MODE_OFFSETS[r.flip_mode]
    out: list[str] = []
    for off in reversed(offsets):
        rf = rank - off
        if r.wrap_around:
            rf = ((rf - 1) % 9) + 1
            code = f"{suit}{rf}"
            if code not in out:
                out.append(code)
        elif 1 <= rf <= 9:
            code = f"{suit}{rf}"
            if code not in out:
                out.append(code)
    return tuple(out)


def is_gold_trigger(
    flipped_code: str, fixed_code: str, rules: ZhuojiRules | None = None
) -> bool:
    """Return True if flipping `flipped_code` upgrades `fixed_code` to Gold Chicken."""
    r = rules or RULE_PRESETS["tongren"]
    f_norm = flipped_code.strip().upper()
    t_norm = fixed_code.strip().upper()
    parse_tile(f_norm)
    if t_norm not in active_fixed_chickens(r):
        return False
    return f_norm in trigger_tiles_for(t_norm, r)
