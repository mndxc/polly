"""Answering the person who pressed a button or used a command."""

from __future__ import annotations

import logging

import discord

from . import activity

log = logging.getLogger(__name__)


def is_private(message: discord.Message | None) -> bool:
    """Whether a button was pressed on a message only this person sees (Polly's private replies)."""
    return message is not None and message.flags.ephemeral


async def refuse(interaction: discord.Interaction, action: str, message: str) -> None:
    """Tell only this person why Polly won't do it, and note it in the activity log."""
    activity.refused(interaction, action, message)
    await say(interaction, message)


async def say(interaction: discord.Interaction, message: str) -> None:
    """Answer only this person, whether or not Polly has already acknowledged the interaction."""
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def acknowledge(interaction: discord.Interaction) -> None:
    """Tell Discord Polly is on it. A button shows nothing; a slash command shows "thinking…" only to its sender."""
    if interaction.response.is_done():
        return
    if interaction.type == discord.InteractionType.component:
        await interaction.response.defer()
    else:
        await interaction.response.defer(ephemeral=True, thinking=True)
