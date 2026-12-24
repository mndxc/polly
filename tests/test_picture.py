import numpy as np
from PIL import Image

from polly import audio, picture
from polly.clip_files import draw_clip_picture, render_voices

RATE = audio.SAMPLE_RATE


def test_levels_every_twentieth_of_a_second():
    samples = np.zeros((RATE, 2), dtype=np.float32)
    samples[RATE // 2 :] = 0.5
    lv = picture.levels(samples)
    assert len(lv) == 20 and lv[0] == 0 and abs(lv[-1] - 0.5) < 1e-6


def test_voices_round_trip(tmp_path):
    path = tmp_path / "1.voices.json"
    picture.save_voices(path, [(10, [0.0, 0.1]), (11, [0.2])])
    assert picture.load_voices(path) == (picture.STEP, [(10, [0.0, 0.1]), (11, [0.2])])
    assert picture.load_voices(tmp_path / "missing.json") is None


def test_too_many_people_share_an_others_row():
    named = [(f"p{i}", [float(i)] * 3) for i in range(8)]
    rows = picture.rows_for_picture(named)
    assert len(rows) == picture.MAX_ROWS
    assert [n for n, _ in rows] == ["p3", "p4", "p5", "p6", "p7", "others"]  # the loudest, in their order
    assert rows[-1][1] == [2.0, 2.0, 2.0]


def test_each_person_gets_their_own_track():
    renders = {1: np.ones((RATE, 2), np.float32), 2: np.full((RATE, 2), 0.5, np.float32)}
    tracks = render_voices(lambda chosen: sum(renders[c[0]] for c in chosen), [(1, [1]), (2, [2]), (1, [1])],
                           start=0.0, cut=None)
    assert [who for who, _ in tracks] == [1, 2]
    assert np.allclose(tracks[0][1], 2.0)  # both of person 1's streams


def test_picture_has_a_row_per_person(tmp_path):
    wav = tmp_path / "1.wav"
    audio.write_wav(wav, np.zeros((3 * RATE, 2), np.float32))
    voices = (picture.STEP, [(10, [0.1] * 60), (11, [0.0] * 30 + [0.3] * 30)])
    image = tmp_path / "clip.png"
    whole = draw_clip_picture(image, "clip 1", wav, voices, {10: "alex"}, (0.5, 1.0))
    assert whole == 3.0
    one_row = tmp_path / "upload.png"
    draw_clip_picture(one_row, "air horn", wav, None, {}, (0.0, 0.0))
    assert Image.open(image).height > Image.open(one_row).height
