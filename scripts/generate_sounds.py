#!/usr/bin/env python3
"""Generate lightweight procedural CC0-equivalent WAV sound effects for Barbarian Prince.

Uses only the Python standard library (wave + struct + math + random) so all audio assets
are deterministic, original, unencumbered, and regenerable in any environment.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOUNDS_DIR = ROOT / "assets" / "sounds"
SAMPLE_RATE = 22050


def _clamp(v: float) -> int:
    return max(-32767, min(32767, int(round(v * 32767.0))))


def _write_wav(name: str, samples: list[float]) -> Path:
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    path = SOUNDS_DIR / name
    # Soft normalize if peak exceeds 0.92
    peak = max((abs(s) for s in samples), default=0.0)
    gain = (0.88 / peak) if peak > 0.92 else 1.0
    pcm = struct.pack("<" + "h" * len(samples), *(_clamp(s * gain) for s in samples))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return path


def _env_ad(t: float, attack: float, decay: float) -> float:
    if t < 0.0:
        return 0.0
    if t < attack:
        return t / max(1e-6, attack)
    return math.exp(-(t - attack) / max(1e-6, decay))


def _tone(freq: float, dur: float, amp: float = 0.5, attack: float = 0.006, decay: float = 0.12, harmonics: tuple[tuple[float, float], ...] = ((1.0, 1.0),)) -> list[float]:
    n = int(SAMPLE_RATE * dur)
    out = [0.0] * n
    for i in range(n):
        t = i / SAMPLE_RATE
        e = _env_ad(t, attack, decay) * amp
        val = 0.0
        for mult, w in harmonics:
            val += math.sin(2.0 * math.pi * freq * mult * t) * w
        out[i] = val * e
    return out


def _mix_into(buf: list[float], part: list[float], offset_sec: float = 0.0, scale: float = 1.0) -> None:
    start = int(offset_sec * SAMPLE_RATE)
    end = start + len(part)
    if end > len(buf):
        buf.extend([0.0] * (end - len(buf)))
    for i, s in enumerate(part):
        buf[start + i] += s * scale


def _lowpass(samples: list[float], alpha: float) -> list[float]:
    out = [0.0] * len(samples)
    prev = 0.0
    for i, s in enumerate(samples):
        prev = prev + alpha * (s - prev)
        out[i] = prev
    return out


def make_ui_click() -> list[float]:
    # Warm wooden tap
    rng = random.Random(10)
    n = int(SAMPLE_RATE * 0.075)
    buf = [0.0] * n
    for i in range(n):
        t = i / SAMPLE_RATE
        body = math.sin(2.0 * math.pi * (420.0 - 1800.0 * t) * t) * _env_ad(t, 0.002, 0.018)
        snap = (rng.uniform(-1, 1) * 0.25) * _env_ad(t, 0.001, 0.008)
        buf[i] = (body * 0.5 + snap)
    return buf


def make_page_flip() -> list[float]:
    rng = random.Random(11)
    n = int(SAMPLE_RATE * 0.16)
    noise = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    filtered = _lowpass(noise, 0.22)
    out = [0.0] * n
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.sin(math.pi * (t / 0.16)) ** 1.4
        out[i] = filtered[i] * env * 0.55
    return out


def make_dice_roll() -> list[float]:
    rng = random.Random(22)
    buf = [0.0] * int(SAMPLE_RATE * 0.42)
    taps = [0.0, 0.065, 0.12, 0.19, 0.26, 0.31]
    for idx, off in enumerate(taps):
        dur = 0.045
        n = int(SAMPLE_RATE * dur)
        pitch = 680.0 + rng.uniform(-140, 260)
        amp = 0.42 * (0.92 ** idx)
        tap = []
        for i in range(n):
            t = i / SAMPLE_RATE
            e = _env_ad(t, 0.0015, 0.011)
            wood = math.sin(2.0 * math.pi * pitch * t) + 0.45 * math.sin(2.0 * math.pi * pitch * 2.13 * t)
            clack = rng.uniform(-1, 1) * 0.35 * _env_ad(t, 0.001, 0.005)
            tap.append((wood * 0.55 + clack) * e * amp)
        _mix_into(buf, tap, off)
    return buf


def make_footstep() -> list[float]:
    rng = random.Random(33)
    buf = [0.0] * int(SAMPLE_RATE * 0.30)
    for off, scale in ((0.0, 0.7), (0.145, 0.55)):
        n = int(SAMPLE_RATE * 0.12)
        noise = _lowpass([rng.uniform(-1.0, 1.0) for _ in range(n)], 0.14)
        step = []
        for i in range(n):
            t = i / SAMPLE_RATE
            thump = math.sin(2.0 * math.pi * (125.0 - 260.0 * t) * t) * _env_ad(t, 0.003, 0.025)
            gravel = noise[i] * _env_ad(t, 0.004, 0.032) * 0.65
            step.append((thump * 0.65 + gravel) * scale)
        _mix_into(buf, step, off)
    return buf


def make_event_alert() -> list[float]:
    # Warm lute/harp fifth
    buf = [0.0] * int(SAMPLE_RATE * 0.62)
    h = ((1.0, 0.75), (2.0, 0.22), (3.0, 0.08))
    _mix_into(buf, _tone(293.66, 0.42, 0.40, 0.008, 0.18, h), 0.0)   # D4
    _mix_into(buf, _tone(440.00, 0.50, 0.42, 0.008, 0.22, h), 0.11)  # A4
    return buf


def make_combat_start() -> list[float]:
    # Low war drum + metallic steel ring
    rng = random.Random(44)
    buf = [0.0] * int(SAMPLE_RATE * 0.72)
    drum_n = int(SAMPLE_RATE * 0.40)
    drum = [
        math.sin(2.0 * math.pi * (95.0 - 48.0 * (i / SAMPLE_RATE)) * (i / SAMPLE_RATE))
        * _env_ad(i / SAMPLE_RATE, 0.004, 0.16)
        * 0.65
        for i in range(drum_n)
    ]
    _mix_into(buf, drum, 0.0)
    ring_n = int(SAMPLE_RATE * 0.55)
    ring = []
    for i in range(ring_n):
        t = i / SAMPLE_RATE
        scrape = rng.uniform(-1, 1) * _env_ad(t, 0.015, 0.055) * 0.22
        shing = (
            math.sin(2.0 * math.pi * 1180.0 * t) * 0.18
            + math.sin(2.0 * math.pi * 1790.0 * t) * 0.13
            + math.sin(2.0 * math.pi * 2640.0 * t) * 0.07
        ) * _env_ad(t, 0.01, 0.19)
        ring.append(scrape + shing)
    _mix_into(buf, ring, 0.08)
    return buf


def make_sword_hit() -> list[float]:
    rng = random.Random(55)
    buf = [0.0] * int(SAMPLE_RATE * 0.28)
    n = len(buf)
    noise = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    for i in range(n):
        t = i / SAMPLE_RATE
        thud = math.sin(2.0 * math.pi * (160.0 - 450.0 * t) * t) * _env_ad(t, 0.002, 0.04) * 0.55
        clang = (
            math.sin(2.0 * math.pi * 1420.0 * t) * 0.28
            + math.sin(2.0 * math.pi * 2310.0 * t) * 0.20
            + math.sin(2.0 * math.pi * 3490.0 * t) * 0.10
        ) * _env_ad(t, 0.001, 0.065)
        burst = noise[i] * _env_ad(t, 0.001, 0.025) * 0.32
        buf[i] = thud + clang + burst
    return buf


def make_sword_miss() -> list[float]:
    rng = random.Random(66)
    n = int(SAMPLE_RATE * 0.20)
    raw = _lowpass([rng.uniform(-1.0, 1.0) for _ in range(n)], 0.26)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.sin(math.pi * (t / 0.20)) ** 1.6
        out.append(raw[i] * env * 0.55)
    return out


def make_coin_gain() -> list[float]:
    buf = [0.0] * int(SAMPLE_RATE * 0.48)
    h = ((1.0, 0.72), (2.76, 0.22))
    for off, freq in ((0.0, 1318.5), (0.075, 1661.2), (0.15, 2093.0)):
        _mix_into(buf, _tone(freq, 0.28, 0.30, 0.002, 0.085, h), off)
    return buf


def make_camp_rest() -> list[float]:
    # Gentle warm harp chord (C - G - E)
    buf = [0.0] * int(SAMPLE_RATE * 0.90)
    h = ((1.0, 0.78), (2.0, 0.18), (3.0, 0.06))
    _mix_into(buf, _tone(261.63, 0.70, 0.28, 0.015, 0.28, h), 0.0)
    _mix_into(buf, _tone(329.63, 0.65, 0.26, 0.015, 0.28, h), 0.10)
    _mix_into(buf, _tone(392.00, 0.65, 0.24, 0.015, 0.30, h), 0.20)
    return buf


def make_warning() -> list[float]:
    # Somber low horn interval
    buf = [0.0] * int(SAMPLE_RATE * 0.55)
    h = ((1.0, 0.70), (2.0, 0.28), (3.0, 0.14))
    _mix_into(buf, _tone(220.00, 0.32, 0.38, 0.02, 0.15, h), 0.0)
    _mix_into(buf, _tone(196.00, 0.38, 0.40, 0.02, 0.18, h), 0.16)
    return buf


def make_victory() -> list[float]:
    # Bright medieval brass fanfare (D4 - A4 - D5 - F#5)
    buf = [0.0] * int(SAMPLE_RATE * 1.25)
    h = ((1.0, 0.68), (2.0, 0.26), (3.0, 0.12), (4.0, 0.06))
    _mix_into(buf, _tone(293.66, 0.35, 0.28, 0.015, 0.16, h), 0.0)
    _mix_into(buf, _tone(440.00, 0.35, 0.30, 0.015, 0.16, h), 0.15)
    _mix_into(buf, _tone(587.33, 0.75, 0.34, 0.018, 0.34, h), 0.30)
    _mix_into(buf, _tone(739.99, 0.75, 0.28, 0.018, 0.36, h), 0.36)
    return buf


def make_defeat() -> list[float]:
    # Solemn descending cadence
    buf = [0.0] * int(SAMPLE_RATE * 1.30)
    h = ((1.0, 0.74), (2.0, 0.24), (3.0, 0.09))
    _mix_into(buf, _tone(261.63, 0.46, 0.34, 0.025, 0.24, h), 0.0)
    _mix_into(buf, _tone(233.08, 0.46, 0.32, 0.025, 0.24, h), 0.28)
    _mix_into(buf, _tone(196.00, 0.72, 0.36, 0.030, 0.36, h), 0.56)
    return buf


def make_save() -> list[float]:
    buf = [0.0] * int(SAMPLE_RATE * 0.32)
    h = ((1.0, 0.75), (2.0, 0.20))
    _mix_into(buf, _tone(392.00, 0.20, 0.30, 0.005, 0.08, h), 0.0)
    _mix_into(buf, _tone(523.25, 0.24, 0.32, 0.005, 0.10, h), 0.07)
    return buf


def main() -> None:
    generators = {
        "ui_click.wav": make_ui_click,
        "page_flip.wav": make_page_flip,
        "dice_roll.wav": make_dice_roll,
        "footstep.wav": make_footstep,
        "event_alert.wav": make_event_alert,
        "combat_start.wav": make_combat_start,
        "sword_hit.wav": make_sword_hit,
        "sword_miss.wav": make_sword_miss,
        "coin_gain.wav": make_coin_gain,
        "camp_rest.wav": make_camp_rest,
        "warning.wav": make_warning,
        "victory.wav": make_victory,
        "defeat.wav": make_defeat,
        "save.wav": make_save,
    }
    for fname, fn in generators.items():
        path = _write_wav(fname, fn())
        print(f"generated {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
