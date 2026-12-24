"""Hearing "clip that": finding the phrase, and deciding when someone's speech is ready to check."""

import itertools
from types import SimpleNamespace

import numpy as np
import pytest

from polly import clipping
from polly.recorder import FRAME_SAMPLES, OPUS_SILENCE, Packet, VoiceBuffer
from polly.trigger import (
    LONGEST_WINDOW,
    OVERLAP,
    PAUSE_SECONDS,
    SpeechTracker,
    Word,
    find_phrase,
    find_trigger,
    for_whisper,
)


def words(text: str) -> list[Word]:
    return [Word(f" {w}", i * 0.3, i * 0.3 + 0.25) for i, w in enumerate(text.split())]


def test_finds_the_phrase_and_its_end():
    found = find_phrase(words("Ha ha ha, Polly, clip that! That was great"))
    assert found is not None and found.text == " that!" and found.end == 5 * 0.3 + 0.25


def test_the_whole_phrase_includes_polly_just_before():
    first, last = find_trigger(words("that was great Polly, clip that!"))
    assert first.text == " Polly," and last.text == " that!"
    first, _ = find_trigger(words("that was great clip that"))
    assert first.text == " clip"


def test_phrase_variants_whisper_writes():
    for text in ["Clip that.", "clip-that", "Flip that!", "Polly clip this", "CLIP THAT"]:
        assert find_phrase(words(text)) is not None, text


def test_ordinary_talk_is_not_the_phrase():
    for text in ["that clip was funny", "clip", "I'll clip it later", "yo yo yo yo yo", ""]:
        assert find_phrase(words(text)) is None, text


def speech(start: float, seconds: float, seq: int = 0, silent: bool = False) -> list[Packet]:
    n = int(round(seconds / 0.02))
    return [Packet(start + (i + 1) * 0.02, seq + i, (seq + i) * FRAME_SAMPLES, OPUS_SILENCE if silent else b"x")
            for i in range(n)]


def test_checked_once_after_a_pause():
    tracker = SpeechTracker(since=0.0)
    talk = {1: [speech(10.0, 2.0)]}
    assert tracker.due(talk, now=12.1) == []  # still might be talking
    [window] = tracker.due(talk, now=12.0 + PAUSE_SECONDS + 0.05)
    assert window.user_id == 1 and window.start < 10.0 and window.end > 12.0
    assert tracker.due(talk, now=13.0) == []  # never checked twice


def test_someone_who_never_stops_is_checked_as_they_go():
    tracker = SpeechTracker(since=0.0)
    stream = speech(10.0, 30.0)
    windows = []
    for tick in np.arange(10.0, 40.0, 0.2):
        heard = {1: [[p for p in stream if p.arrival <= tick]]}
        windows += tracker.due(heard, now=tick)
    assert len(windows) >= 4
    for a, b in itertools.pairwise(windows):
        assert b.start < a.end  # each check overlaps the last, so a phrase cut in half is still heard
        assert a.end - b.start <= OVERLAP + 1
    assert all(w.end - w.start <= LONGEST_WINDOW + 1 for w in windows)


def test_people_are_checked_separately():
    tracker = SpeechTracker(since=0.0)
    talk = {1: [speech(10.0, 1.0)], 2: [speech(10.5, 3.0)]}
    [first] = tracker.due(talk, now=11.6)
    assert first.user_id == 1  # person 2 is still talking
    [second] = tracker.due(talk, now=14.0)
    assert second.user_id == 2


def test_coughs_and_silence_are_not_checked():
    tracker = SpeechTracker(since=0.0)
    assert tracker.due({1: [speech(10.0, 0.1)]}, now=12.0) == []
    assert tracker.due({2: [speech(10.0, 2.0, silent=True)]}, now=13.0) == []


def test_speech_found_is_not_checked_again():
    tracker = SpeechTracker(since=0.0)
    tracker.heard(1, 20.0)
    assert tracker.due({1: [speech(15.0, 4.0)]}, now=21.0) == []


def test_for_whisper_is_16k_mono_and_level():
    t = np.arange(48000) / 48000
    stereo = np.stack([np.sin(2 * np.pi * 300 * t) * 0.05] * 2, axis=1).astype(np.float32)
    out = for_whisper(stereo)
    assert out.dtype == np.float32 and out.shape == (16000,)
    assert 0.85 < np.max(np.abs(out)) <= 0.9 + 1e-6


