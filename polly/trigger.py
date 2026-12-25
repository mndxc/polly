"""Hearing "clip that" (milestone 3d). "Polly" before it is optional (decision 0014).

Each person's voice is checked on its own, so people talking over each other
don't confuse it. When someone pauses (or every few seconds if they keep
talking), that stretch of their audio is turned into text by Whisper running
on this computer (decision 0004), and the text is searched for the phrase.

Whisper runs on the Mac's graphics chip when it can (mlx-whisper, Apple
silicon only), and otherwise on the processor (faster-whisper, any computer,
including Windows). On the owner's M1 Pro either one takes about 0.3–0.5 s
to check 8 s of speech.

Lessons from the test clip bot (docs/archive/status-2026-12.md):
- Whisper must never retry when it thinks it repeated itself: we really do say
  "yo yo yo yo". One attempt at temperature 0, plus a generous output cap.
- "clip" is sometimes heard as "flip", so both count.
- The clip ends just after the phrase finishes, but the voice of whoever said it
  is muted from the start of the phrase, so "clip that" isn't in the clip.
- Cooldowns are per person.

The words are also kept for the last minute (in memory only, like the audio),
so each clip's post can show who said what (decision 0016).
"""

from __future__ import annotations

import logging
import os
import platform
import re
import sys
import time
from collections.abc import Set
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .recorder import OPUS_SILENCE, RATE, Packet

log = logging.getLogger(__name__)

# No download progress bar when Whisper checks for its model: it would land in the always-on Polly's
# crashes.log and make `tools/live.py status` warn about a crash that didn't happen
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

WHISPER_RATE = 16000
PAUSE_SECONDS = 0.5  # this much quiet after speaking means they finished a sentence
LONGEST_WINDOW = 4.0  # someone talking non-stop is checked every so often anyway…
OVERLAP = 1.5  # …and each check repeats the end of the last, so a phrase cut in half is still heard
LEAD_IN = 0.3  # audio kept from just before the speech started
SHORTEST_SPEECH = 0.25  # shorter than this can't be "clip that" (a cough, a click)
TOO_LATE = 20.0  # speech that waited this long to be checked is skipped (Whisper fell behind)
AFTER_PHRASE = 0.25  # the clip runs on this long after "that", since Whisper's timings run a little early
KEEP_WORDS_SECONDS = 60  # what people said is forgotten with their audio (decision 0003)
CAPTION_GAP = 1.0  # a pause this long in someone's speech starts a new caption line

# Words Whisper writes for "clip", then for "that". Whisper sometimes hears "clip" as "flip"
# (docs/archive/status-2026-12.md).
CLIP_WORDS = {"clip", "clips", "flip", "klip"}
THAT_WORDS = {"that", "this", "dat"}
POLLY_WORDS = {"polly", "poly", "pauly", "paulie", "pollie"}  # "Polly" just before is part of the phrase
# A hint for Whisper so it expects the phrase and spells it the usual way. It doesn't make Whisper imagine
# the phrase in noise or silence, but it can in a short unclear sound (an "mm", a breath): it heard
# "clip that!" and "!" there in a test. So a short sound heard as "clip that" is checked again without it.
# Longer speech isn't: there the hint didn't imagine the phrase, and without it Whisper sometimes misses
# a real one ("every real clip that…" came out as "…that").
PROMPT = "Polly, clip that!"
# That second check is only there to catch imagined phrases, so nearly "clip that" is enough: without the hint,
# a quick but real one often comes out as "click that", "clear that" or "glib that".
RECHECK_SHORTER_THAN = 2.0  # seconds
NEARLY_CLIP = ("cl", "gl", "kl")  # how a misheard "clip" starts
# Memory mlx-whisper keeps for reuse on the graphics chip. Without a limit it grew past 3 GB, for no extra speed.
GRAPHICS_CACHE_BYTES = 128 * 1024 * 1024


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds from the start of the audio Whisper was given
    end: float


def find_trigger(words: list[Word]) -> tuple[Word, Word] | None:
    """The first and last word of the first "(Polly,) clip that" in what someone said, or None."""
    # "clip-that" can come as one word: split on anything that isn't a letter, keeping each part's timing
    parts = [(part, w) for w in words for part in re.split(r"[^a-z]+", w.text.lower()) if part]
    for i in range(len(parts) - 1):
        (first, clip), (second, that) = parts[i], parts[i + 1]
        if first in CLIP_WORDS and second in THAT_WORDS:
            if i > 0 and parts[i - 1][0] in POLLY_WORDS:
                clip = parts[i - 1][1]
            return clip, that
    return None


