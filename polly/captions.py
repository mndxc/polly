"""The text on a clip's post: who said what, and how it's trimmed."""

from __future__ import annotations

TRIM_TIP = "Too long? Pick where it starts and ends below. **✏️ Rename** gives it a better name."
MESSAGE_LIMIT = 2000  # Discord's longest message
TRIM_NOTE_ROOM = 150  # kept free in a clip's post for the "✂️ Trimmed to…" line
TRIM_NOTE = "-# ✂️ "


def add_captions(news: str, lines: list[tuple[str, str]]) -> str:
    """The news, then one `> **Name:** words` line per phrase, cut short to fit in one message."""
    text = news
    for name, words in lines:
        line = f"\n> **{name}:** {words}"
        if len(text) + len(line) > MESSAGE_LIMIT - 4 - TRIM_NOTE_ROOM:
            return text + "\n> …"
        text += line
    return text


def with_trim_note(content: str, note: str | None) -> str:
    """A clip's post with its "✂️ Trimmed to…" line replaced (or removed, for None)."""
    lines = [line for line in content.split("\n") if not line.startswith(TRIM_NOTE)]
    if note is not None:
        lines.append(TRIM_NOTE + note)
    return "\n".join(lines)[:MESSAGE_LIMIT]
