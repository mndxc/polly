"""The "Polly is listening" notice: up while Polly listens, gone when it doesn't."""

from types import SimpleNamespace

import pytest

from polly.presence import NOTICE_START
from polly.recorder import VoiceBuffer

from .fake_discord import POLLY_ID, Message


@pytest.fixture
def notices(server):
    return lambda: [m for m in server["clips"].messages if m.content.startswith(NOTICE_START)]


async def finish(polly):
    for task in list(polly._tasks):
        await task


async def leave(polly, server):
    me = SimpleNamespace(id=POLLY_ID, guild=server)
    await polly.on_voice_state_update(me, SimpleNamespace(channel=server.voice), SimpleNamespace(channel=None))
    await finish(polly)


async def test_only_one_however_often_polly_reconnects(polly, server, notices):
    polly.buffers[server.id] = VoiceBuffer()
    for _ in range(3):
        await polly.update_notice(server, server.voice)
    assert len(notices()) == 1 and "/privacy" in notices()[0].content


async def test_it_goes_when_polly_leaves(polly, server, notices):
    polly.buffers[server.id] = VoiceBuffer()
    await polly.update_notice(server, server.voice)
    await leave(polly, server)
    assert not notices()


async def test_nothing_else_is_removed(polly, server):
    clips = server["clips"]
    clip = await clips.send("🎬 New clip: **goat**")
    quoted = Message(clips, NOTICE_START + "? Since when?", author_id=5)  # someone else's message
    clips.messages.append(quoted)
    await clips.send(NOTICE_START + " in #General")  # left from before a restart
    await polly.update_notice(server)
    assert clips.messages == [clip, quoted]


async def test_without_a_clips_channel_it_uses_the_calls_own_chat(polly, server):
    chat = server["general"]  # stands in for the voice channel's chat
    server.text_channels.remove(server["clips"])
    polly.buffers[server.id] = VoiceBuffer()
    await polly.update_notice(server, chat)
    assert len(chat.messages) == 1
    polly.buffers.clear()
    await polly.update_notice(server, chat)
    assert not chat.messages
