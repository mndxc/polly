"""Clipping a call from start to finish: voices in, and a clip, its post and its button out.

Two things are made up: Opus (a "packet" is just how loud it is) and Whisper (it hears what the test says).
"""

import asyncio
import struct
import time
from collections import Counter
from types import SimpleNamespace
from unittest.mock import MagicMock

import discord
import numpy as np
import pytest
from discord.ext import voice_recv

from polly import audio, clipping, player, trigger
from polly.recorder import FRAME_SAMPLES, RATE, Packet, VoiceBuffer

from .fake_discord import Press


class ToneDecoder:
    """Turns a packet into 20 ms of a tone as loud as the packet says."""

    def decode(self, data, *, fec=False):
        level = struct.unpack("<h", data)[0] if data else 0
        wave = np.sin(2 * np.pi * 400 * np.arange(FRAME_SAMPLES) / RATE) * level
        return np.repeat(wave[:, None], 2, axis=1).astype("<i2").tobytes()


class Call:
    """A voice call Polly has been listening to for a minute."""

    def __init__(self, polly, server):
        self.now = time.monotonic()
        self.polly, self.server = polly, server
        self.sent: Counter[int] = Counter()  # packets, by person
        self.buffer = polly.buffers[server.id] = VoiceBuffer()
        self.buffer.listening_since = self.now - 60
        self.tracker = polly._trackers[server.id] = trigger.SpeechTracker(self.now - 60)
        self.transcript = polly._transcripts[server.id] = trigger.Transcript()
        server.voice_client = MagicMock(spec=voice_recv.VoiceRecvClient)
        server.voice_client.is_connected.return_value = True
        server.voice_client.channel = server.voice

    def talk(self, who, start: float, end: float, words: str = "", level: int = 8000):
        """Someone talks between two moments, in seconds from now (negative)."""
        for i in range(round((end - start) * 50)):
            clock = round((start + 60) * 50 + i) * FRAME_SAMPLES  # runs on through the quiet; the numbering doesn't
            self.buffer.add(who.id, who.id, Packet(self.now + start + (i + 1) * 0.02, self.sent[who.id], clock,
                                                   struct.pack("<h", level)))
            self.sent[who.id] += 1
        said = words.split()
        each = (end - start) / max(1, len(said))
        for i, word in enumerate(said):
            at = self.now + start + i * each
            self.transcript.words.append(trigger.Spoken(who.id, at, at + each, word))
        self.transcript.done_until[who.id] = self.now

    def sound(self):
        (sound,) = self.polly.library.sounds(self.server.id)
        return sound


@pytest.fixture
async def call(polly, server, monkeypatch):
    monkeypatch.setattr(discord.opus, "Decoder", ToneDecoder)
    monkeypatch.setattr(polly, "start_listening", lambda vc: False)  # it already is
    await polly.set_up_soundboard(server)
    return Call(polly, server)


@pytest.fixture
def robin(server):
    member = server.add_member("robin")
    member.voice = SimpleNamespace(channel=server.voice)
    return member


@pytest.fixture
def sam(server):
    return server.add_member("sam")


async def test_the_clip_button(call, polly, server, robin, sam):
    call.talk(robin, -30, -28, "Too long ago.")
    call.talk(robin, -10, -8, "Who invited the goat?")
    call.talk(sam, -7, -6, "Yeah.")
    await polly.clip_pressed(press := Press(robin))
    sound = call.sound()
    assert sound.name == "Who invited the goat?" and sound.added_by == robin.id
    assert 4 <= sound.duration <= 5  # the 4 s someone was talking, not all 15
    (post,) = server["clips"].messages
    assert "@robin clipped the last 15 seconds" in post.content
    assert "> **robin:** Who invited the goat?\n> **sam:** Yeah." in post.content and "ago" not in post.content
    assert post.files == ["Who invited the goat.mp3", "Who invited the goat.png"]
    assert server["soundboard"].messages[1].labels == ["Who invited the goat?"]
    assert "Saved **Who invited the goat?**" in press.answer


async def test_clip_that_leaves_the_phrase_out_but_keeps_everyone_else(call, polly, server, robin, sam):
    call.talk(robin, -6, -4, "The goat has my keys.")
    call.talk(robin, -3.9, -1, "clip that")
    call.talk(sam, -6, -1, "Ha.", level=2000)  # laughing the whole time
    await polly.voice_clip(server.id, robin.id, call.now - 1, call.now - 3.9)
    sound = call.sound()
    assert sound.name == "The goat has my keys"
    (post,) = server["clips"].messages
    assert "said “clip that”" in post.content and "**robin:** clip that" not in post.content
    samples = audio.decode(polly.library.sound_path(server.id, sound.id))
    before, after = (float(np.abs(samples[int(a * RATE):int(b * RATE)]).max()) for a, b in ((0.5, 1.5), (3, 4.5)))
    assert 0.1 * before < after < 0.3 * before  # only sam's quieter voice is left


