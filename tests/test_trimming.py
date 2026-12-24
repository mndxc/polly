"""Trimming a clip from its post, or with /trim."""

import asyncio
from unittest.mock import MagicMock

import pytest

from polly import audio, panel, trimming

from .fake_discord import Press


@pytest.fixture
def robin(server):
    return server.add_member("robin")


@pytest.fixture
async def clip(server, add_sound):
    """A 4-second clip and its post."""
    sound = add_sound("goat")
    return sound, await server["clips"].send("🎬 New clip: **goat**", view=panel.clip_buttons(sound.id, 4.0))


@pytest.fixture
def seconds(polly, server, clip):
    """How long the clip's sound file is now."""
    return lambda: audio.wav_seconds(polly.library.sound_path(server.id, clip[0].id))


async def test_menus_cut_the_sound_and_update_the_post(polly, server, clip, seconds, robin):
    sound, post = clip
    await polly.trim_menu_chosen(Press(robin, post), sound.id, "start", 1.0)
    await polly.trim_menu_chosen(Press(robin, post), sound.id, "end", 3.0)
    assert seconds() == pytest.approx(2.0, abs=0.01)
    assert polly.library.cuts(sound.id) == (1.0, 1.0)
    assert polly.library.get(server.id, sound.id).duration == pytest.approx(2.0, abs=0.01)
    assert post.content.count("Trimmed to 2.0 s") == 1 and post.content.startswith("🎬 New clip: **goat**")
    assert post.files == ["goat.mp3", "goat.png"]


async def test_undo_brings_the_whole_clip_back(polly, server, clip, seconds, robin):
    sound, post = clip
    await polly.trim_button_pressed(Press(robin, post), sound.id, "start", 0.25)
    assert seconds() == pytest.approx(3.75, abs=0.01)
    await polly.trim_button_pressed(Press(robin, post), sound.id, "undo", 0)
    assert seconds() == pytest.approx(4.0, abs=0.01)
    assert post.content == "🎬 New clip: **goat**"
    assert not polly.library.original_path(server.id, sound.id).exists()


async def test_quick_presses_build_on_each_other(polly, clip, seconds, robin):
    sound, post = clip
    await asyncio.gather(*(polly.trim_button_pressed(Press(robin, post), sound.id, "end", -0.25) for _ in range(3)))
    assert seconds() == pytest.approx(3.25, abs=0.01)


@pytest.mark.parametrize("edge, step, why", [
    ("undo", 0, "already the whole clip"),
    ("start", -0.25, "at the beginning"),
    ("end", 0.25, "at the end"),
])
async def test_a_button_with_nowhere_to_go_says_so(polly, clip, seconds, robin, edge, step, why):
    sound, post = clip
    await polly.trim_button_pressed(press := Press(robin, post), sound.id, edge, step)
    assert why in press.answer and seconds() == pytest.approx(4.0) and post.content == "🎬 New clip: **goat**"


async def test_start_and_end_cant_cross(polly, clip, robin):
    sound, post = clip
    polly.library.set_cuts(sound.id, 1.0, 1.0)
    await polly.trim_menu_chosen(press := Press(robin, post), sound.id, "start", 3.5)
    assert "after where it ends (3 s)" in press.answer
    await polly.trim_menu_chosen(press := Press(robin, post), sound.id, "end", 0.5)
    assert "before where it starts (1 s)" in press.answer
    assert polly.library.cuts(sound.id) == (1.0, 1.0)


async def test_trimming_a_clip_thats_gone(polly, clip, robin):
    await polly.trim_menu_chosen(press := Press(robin, clip[1]), 12345, "start", 1.0)
    assert "deleted" in press.answer


async def test_a_crash_leaves_the_clip_alone(polly, clip, seconds, robin, monkeypatch):
    sound, post = clip
    monkeypatch.setattr(trimming, "trim_sound", MagicMock(side_effect=RuntimeError("disk full")))
    await polly.trim_menu_chosen(press := Press(robin, post), sound.id, "start", 1.0)
    assert "Something went wrong" in press.answer
    assert polly.library.cuts(sound.id) == (0, 0) and seconds() == pytest.approx(4.0)


async def test_the_trim_command_always_starts_from_the_whole_sound(polly, clip, seconds, robin):
    sound, _ = clip
    await polly.trim(press := Press(robin), sound, 1.0, 1.0)
    assert "now 2.0 s" in press.answer and press.answers[0].files == ["goat.mp3"]
    await polly.trim(Press(robin), sound, 0.5, 0)
    assert seconds() == pytest.approx(3.5, abs=0.01)
    await polly.trim(press := Press(robin), sound, 0, 0)
    assert "back to its whole length" in press.answer and seconds() == pytest.approx(4.0, abs=0.01)


async def test_the_trim_command_wont_cut_everything(polly, clip, seconds, robin):
    await polly.trim(press := Press(robin), clip[0], 3.0, 3.0)
    assert "Couldn't trim" in press.answer and seconds() == pytest.approx(4.0)
