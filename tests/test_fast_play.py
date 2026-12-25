"""A button press is heard as soon as possible."""

import asyncio
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import numpy as np
import pytest

from polly import player, replies, sounds

from .conftest import tone, write_wav
from .fake_discord import Press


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


# --- pressing again while a sound plays ---


class RecordingConnection(player.VoiceConnection):
    """discord.py's real playing, except that what it would send is written down."""

    ws = MagicMock()

    def __init__(self):
        self._player, self._reader, self.client, self.sent = None, discord.utils.MISSING, MagicMock(), []

    def is_connected(self):
        return True

    def send_audio_packet(self, data, *, encode=True):
        self.sent.append(data)


@pytest.fixture
def call(monkeypatch):
    monkeypatch.setattr(discord.player.AudioPlayer, "_speak", lambda *_: None)
    monkeypatch.setattr(discord.opus, "Encoder", MagicMock(FRAME_SIZE=3840, SAMPLES_PER_FRAME=960))
    vc = RecordingConnection()
    yield vc
    vc.stop_playing()


def level_sound(path, level, seconds=1.0):
    return write_wav(path, np.full(int(48000 * seconds), level), channels=2)


def wait_until(ready):
    deadline = time.monotonic() + 5
    while not ready():
        assert time.monotonic() < deadline
        time.sleep(0.001)


def test_pressing_again_restarts_with_no_silence_between(call, tmp_path):
    horn, other = level_sound(tmp_path / "1.wav", 0.5, 10), level_sound(tmp_path / "2.wav", 0.25, 0.1)
    player.play(call, horn)
    wait_until(lambda: len(call.sent) > 3)
    for _ in range(10):  # spamming the button
        player.play(call, horn)
        time.sleep(0.005)
    player.play(call, other)
    wait_until(lambda: not call.is_playing())
    whole = [data for data in call.sent if data != discord.player.OPUS_SILENCE]
    assert whole == call.sent[:len(whole)]  # silence only at the very end
    assert whole[-5:] == [player.WavSource(other).read()] * 5 and whole[-6] != whole[-5]  # all of the last one


def test_pressing_just_as_a_sound_ends_still_plays(call, tmp_path):
    short, horn = level_sound(tmp_path / "1.wav", 0.5, 0.02), level_sound(tmp_path / "2.wav", 0.25)
    ended = player.WavSource(short)
    while ended.read():
        pass
    assert not ended.switch_to(player.WavSource(horn))
    call._player = MagicMock(source=ended)  # discord.py hasn't noticed yet
    player.play(call, horn)
    wait_until(lambda: call.sent)
    assert call.sent[0] == player.WavSource(horn).read()


def test_a_sound_that_starts_late_is_still_found(tmp_path):
    path = write_wav(tmp_path / "a.wav", np.concatenate([np.zeros(48000 * 3 + 500), tone(1)]), channels=2)
    assert seconds_skipped(path) == pytest.approx(3 + 500 / 48000 - player.KEEP_BEFORE, abs=0.002)


# --- the same, from the buttons people press ---


@pytest.fixture
def in_call(call, polly, server, add_sound, monkeypatch):
    """Polly is in a call with robin and kit, and has two sounds. Returns (people, sounds)."""
    monkeypatch.setattr(polly, "start_listening", lambda _: False)
    call.channel = server.voice
    server.voice_client = call
    people = [server.add_member("robin"), server.add_member("kit")]
    for person in people:
        person.voice = SimpleNamespace(channel=server.voice)
    horn, other = add_sound("horn"), add_sound("other")
    level_sound(polly.library.sound_path(server.id, horn.id), 0.5, 10)  # so neither ends by itself on a slow computer
    level_sound(polly.library.sound_path(server.id, other.id), 0.25, 10)
    return people, (horn, other)


async def pressed(polly, person, sound):
    press = Press(person)
    await polly.play_button_pressed(press, sound.id)
    assert press.is_done() and press.answers == []  # Discord got its answer, and nobody sees a message


async def test_two_people_spamming_buttons(polly, server, call, in_call):
    people, (horn, other) = in_call
    await pressed(polly, people[0], horn)
    stream = call._player
    for _ in range(5):
        await asyncio.gather(*(pressed(polly, person, sound) for person in people for sound in (horn, other)))
    await pressed(polly, people[1], other)
    assert call._player is stream  # one stream all along, not a new one for each press
    await player.stop(server)
    await asyncio.to_thread(wait_until, lambda: not stream.is_alive())
    whole = [data for data in call.sent if data != discord.player.OPUS_SILENCE]
    assert whole == call.sent[:len(whole)]
    assert [polly.library.get(server.id, s.id).plays for s in (horn, other)] == [11, 11]  # and every press counts


async def test_stop_still_stops_after_spamming_and_the_next_press_plays(polly, call, in_call):
    (robin, _), (horn, other) = in_call
    for _ in range(3):
        await pressed(polly, robin, horn)
    stream = call._player
    assert await player.stop(robin.guild)
    await asyncio.to_thread(wait_until, lambda: not stream.is_alive())
    assert not call.is_playing()
    call.sent.clear()
    await pressed(polly, robin, other)
    await asyncio.to_thread(wait_until, lambda: call.sent)
    assert call.sent[0] != discord.player.OPUS_SILENCE


async def test_a_missing_file_doesnt_cut_off_what_is_playing(polly, server, call, in_call):
    (robin, _), (horn, other) = in_call
    await pressed(polly, robin, horn)
    polly.library.sound_path(server.id, other.id).unlink()
    await polly.play_button_pressed(press := Press(robin), other.id)
    assert "is missing" in press.answer and call.is_playing()


def test_switching_never_mixes_two_sounds(tmp_path):
    """Discord's thread reads while presses switch the sound: each piece must come from one sound only."""
    loud, soft = (player.WavSource(level_sound(tmp_path / f"{n}.wav", n / 4, 0.1)) for n in (1, 2))
    whole = {loud.read(), soft.read()}
    source, stop = player.WavSource(tmp_path / "1.wav"), threading.Event()

    def spam():
        while not stop.is_set():
            source.switch_to(soft)
            source.switch_to(loud)

    presses = threading.Thread(target=spam)
    presses.start()
    try:
        pieces = {source.read() for _ in range(3000)}
    finally:
        stop.set()
        presses.join()
    assert pieces <= whole | {b""}