async def test_one_phrase_heard_twice_makes_one_clip(call, polly, server, robin):
    call.talk(robin, -6, -4, "The goat has my keys.")
    await polly.voice_clip(server.id, robin.id, call.now - 1, call.now - 2)
    await polly.voice_clip(server.id, robin.id, call.now, call.now - 1)
    assert len(polly.library.sounds(server.id)) == 1


@pytest.mark.parametrize("talking", [False, True], ids=["silence", "only the phrase"])
async def test_nothing_to_clip_leaves_nothing_behind(call, polly, server, robin, talking):
    if talking:
        call.talk(robin, -3, -1, "clip that")
        await polly.voice_clip(server.id, robin.id, call.now - 1, call.now - 3)
    else:
        await polly.clip_pressed(press := Press(robin))
        assert "Nobody said anything in the last 15 seconds" in press.answer
    assert polly.library.sounds(server.id) == [] and server["clips"].messages == []
    assert polly.library.next_clip_name(server.id) == "clip 1"  # and its name is free again


async def test_people_who_opted_out_arent_quoted(call, polly, server, robin, sam):
    polly.library.set_left_out(server.id, sam.id, True)
    call.talk(robin, -10, -8, "Who invited the goat?")
    call.talk(sam, -7, -6, "Don't quote me.")
    await polly.clip_pressed(Press(robin))
    assert call.sound().name == "Who invited the goat?"
    assert "quote" not in server["clips"].messages[0].content


async def test_a_name_someone_already_gave_it_is_kept(call, polly, server, robin, add_sound, tmp_path):
    sound = add_sound("clip 1")
    polly.library.rename(server.id, sound.id, "my name for it")
    named, preview = polly.name_clip(sound, ["Who invited the goat?"], tmp_path / "clip 1.mp3")
    assert named.name == "my name for it" and preview == tmp_path / "clip 1.mp3"


async def test_a_crash_while_clipping_is_admitted_and_cleaned_up(call, polly, server, robin, monkeypatch):
    monkeypatch.setattr(clipping, "make_clip", MagicMock(side_effect=RuntimeError("disk full")))
    await polly.clip_pressed(press := Press(robin))
    assert "Something went wrong" in press.answer and polly.library.next_clip_name(server.id) == "clip 1"
    await polly.voice_clip(server.id, robin.id, call.now, call.now - 1)
    assert polly.library.next_clip_name(server.id) == "clip 1" and server["clips"].messages == []


async def test_polly_left_before_the_clip_was_made(call, polly, server, robin):
    polly.buffers.clear()
    await polly.clip_pressed(press := Press(robin))
    assert "just left voice" in press.answer
    await polly.voice_clip(server.id, robin.id, call.now, call.now - 1)
    assert polly.library.sounds(server.id) == []


async def test_the_clip_button_brings_polly_in_first(polly, server, robin, monkeypatch):
    robin.voice = None
    await polly.clip_pressed(press := Press(robin))
    assert "Join a voice channel first" in press.answer

    async def connect(_):
        return SimpleNamespace(channel="General")

    robin.voice = SimpleNamespace(channel=server.voice)
    monkeypatch.setattr(player, "connect", connect)
    monkeypatch.setattr(polly, "start_listening", lambda vc: True)
    await polly.clip_pressed(press := Press(robin))
    assert "I've joined **General**" in press.answer


async def test_saying_clip_that_from_microphone_to_soundboard(call, polly, server, robin, monkeypatch):
    """The loop that runs all day: it finds the speech, has Whisper check it, and makes one clip."""
    heard = [("The", 0.3), ("goat", 0.6), ("has", 0.9), ("my", 1.2), ("keys.", 1.5), ("clip", 2.6), ("that", 2.9)]
    whisper = SimpleNamespace(load=lambda: None, transcribe=lambda samples, hint=True: [
        trigger.Word(word, at, at + 0.25) for word, at in heard])
    monkeypatch.setattr(trigger, "Transcriber", lambda: whisper)
    call.talk(robin, -4, -1)
    call.transcript.words.clear()
    listening = asyncio.create_task(polly.listen_for_clip_that())
    try:
        async with asyncio.timeout(20):
            while not server["soundboard"].messages[1].labels:  # noqa: ASYNC110
                await asyncio.sleep(0.05)
    finally:
        listening.cancel()
    assert server["soundboard"].messages[1].labels == ["The goat has my keys"]
    assert len(server["clips"].messages) == 1
