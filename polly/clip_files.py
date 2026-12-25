"""Making a clip's files: its sound, its MP3 preview and its picture. Nothing here talks to Discord."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import discord
import numpy as np

from . import audio, picture, recorder


def clip_start(end: float, seconds: float, listening_since: float | None) -> tuple[float, str]:
    """Where a clip of the `seconds` before `end` starts, and a note for its post explaining a shorter one."""
    since = end if listening_since is None else listening_since
    if since > end - seconds:
        return since, f" (Polly had only been listening for {end - since:.0f} s)"
    return end - seconds, ""


def mp3_path(folder: Path, name: str) -> Path:
    """Where to put a sound's MP3, named after it but without the characters file names can't have ("24/7", "what?")."""
    return folder / f"{re.sub(r'[<>:"/|?*\\\x00-\x1f]', '', name).strip(' .') or 'sound'}.mp3"


def make_clip(streams: list[tuple[int, list[recorder.Packet]]], start: float, end: float, destination: Path,
              preview: Path, cut: tuple[int, float] | None = None, voices: Path | None = None) -> float:
    """Decode, mix, trim silence and level a clip; save it and an MP3 preview. Returns its length in seconds.
    `cut` (person, moment Whisper says their "clip that" starts) mutes that person from the phrase on.
    `voices`: where to save how loud each person was, for the clip's picture."""
    tracks = render_voices(
        lambda chosen: recorder.render(chosen, start, end, discord.opus.Decoder), streams, start, cut)
    samples = mix(tracks, lambda: recorder.render([], start, end, discord.opus.Decoder))
    bounds = audio.silence_bounds(samples)
    if bounds is None:
        raise audio.AudioError("Nobody said anything.")
    first, last = bounds
    leveled, _ = audio.level(samples[first:last])
    audio.write_wav(destination, leveled)
    audio.write_mp3(preview, leveled)
    if voices is not None:
        talking = [(who, picture.levels(track[first:last])) for who, track in tracks]
        picture.save_voices(voices, [(who, lv) for who, lv in talking if max(lv, default=0) > 0])
    return len(leveled) / audio.SAMPLE_RATE


def render_voices(render, streams: list[tuple[int, list[recorder.Packet]]], start: float,
                  cut: tuple[int, float] | None) -> list[tuple[int, np.ndarray]]:
    """Each person's audio on its own, in the order they appear, with the person in `cut` muted from where
    their "clip that" really starts. Everyone else is kept, even while they say it."""
    by_person: dict[int, list[list[recorder.Packet]]] = {}
    for who, packets in streams:
        by_person.setdefault(who, []).append(packets)
    tracks = []
    for who, packet_lists in by_person.items():
        track = render(packet_lists)
        if cut is not None and who == cut[0]:
            track = audio.mute_from(track, audio.phrase_start(track, cut[1] - start))
        tracks.append((who, track))
    return tracks


def mix(tracks: list[tuple[int, np.ndarray]], silence) -> np.ndarray:
    """Everyone's tracks added together (`silence()` when there are none)."""
    if not tracks:
        return silence()
    return sum((track for _, track in tracks[1:]), tracks[0][1])


def mix_without_phrase(render, streams: list[tuple[int, list[recorder.Packet]]], start: float,
                       cut: tuple[int, float] | None):
    """Everyone's audio mixed, with the person in `cut` muted from where their "clip that" really starts."""
    return mix(render_voices(render, streams, start, cut), lambda: render([]))


def trim_sound(current: Path, original: Path, cut_start: float, cut_end: float, preview: Path) -> tuple[float, float]:
    """Trim from the untrimmed version (saved the first time). Returns (new length, untrimmed length)."""
    if not original.exists():
        part = original.with_suffix(".part")  # half an original would be trusted as the whole sound
        shutil.copyfile(current, part)
        part.replace(original)
    whole = audio.decode(original)
    kept = audio.cut(whole, cut_start, cut_end)
    leveled, _ = audio.level(kept)
    audio.write_wav(current, leveled)
    audio.write_mp3(preview, leveled)
    if cut_start == 0 and cut_end == 0:
        original.unlink()  # back to whole: nothing to remember
    return len(leveled) / audio.SAMPLE_RATE, len(whole) / audio.SAMPLE_RATE


def draw_clip_picture(image: Path, title: str, source: Path,
                      voices: tuple[float, list[tuple[int, list[float]]]] | None, names: dict[int, str],
                      cuts: tuple[float, float]) -> float:
    """Draw a sound's picture: a row per person if their levels were saved, else one row from the sound.
    Returns the whole (untrimmed) sound's length."""
    whole = audio.wav_seconds(source)
    if voices is not None and voices[1]:
        step, by_person = voices
        rows = picture.rows_for_picture([(names.get(u, "someone"), lv) for u, lv in by_person])
    else:
        step, rows = picture.STEP, [("", picture.levels(audio.decode(source)))]
    picture.draw(image, title, rows, step, whole, cuts[0], whole - cuts[1])
    return whole