def test_buffer_gives_recent_speech_by_person():
    buffer = VoiceBuffer(clock=lambda: 30.0)
    buffer.start()
    for p in speech(10.0, 1.0):
        buffer.add(111, 1, p)
    for p in speech(20.0, 1.0):
        buffer.add(222, 2, p)
    recent = buffer.recent(since=15.0)
    assert list(recent) == [2] and len(recent[2][0]) == 50


# --- who said what (captions under clips) ---

from polly.trigger import CAPTION_GAP, Transcript, Window  # noqa: E402


def window(user_id: int, start: float, end: float) -> Window:
    return Window(user_id, start, end, [])


def test_captions_one_line_per_phrase_in_time_order():
    t = Transcript()
    t.add(window(1, 10.0, 12.0), words("ha ha ha"))  # 10.0–10.85
    t.add(window(2, 10.5, 12.0), words("no way"))  # 10.5–10.85
    t.add(window(1, 20.0, 22.0), words("clip that"))
    assert t.lines(0, 30) == [(1, "ha ha ha"), (2, "no way"), (1, "clip that")]


def test_a_lone_exclamation_mark_isnt_a_caption():
    t = Transcript()
    t.add(window(1, 0.0, 1.0), words("!"))  # what Whisper's hint can turn a breath into
    t.add(window(1, 5.0, 7.0), words("so funny!"))
    assert t.lines(0, 10) == [(1, "so funny!")]


def test_repeated_words_are_kept():
    t = Transcript()
    t.add(window(1, 0.0, 3.0), words("yo yo yo yo yo"))
    assert t.lines(0, 5) == [(1, "yo yo yo yo yo")]


def test_overlapping_checks_dont_repeat_words():
    t = Transcript()
    t.add(window(1, 0.0, 4.0), words("one two three"))  # ends at 0.85
    t.add(window(1, 0.6, 4.0), words("three four"))  # "three" again at 0.6, then "four" at 0.9
    assert t.lines(0, 5) == [(1, "one two three four")]


def test_captions_only_for_the_clip_and_not_for_people_left_out():
    t = Transcript()
    t.add(window(1, 0.0, 1.0), words("before"))
    t.add(window(1, 10.0, 11.0), words("during"))
    t.add(window(2, 10.0, 11.0), words("private"))
    assert t.lines(5, 15, leave_out={2}) == [(1, "during")]


def test_a_long_pause_starts_a_new_line():
    t = Transcript()
    t.add(window(1, 0.0, 1.0), words("first"))
    t.add(window(1, 0.25 + CAPTION_GAP + 0.1, 3.0), words("second"))
    assert t.lines(0, 5) == [(1, "first"), (1, "second")]


def test_words_are_forgotten_after_a_minute():
    t = Transcript()
    t.add(window(1, 0.0, 1.0), words("old"))
    t.add(window(1, 70.0, 71.0), words("new"))
    assert t.lines(0, 100) == [(1, "new")]


def test_captions_leave_out_the_speakers_clip_that_but_not_others():
    t = Transcript()
    t.add(window(1, 10.0, 12.0), words("so funny clip that"))  # "clip" at 10.6
    t.add(window(2, 10.0, 12.0), words("ha ha ha ha"))  # talking over it
    assert t.lines(0, 20, cut=(1, 10.6)) == [(1, "so funny"), (2, "ha ha ha ha")]


@pytest.mark.parametrize("second_listen, kept", [
    ("clip that", True), ("Click that.", True), ("Clear that!", True), ("Glib that", True),
    ("Mm.", False), ("Get that.", False), ("Thank you.", False), ("Click", False), ("", False)])
def test_a_short_clip_that_only_needs_to_be_nearly_heard_twice(monkeypatch, second_listen, kept):
    monkeypatch.setattr(clipping.recorder, "render", lambda *_: np.zeros((48000, 2), np.float32))
    heard = {True: words("clip that"), False: words(second_listen)}
    whisper = SimpleNamespace(transcribe=lambda _, hint=True: heard[hint])
    found, _ = clipping.check_window(whisper, window(1, 0.0, 0.9))
    assert bool(find_trigger(found)) == kept
