import logging
from types import SimpleNamespace

from polly import activity


def fake_interaction():
    return SimpleNamespace(guild=SimpleNamespace(name="Polly Lab"), user=SimpleNamespace(name="megoliath", id=42))


def test_lines_say_who_did_what(caplog):
    with caplog.at_level(logging.INFO, logger="polly.activity"):
        activity.record(fake_interaction(), "rename “glass” → “glass 2”")
        activity.refused(fake_interaction(), "play “glass 2” (button)", "Join a voice channel first.")
    assert caplog.messages == [
        "Polly Lab | megoliath (42) | rename “glass” → “glass 2”",
        "Polly Lab | megoliath (42) | play “glass 2” (button) REFUSED: Join a voice channel first.",
    ]


def test_log_file_is_written(tmp_path):
    activity.log_to_file(tmp_path)
    try:
        activity.record(fake_interaction(), "/stop")
        text = (tmp_path / activity.LOG_FILE_NAME).read_text(encoding="utf-8")
    finally:
        for h in list(activity.log.handlers):
            activity.log.removeHandler(h)
            h.close()
    assert "Polly Lab | megoliath (42) | /stop" in text
