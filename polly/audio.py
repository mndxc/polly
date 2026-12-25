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
# The kinds of file Polly opens, by FFmpeg's names. Only plain sound and video files: FFmpeg also reads playlists,
# which can point at any other file on this computer.
FILE_TYPES = ("aac,ac3,aiff,amr,asf,au,avi,caf,flac,flv,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,mp3,mpeg,mpegts,"
              "ogg,w64,wav")
# Real sounds are 8,000 to 192,000. Far outside that, a tiny file can take gigabytes to convert
SAMPLE_RATES = range(4000, 768_001)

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
        container = av.open(str(path), options={"format_whitelist": FILE_TYPES, "protocol_whitelist": "file"})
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
        seconds = 0.0
        try:
            for frame in container.decode(stream):
                if frame.sample_rate not in SAMPLE_RATES:
                    raise AudioError("That file has an unusual sample rate Polly can't use.")
                seconds += frame.samples / frame.sample_rate
                if seconds > MAX_SECONDS + 1:  # before converting it: one piece can be hours long
                    raise AudioError(f"That sound is longer than {MAX_SECONDS} seconds.")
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
    part = path.with_suffix(".part")  # so a crash, or someone playing it meanwhile, never meets half a file
    try:
        with wave.open(str(part), "wb") as w:
            w.setnchannels(CHANNELS)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(pcm.tobytes())
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def prepare(source: Path, destination: Path) -> PreparedSound:
    """Decode, level and save a sound. Raises AudioError if the file can't be used."""
    return save(decode(source), destination)


def save(samples: np.ndarray, destination: Path) -> PreparedSound:
    """Level and save samples as a sound. Raises AudioError if they're too short or silent."""
    if len(samples) < SAMPLE_RATE // 20:
        raise AudioError("That sound is too short.")
    leveled, loudness = level(samples)
    write_wav(destination, leveled)
    return PreparedSound(duration=len(samples) / SAMPLE_RATE, loudness_before=loudness)


# --- clips ---

SILENCE_DB = -45.0  # quieter than this (per 20 ms) counts as nobody talking
TRIM_PADDING = 0.25  # seconds of quiet kept before and after the talking
MIN_CLIP_SECONDS = 1.0


def trim_silence(samples: np.ndarray) -> np.ndarray | None:
    """Cut the quiet start and end off, keeping a little padding and every pause in the middle.

    Returns None if there's no talking at all.
    """
    bounds = silence_bounds(samples)
    return None if bounds is None else samples[bounds[0] : bounds[1]]


def silence_bounds(samples: np.ndarray) -> tuple[int, int] | None:
    """Where trim_silence cuts (first and last sample kept, as a slice), or None if there's no talking."""
    frame = SAMPLE_RATE // 50
    frames = len(samples) // frame
    if frames == 0:
        return None
    rms = np.sqrt((samples[: frames * frame].reshape(frames, -1) ** 2).mean(axis=1))
    loud = np.flatnonzero(rms > 10 ** (SILENCE_DB / 20))
    if len(loud) == 0:
        return None
    pad = int(TRIM_PADDING * SAMPLE_RATE)
    start = max(0, loud[0] * frame - pad)
    end = min(len(samples), (loud[-1] + 1) * frame + pad)
    short = int(MIN_CLIP_SECONDS * SAMPLE_RATE) - (end - start)
    if short > 0:  # never shorter than MIN_CLIP_SECONDS: grow both ends, within the clip
        start = max(0, start - short // 2)
        end = min(len(samples), start + int(MIN_CLIP_SECONDS * SAMPLE_RATE))
    return int(start), int(end)


PHRASE_SEARCH = (0.05, 0.35)  # look this far before and after where Whisper says "clip that" starts
FADE_SECONDS = 0.01


def phrase_start(samples: np.ndarray, at: float) -> int:
    """Where the speaker really starts "clip that", in samples, from Whisper's guess `at` (seconds).

    Whisper's timings run a little early. Every word starting with "k" (or "p") begins with a moment of
    silence, so the first quiet moment from just before Whisper's guess is the gap before the phrase.
    Not the quietest one: "clip" has another silence inside it, just before the "p". Tested on real clips.
    """
    frame = SAMPLE_RATE // 100
    lo = max(0, int((at - PHRASE_SEARCH[0]) * SAMPLE_RATE))
    hi = min(len(samples), int((at + PHRASE_SEARCH[1]) * SAMPLE_RATE))
    quiet = 10 ** (SILENCE_DB / 20)
    best, best_at = float("inf"), lo
    for i in range(lo, hi - frame + 1, frame // 2):
        level = float(np.sqrt((samples[i:i + frame] ** 2).mean()))
        if level < quiet:
            return i
        if level < best:
            best, best_at = level, i
    return best_at  # never quiet: the quietest moment


def mute_from(samples: np.ndarray, index: int) -> np.ndarray:
    """Silence everything from `index` on, with a very short fade so there's no click."""
    out = samples.copy()
    index = max(0, min(index, len(out)))
    fade = min(int(FADE_SECONDS * SAMPLE_RATE), index)
    ramp = np.linspace(1, 0, fade, dtype=np.float32)
    out[index - fade:index] *= ramp[:, None] if out.ndim == 2 else ramp
    out[index:] = 0
    return out


def cut(samples: np.ndarray, cut_start: float, cut_end: float) -> np.ndarray:
    """Remove seconds from the start and the end. Raises AudioError if too little would be left."""
    if cut_start < 0 or cut_end < 0:
        raise AudioError("The seconds to cut can't be negative.")
    start = int(round(cut_start * SAMPLE_RATE))
    end = len(samples) - int(round(cut_end * SAMPLE_RATE))
    if end - start < SAMPLE_RATE // 5:
        total = len(samples) / SAMPLE_RATE
        raise AudioError(f"That would leave almost nothing: the untrimmed sound is {total:.1f} s long.")
    return samples[start:end]


def wav_seconds(path: Path) -> float:
    """The length of one of Polly's saved sounds, read from its header."""
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def write_mp3(path: Path, samples: np.ndarray) -> None:
    """Save a copy people can listen to in Discord before playing it to everyone."""
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mp3", rate=SAMPLE_RATE, layout="stereo")
        stream.codec_context.bit_rate = 128_000
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").reshape(1, -1)
        frame = av.AudioFrame.from_ndarray(pcm, format="s16", layout="stereo")
        frame.sample_rate = SAMPLE_RATE
        formats = stream.codec_context.codec.audio_formats
        assert formats  # every MP3 encoder lists the formats it takes
        resampler = av.AudioResampler(format=formats[0].name, layout="stereo",
                                      rate=SAMPLE_RATE, frame_size=stream.codec_context.frame_size or None)
        for f in [*resampler.resample(frame), *resampler.resample(None)]:
            for packet in stream.encode(f):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
