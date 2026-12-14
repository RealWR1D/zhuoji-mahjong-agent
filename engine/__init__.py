"""Universal Guizhou Zhuoji Mahjong probability and statistical inference engine."""

from .rules import (
    ALL_TILES,
    FIXED_CHICKENS,
    FLIP_MODE_LABELS,
    RESPONSIBILITY_MODE_LABELS,
    RULE_PRESETS,
    WUGUJI,
    YAOJI,
    TongrenRules,
    ZhuojiRules,
    active_fixed_chickens,
    flip_chickens_for,
    is_gold_trigger,
    parse_tile,
    tile_label,
    tile_short_label,
    trigger_tiles_for,
)

__all__ = [
    "ALL_TILES",
    "FIXED_CHICKENS",
    "FLIP_MODE_LABELS",
    "RESPONSIBILITY_MODE_LABELS",
    "RULE_PRESETS",
    "WUGUJI",
    "YAOJI",
    "TongrenRules",
    "ZhuojiRules",
    "active_fixed_chickens",
    "flip_chickens_for",
    "is_gold_trigger",
    "parse_tile",
    "tile_label",
    "tile_short_label",
    "trigger_tiles_for",
]
