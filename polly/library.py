"""The list of sounds and button panels, kept in a small SQLite database file.

The audio itself lives next to it, in sounds/<server id>/<sound id>.wav. A sound
that has been trimmed also keeps its untrimmed version, <sound id>.original.wav,
so every trim starts from the whole sound and can be undone.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

MAX_NAME_LENGTH = 32
MAX_SOUNDS = 500  # per server: at 11 MB a minute, about 6 GB of the longest sounds (twice that if all are trimmed)
MIN_FREE_BYTES = 2 * 1024**3  # leave the computer this much room


@dataclass
class Sound:
    id: int
    guild_id: int
    name: str
    duration: float
    added_by: int
    plays: int


@dataclass
class Panel:
    guild_id: int
    channel_id: int
    message_id: int
    page: int


class InvalidName(ValueError):
    """A sound name Polly can't accept. The message is shown to the person."""


def clean_name(name: str) -> str:
    name = " ".join(name.split())  # collapse spaces and newlines
    if not name:
        raise InvalidName("The name can't be empty.")
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidName(f"Names can be at most {MAX_NAME_LENGTH} characters.")
    return name


class LibraryFull(Exception):
    """There's no room for another sound. The message is shown to the person."""


class Library:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        data_dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(data_dir / "polly.db")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS sounds (
                id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                name TEXT NOT NULL COLLATE NOCASE,
                duration REAL NOT NULL,
                added_by INTEGER NOT NULL,
                added_at TEXT NOT NULL,
                plays INTEGER NOT NULL DEFAULT 0,
                UNIQUE (guild_id, name)
            );
            CREATE TABLE IF NOT EXISTS left_out (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS auto_join_off (
                guild_id INTEGER PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS voice_trigger_off (
                guild_id INTEGER PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS tidy_channels (
                channel_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS trims (
                sound_id INTEGER PRIMARY KEY,
                cut_start REAL NOT NULL,
                cut_end REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS last_sound_id (
                id INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS panels (
                message_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                page INTEGER NOT NULL
            );
            """
        )
        # uploads that never finished (Polly stopped halfway): free their names
        for row in self.db.execute("SELECT guild_id, id FROM sounds WHERE duration = 0").fetchall():
            self.sound_path(row["guild_id"], row["id"]).unlink(missing_ok=True)
        self.db.execute("DELETE FROM sounds WHERE duration = 0")
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # --- sounds ---

    def sound_path(self, guild_id: int, sound_id: int) -> Path:
        return self.data_dir / "sounds" / str(guild_id) / f"{sound_id}.wav"

    def original_path(self, guild_id: int, sound_id: int) -> Path:
        return self.data_dir / "sounds" / str(guild_id) / f"{sound_id}.original.wav"

    def voices_path(self, guild_id: int, sound_id: int) -> Path:
        """How loud each person was in a clip, for its picture (see picture.py)."""
        return self.data_dir / "sounds" / str(guild_id) / f"{sound_id}.voices.json"

    def next_clip_name(self, guild_id: int) -> str:
        """"clip 1", "clip 2"…: one more than the highest number in use. Numbers of 7 digits or more don't count:
        someone made those up, and counting on from a very long one gives a name that's too long to save."""
        rows = self.db.execute("SELECT name FROM sounds WHERE guild_id = ? AND name LIKE 'clip %'", (guild_id,))
        numbers = [int(m[1]) for (name,) in rows if (m := re.fullmatch(r"clip ([0-9]{1,6})", name, re.IGNORECASE))]
        return self.free_name(guild_id, f"clip {max(numbers, default=0) + 1}")

    def free_name(self, guild_id: int, name: str) -> str:
        """The name, or "name 2", "name 3"… if it's taken (shortened if needed to make room for the number)."""
        free, number = name, 1
        while self.db.execute("SELECT 1 FROM sounds WHERE guild_id = ? AND name = ?",  # uploads in progress count too
                              (guild_id, free)).fetchone():
            number += 1
            ending = f" {number}"
            short = name
            if len(name) + len(ending) > MAX_NAME_LENGTH:
                short = name[: MAX_NAME_LENGTH - len(ending) - 1]  # room for the "…"
                short = (short[: short.rfind(" ")] if " " in short else short).rstrip(" ,;:-–—.…") + "…"
            free = short + ending
        return free

    def check_room(self, guild_id: int) -> None:
        """Raises LibraryFull if this server or the computer has no room for another sound."""
        (count,) = self.db.execute("SELECT COUNT(*) FROM sounds WHERE guild_id = ?", (guild_id,)).fetchone()
        if count >= MAX_SOUNDS:
            raise LibraryFull(f"The soundboard is full ({MAX_SOUNDS} sounds). Delete one first.")
        if shutil.disk_usage(self.data_dir).free < MIN_FREE_BYTES:
            raise LibraryFull("The computer Polly runs on is almost out of disk space. Tell whoever runs Polly.")

    def _new_id(self) -> int:
        """A number no sound has had before. (SQLite would hand out a deleted sound's number again, and buttons
        left over from that one would then work on the new sound.)"""
        (last,) = self.db.execute("SELECT max(coalesce((SELECT max(id) FROM last_sound_id), 0), "
                                  "coalesce((SELECT max(id) FROM sounds), 0))").fetchone()
        self.db.execute("DELETE FROM last_sound_id")
        self.db.execute("INSERT INTO last_sound_id (id) VALUES (?)", (last + 1,))
        return last + 1

    def reserve(self, guild_id: int, name: str, added_by: int) -> Sound:
        """Add a sound entry (duration filled in later by finish). Raises InvalidName if the name is taken."""
        name = clean_name(name)
        try:
            cur = self.db.execute(
                "INSERT INTO sounds (id, guild_id, name, duration, added_by, added_at) VALUES (?, ?, ?, 0, ?, ?)",
                (self._new_id(), guild_id, name, added_by, datetime.now(UTC).isoformat()),
            )
        except sqlite3.IntegrityError:
            self.db.rollback()
            raise InvalidName(f"There's already a sound called “{name}”.") from None
        self.db.commit()
        assert cur.lastrowid is not None  # it always has one after an INSERT
        return Sound(cur.lastrowid, guild_id, name, 0.0, added_by, 0)

    def finish(self, sound_id: int, duration: float) -> None:
        self.db.execute("UPDATE sounds SET duration = ? WHERE id = ?", (duration, sound_id))
        self.db.commit()

    def get(self, guild_id: int, sound_id: int) -> Sound | None:
        row = self.db.execute(
            "SELECT * FROM sounds WHERE guild_id = ? AND id = ? AND duration > 0", (guild_id, sound_id)
        ).fetchone()
        return _sound(row) if row else None

    def find(self, guild_id: int, name: str) -> Sound | None:
        row = self.db.execute(
            "SELECT * FROM sounds WHERE guild_id = ? AND name = ? AND duration > 0", (guild_id, name.strip())
        ).fetchone()
        return _sound(row) if row else None

    def sounds(self, guild_id: int) -> list[Sound]:
        """All ready sounds of a server, in the order they were added."""
        rows = self.db.execute(
            "SELECT * FROM sounds WHERE guild_id = ? AND duration > 0 ORDER BY id", (guild_id,)
        ).fetchall()
        return [_sound(r) for r in rows]

    def rename(self, guild_id: int, sound_id: int, new_name: str) -> str:
        new_name = clean_name(new_name)
        try:
            self.db.execute("UPDATE sounds SET name = ? WHERE guild_id = ? AND id = ?", (new_name, guild_id, sound_id))
        except sqlite3.IntegrityError:
            raise InvalidName(f"There's already a sound called “{new_name}”.") from None
        self.db.commit()
        return new_name

    def delete(self, guild_id: int, sound_id: int) -> None:
        self.db.execute("DELETE FROM sounds WHERE guild_id = ? AND id = ?", (guild_id, sound_id))
        self.db.execute("DELETE FROM trims WHERE sound_id = ?", (sound_id,))
        self.db.commit()
        self.sound_path(guild_id, sound_id).unlink(missing_ok=True)
        self.original_path(guild_id, sound_id).unlink(missing_ok=True)
        self.voices_path(guild_id, sound_id).unlink(missing_ok=True)

    def cuts(self, sound_id: int) -> tuple[float, float]:
        """Seconds cut off the (untrimmed) sound's start and end: (0, 0) if it isn't trimmed."""
        row = self.db.execute("SELECT cut_start, cut_end FROM trims WHERE sound_id = ?", (sound_id,)).fetchone()
        return (row["cut_start"], row["cut_end"]) if row else (0.0, 0.0)

    def set_cuts(self, sound_id: int, cut_start: float, cut_end: float) -> None:
        if cut_start == 0 and cut_end == 0:
            self.db.execute("DELETE FROM trims WHERE sound_id = ?", (sound_id,))
        else:
            self.db.execute("INSERT OR REPLACE INTO trims (sound_id, cut_start, cut_end) VALUES (?, ?, ?)",
                            (sound_id, cut_start, cut_end))
        self.db.commit()

    def count_play(self, sound_id: int) -> None:
        self.db.execute("UPDATE sounds SET plays = plays + 1 WHERE id = ?", (sound_id,))
        self.db.commit()

    # --- people who don't want to be in clips (/privacy) ---

    def left_out(self, guild_id: int) -> set[int]:
        rows = self.db.execute("SELECT user_id FROM left_out WHERE guild_id = ?", (guild_id,))
        return {r[0] for r in rows}

    def set_left_out(self, guild_id: int, user_id: int, leave_out: bool) -> None:
        if leave_out:
            self.db.execute("INSERT OR IGNORE INTO left_out (guild_id, user_id) VALUES (?, ?)", (guild_id, user_id))
        else:
            self.db.execute("DELETE FROM left_out WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
        self.db.commit()

    # --- panels (messages holding play buttons) ---

    def add_panel(self, guild_id: int, channel_id: int, message_id: int, page: int) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO panels (message_id, guild_id, channel_id, page) VALUES (?, ?, ?, ?)",
            (message_id, guild_id, channel_id, page),
        )
        self.db.commit()

    def panels(self, guild_id: int) -> list[Panel]:
        rows = self.db.execute(
            "SELECT * FROM panels WHERE guild_id = ? ORDER BY channel_id, page", (guild_id,)
        ).fetchall()
        return [Panel(r["guild_id"], r["channel_id"], r["message_id"], r["page"]) for r in rows]

    def is_panel_message(self, message_id: int) -> bool:
        return self.db.execute("SELECT 1 FROM panels WHERE message_id = ?", (message_id,)).fetchone() is not None

    # --- auto-join (on unless a server turns it off with /autojoin) ---

    def auto_join(self, guild_id: int) -> bool:
        return self.db.execute("SELECT 1 FROM auto_join_off WHERE guild_id = ?", (guild_id,)).fetchone() is None

    def set_auto_join(self, guild_id: int, on: bool) -> None:
        if on:
            self.db.execute("DELETE FROM auto_join_off WHERE guild_id = ?", (guild_id,))
        else:
            self.db.execute("INSERT OR IGNORE INTO auto_join_off (guild_id) VALUES (?)", (guild_id,))
        self.db.commit()

    # --- "Polly, clip that" (on unless a server turns it off with /voiceclip) ---

    def voice_trigger(self, guild_id: int) -> bool:
        return self.db.execute("SELECT 1 FROM voice_trigger_off WHERE guild_id = ?", (guild_id,)).fetchone() is None

    def set_voice_trigger(self, guild_id: int, on: bool) -> None:
        if on:
            self.db.execute("DELETE FROM voice_trigger_off WHERE guild_id = ?", (guild_id,))
        else:
            self.db.execute("INSERT OR IGNORE INTO voice_trigger_off (guild_id) VALUES (?)", (guild_id,))
        self.db.commit()

    # --- soundboard channels Polly keeps tidy (only the soundboard below its start message) ---

    def set_tidy(self, guild_id: int, channel_id: int, tidy: bool) -> None:
        if tidy:
            self.db.execute("INSERT OR IGNORE INTO tidy_channels (channel_id, guild_id) VALUES (?, ?)",
                            (channel_id, guild_id))
        else:
            self.db.execute("DELETE FROM tidy_channels WHERE channel_id = ?", (channel_id,))
        self.db.commit()

    def is_tidy(self, channel_id: int) -> bool:
        return self.db.execute("SELECT 1 FROM tidy_channels WHERE channel_id = ?", (channel_id,)).fetchone() is not None

    def start_message(self, channel_id: int) -> int | None:
        row = self.db.execute(
            "SELECT message_id FROM panels WHERE channel_id = ? AND page = -1", (channel_id,)).fetchone()
        return row[0] if row else None

    def remove_panel(self, message_id: int) -> None:
        self.db.execute("DELETE FROM panels WHERE message_id = ?", (message_id,))
        self.db.commit()


def _sound(row: sqlite3.Row) -> Sound:
    return Sound(row["id"], row["guild_id"], row["name"], row["duration"], row["added_by"], row["plays"])
