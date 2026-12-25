#!/usr/bin/env python3
"""Generate crisp flat-top procedural PNG hex terrain tiles and icons.

Uses only the Python standard library (struct + zlib + math) so assets can be
regenerated identically in any environment without requiring Pillow or Cairo.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
TILES_DIR = ROOT / "assets" / "tiles"
ICONS_DIR = ROOT / "assets" / "icons"

Color = tuple[int, int, int, int]
PixelFn = Callable[[float, float, int, int], Color]


def write_png(path: Path, width: int, height: int, pixels: bytearray) -> None:
    """Write raw RGBA8 pixel buffer to a PNG file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        start = y * stride
        raw.extend(pixels[start : start + stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), level=6))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _clamp_u8(v: float) -> int:
    return max(0, min(255, int(round(v))))


def _blend(dst: Color, src: Color) -> Color:
    sa = src[3] / 255.0
    if sa <= 0.0:
        return dst
    da = dst[3] / 255.0
    oa = sa + da * (1.0 - sa)
    if oa <= 0.0:
        return (0, 0, 0, 0)
    r = (src[0] * sa + dst[0] * da * (1.0 - sa)) / oa
    g = (src[1] * sa + dst[1] * da * (1.0 - sa)) / oa
    b = (src[2] * sa + dst[2] * da * (1.0 - sa)) / oa
    return (_clamp_u8(r), _clamp_u8(g), _clamp_u8(b), _clamp_u8(oa * 255.0))


def _hex_sdf_flat_top(px: float, py: float, radius: float) -> float:
    """Signed distance to flat-top regular hexagon centered at (0, 0). Negative = inside."""
    ax = abs(px)
    ay = abs(py)
    # Flat-top apothem = radius * sqrt(3) / 2
    apothem = radius * math.sqrt(3.0) * 0.5
    d_h = ay - apothem
    d_diag = (ax * math.sqrt(3.0) * 0.5 + ay * 0.5) - apothem
    return max(d_h, d_diag)


def _hash2(x: float, y: float, seed: int) -> float:
    n = math.sin(x * 12.9898 + y * 78.233 + seed * 37.719) * 43758.5453
    return n - math.floor(n)


