"""What a careless or unkind person could do to Polly, and what mustn't happen then (the review of 2026-12-24)."""

import asyncio
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import av
import discord
import pytest
from discord.ext import voice_recv

from polly import audio, clipping, library, player, presence, recorder, trigger, trimming
from polly.library import InvalidName, Library
from polly.recorder import Packet, VoiceBuffer
from tools import live

from .conftest import tone, write_encoded
from .fake_discord import POLLY_ID, Message, Press, VoiceChannel


@pytest.fixture
def robin(server):
    return server.add_member("robin")


def heard(polly, server, *ages: float) -> VoiceBuffer:
    """Polly has been listening, and heard a packet from person 7 this many seconds ago, each."""
    buffer = polly.buffers[server.id] = VoiceBuffer()
    buffer.start()
    for i, age in enumerate(ages):
        buffer.add(1, 7, Packet(time.monotonic() - age, i, i * 960, b"secret"))
    polly._transcripts[server.id] = trigger.Transcript(words=[
        trigger.Spoken(7, time.monotonic() - age, time.monotonic() - age, "secret") for age in ages])
    polly._trackers[server.id] = trigger.SpeechTracker(buffer.listening_since)
    return buffer


def in_voice(server, channel) -> MagicMock:
    vc = server.voice_client = MagicMock(spec=voice_recv.VoiceRecvClient)
    vc.guild, vc.channel = server, channel
    vc.is_connected.return_value = vc.is_listening.return_value = True
    return vc


async def polly_goes(polly, server, before, after) -> None:
    await polly.on_voice_state_update(SimpleNamespace(id=POLLY_ID, guild=server), SimpleNamespace(channel=before),
                                      SimpleNamespace(channel=after))


# --- other people's calls ---


@pytest.mark.parametrize("where", [None, VoiceChannel()], ids=["not in voice", "in another channel"])
async def test_only_people_in_the_call_can_clip_it(polly, server, robin, where):
    in_voice(server, server.voice)
    heard(polly, server, 5)
    robin.voice = where and SimpleNamespace(channel=where)
    await polly.clip(press := Press(robin), 60, via="/clip")
    assert "only clip a call you're in" in press.answer and polly.library.sounds(server.id) == []


async def test_moving_forgets_the_old_channel(polly, server):
    buffer = heard(polly, server, 1)
    await polly_goes(polly, server, server.voice, VoiceChannel())
    assert buffer.snapshot() == [] and buffer.listening_since is not None  # and it listens on
    assert server.id not in polly._transcripts


def test_audio_still_coming_from_the_old_channel_is_dropped():
    old, new, buffer = VoiceChannel(), VoiceChannel(), VoiceBuffer()
    vc = MagicMock(channel=new, _ssrc_to_id={1: 7}, _connection=SimpleNamespace(dave_session=None))
    vc.guild._voice_state_for = lambda _: SimpleNamespace(channel=where)
    packet = SimpleNamespace(ssrc=1, sequence=1, timestamp=0, decrypted_data=b"hi", padding=False)
    where = old
    recorder._receive(vc, buffer, packet)
    assert buffer.snapshot() == [] and buffer.counts.elsewhere == 1
    where = new
    recorder._receive(vc, buffer, packet)
    assert len(buffer.snapshot()) == 1


# --- 60 seconds means 60 seconds ---


async def test_audio_and_words_go_after_a_minute_even_if_nobody_speaks(polly, server, monkeypatch):
    monkeypatch.setattr(presence, "FORGET_EVERY_SECONDS", 0.01)
    buffer = heard(polly, server, 70, 61, 5)
    forgetting = asyncio.create_task(polly.forget_old())
    await asyncio.sleep(0.1)
    forgetting.cancel()
    assert [len(s.packets) for s in buffer._streams.values()] == [1]
    assert len(polly._transcripts[server.id].words) == 1


async def test_words_go_when_polly_leaves(polly, server):
    heard(polly, server, 1)
    await polly_goes(polly, server, server.voice, None)
    assert server.id not in polly._transcripts and server.id not in polly.buffers


async def test_privacy_forgets_words_too(polly, server, robin):
    heard(polly, server, 1)
    robin.id = 7
    await polly.tree.get_command("privacy").callback(Press(robin), SimpleNamespace(value="out", name="Leave me out"))
    assert polly._transcripts[server.id].words == [] and polly.buffers[server.id].snapshot() == []


