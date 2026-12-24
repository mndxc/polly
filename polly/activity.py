"""The activity log: one line for everything someone does with Polly.

Kept separate from the technical log so it reads as a plain history, e.g.

    2026-12-11 18:40:02 Polly Lab | alex (123456789012345678) | rename "glass" → "glass 2" [0.1 s, 3 in call]
    2026-12-11 18:40:09 Polly Lab | alex (123456789012345678) | play "glass 2" (button) REFUSED: … [0.1 s, not in call]

The brackets say how long after the press it was done, and how many people (not bots) were in the call with them.
It goes to the console and, from __main__, to data/activity.log. tools/usage.py sums it up.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import discord

log = logging.getLogger("polly.activity")
log.setLevel(logging.INFO)  # always kept, whatever the rest of the log shows

LOG_FILE_NAME = "activity.log"


def log_to_file(data_dir: Path) -> None:
    """Also write activity to data/activity.log (5 files of 5 MB, oldest dropped)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(data_dir / LOG_FILE_NAME, maxBytes=5_000_000, backupCount=4, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)


def who(interaction: discord.Interaction) -> str:
    server = interaction.guild.name if interaction.guild else "DM"
    return f"{server} | {interaction.user.name} ({interaction.user.id})"


def seconds_since(interaction: discord.Interaction) -> float:
    """How long ago Discord got the press or command. (Off by however much this computer's clock is.)"""
    return max(0.0, (datetime.now(UTC) - interaction.created_at).total_seconds())


def people_in(channel: object) -> int:
    """How many people, not bots, are in a voice channel."""
    return sum(not m.bot for m in getattr(channel, "members", []))


def details(took: float, channel: object | None) -> str:
    return f"[{took:.1f} s, {f'{people_in(channel)} in call' if channel else 'not in call'}]"


def _details(interaction: discord.Interaction, took: float | None = None) -> str:
    voice = getattr(interaction.user, "voice", None)
    return details(seconds_since(interaction) if took is None else took, voice.channel if voice else None)


def record(interaction: discord.Interaction, action: str, took: float | None = None) -> None:
    """Something someone did that worked. `took` is for when it was done before now."""
    log.info("%s | %s %s", who(interaction), action, _details(interaction, took))


def refused(interaction: discord.Interaction, action: str, reason: str) -> None:
    """Something someone tried that Polly said no to, and why."""
    log.info("%s | %s REFUSED: %s %s", who(interaction), action, reason, _details(interaction))


def failed(interaction: discord.Interaction, action: str, error: str) -> None:
    """Something that broke on Polly's side."""
    log.warning("%s | %s FAILED: %s %s", who(interaction), action, error, _details(interaction))


def polly(guild: discord.Guild, action: str) -> None:
    """Something Polly did by itself, e.g. leaving an empty voice channel."""
    log.info("%s | Polly | %s", guild.name, action)
