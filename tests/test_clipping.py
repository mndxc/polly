"""Where a clip starts, and the who-said-what lines under its post."""

from polly.bot import MESSAGE_LIMIT, add_captions, clip_start


def test_a_clip_is_the_last_30_seconds():
    assert clip_start(100.0, 30, listening_since=0.0, last_clip_end=None) == (70.0, "")


def test_a_clip_starts_where_the_last_one_ended():
    # "clip that" 18 s after a clip: the new one mustn't contain the old one again
    start, note = clip_start(100.0, 30, listening_since=0.0, last_clip_end=82.0)
    assert start == 82.0 and "last clip" in note


def test_an_older_clip_doesnt_shorten_a_new_one():
    assert clip_start(100.0, 30, listening_since=0.0, last_clip_end=50.0) == (70.0, "")


def test_only_what_polly_heard():
    start, note = clip_start(100.0, 30, listening_since=90.0, last_clip_end=None)
    assert start == 90.0 and "10 s" in note


def test_never_starts_after_it_ends():
    start, _ = clip_start(100.0, 30, listening_since=0.0, last_clip_end=101.0)
    assert start == 100.0


def test_captions_are_quoted_lines():
    assert add_captions("News", [("Jon", "ha ha"), ("Sam", "clip that")]) == \
        "News\n> **Jon:** ha ha\n> **Sam:** clip that"


def test_long_captions_are_cut_to_fit_one_message():
    text = add_captions("News", [("Jon", "word " * 50)] * 100)
    assert len(text) <= MESSAGE_LIMIT and text.endswith("\n> …")
