"""Generate one monochrome text-image placeholder for each catalog event."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
EVENT_CATALOGS = (
    ("barbarian_prince", ROOT / "data" / "events_catalog.json", ROOT / "data" / "barbarian_prince" / "event_images"),
    ("star_smuggler", ROOT / "data" / "star_smuggler" / "events_catalog.json", ROOT / "data" / "star_smuggler" / "event_images"),
)
IMAGE_SIZE = (640, 360)

SCENE_CUES = (
    (("arrest", "police", "security", "jail", "guard", "inspection"), "Authorities confront the travelers."),
    (("bandit", "pirate", "raider", "attack", "ambush", "enemy", "fight"), "A tense confrontation interrupts the journey."),
    (("storm", "weather", "flood", "earthquake", "fire"), "A dangerous natural event disrupts the route."),
    (("wound", "sick", "illness", "doctor", "healing", "hospital"), "An injury or illness calls for aid."),
    (("merchant", "trader", "trade", "market", "cargo", "wager"), "A meeting over goods, money, or a risky deal."),
    (("ruin", "cave", "tomb", "castle", "temple", "treasure", "ancient"), "The party investigates a mysterious place."),
    (("hire", "recruit", "crew", "join", "companion", "ally"), "A potential ally crosses the party's path."),
    (("ship", "starship", "space", "planet", "orbit", "hyperjump"), "A crew faces an encounter among the stars."),
    (("road", "journey", "travel", "caravan", "crossing", "river"), "Travelers press on through a hazardous landscape."),
    (("animal", "beast", "wolf", "horse", "mount", "eagle"), "A wild creature appears along the way."),
)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    font_name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(font_name, size)
    except OSError:
        return ImageFont.load_default()


def _ascii(text: str) -> str:
    return text.encode("ascii", errors="replace").decode("ascii")


def _scene_caption(title: str, event: dict[str, Any], game_id: str) -> str:
    context = f"{title} {event.get('text', '')}".casefold()
    for terms, caption in SCENE_CUES:
        if any(term in context for term in terms):
            return caption
    if game_id == "star_smuggler":
        return "A chance encounter puts the crew's plans to the test."
    return "A chance encounter tests the party's judgment and resolve."


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def _draw_event_card(game_id: str, event_id: str, event: dict[str, Any], path: Path) -> None:
    image = Image.new("L", IMAGE_SIZE, color=255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((17, 17, IMAGE_SIZE[0] - 18, IMAGE_SIZE[1] - 18), outline=0, width=2)
    draw.rectangle((24, 24, IMAGE_SIZE[0] - 25, IMAGE_SIZE[1] - 25), outline=96, width=1)

    small = _font(14, bold=True)
    title_font = _font(27, bold=True)
    body_font = _font(21)

    draw.text((42, 39), "EVENT SCENE - PENCIL ART PLACEHOLDER", fill=0, font=small)
    draw.text((IMAGE_SIZE[0] - 42, 39), event_id.upper(), fill=0, font=small, anchor="ra")
    draw.line((42, 68, IMAGE_SIZE[0] - 42, 68), fill=0, width=2)

    title = _ascii(str(event.get("title") or event_id))
    title_lines = _wrap(draw, title, title_font, IMAGE_SIZE[0] - 84)[:2]
    y = 91
    for line in title_lines:
        draw.text((42, y), line, fill=0, font=title_font)
        y += 37

    draw.line((42, 174, IMAGE_SIZE[0] - 42, 174), fill=128, width=1)
    caption = _ascii(_scene_caption(title, event, game_id))
    for line in _wrap(draw, caption, body_font, IMAGE_SIZE[0] - 84)[:4]:
        draw.text((42, y + 14), line, fill=0, font=body_font)
        y += 31

    footer = "Text-only scene card; replace with commissioned pencil artwork."
    draw.text((42, IMAGE_SIZE[1] - 49), footer, fill=64, font=small)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)


def main() -> None:
    total = 0
    for game_id, catalog_path, output_dir in EVENT_CATALOGS:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        events = catalog.get("events", catalog)
        for event_id, event in events.items():
            if re.fullmatch(r"[A-Za-z0-9_-]+", event_id) is None:
                raise ValueError(f"Unsafe event ID in {catalog_path}: {event_id!r}")
            _draw_event_card(game_id, event_id, event, output_dir / f"{event_id}.png")
            total += 1
        print(f"{game_id}: generated {len(events)} event placeholders in {output_dir}")
    print(f"Generated {total} event images.")


if __name__ == "__main__":
    main()
