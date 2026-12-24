import wave
from pathlib import Path
from types import SimpleNamespace

import av
import numpy as np
import pytest

from polly.bot import Polly
from polly.library import Library

from .fake_discord import POLLY_ID, Guild


def tone(seconds: float, rate: int = 48000, level: float = 0.5, freq: float = 440.0) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return (np.sin(2 * np.pi * freq * t) * level).astype(np.float32)


def write_wav(path: Path, mono: np.ndarray, rate: int = 48000, channels: int = 1) -> Path:
    data = np.repeat(mono[:, None], channels, axis=1) if channels > 1 else mono
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def write_encoded(path: Path, mono: np.ndarray, codec: str, rate: int = 48000) -> Path:
    """Write a file in another format (flac, mp3...) with PyAV."""
    with av.open(str(path), "w") as out:
        stream = out.add_stream(codec, rate=rate, layout="mono")
        frame = av.AudioFrame.from_ndarray((mono * 32767).astype(np.int16)[None, :], format="s16", layout="mono")
        frame.sample_rate = rate
        # convert to the sample format and frame size this encoder wants
        resampler = av.AudioResampler(format=stream.codec_context.codec.audio_formats[0].name, layout="mono",
                                      rate=rate, frame_size=stream.codec_context.frame_size or None)
        for f in [*resampler.resample(frame), *resampler.resample(None)]:
            for packet in stream.encode(f):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return path


@pytest.fixture
def make_tone():
    return tone


@pytest.fixture
def server():
    """A made-up Discord server."""
    return Guild("general", "clips", "soundboard")


@pytest.fixture
async def polly(tmp_path, server, monkeypatch):
    """The real bot, in the made-up server, with an empty database."""
    monkeypatch.delenv("POLLY_VOICE_TRIGGER", raising=False)
    bot = Polly(Library(tmp_path / "data"), sync_commands=False)
    bot._connection.user = SimpleNamespace(id=POLLY_ID)
    monkeypatch.setattr(bot, "get_guild", lambda guild_id: server if guild_id == server.id else None)
    yield bot
    for task in list(bot._tasks):
        task.cancel()
    bot.library.close()


@pytest.fixture
def add_sound(polly, server):
    """Puts a sound straight into the library: a tone, so there's something to trim and play."""
    def add(name: str, added_by: int = 1, seconds: float = 4.0):
        lib = polly.library
        sound = lib.reserve(server.id, name, added_by)
        path = lib.sound_path(server.id, sound.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_wav(path, tone(seconds), channels=2)
        lib.finish(sound.id, seconds)
        return lib.get(server.id, sound.id)
    return add
