"""The picture on a clip's post: how loud each person is over the clip, with the part that's kept.

When a clip is made, Polly saves a small list of loudness levels for each person in it
(<sound id>.voices.json, next to the sound): not their audio, just how loud they were,
twenty times a second. The picture is drawn from those levels, so it can show one row
per person. Sounds without them (uploads, older clips) get one row drawn from the sound itself.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import audio

STEP = 0.05  # seconds per saved level
MAX_ROWS = 6  # more people than this: the quietest are put together in one "others" row

# Drawn big and shown smaller by Discord (about half size), so it stays sharp
WIDTH = 1200
PAD = 28
NAME_WIDTH = 210
ROW_HEIGHT = 86
ROW_GAP = 10
HEADER = 58
RULER = 46
BAR = 6
BAR_GAP = 2

BACKGROUND = (30, 31, 34)
KEPT = (242, 120, 75)
CUT = (78, 80, 88)
TEXT = (219, 222, 225)
DIM_TEXT = (181, 186, 193)
MARKER = (242, 243, 245)


def levels(samples: np.ndarray, step: float = STEP) -> list[float]:
    """How loud the samples are, every `step` seconds (root mean square, rounded)."""
    mono = samples.mean(axis=1) if samples.ndim == 2 else samples
    size = max(1, int(round(step * audio.SAMPLE_RATE)))
    count = -(-len(mono) // size)
    padded = np.zeros(count * size, dtype=np.float32)
    padded[: len(mono)] = mono
    rms = np.sqrt((padded.reshape(count, size) ** 2).mean(axis=1))
    return [round(float(x), 5) for x in rms]


def save_voices(path: Path, voices: list[tuple[int, list[float]]]) -> None:
    path.write_text(json.dumps({"step": STEP, "voices": [{"user": u, "levels": lv} for u, lv in voices]}))


def load_voices(path: Path) -> tuple[float, list[tuple[int, list[float]]]] | None:
    """(seconds per level, [(person, levels)]), or None if this sound has none saved."""
    try:
        data = json.loads(path.read_text())
        return float(data["step"]), [(int(v["user"]), [float(x) for x in v["levels"]]) for v in data["voices"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def rows_for_picture(named: list[tuple[str, list[float]]]) -> list[tuple[str, list[float]]]:
    """At most MAX_ROWS rows: the loudest people, in the order they were given, and "others" for the rest."""
    if len(named) <= MAX_ROWS:
        return named
    by_talking = sorted(range(len(named)), key=lambda i: -sum(named[i][1]))
    keep = sorted(by_talking[: MAX_ROWS - 1])
    rest = [named[i][1] for i in by_talking[MAX_ROWS - 1 :]]
    length = max(len(lv) for lv in rest)
    others = np.zeros(length)
    for lv in rest:
        others[: len(lv)] = np.maximum(others[: len(lv)], lv)
    return [named[i] for i in keep] + [("others", others.tolist())]


def tick_every(seconds: float) -> float:
    for every in (1, 2, 5, 10):
        if seconds / every <= 16:
            return every
    return 15


def seconds_label(x: float) -> str:
    return f"{round(x, 2):g} s"


def draw(destination: Path, title: str, rows: list[tuple[str, list[float]]], step: float, whole: float,
         keep_from: float, keep_to: float) -> None:
    """Save a PNG: one row of level bars per name, the kept part bright, a time ruler underneath."""
    rows = rows or [("", [])]
    height = PAD + HEADER + len(rows) * ROW_HEIGHT + (len(rows) - 1) * ROW_GAP + RULER + PAD // 2
    image = Image.new("RGB", (WIDTH, height), BACKGROUND)
    pen = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=26)
    small = ImageFont.load_default(size=22)

    pen.text((PAD, PAD), title, font=font, fill=TEXT)
    kept = f"kept: {seconds_label(keep_from)} to {seconds_label(keep_to)} ({seconds_label(keep_to - keep_from)})"
    pen.text((WIDTH - PAD, PAD), kept, font=font, fill=KEPT, anchor="ra")

    left, right = PAD + NAME_WIDTH, WIDTH - PAD
    bars = (right - left + BAR_GAP) // (BAR + BAR_GAP)
    loudest = max((max(lv) for _, lv in rows if lv), default=0.0) or 1.0
    top = PAD + HEADER
    for name, lv in rows:
        middle = top + ROW_HEIGHT // 2
        label = name if pen.textlength(name, font=font) <= NAME_WIDTH - 16 else name[:14] + "…"
        pen.text((PAD, middle), label, font=font, fill=TEXT, anchor="lm")
        values = np.asarray(lv, dtype=float)
        for i in range(bars):
            t0, t1 = i * whole / bars, (i + 1) * whole / bars
            chunk = values[int(t0 / step) : max(int(t0 / step) + 1, int(t1 / step))]
            level = float(chunk.max()) if len(chunk) else 0.0
            half = max(1, int(np.sqrt(level / loudest) * (ROW_HEIGHT // 2 - 4)))
            x = left + i * (BAR + BAR_GAP)
            colour = KEPT if keep_from <= (t0 + t1) / 2 <= keep_to else CUT
            pen.rectangle((x, middle - half, x + BAR - 1, middle + half), fill=colour)
        top += ROW_HEIGHT + ROW_GAP

    rows_bottom = top - ROW_GAP
    to_x = lambda t: left + (right - left) * t / whole if whole > 0 else left  # noqa: E731
    for t in (keep_from, keep_to):
        x = int(round(to_x(t)))
        pen.rectangle((x - 1, PAD + HEADER - 6, x + 1, rows_bottom + 6), fill=MARKER)

    ruler = rows_bottom + 12
    pen.line((left, ruler, right, ruler), fill=CUT, width=2)
    every = tick_every(whole)
    t = 0.0
    while t <= whole + 1e-9:
        x = to_x(t)
        pen.line((x, ruler, x, ruler + 8), fill=CUT, width=2)
        anchor = "la" if t == 0 else "ra" if whole - t < every / 2 else "ma"
        pen.text((x, ruler + 12), f"{t:g}", font=small, fill=DIM_TEXT, anchor=anchor)
        t += every
    image.save(destination, "PNG")
