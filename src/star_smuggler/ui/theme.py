"""Dark spacefaring palette and typography constants for Star Smuggler (Arcade 3.x)."""

from __future__ import annotations

# Spacefaring slate / brass / cyan palette with crisp off-white narrative cards
BG_VOID = (11, 16, 26)
BG_PANEL = (19, 27, 42)
BG_PANEL_ALT = (26, 36, 54)
BG_CARD = (242, 244, 248)
BG_CARD_HEADER = (21, 32, 50)
BG_RECAP = (232, 241, 248)

BORDER_SUBTLE = (56, 76, 106)
BORDER_ACCENT = (86, 198, 224)
BORDER_BRASS = (218, 174, 86)

TEXT_LIGHT = (232, 238, 246)
TEXT_MUTED = (148, 166, 192)
TEXT_DARK = (20, 28, 42)
TEXT_CARD_MUTED = (76, 92, 114)
TEXT_CYAN = (98, 214, 240)
TEXT_BRASS = (236, 192, 98)
TEXT_DANGER = (232, 92, 92)
TEXT_OK = (92, 210, 142)

# r204g surface access color codes
ACCESS_COLORS: dict[str, tuple[int, int, int]] = {
    "white": (232, 236, 242),
    "yellow": (240, 200, 74),
    "red": (224, 84, 84),
    "purple": (176, 112, 232),
}

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 760
HUD_HEIGHT = 56
NAV_HEIGHT = 42
