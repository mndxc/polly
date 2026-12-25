"""A button press is heard as soon as possible."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import numpy as np
import pytest

from polly import player, replies, sounds

from .conftest import tone, write_wav


def seconds_skipped(path):
    return player.WavSource(path)._pos / (48000 * 4)


def test_quiet_start_is_skipped_but_a_little_is_kept(tmp_path):
    path = write_wav(tmp_path / "a.wav", np.concatenate([np.zeros(24000), tone(1)]), channels=2)
    assert seconds_skipped(path) == pytest.approx(0.5 - player.KEEP_BEFORE, abs=0.002)
    assert player.WavSource(path)._pos % 4 == 0  # never starts halfway through a sample


@pytest.mark.parametrize("sound", [tone(1), np.zeros(48000), np.zeros(0)], ids=["starts at once", "silent", "empty"])
def test_nothing_skipped(tmp_path, sound):
    assert seconds_skipped(write_wav(tmp_path / "a.wav", sound, channels=2)) == 0


class Response:
    """Discord's side of a button press: answering takes a moment."""

    def __init__(self, events, fails=False):
        self.events, self.fails, self.done = events, fails, False

    def is_done(self):
        return self.done

    async def defer(self, **_):
        await asyncio.sleep(0.01)
        if self.fails:
            raise RuntimeError("Discord didn't take it")
        self.done = True
        self.events.append("acknowledged")


@pytest.fixture
def press(tmp_path, monkeypatch):
    path = tmp_path / "1.wav"
    path.touch()
    monkeypatch.setattr(sounds, "activity", MagicMock())
    monkeypatch.setattr(replies, "activity", MagicMock())

    async def go(play, fails=False):
        events = []

        async def bring_to(_):
            return play()

        monkeypatch.setattr(player, "play", lambda *_: events.append("playing"))
        interaction = SimpleNamespace(
            user=MagicMock(spec=discord.Member), type=discord.InteractionType.component,
            response=Response(events, fails), followup=SimpleNamespace(send=AsyncMock()))
        polly = SimpleNamespace(library=MagicMock(sound_path=lambda *_: path), start_listening=MagicMock(),
                                bring_to=bring_to, _join_locks={})
        sound = SimpleNamespace(name="x", id=1, guild_id=1)
        return await sounds.Sounds.play_sound(polly, interaction, sound, "button"), events, interaction

    return go


async def test_sound_starts_before_discord_has_answered(press):
    ok, events, _ = await press(MagicMock)
    assert ok and events == ["playing", "acknowledged"]


async def test_refusal_is_still_shown(press):
    def refuse():
        raise player.PlayError("Join a voice channel first")

    ok, _, interaction = await press(refuse)
    assert not ok
    interaction.followup.send.assert_awaited_once_with("Join a voice channel first", ephemeral=True)


async def test_sound_plays_even_if_acknowledging_fails(press):
    ok, events, _ = await press(MagicMock, fails=True)
    assert ok and events == ["playing"]