def render_hex_tile(name: str, base: tuple[int, int, int], accent: tuple[int, int, int], seed: int, detail: str) -> None:
    """Render a 128x112 flat-top hex tile with bevel border and terrain motif."""
    w, h = 128, 112
    cx, cy = w * 0.5, h * 0.5
    radius = 62.0
    buf = bytearray(w * h * 4)

    for y in range(h):
        for x in range(w):
            px = x - cx
            py = y - cy
            d = _hex_sdf_flat_top(px, py, radius)
            if d > 1.2:
                continue
            alpha = 1.0 if d < -0.5 else max(0.0, min(1.0, (1.2 - d) / 1.7))

            # Subtle organic grain + NW-to-SE warm lighting
            noise = (_hash2(x * 0.35, y * 0.35, seed) - 0.5) * 18.0
            light = (-px * 0.14 - py * 0.22)
            r = base[0] + noise + light
            g = base[1] + noise + light * 0.9
            b = base[2] + noise * 0.8 + light * 0.6

            # Terrain-specific stylized motifs
            if detail == "farmland":
                stripe = math.sin((px * 0.45 + py * 0.85))
                if abs(px) < 36 and abs(py) < 28:
                    mix = 0.38 if stripe > 0 else -0.18
                    r = r * (1.0 - max(0.0, mix)) + accent[0] * max(0.0, mix)
                    g = g * (1.0 - max(0.0, mix)) + accent[1] * max(0.0, mix)
                    b = b * (1.0 - max(0.0, mix)) + accent[2] * max(0.0, mix)
                # Subtle field divider cross
                if (abs(px - 2) < 1.5 and abs(py) < 30) or (abs(py + 3) < 1.5 and abs(px) < 34):
                    r, g, b = r * 0.72, g * 0.68, b * 0.58

            elif detail == "countryside":
                # Gentle grass tufts
                for tx, ty in [(-22, -8), (18, 12), (-6, 18), (24, -14)]:
                    dist = math.hypot(px - tx, py - ty)
                    if dist < 9.0:
                        wave = math.sin((px - tx) * 0.9) * 0.5 + 0.5
                        if wave > 0.55 and abs(py - ty) < 4.5:
                            r = r * 0.65 + accent[0] * 0.35
                            g = g * 0.65 + accent[1] * 0.35
                            b = b * 0.65 + accent[2] * 0.35

            elif detail == "forest":
                # Stylized dark canopy clusters
                trees = [(-22, -10, 14), (4, -18, 15), (24, -6, 13), (-14, 14, 15), (14, 15, 14)]
                for tx, ty, tr in trees:
                    td = math.hypot(px - tx, py - ty)
                    if td < tr:
                        shade = 1.0 - (td / tr) * 0.35
                        hl = max(0.0, 1.0 - math.hypot(px - (tx - 4), py - (ty - 4)) / (tr * 0.8))
                        r = accent[0] * shade + 24 * hl
                        g = accent[1] * shade + 34 * hl
                        b = accent[2] * shade + 14 * hl
                    elif td < tr + 1.8 and (py - ty) > 2:
                        r, g, b = r * 0.6, g * 0.6, b * 0.6

            elif detail == "hills":
                # Rolling ridge arcs
                for rx, ry, rw, rh in [(-18, -8, 22, 11), (16, -2, 20, 10), (-2, 14, 24, 11)]:
                    dy = py - ry + math.sqrt(max(0.0, 1.0 - ((px - rx) / rw) ** 2)) * rh
                    if abs(px - rx) < rw and 0.0 < dy < rh * 1.1:
                        if dy < 3.2:
                            r, g, b = accent[0] * 0.62, accent[1] * 0.58, accent[2] * 0.52
                        else:
                            r = r * 0.72 + accent[0] * 0.28
                            g = g * 0.72 + accent[1] * 0.28
                            b = b * 0.72 + accent[2] * 0.28

            elif detail == "mountains":
                # Twin stylized peaks with snow caps and shadowed east slope
                peaks = [(-14, 16, 26, 36), (16, 20, 22, 30)]
                for px0, py_base, hw, ph in peaks:
                    if py_base - ph <= py <= py_base:
                        t = (py_base - py) / ph
                        half_span = hw * (1.0 - t)
                        dx = px - px0
                        if abs(dx) <= half_span:
                            if t > 0.70 + 0.08 * math.sin(dx * 0.6):
                                # Snow cap
                                r, g, b = (232, 232, 236) if dx < 0 else (188, 194, 206)
                            elif dx < 0:
                                r, g, b = (146, 142, 152)
                            else:
                                r, g, b = (88, 86, 100)
                            if abs(abs(dx) - half_span) < 1.4:
                                r, g, b = 52, 48, 56

            elif detail == "desert":
                # Wind-swept sand dune ripples
                dune = math.sin(py * 0.23 + math.sin(px * 0.09) * 1.4)
                if dune > 0.35:
                    r = r * 0.8 + accent[0] * 0.2
                    g = g * 0.8 + accent[1] * 0.2
                    b = b * 0.8 + accent[2] * 0.2
                elif dune < -0.55:
                    r, g, b = r * 0.9, g * 0.87, b * 0.78

            elif detail == "swamp":
                # Marsh pools + dark reeds
                pools = [(-14, -4, 16, 9), (16, 10, 15, 8), (0, -20, 12, 6)]
                for px0, py0, rx, ry in pools:
                    ed = ((px - px0) / rx) ** 2 + ((py - py0) / ry) ** 2
                    if ed < 1.0:
                        r = accent[0] + (1.0 - ed) * 18
                        g = accent[1] + (1.0 - ed) * 20
                        b = accent[2] + (1.0 - ed) * 24
                if abs(math.sin(px * 0.7) * math.cos(py * 0.45)) > 0.90 and abs(px) < 38 and abs(py) < 28:
                    r, g, b = 46, 62, 42

            # Subtle dark antique bevel along hex rim
            if d > -2.4:
                edge_t = max(0.0, min(1.0, (d + 2.4) / 2.4))
                r = r * (1.0 - 0.48 * edge_t) + 52 * 0.48 * edge_t
                g = g * (1.0 - 0.48 * edge_t) + 46 * 0.48 * edge_t
                b = b * (1.0 - 0.48 * edge_t) + 34 * 0.48 * edge_t

            idx = (y * w + x) * 4
            buf[idx] = _clamp_u8(r)
            buf[idx + 1] = _clamp_u8(g)
            buf[idx + 2] = _clamp_u8(b)
            buf[idx + 3] = _clamp_u8(alpha * 255.0)

    write_png(TILES_DIR / f"{name}.png", w, h, buf)


def render_icon(name: str, draw_fn: Callable[[float, float], Color]) -> None:
    w, h = 48, 48
    buf = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            c = draw_fn(x - w * 0.5, y - h * 0.5)
            idx = (y * w + x) * 4
            buf[idx : idx + 4] = bytes(c)
    write_png(ICONS_DIR / f"{name}.png", w, h, buf)


def _icon_town(px: float, py: float) -> Color:
    c: Color = (0, 0, 0, 0)
    # Two cottage bodies + pitched roofs
    for hx, hw, hh in [(-9, 12, 12), (8, 14, 15)]:
        if abs(px - hx) <= hw / 2 and 12 - hh <= py <= 12:
            c = (218, 204, 172, 255)
            if abs(abs(px - hx) - hw / 2) < 1.3 or abs(py - 12) < 1.3:
                c = (54, 42, 30, 255)
        roof_y = 12 - hh
        if roof_y - 8 <= py <= roof_y:
            span = (hw / 2 + 2) * ((py - (roof_y - 8)) / 8.0)
            if abs(px - hx) <= span:
                c = (158, 66, 48, 255)
    return c


