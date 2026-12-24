"""Where a clip starts, cutting "clip that" out of it, and the who-said-what lines under its post."""

import numpy as np

from polly import audio
from polly.captions import MESSAGE_LIMIT, TRIM_NOTE_ROOM, add_captions, with_trim_note
from polly.clip_files import clip_start, mix_without_phrase

RATE = audio.SAMPLE_RATE


def test_a_clip_is_the_last_30_seconds_even_right_after_another():
    assert clip_start(100.0, 30, listening_since=0.0) == (70.0, "")


def test_only_what_polly_heard():
    start, note = clip_start(100.0, 30, listening_since=90.0)
    assert start == 90.0 and "10 s" in note


def tone(seconds: float, level: float = 0.3) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    wave = (level * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    return np.stack([wave, wave], axis=1)


def quiet(seconds: float) -> np.ndarray:
    return np.zeros((int(seconds * RATE), 2), dtype=np.float32)


def test_phrase_starts_at_the_first_quiet_moment_not_the_quietest():
    # "...got" | gap before "k" | "cli" | silence before "p" (quieter and longer) | "p that"
    samples = np.concatenate([tone(1.0), quiet(0.03), tone(0.15), quiet(0.08), tone(0.3)])
    at = audio.phrase_start(samples, at=1.0)  # Whisper put "clip" at the right time
    assert 1.0 * RATE - RATE // 100 <= at <= 1.03 * RATE


def test_phrase_start_allows_for_whisper_being_early():
    samples = np.concatenate([tone(1.2), quiet(0.03), tone(0.4)])
    at = audio.phrase_start(samples, at=1.0)  # Whisper says 1.0, but the speech carries on until 1.2
    assert 1.19 * RATE <= at <= 1.23 * RATE


def test_phrase_start_never_quiet_takes_the_quietest():
    samples = np.concatenate([tone(1.0), tone(0.05, level=0.01), tone(0.5)])
    at = audio.phrase_start(samples, at=1.0)
    assert 0.99 * RATE <= at <= 1.05 * RATE


def test_mute_from_silences_the_rest_only():
    out = audio.mute_from(tone(1.0), RATE // 2)
    assert np.all(out[RATE // 2:] == 0) and np.abs(out[: RATE // 2 - RATE // 50]).max() > 0.2


def test_only_the_speaker_is_muted_others_are_kept():
    speaker = np.concatenate([tone(1.0), quiet(0.05), tone(0.5)])  # "funny stuff", then "clip that"
    friend = tone(1.55, level=0.1)  # laughing all the way through
    renders = {1: speaker, 2: friend}
    mixed = mix_without_phrase(lambda chosen: sum(renders[c[0]] for c in chosen) if chosen else quiet(1.55),
                               [(1, [1]), (2, [2])], start=0.0, cut=(1, 1.0))
    assert np.allclose(mixed[: RATE // 2], speaker[: RATE // 2] + friend[: RATE // 2])
    assert np.allclose(mixed[int(1.1 * RATE):], friend[int(1.1 * RATE):])


def test_captions_are_quoted_lines():
    assert add_captions("News", [("Jon", "ha ha"), ("Sam", "clip that")]) == \
        "News\n> **Jon:** ha ha\n> **Sam:** clip that"


def test_long_captions_are_cut_to_fit_one_message():
    text = add_captions("News", [("Jon", "word " * 50)] * 100)
    assert len(text) <= MESSAGE_LIMIT and text.endswith("\n> …")


def test_trim_note_is_replaced_not_stacked():
    post = "🎬 News\n> **Jon:** ha ha"
    once = with_trim_note(post, "Trimmed to 3.0 s")
    twice = with_trim_note(once, "Trimmed to 2.0 s")
    assert twice == post + "\n-# ✂️ Trimmed to 2.0 s"
    assert with_trim_note(twice, None) == post


def test_long_captions_leave_room_for_the_trim_note():
    text = add_captions("News", [("Jon", "word " * 50)] * 100)
    assert len(with_trim_note(text, "x" * (TRIM_NOTE_ROOM - 10))) <= MESSAGE_LIMIT
