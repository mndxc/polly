"""Turning an uploaded sound file into something Polly can play.

Every sound is decoded (any common format), converted to Discord's format
(48 kHz, stereo, 16-bit) and evened out in loudness, so a quiet clip and a
loud meme sound come out at about the same volume. The result is saved as WAV.
"""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path

import av
import numpy as np
import pyloudnorm

SAMPLE_RATE = 48000
CHANNELS = 2
MAX_SECONDS = 60

# How loud every sound ends up, in LUFS (perceived loudness; higher is louder).
# -18 sits comfortably next to people talking on Discord.
TARGET_LUFS = -18.0
# Highest allowed sample level after leveling: -1 dB below full scale, to avoid distortion.
PEAK_LIMIT = 10 ** (-1 / 20)


class AudioError(Exception):
    """A file Polly can't use. The message is shown to the person who uploaded it."""


@dataclass
class PreparedSound:
    duration: float  # seconds
    loudness_before: float  # LUFS of the original


def decode(path: Path) -> np.ndarray:
    """Decode any audio file into float samples of shape (n, 2) at 48 kHz."""
    try:
        container = av.open(str(path))
    except (av.error.FFmpegError, OSError) as e:
        raise AudioError("That file isn't a sound file Polly can read.") from e
    with container:
        if not container.streams.audio:
            raise AudioError("That file has no sound in it.")
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="flt", layout="stereo", rate=SAMPLE_RATE)
        chunks = []
        limit = (MAX_SECONDS + 1) * SAMPLE_RATE
        total = 0
        try:
            for frame in container.decode(stream):
                for out in resampler.resample(frame):
                    chunk = out.to_ndarray().reshape(-1, CHANNELS)
                    chunks.append(chunk)
                    total += len(chunk)
                if total > limit:
                    raise AudioError(f"That sound is longer than {MAX_SECONDS} seconds.")
            for out in resampler.resample(None):  # flush what the resampler still holds
                chunks.append(out.to_ndarray().reshape(-1, CHANNELS))
        except av.error.FFmpegError as e:
            raise AudioError("That file seems to be damaged.") from e
    if not chunks:
        raise AudioError("That file has no sound in it.")
    samples = np.concatenate(chunks).astype(np.float32)
    if len(samples) > MAX_SECONDS * SAMPLE_RATE:
        raise AudioError(f"That sound is longer than {MAX_SECONDS} seconds.")
    return samples


def measure_loudness(samples: np.ndarray) -> float:
    """Perceived loudness in LUFS. Very short sounds are padded with silence to be measurable."""
    meter = pyloudnorm.Meter(SAMPLE_RATE)
    min_len = int(0.4 * SAMPLE_RATE) + 1  # the meter needs at least one 400 ms block
    if len(samples) < min_len:
        # silence is ignored by the measurement, so padding doesn't change the result
        samples = np.concatenate([samples, np.zeros((min_len - len(samples), CHANNELS), np.float32)])
    return float(meter.integrated_loudness(samples))


def level(samples: np.ndarray) -> tuple[np.ndarray, float]:
    """Return the samples at TARGET_LUFS (never louder than PEAK_LIMIT) and the original loudness."""
    loudness = measure_loudness(samples)
    if not np.isfinite(loudness) or loudness < -70:
        raise AudioError("That sound is silent.")
    out = samples * np.float32(10 ** ((TARGET_LUFS - loudness) / 20))
    peak = float(np.abs(out).max())
    if peak > PEAK_LIMIT:
        out *= np.float32(PEAK_LIMIT / peak)  # a very peaky sound ends up a little quieter instead of distorting
    return out, loudness


def write_wav(path: Path, samples: np.ndarray) -> None:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(CHANNELS)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())


def prepare(source: Path, destination: Path) -> PreparedSound:
    """Decode, level and save a sound. Raises AudioError if the file can't be used."""
    samples = decode(source)
    if len(samples) < SAMPLE_RATE // 20:
        raise AudioError("That sound is too short.")
    leveled, loudness = level(samples)
    write_wav(destination, leveled)
    return PreparedSound(duration=len(samples) / SAMPLE_RATE, loudness_before=loudness)