def _icon_castle(px: float, py: float) -> Color:
    c: Color = (0, 0, 0, 0)
    # Keep + flanking towers
    if abs(px) <= 13 and -2 <= py <= 16:
        c = (182, 176, 168, 255)
    if (abs(px + 11) <= 4.5 or abs(px - 11) <= 4.5) and -12 <= py <= 16:
        c = (204, 198, 188, 255)
    if abs(px) <= 6 and -16 <= py <= 16:
        c = (216, 210, 200, 255)
    # Gate arch
    if abs(px) <= 3.5 and 6 <= py <= 16:
        c = (48, 36, 28, 255)
    # Pennant
    if abs(px - 1) <= 0.8 and -21 <= py <= -15:
        c = (72, 48, 24, 255)
    if 1 <= px <= 8 and -21 <= py <= -17 and py + 21 <= (8 - px) * 0.7:
        c = (186, 48, 42, 255)
    return c


def _icon_temple(px: float, py: float) -> Color:
    c: Color = (0, 0, 0, 0)
    # Base plinth
    if abs(px) <= 15 and 9 <= py <= 15:
        c = (224, 214, 190, 255)
    # Four marble pillars
    for cx0 in (-10, -3.5, 3.5, 10):
        if abs(px - cx0) <= 1.8 and -6 <= py <= 9:
            c = (238, 232, 216, 255)
    # Triangular pediment
    if -16 <= py <= -5:
        t = (py + 16) / 11.0
        if abs(px) <= 16 * t:
            c = (214, 192, 132, 255)
    return c


def _icon_ruins(px: float, py: float) -> Color:
    c: Color = (0, 0, 0, 0)
    # Broken columns & rubble
    if abs(px + 9) <= 2.5 and -4 <= py <= 12:
        c = (158, 152, 140, 255)
    if abs(px + 1) <= 2.5 and 2 <= py <= 12:
        c = (146, 140, 128, 255)
    if abs(px - 8) <= 2.8 and -10 <= py <= 12:
        c = (168, 162, 148, 255)
    if abs(px) <= 14 and 11 <= py <= 15:
        c = (118, 112, 102, 255)
    return c


def _icon_oasis(px: float, py: float) -> Color:
    c: Color = (0, 0, 0, 0)
    if (px / 11.0) ** 2 + ((py - 8) / 5.5) ** 2 <= 1.0:
        c = (56, 142, 178, 255)
    if abs(px - 2 + (py + 2) * 0.15) <= 1.5 and -8 <= py <= 6:
        c = (118, 86, 52, 255)
    for angle in (-0.8, -0.25, 0.35, 0.9):
        fx = 2 + math.sin(angle) * 8.0
        fy = -8 - math.cos(angle) * 2.5
        if math.hypot((px - fx) * 0.65, py - fy) < 4.5:
            c = (58, 138, 66, 255)
    return c


def _icon_prince_token(px: float, py: float) -> Color:
    d = math.hypot(px, py)
    if d > 20.5:
        return (0, 0, 0, 0)
    if d > 17.0:
        return (212, 170, 74, 255)  # Brass rim
    if d > 15.2:
        return (72, 48, 24, 255)
    # Crimson medallion with gold crown emblem
    c: Color = (146, 38, 34, 255)
    if -4 <= py <= 6 and abs(px) <= 9:
        if py >= 2 or abs(px) >= 6.5 or abs(px) <= 2.2:
            if abs(py + 4) + (0 if abs(px) in (0, 8) else 0) >= 0:
                if py >= 1 or (abs(px) < 1.8 and py > -6) or (abs(abs(px) - 7.5) < 1.8 and py > -4.5):
                    c = (242, 206, 108, 255)
    return c


def _icon_cache(px: float, py: float) -> Color:
    c: Color = (0, 0, 0, 0)
    if abs(px) <= 9 and -4 <= py <= 8:
        c = (138, 92, 42, 255)
        if abs(py - 1) < 1.5 or abs(px) > 7.5 or abs(py - 7.5) < 1.2:
            c = (212, 172, 72, 255)
    return c


def main() -> None:
    tiles = [
        ("farmland", (174, 166, 106), (208, 178, 98), 1, "farmland"),
        ("countryside", (138, 162, 102), (96, 128, 70), 2, "countryside"),
        ("forest", (94, 128, 82), (48, 84, 48), 3, "forest"),
        ("hills", (152, 134, 114), (108, 88, 78), 4, "hills"),
        ("mountains", (132, 128, 136), (222, 224, 232), 5, "mountains"),
        ("desert", (218, 194, 128), (190, 152, 86), 6, "desert"),
        ("swamp", (104, 130, 110), (76, 122, 140), 7, "swamp"),
    ]
    for name, base, accent, seed, detail in tiles:
        render_hex_tile(name, base, accent, seed, detail)

    render_icon("town", _icon_town)
    render_icon("castle", _icon_castle)
    render_icon("temple", _icon_temple)
    render_icon("ruins", _icon_ruins)
    render_icon("oasis", _icon_oasis)
    render_icon("prince_token", _icon_prince_token)
    render_icon("cache", _icon_cache)

    print(f"Generated {len(tiles)} hex tiles in {TILES_DIR}")
    print(f"Generated 7 icons in {ICONS_DIR}")


if __name__ == "__main__":
    main()