async def test_a_clip_being_made_keeps_the_words_it_needs(polly, server):
    heard(polly, server, 62)
    transcript, now = polly._transcripts[server.id], time.monotonic()
    with polly.words_kept(server, now - 65):
        transcript.forget_old(now)
        assert len(transcript.words) == 1
    transcript.forget_old(now)
    assert transcript.words == []


# --- staying awake ---


class RealConnection(player.VoiceConnection):
    """The add-on's real voice connection, without Discord behind it."""

    mode, secret_key, guild = "aead_xchacha20_poly1305_rtpsize", bytes(32), MagicMock()

    def __init__(self, sock):
        self._reader, self._player = discord.utils.MISSING, None
        self._ssrc_to_id, self._id_to_ssrc, self._event_listeners = {1: 7}, {7: 1}, {}
        self._connection = SimpleNamespace(socket=sock, endpoint_ip="127.0.0.1", voice_port=9, dave_session=None,
                                           add_socket_listener=lambda _: None, remove_socket_listener=lambda _: None)

    def is_connected(self):
        return True

    def wait_until_connected(self, timeout=None):
        return True


def test_listening_again_at_once_isnt_undone_by_the_old_threads():
    with (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as there,
          socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as us):
        there.bind(("127.0.0.1", 0))
        us.connect(there.getsockname())
        before = threading.active_count()
        for _ in range(25):  # it went wrong more often than not
            vc = RealConnection(us)
            recorder.listen(vc, VoiceBuffer())
            vc.stop_listening()
            recorder.listen(vc, VoiceBuffer())
            time.sleep(0.02)
            assert vc.is_listening()
            vc.stop_listening()
            assert not vc.is_listening()
        deadline = time.monotonic() + 5
        while threading.active_count() > before + 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert threading.active_count() <= before + 2  # and no threads pile up


def test_someone_leaving_before_polly_listens_doesnt_crash():
    vc = RealConnection(None)
    vc._remove_ssrc(user_id=7)
    vc._remove_ssrc(user_id=7)
    assert vc._ssrc_to_id == {} and vc._id_to_ssrc == {}


async def test_a_problem_doesnt_end_listening_for_clip_that(polly, server, monkeypatch):
    monkeypatch.setattr(clipping, "RETRY_LISTENING_SECONDS", 0)
    monkeypatch.setattr(clipping, "RETRY_WHISPER_SECONDS", 0)
    load = MagicMock(side_effect=[OSError("no internet"), None])
    monkeypatch.setattr(trigger, "Transcriber", lambda: SimpleNamespace(load=load))
    heard(polly, server)
    looks = MagicMock(side_effect=[sqlite3.OperationalError("disk I/O error"), False, False])
    monkeypatch.setattr(polly.library, "voice_trigger", looks)
    listening = asyncio.create_task(polly.listen_for_clip_that())
    await asyncio.sleep(0.7)
    assert load.call_count == 2 and looks.call_count >= 2 and not listening.done()
    listening.cancel()


async def test_a_sound_pressed_while_polly_joins_waits_for_that_join(polly, server, robin, add_sound, monkeypatch):
    joins, robin.voice = [], SimpleNamespace(channel=server.voice)
    server.voice.members = [robin]

    async def join_channel(channel):
        joins.append(channel)
        await asyncio.sleep(0.05)
        return in_voice(server, channel)

    monkeypatch.setattr(player, "join_channel", join_channel)
    monkeypatch.setattr(player, "busiest_channel", lambda _: server.voice)
    monkeypatch.setattr(player, "play", lambda *_: None)
    monkeypatch.setattr(polly, "start_listening", lambda _: False)
    sound = add_sound("airhorn")
    await asyncio.gather(polly.follow_people(server), polly.play_button_pressed(Press(robin), sound.id))
    assert len(joins) == 1 and polly.library.get(server.id, sound.id).plays == 1


# --- uploads ---


def one_piece(path: Path, samples: int, rate: int) -> Path:
    """A sound file whose audio is all in one piece."""
    with av.open(str(path), "w", format="matroska") as out:
        stream = out.add_stream("pcm_s16le", rate=rate, layout="mono")
        packet = av.Packet(b"\x10\x01" * samples)
        packet.stream, packet.pts, packet.dts, packet.time_base = stream, 0, 0, Fraction(1, 1000)
        out.mux(packet)
    return path


