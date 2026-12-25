"""Medieval walnut, antique gold, and warm parchment design tokens matching ADR-008 mockup."""

from __future__ import annotations

DEFAULT_WIDTH = 1440
DEFAULT_HEIGHT = 900
TOP_BAR_H = 52
PANEL_RATIO = 0.38  # Right docked panel takes 38%, map viewport takes 62%

# Core palette (RGBA / RGB tuples for Arcade 3.x)
BG_VOID = (24, 18, 13)
WALNUT_DARK = (38, 27, 19)
WALNUT_MID = (56, 40, 28)
WALNUT_LIGHT = (82, 59, 41)
GOLD_BRIGHT = (218, 180, 92)
GOLD_MUTED = (158, 126, 62)
PARCHMENT = (232, 217, 185)
PARCHMENT_DARK = (210, 192, 154)
PARCHMENT_CARD = (240, 228, 200)
INK_DARK = (34, 24, 16)
INK_MUTED = (88, 68, 48)
CRIMSON = (156, 42, 36)
EMERALD = (48, 118, 68)
AMBER_GLOW = (245, 196, 78, 110)
AMBER_BORDER = (252, 214, 108, 235)
RIVER_BLUE = (48, 112, 158)
RIVER_HIGHLIGHT = (118, 182, 222)
ROAD_COLOR = (176, 136, 92)
ROAD_BORDER = (92, 66, 38)
BRIDGE_COLOR = (116, 76, 42)
HEX_TEXT = (38, 32, 22, 175)
SLATE_BLUE = (58, 92, 134)
PARCHMENT_OUTCOME = (221, 206, 171)
OUTCOME_BORDER = (138, 102, 48)

CATEGORY_COLORS = {
    "event": (152, 98, 22),
    "combat": (156, 42, 36),
    "upkeep": (44, 108, 62),
    "dice": (96, 76, 56),
    "errata": (58, 92, 134),
    "victory": (36, 118, 62),
    "defeat": (156, 36, 32),
    "info": (82, 62, 44),
}

# Terrain fallback colors
TERRAIN_COLORS = {
    "farmland": (174, 166, 106),
    "countryside": (138, 162, 102),
    "forest": (94, 128, 82),
    "hills": (152, 134, 114),
    "mountains": (132, 128, 136),
    "desert": (218, 194, 128),
    "swamp": (104, 130, 110),
}
