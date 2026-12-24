import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from polly import activity


def fake_interaction(in_call=False):
    people = [SimpleNamespace(bot=False), SimpleNamespace(bot=False), SimpleNamespace(bot=True)]  # Polly is there too
    voice = SimpleNamespace(channel=SimpleNamespace(members=people)) if in_call else None
    return SimpleNamespace(guild=SimpleNamespace(name="Polly Lab"),
                           user=SimpleNamespace(name="alex", id=42, voice=voice),
                           created_at=datetime.now(UTC) - timedelta(seconds=2))


def test_lines_say_who_did_what(caplog):
    with caplog.at_level(logging.INFO, logger="polly.activity"):
        activity.record(fake_interaction(in_call=True), "rename “glass” → “glass 2”")
        activity.refused(fake_interaction(), "play “glass 2” (button)", "Join a voice channel first.")
    assert caplog.messages == [
        "Polly Lab | alex (42) | rename “glass” → “glass 2” [2.0 s, 2 in call]",
        "Polly Lab | alex (42) | play “glass 2” (button) REFUSED: Join a voice channel first. [2.0 s, not in call]",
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
    assert "Polly Lab | alex (42) | /stop" in text
