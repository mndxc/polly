"""The slash commands, as Discord is told about them."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord import app_commands

from polly.commands import add_commands


@pytest.fixture
def polly():
    bot = SimpleNamespace(tree=app_commands.CommandTree(discord.Client(intents=discord.Intents.none())),
                          library=MagicMock(), clip=AsyncMock())
    add_commands(bot)
    return bot


async def test_clip_saves_the_whole_minute_unless_told_otherwise(polly):
    command = polly.tree.get_command("clip")
    (seconds,) = command.parameters
    assert (seconds.required, seconds.default, seconds.min_value, seconds.max_value) == (False, 60, 5, 60)
    await command.callback("press")
    polly.clip.assert_awaited_with("press", 60, via="/clip")
    await command.callback("press", 30)
    polly.clip.assert_awaited_with("press", 30, via="/clip")


def test_descriptions_fit_discord_limits(polly):
    for command in polly.tree.get_commands():
        assert len(command.description) <= 100
        assert all(len(str(p.description)) <= 100 for p in command.parameters)