def nearly_trigger(words: list[Word]) -> bool:
    """Whether this has "clip that", or something Whisper could have misheard it as, like "click that"."""
    parts = [part for w in words for part in re.split(r"[^a-z]+", w.text.lower()) if part]
    return find_trigger(words) is not None or any(
        first.startswith(NEARLY_CLIP) and second in THAT_WORDS for first, second in zip(parts, parts[1:], strict=False))


def find_phrase(words: list[Word]) -> Word | None:
    """The "that" of the first "clip that" in what someone said, or None."""
    found = find_trigger(words)
    return found[1] if found else None


@dataclass(frozen=True)
class Window:
    """A stretch of one person's speech to check."""
    user_id: int
    start: float  # time.monotonic() values
    end: float
    streams: list[list[Packet]]


@dataclass
class SpeechTracker:
    """Decides when a stretch of someone's speech is ready to check, so each moment is checked once."""
    since: float  # nothing before this is checked (when Polly started listening)
    checked_until: dict[int, float] = field(default_factory=dict)  # by person

    def oldest(self, now: float) -> float:
        """How far back the buffer needs to be read for the next due() call."""
        return max(self.since, now - TOO_LATE) - LEAD_IN - 1

    def due(self, recent: dict[int, list[list[Packet]]], now: float) -> list[Window]:
        windows = []
        for user_id, streams in recent.items():
            after = max(self.checked_until.get(user_id, self.since), now - TOO_LATE)
            speech = sorted(p.arrival for s in streams for p in s if p.arrival > after and p.opus != OPUS_SILENCE)
            if not speech:
                continue
            first, last = speech[0], speech[-1]
            if now - last >= PAUSE_SECONDS:  # they finished a sentence
                self.checked_until[user_id] = last
                end = last + 0.1
            elif last - first >= LONGEST_WINDOW:  # still talking: check what they've said so far
                self.checked_until[user_id] = last - OVERLAP
                end = last
            else:
                continue
            if len(speech) * 0.02 < SHORTEST_SPEECH:
                continue
            start = first - 0.02 - LEAD_IN
            windows.append(Window(user_id, start, end,
                                  [[p for p in s if start <= p.arrival <= end] for s in streams]))
        return windows

    def heard(self, user_id: int, until: float) -> None:
        """The phrase was found up to here: don't check this speech again (no second clip from the overlap)."""
        self.checked_until[user_id] = max(self.checked_until.get(user_id, self.since), until)


@dataclass(frozen=True)
class Spoken:
    """One word someone said, at its real time (time.monotonic() values)."""
    user_id: int
    start: float
    end: float
    text: str


@dataclass
class Transcript:
    """What each person said in the last minute, for the who-said-what lines under a clip."""
    keep_seconds: float = KEEP_WORDS_SECONDS
    words: list[Spoken] = field(default_factory=list)
    done_until: dict[int, float] = field(default_factory=dict)  # by person: their speech up to here is in `words`
    needed_from: list[float] = field(default_factory=list)  # starts of clips being made, which need these words

    def add(self, window: Window, words: list[Word]) -> None:
        # Long speech is checked in overlapping pieces: skip words already kept from the previous piece
        kept_until = max((w.end for w in self.words if w.user_id == window.user_id), default=float("-inf"))
        for w in words:
            start, end = window.start + w.start, window.start + w.end
            if start >= kept_until - 0.1 and any(c.isalnum() for c in w.text):  # not a lone "!" from the hint
                self.words.append(Spoken(window.user_id, start, end, w.text.strip()))
        self.forget_old(window.end)

    def forget_old(self, now: float) -> None:
        """Drop words older than keep_seconds, except those a clip being made right now still needs."""
        too_old = min([now - self.keep_seconds, *self.needed_from])
        self.words = [w for w in self.words if w.end >= too_old]

    def forget_person(self, user_id: int) -> None:
        self.words = [w for w in self.words if w.user_id != user_id]

    def caught_up(self, checked_until: dict[int, float]) -> None:
        """Everything the tracker has handed out so far has been turned into text."""
        for user_id, until in checked_until.items():
            self.done_until[user_id] = max(self.done_until.get(user_id, float("-inf")), until)

    def lines(self, start: float, end: float, leave_out: Set[int] = frozenset(),
              cut: tuple[int, float] | None = None) -> list[tuple[int, str]]:
        """(person, phrase) for the speech between two moments, one line per phrase, in time order.
        `cut` (person, moment) leaves out what that person said from then on: their "clip that"."""
        return [(phrase[0].user_id, " ".join(w.text for w in phrase))
                for phrase in self._phrases(start, end, leave_out, cut)]

    def sentences(self, start: float, end: float, leave_out: Set[int] = frozenset(),
                  cut: tuple[int, float] | None = None) -> list[str]:
        """The same speech, one sentence each, in the order they were finished."""
        found: list[tuple[float, str]] = []
        for phrase in self._phrases(start, end, leave_out, cut):
            sentence: list[str] = []
            for i, w in enumerate(phrase):
                sentence.append(w.text)
                if w.text.endswith((".", "!", "?", "…")) or i == len(phrase) - 1:
                    found.append((w.end, " ".join(sentence)))
                    sentence = []
        return [text for _, text in sorted(found, key=lambda f: f[0])]

    def _phrases(self, start: float, end: float, leave_out: Set[int],
                 cut: tuple[int, float] | None) -> list[list[Spoken]]:
        phrases: list[list[Spoken]] = []
        current: dict[int, list[Spoken]] = {}  # by person: the phrase they're in the middle of
        for w in sorted(self.words, key=lambda w: w.start):
            if w.end <= start or w.start >= end or w.user_id in leave_out:
                continue
            if cut and w.user_id == cut[0] and w.start >= cut[1] - 0.01:
                continue
            if w.user_id not in current or w.start - current[w.user_id][-1].end >= CAPTION_GAP:
                current[w.user_id] = []
                phrases.append(current[w.user_id])
            current[w.user_id].append(w)
        return phrases


