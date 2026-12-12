"""The activity log: one line for everything someone does with Polly.

Kept separate from the technical log so it reads as a plain history, e.g.

    2026-12-11 18:40:02 Polly Lab | megoliath (238197562887110658) | rename "glass" → "glass 2"
    2026-12-11 18:40:09 Polly Lab | megoliath (238197562887110658) | play "glass 2" (button) REFUSED: not in voice

It goes to the console and, from __main__, to data/activity.log.
"""

from __future__ import annotations

import logging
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


def record(interaction: discord.Interaction, action: str) -> None:
    """Something someone did that worked."""
    log.info("%s | %s", who(interaction), action)


def refused(interaction: discord.Interaction, action: str, reason: str) -> None:
    """Something someone tried that Polly said no to, and why."""
    log.info("%s | %s REFUSED: %s", who(interaction), action, reason)


def failed(interaction: discord.Interaction, action: str, error: str) -> None:
    """Something that broke on Polly's side."""
    log.warning("%s | %s FAILED: %s", who(interaction), action, error)


def polly(guild: discord.Guild, action: str) -> None:
    """Something Polly did by itself, e.g. leaving an empty voice channel."""
    log.info("%s | Polly | %s", guild.name, action)
