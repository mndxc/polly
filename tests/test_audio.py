import wave

import av
import numpy as np
import pytest

from polly import audio
from tests.conftest import tone, write_encoded, write_wav


def read_wav(path):
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (48000, 2, 2)
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).astype(np.float32) / 32767


def test_quiet_and_loud_sounds_end_up_equally_loud(tmp_path):
    quiet = write_wav(tmp_path / "quiet.wav", tone(2, level=0.02))
    loud = write_wav(tmp_path / "loud.wav", tone(2, level=0.6))
    results = []
    for src in (quiet, loud):
        out = tmp_path / f"{src.stem}-out.wav"
        audio.prepare(src, out)
        results.append(audio.measure_loudness(read_wav(out)))
    assert results[0] == pytest.approx(audio.TARGET_LUFS, abs=0.5)
    assert results[1] == pytest.approx(audio.TARGET_LUFS, abs=0.5)


def test_mono_44k_file_becomes_48k_stereo_same_length(tmp_path):
    src = write_wav(tmp_path / "mono.wav", tone(1.5, rate=44100), rate=44100)
    info = audio.prepare(src, tmp_path / "out.wav")
    assert info.duration == pytest.approx(1.5, abs=0.01)
    assert len(read_wav(tmp_path / "out.wav")) == pytest.approx(1.5 * 48000, abs=100)


def test_peaky_sound_never_goes_over_the_peak_limit(tmp_path):
    clicks = np.zeros(48000, np.float32)
    clicks[::4800] = 0.9  # a few sharp clicks in silence: low loudness, high peaks
    src = write_wav(tmp_path / "clicks.wav", clicks)
    audio.prepare(src, tmp_path / "out.wav")
    assert np.abs(read_wav(tmp_path / "out.wav")).max() <= audio.PEAK_LIMIT + 1e-3


@pytest.mark.parametrize("codec,suffix", [("flac", ".flac"), ("libmp3lame", ".mp3"), ("libopus", ".ogg")])
def test_other_formats(tmp_path, codec, suffix):
    if codec not in av.codecs_available:
        pytest.skip(f"{codec} encoder not in this PyAV build")
    src = write_encoded(tmp_path / f"in{suffix}", tone(1.0), codec)
    info = audio.prepare(src, tmp_path / "out.wav")
    assert info.duration == pytest.approx(1.0, abs=0.08)  # encoders may add a little padding


def test_very_short_sound_is_measured(tmp_path):
    src = write_wav(tmp_path / "blip.wav", tone(0.2, level=0.3))
    audio.prepare(src, tmp_path / "out.wav")
    assert audio.measure_loudness(read_wav(tmp_path / "out.wav")) == pytest.approx(audio.TARGET_LUFS, abs=1)


def test_silent_file_is_refused(tmp_path):
    src = write_wav(tmp_path / "silent.wav", np.zeros(48000, np.float32))
    with pytest.raises(audio.AudioError, match="silent"):
        audio.prepare(src, tmp_path / "out.wav")


def test_too_long_file_is_refused(tmp_path):
    src = write_wav(tmp_path / "long.wav", tone(audio.MAX_SECONDS + 2, level=0.1))
    with pytest.raises(audio.AudioError, match="longer"):
        audio.prepare(src, tmp_path / "out.wav")


def test_not_a_sound_file_is_refused(tmp_path):
    src = tmp_path / "notes.mp3"
    src.write_text("this is not audio")
    with pytest.raises(audio.AudioError):
        audio.prepare(src, tmp_path / "out.wav")
    assert not (tmp_path / "out.wav").exists()


def test_trim_silence_keeps_padding_and_pauses():
    rate = audio.SAMPLE_RATE
    quiet = np.zeros((rate * 2, 2), np.float32)
    talk = np.repeat(tone(0.5, level=0.3)[:, None], 2, axis=1)
    clip = np.concatenate([quiet, talk, quiet[: rate // 2], talk, quiet])
    out = audio.trim_silence(clip)
    assert len(out) / rate == pytest.approx(0.5 + 0.5 + 0.5 + 2 * audio.TRIM_PADDING, abs=0.03)
    assert audio.trim_silence(quiet) is None


def test_trim_silence_never_below_one_second():
    rate = audio.SAMPLE_RATE
    blip = np.repeat(tone(0.1, level=0.3)[:, None], 2, axis=1)
    quiet = np.zeros((rate * 2, 2), np.float32)
    out = audio.trim_silence(np.concatenate([quiet, blip, quiet]))
    assert len(out) == rate * audio.MIN_CLIP_SECONDS


def test_cut():
    samples = np.zeros((audio.SAMPLE_RATE * 10, 2), np.float32)
    assert len(audio.cut(samples, 2, 3)) == audio.SAMPLE_RATE * 5
    with pytest.raises(audio.AudioError):
        audio.cut(samples, 6, 4)


def test_mp3_preview(tmp_path):
    samples = np.repeat(tone(1.0, level=0.3)[:, None], 2, axis=1)
    audio.write_mp3(tmp_path / "x.mp3", samples)
    assert audio.decode(tmp_path / "x.mp3").shape[0] == pytest.approx(audio.SAMPLE_RATE, rel=0.05)
