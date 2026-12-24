"""Playing, adding, renaming and deleting sounds."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from polly import panel, player, sounds

from .conftest import tone, write_wav
from .fake_discord import Message, Press


@pytest.fixture
def robin(server):
    return server.add_member("robin")


@pytest.fixture
async def board(polly, server):
    """The soundboard's page of buttons."""
    await polly.set_up_soundboard(server)
    return server["soundboard"].messages[1]


@pytest.fixture
async def clip_post(polly, server, add_sound, robin):
    """A clip and its post in #clips."""
    sound = add_sound("clip 1", added_by=robin.id)
    view = panel.clip_buttons(sound.id, 4.0)
    return sound, await server["clips"].send("🎬 @robin clipped → **clip 1** (4.0 s).", view=view)


def upload(name="air_horn.wav", seconds=1.0, size=1000, content=None):
    async def save(path: Path):
        if content is None:
            write_wav(path, tone(seconds))
        else:
            path.write_bytes(content)  # noqa: ASYNC240
    return SimpleNamespace(filename=name, size=size, save=save)


# --- playing ---


async def test_a_press_plays_the_sound_and_counts_it(polly, server, add_sound, robin, monkeypatch):
    sound, played = add_sound("airhorn"), []

    async def play(member, path):
        played.append((member, path))
        return MagicMock()

    monkeypatch.setattr(player, "play", play)
    await polly.play_button_pressed(Press(robin), sound.id)
    assert played == [(robin, polly.library.sound_path(server.id, sound.id))]
    assert polly.library.get(server.id, sound.id).plays == 1


@pytest.mark.parametrize("problem", [player.PlayError("Join a voice channel first"), player.JoinError("Couldn't join")])
async def test_why_it_didnt_play(polly, server, add_sound, robin, monkeypatch, problem):
    async def play(*_):
        raise problem

    monkeypatch.setattr(player, "play", play)
    sound = add_sound("airhorn")
    await polly.play_button_pressed(press := Press(robin), sound.id)
    assert press.answer == str(problem) and polly.library.get(server.id, sound.id).plays == 0


async def test_playing_a_sound_thats_gone(polly, server, add_sound, robin):
    await polly.play_button_pressed(press := Press(robin), 12345)
    assert press.answer == "That sound was deleted."
    sound = add_sound("airhorn")
    polly.library.sound_path(server.id, sound.id).unlink()
    await polly.play_button_pressed(press := Press(robin), sound.id)
    assert "missing" in press.answer


# --- adding ---


async def test_an_upload_gets_a_button_and_the_call_is_told(polly, server, board, robin):
    robin.voice = SimpleNamespace(channel=server.voice)
    await polly.add_sound(press := Press(robin), upload(), None)
    (sound,) = polly.library.sounds(server.id)
    assert sound.name == "air horn" and sound.added_by == robin.id and sound.duration == pytest.approx(1, abs=0.1)
    assert "Added **air horn**" in press.answer
    assert board.labels == ["air horn"]
    assert "@robin added **air horn**" in server["clips"].messages[0].content


@pytest.mark.parametrize("file, name, why", [
    (upload(size=26 * 1024 * 1024), None, "too big"),
    (upload(), "x" * 33, "at most 32"),
    (upload(), "taken", "already a sound"),
    (upload(name="notes.txt", content=b"not a sound"), None, "Couldn't add “notes.txt”"),
], ids=["too big", "long name", "taken name", "not a sound"])
async def test_an_upload_that_cant_be_added_leaves_nothing_behind(polly, server, add_sound, robin, file, name, why):
    add_sound("taken")
    await polly.add_sound(press := Press(robin), file, name)
    assert why in press.answer
    assert [s.name for s in polly.library.sounds(server.id)] == ["taken"]
    if name is None:  # the name it would have had is still free
        polly.library.reserve(server.id, Path(file.filename).stem, robin.id)


async def test_a_crash_while_adding_is_admitted_and_cleaned_up(polly, server, robin, monkeypatch):
    monkeypatch.setattr(sounds.audio, "prepare", MagicMock(side_effect=RuntimeError("disk full")))
    await polly.add_sound(press := Press(robin), upload(), "airhorn")
    assert "Something went wrong" in press.answer
    polly.library.reserve(server.id, "airhorn", robin.id)


# --- renaming ---