@pytest.mark.parametrize("samples, rate, why", [(50_000, 100, "sample rate"), (8000 * 70, 8000, "longer than 60")])
def test_a_small_file_cant_unpack_into_gigabytes(tmp_path, monkeypatch, samples, rate, why):
    converted = MagicMock(side_effect=AssertionError("it was converted before it was checked"))
    monkeypatch.setattr(audio.av, "AudioResampler", lambda **_: SimpleNamespace(resample=converted))
    with pytest.raises(audio.AudioError, match=why):
        audio.decode(one_piece(tmp_path / "upload.mka", samples, rate))


@pytest.mark.skipif(sys.platform == "win32", reason="counts memory the Unix way")
def test_memory_stays_small_for_a_hostile_file(tmp_path):
    path = one_piece(tmp_path / "upload.mka", 50_000, 100)
    code = ("import resource, sys\nfrom pathlib import Path\nfrom polly import audio\n"
            "use = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\nbefore = use()\n"
            "try: audio.decode(Path(sys.argv[1]))\nexcept audio.AudioError: pass\nprint(use() - before)")
    grown = int(subprocess.run([sys.executable, "-c", code, str(path)], check=True, capture_output=True,
                               cwd=Path(__file__).parent.parent).stdout)
    megabytes = grown / (1e6 if sys.platform == "darwin" else 1e3)
    assert megabytes < 100  # it was 962


@pytest.mark.parametrize("extension", ["m3u8", "mp3"])
def test_an_upload_cant_read_other_files(tmp_path, extension):
    secret = write_encoded(tmp_path / "secret.mp3", tone(2), "mp3")
    assert len(audio.decode(secret)) > 48000  # a normal MP3 is fine
    playlist = tmp_path / f"upload.{extension}"
    playlist.write_text(f"#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:3\n#EXTINF:2.0,\n{secret}\n#EXT-X-ENDLIST\n")
    with pytest.raises(audio.AudioError):
        audio.decode(playlist)


async def test_uploads_take_turns(polly, server, robin, monkeypatch):
    busy, most, lock = 0, 0, threading.Lock()

    def prepare(*_):
        nonlocal busy, most
        with lock:
            busy += 1
            most = max(most, busy)
        time.sleep(0.03)
        with lock:
            busy -= 1
        return audio.PreparedSound(1.0, -18.0)

    async def save(path):
        path.touch()

    monkeypatch.setattr(audio, "prepare", prepare)
    await asyncio.gather(*(polly.add_sound(Press(robin), SimpleNamespace(filename=f"{i}.wav", size=1, save=save), None)
                           for i in range(6)))
    assert most <= 2 and len(polly.library.sounds(server.id)) == 6


@pytest.mark.parametrize("full", ["sounds", "disk"])
async def test_a_full_soundboard_or_disk_is_refused(polly, server, robin, add_sound, monkeypatch, full):
    add_sound("airhorn")
    if full == "sounds":
        monkeypatch.setattr(library, "MAX_SOUNDS", 1)
    else:
        monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=1000))
    await polly.add_sound(press := Press(robin), SimpleNamespace(filename="b.wav", size=1), None)
    assert ("is full" if full == "sounds" else "disk space") in press.answer
    in_voice(server, server.voice)
    heard(polly, server, 1)
    robin.voice = SimpleNamespace(channel=server.voice)
    await polly.clip(press := Press(robin), 15, via="button")
    assert ("is full" if full == "sounds" else "disk space") in press.answer
    assert len(polly.library.sounds(server.id)) == 1


# --- names and numbers ---


def test_a_huge_clip_number_doesnt_stop_clips(tmp_path):
    lib = Library(tmp_path)
    for name in ("clip " + "9" * 27, "clip 999999", "clip 3"):
        lib.finish(lib.reserve(1, name, 1).id, 1.0)
    for _ in range(3):  # it used to be too long to save, every time
        lib.finish(lib.reserve(1, lib.next_clip_name(1), 1).id, 1.0)
    lib.close()