def for_whisper(samples: np.ndarray) -> np.ndarray:
    """Polly's 48 kHz stereo → the 16 kHz mono Whisper wants, at a steady level."""
    mono = samples.mean(axis=1) if samples.ndim == 2 else samples
    factor = RATE // WHISPER_RATE
    mono = mono[: len(mono) // factor * factor].reshape(-1, factor).mean(axis=1).astype(np.float32)
    peak = float(np.max(np.abs(mono))) if len(mono) else 0.0
    if peak > 0.001:
        mono *= 0.9 / peak  # quiet microphones are as easy to understand as loud ones
    return mono


# --- Whisper ---


def _graphics_chip_available() -> bool:
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return False
    try:
        import mlx_whisper  # noqa: F401
    except ImportError:
        return False
    return True


class Transcriber:
    """Speech to text with word timings. Use from one thread at a time.

    POLLY_WHISPER_MODEL in .env picks a different model, e.g. medium.en (slower, more accurate).
    """

    def __init__(self, model: str | None = None):
        self.model = model or os.getenv("POLLY_WHISPER_MODEL") or ""
        self.graphics_chip = _graphics_chip_available()
        self._faster: Any = None  # the faster-whisper model, once it's needed

    @property
    def description(self) -> str:
        how = "the graphics chip (mlx-whisper)" if self.graphics_chip else "the processor (faster-whisper)"
        return f"Whisper {self._model_name()} on {how}"

    def _model_name(self) -> str:
        return self.model or ("small.en" if self.graphics_chip else "base.en")

    def load(self) -> None:
        """Load the model (downloaded the first time, ~150–500 MB), so the first "clip that" isn't slow."""
        started = time.perf_counter()
        if self.graphics_chip:
            import mlx.core

            mlx.core.set_cache_limit(GRAPHICS_CACHE_BYTES)
        self.transcribe(np.zeros(WHISPER_RATE, dtype=np.float32))
        log.info("Listening for \"clip that\" with %s (ready in %.1f s)",
                 self.description, time.perf_counter() - started)

    def transcribe(self, audio: np.ndarray, hint: bool = True) -> list[Word]:
        """The words in `audio`, with their timings. `hint=False` leaves out the "Polly, clip that!" hint."""
        prompt = PROMPT if hint else None
        cap = min(224, 30 + int(len(audio) / WHISPER_RATE * 20))  # generous: ~20 word pieces per second
        if self.graphics_chip:
            import mlx_whisper

            name = self._model_name()
            repo = name if "/" in name else f"mlx-community/whisper-{name}-mlx"
            result = mlx_whisper.transcribe(
                audio, path_or_hf_repo=repo, language="en", temperature=0.0, condition_on_previous_text=False,
                initial_prompt=prompt, word_timestamps=True, verbose=None, sample_len=cap)
            return [Word(w["word"], w["start"], w["end"])
                    for s in result["segments"] for w in s.get("words", [])]
        if self._faster is None:
            from faster_whisper import WhisperModel

            self._faster = WhisperModel(self._model_name(), device="cpu", compute_type="int8")
        segments, _ = self._faster.transcribe(
            audio, language="en", beam_size=1, temperature=0.0, condition_on_previous_text=False,
            initial_prompt=prompt, word_timestamps=True, vad_filter=False, max_new_tokens=cap)
        return [Word(w.word, w.start, w.end) for s in segments for w in (s.words or [])]