async def test_renaming_from_the_post_updates_the_post_and_the_button(polly, server, board, clip_post, robin):
    sound, post = clip_post
    await polly.rename_button_pressed(press := Press(robin, post), sound.id)
    assert press.form.new_name.default == "clip 1"
    await polly.rename_from_post(press := Press(robin, post), sound.id, "Who invited the goat?")
    assert "**Who invited the goat?**" in post.content and "clip 1" not in post.content
    assert post.files == ["Who invited the goat.mp3", "Who invited the goat.png"]
    assert board.labels == ["Who invited the goat?"]


async def test_renaming_from_the_list_updates_the_post_too(polly, server, board, clip_post, robin):
    sound, post = clip_post
    card = Message(None, "clip 1", private=True)
    await polly.rename_from_list(Press(robin, card), sound.id, "goat")
    assert "Renamed **clip 1** to **goat**" in card.content
    assert "**goat**" in post.content and board.labels == ["goat"]


@pytest.mark.parametrize("rename", ["rename_from_post", "rename_from_list"])
async def test_names_that_change_nothing(polly, server, clip_post, add_sound, robin, rename):
    sound, post = clip_post
    add_sound("taken")
    before = post.content
    await getattr(polly, rename)(press := Press(robin, post), sound.id, " clip  1 ")  # the same name, untidily
    assert press.is_done() and not press.answers
    await getattr(polly, rename)(press := Press(robin, post), sound.id, "Taken")
    assert "already a sound" in press.answer
    assert polly.library.get(server.id, sound.id).name == "clip 1" and post.content == before


@pytest.mark.parametrize("rename", ["rename_from_post", "rename_from_list"])
async def test_renaming_a_sound_thats_gone(polly, robin, rename):
    await getattr(polly, rename)(press := Press(robin), 12345, "goat")
    assert "deleted" in press.answer


# --- the Edit sounds list, and deleting ---


async def test_edit_sounds_is_private(polly, add_sound, robin):
    sound = add_sound("airhorn")
    await polly.edit_sounds_pressed(press := Press(robin))
    (listed,) = press.answers
    assert listed.flags.ephemeral
    await polly.sound_picked(Press(robin, listed), sound.id)
    assert "airhorn" in listed.content and any("Delete" in label for label in listed.labels)
    await polly.edit_sounds_pressed(back := Press(robin, listed))  # "Back to the list" reuses the message
    assert not back.answers
    await polly.sound_picked(Press(robin, listed), 12345)
    assert "That sound was deleted." in listed.content


async def test_deleting_asks_first_then_cleans_up_everywhere(polly, server, board, clip_post, robin):
    sound, post = clip_post
    await polly.delete_button_pressed(press := Press(robin, post), sound.id, "ask")
    question = press.answers[0]
    assert "can't be undone" in question.content and polly.library.get(server.id, sound.id)
    await polly.delete_button_pressed(Press(robin, question), sound.id, "yes")
    assert polly.library.get(server.id, sound.id) is None
    assert not polly.library.sound_path(server.id, sound.id).exists()
    assert post.content == "🗑️ **clip 1** was deleted by @robin." and post.files == [] and post.labels == []
    assert board.labels == []


async def test_changing_your_mind_keeps_it(polly, server, clip_post, robin):
    sound, _ = clip_post
    question = Message(None, "Delete?", panel.confirm_delete(sound.id), private=True)
    await polly.delete_button_pressed(Press(robin, question), sound.id, "no")
    assert question.content == "Kept **clip 1**." and polly.library.get(server.id, sound.id)


@pytest.mark.parametrize("step", ["ask", "yes"])
async def test_only_its_owner_or_a_manager_may_delete(polly, server, clip_post, step):
    sound, post = clip_post
    await polly.delete_button_pressed(press := Press(server.add_member("sam"), post), sound.id, step)
    assert "Only the person who added it" in press.answer and polly.library.get(server.id, sound.id)
    question = Message(None, "Delete?", private=True)
    await polly.delete_button_pressed(Press(server.add_member("alex", manager=True), question), sound.id, "yes")
    assert polly.library.get(server.id, sound.id) is None


async def test_deleting_twice(polly, robin):
    question = Message(None, "Delete?", private=True)
    await polly.delete_button_pressed(Press(robin, question), 12345, "yes")
    assert question.content == "That sound was already deleted."
    await polly.delete_button_pressed(press := Press(robin, Message(None, "a post")), 12345, "ask")
    assert press.answer == "That sound was already deleted."