async def test_a_name_an_upload_is_about_to_get_isnt_taken(polly, server, add_sound, tmp_path, monkeypatch):
    sound = add_sound("clip 1")
    polly.library.reserve(server.id, "What a goal", 2)  # still being uploaded
    preview = tmp_path / "clip 1.mp3"
    preview.touch()
    named, _ = polly.name_clip(sound, ["What a goal"], preview)
    assert named.name == "What a goal 2"
    monkeypatch.setattr(polly.library, "rename", MagicMock(side_effect=InvalidName("no")))
    assert polly.name_clip(named, ["Something else"], preview)[0].name == "What a goal 2"  # still posted


def test_a_deleted_sounds_number_isnt_used_again(tmp_path):
    lib = Library(tmp_path)
    first, second = lib.reserve(1, "a", 1), lib.reserve(1, "b", 1)
    lib.delete(1, second.id)
    lib.close()
    lib = Library(tmp_path)  # also after a restart
    assert lib.reserve(1, "c", 1).id > second.id > first.id
    lib.close()


async def test_deleting_waits_for_a_trim_in_progress(polly, server, robin, add_sound, monkeypatch, tmp_path):
    sound, lib = add_sound("airhorn", added_by=robin.id), polly.library
    started, carry_on, real = threading.Event(), threading.Event(), trimming.trim_sound

    def slow(*args):
        started.set()
        carry_on.wait(5)
        return real(*args)

    monkeypatch.setattr(trimming, "trim_sound", slow)
    trim = asyncio.create_task(polly.trim(Press(robin), sound, 1, 0))
    await asyncio.to_thread(started.wait, 5)
    delete = asyncio.create_task(polly.delete_sound(Press(robin), sound, "delete"))
    await asyncio.sleep(0.05)
    late = asyncio.create_task(polly.trim(press := Press(robin), sound, 2, 0))
    await asyncio.sleep(0.05)
    carry_on.set()
    await asyncio.gather(trim, delete, late)
    assert list(lib.sound_path(server.id, sound.id).parent.iterdir()) == [] and lib.cuts(sound.id) == (0, 0)
    assert "just been deleted" in press.answer


# --- the soundboard ---


def panel_press(member, channel, may: bool) -> Press:
    press = Press(member)
    press.channel, press.permissions = channel, discord.Permissions(manage_guild=may)
    return press


async def test_only_managers_can_post_the_soundboard(polly, server, robin):
    command, general = polly.tree.get_command("panel"), server["general"]
    assert command.default_permissions.manage_guild
    await command.callback(press := panel_press(robin, general, may=False))
    assert "manage the server" in press.answer
    assert general.messages == [] and not polly.library.is_tidy(general.id)
    await command.callback(panel_press(robin, general, may=True))
    assert len(general.messages) == 2 and polly.library.is_tidy(general.id)


@pytest.mark.parametrize("how", ["seen at once", "in bulk", "while Polly was off"])
async def test_deleting_the_soundboard_stops_the_tidying(polly, server, robin, monkeypatch, how):
    monkeypatch.setattr("polly.soundboard.TIDY_AFTER_SECONDS", 0.05)
    general = server["general"]
    await polly.post_panel(general, server)
    waiting = Message(general, "sent just before", author_id=robin.id)
    general.messages.append(waiting)
    await polly.on_message(waiting)
    start = general.messages[0]
    for message in general.messages[:2]:
        await message.delete()
    where = {"guild_id": server.id, "channel_id": general.id}
    if how == "seen at once":
        await polly.on_raw_message_delete(SimpleNamespace(message_id=start.id, **where))
    elif how == "in bulk":
        await polly.on_raw_bulk_message_delete(SimpleNamespace(message_ids={start.id}, **where))
    await polly.refresh_panels(server)
    chat = Message(general, "hello everyone", author_id=robin.id)
    general.messages.append(chat)
    await polly.on_message(chat)
    await asyncio.sleep(0.1)
    assert general.messages == [waiting, chat]  # nothing vanished, and the soundboard didn't come back


async def test_names_cant_notify_everyone(polly):
    assert polly.allowed_mentions.to_dict() == {"parse": []}


@pytest.mark.skipif(sys.platform == "win32", reason="live.py is for the Mac")
def test_the_token_file_is_private(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "LIVE", tmp_path)
    monkeypatch.setattr(live, "PYTHON", tmp_path)
    monkeypatch.setattr(live, "run", MagicMock())
    live.setup()
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600
