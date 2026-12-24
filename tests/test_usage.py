"""The usage summary reads the activity log, from before and after it had timings."""

from tools import usage

LOG = """\
2026-12-20 20:00:00 Lab | Polly | alex (1) said “clip that” → “clip 1” (14.0 s) in #General
2026-12-20 20:01:00 Lab | alex (1) | trim “clip 1” (start at 10 s menu) → 4.0 s (cut 10 s / 0 s)
2026-12-20 20:01:30 Lab | alex (1) | trim “clip 1” (End ◀ ¼ s button) → 3.8 s (cut 10 s / 0.25 s)
2026-12-25 20:00:00 Lab | alex (1) | opened the rename form for “clip 1” [0.1 s, 3 in call]
2026-12-25 20:00:09 Lab | alex (1) | rename “clip 1” → “goat” [0.1 s, 3 in call]
2026-12-25 20:00:20 Lab | sam (2) | opened the rename form for “goat” [0.1 s, 3 in call]
2026-12-25 20:01:00 Lab | sam (2) | play “goat” (button) in #General [0.4 s, 3 in call]
2026-12-25 20:02:00 Lab | sam (2) | play “goat” (button) REFUSED: Join a voice channel first. [0.1 s, not in call]
2026-12-25 20:03:00 Lab | Polly | sam (2) said “clip that” → “The goat is back” (9.0 s) in #General [1.4 s, 3 in call]
not a log line
"""


def test_summary():
    events = usage.read(LOG.splitlines())
    assert len(events) == 9 and events[0].took is None and (events[6].took, events[6].in_call) == (0.4, 3)
    text = usage.summary("Lab", events)
    assert "alex: 5 actions on 2 day(s), 0 plays, 1 clips" in text
    assert "sam: 4 actions on 1 day(s), 1 plays, 1 clips" in text
    assert "Clips made: 2. Played 1, trimmed 1, renamed 1, deleted 0" in text
    assert "usually 2 steps over 30 s (most: 2 steps), down to 3.8 s" in text
    assert "Rename forms: 2 opened, 1 left without an answer" in text
    assert "Time to play a sound: usually 0.4 s" in text and "Time to make a clip: usually 1.4 s" in text
    assert "1× play … (button) REFUSED: Join a voice channel first." in text
