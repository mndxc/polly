"""Hearing "clip that" (milestone 3d). "Polly" before it is optional (decision 0014).

Each person's voice is checked on its own, so people talking over each other
don't confuse it. When someone pauses (or every few seconds if they keep
talking), that stretch of their audio is turned into text by Whisper running
on this computer (decision 0004), and the text is searched for the phrase.

Whisper runs on the Mac's graphics chip when it can (mlx-whisper, Apple
silicon only), and otherwise on the processor (faster-whisper, any computer,
including Windows). On the owner's M1 Pro either one takes about 0.3–0.5 s
to check 8 s of speech.

Lessons from the test clip bot (docs/status.md):
- Whisper must never retry when it thinks it repeated itself: we really do say
  "yo yo yo yo". One attempt at temperature 0, plus a generous output cap.
- "clip" is sometimes heard as "flip", so both count.
- The clip ends just after the phrase finishes, so "clip that" is heard at the end.
- Cooldowns are per person.
"""

from __future__ import annotations

import logging
import os
import platform
import re
import sys
import time
from dataclasses import dataclass, field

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

# Words Whisper writes for "clip", then for "that". Whisper sometimes hears "clip" as "flip" (status.md).
CLIP_WORDS = {"clip", "clips", "flip", "klip"}
THAT_WORDS = {"that", "this", "dat"}
# A hint for Whisper so it expects the phrase and spells it the usual way. Tested: it doesn't make
# Whisper imagine the phrase in noise or silence.
PROMPT = "Polly, clip that!"


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds from the start of the audio Whisper was given
    end: float


def find_phrase(words: list[Word]) -> Word | None:
    """The "that" of the first "clip that" in what someone said, or None."""
    # "clip-that" can come as one word: split on anything that isn't a letter, keeping each part's timing
    parts = [(part, w) for w in words for part in re.split(r"[^a-z]+", w.text.lower()) if part]
    for (first, _), (second, word) in zip(parts, parts[1:]):
        if first in CLIP_WORDS and second in THAT_WORDS:
            return word
    return None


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
        self._faster = None

    @property
    def description(self) -> str:
        how = "the graphics chip (mlx-whisper)" if self.graphics_chip else "the processor (faster-whisper)"
        return f"Whisper {self._model_name()} on {how}"

    def _model_name(self) -> str:
        return self.model or ("small.en" if self.graphics_chip else "base.en")

    def load(self) -> None:
        """Load the model (downloaded the first time, ~150–500 MB), so the first "clip that" isn't slow."""
        started = time.perf_counter()
        self.transcribe(np.zeros(WHISPER_RATE, dtype=np.float32))
        log.info("Listening for \"clip that\" with %s (ready in %.1f s)", self.description, time.perf_counter() - started)

    def transcribe(self, audio: np.ndarray) -> list[Word]:
        cap = min(224, 30 + int(len(audio) / WHISPER_RATE * 20))  # generous: ~20 word pieces per second
        if self.graphics_chip:
            import mlx_whisper

            name = self._model_name()
            repo = name if "/" in name else f"mlx-community/whisper-{name}-mlx"
            result = mlx_whisper.transcribe(
                audio, path_or_hf_repo=repo, language="en", temperature=0.0, condition_on_previous_text=False,
                initial_prompt=PROMPT, word_timestamps=True, verbose=None, sample_len=cap)
            return [Word(w["word"], w["start"], w["end"])
                    for s in result["segments"] for w in s.get("words", [])]
        if self._faster is None:
            from faster_whisper import WhisperModel

            self._faster = WhisperModel(self._model_name(), device="cpu", compute_type="int8")
        segments, _ = self._faster.transcribe(
            audio, language="en", beam_size=1, temperature=0.0, condition_on_previous_text=False,
            initial_prompt=PROMPT, word_timestamps=True, vad_filter=False, max_new_tokens=cap)
        return [Word(w.word, w.start, w.end) for s in segments for w in (s.words or [])]
