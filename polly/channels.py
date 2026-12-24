"""Finding the text channels Polly posts in."""

from __future__ import annotations

import re

import discord

CLIPS_CHANNEL = "clips"  # Polly posts new clips and sounds in the text channel with this name
SOUNDBOARD_CHANNEL = "soundboard"  # and puts the soundboard there by itself if a server has none yet


def channel_key(name: str) -> str:
    """A channel name with only its letters, so "#clips", "🎬-clips" and "Clips" all match "clips"."""
    return re.sub(r"[^a-z]", "", name.casefold())


def find_text_channel(guild: discord.Guild, name: str) -> discord.TextChannel | None:
    """The server's text channel called `name` (ignoring case, emoji and dashes), if it has one."""
    for channel in guild.text_channels:  # in the order they're listed in Discord
        if channel_key(channel.name) == name:
            return channel
    return None


def can_post(channel: discord.TextChannel) -> bool:
    me = channel.guild.me
    perms = channel.permissions_for(me)
    return perms.view_channel and perms.send_messages and perms.attach_files
