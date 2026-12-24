"""New clips are named after the last thing said in them (decision 0019)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from polly.clip_files import mp3_path
from polly.clipping import Clipping
from polly.library import MAX_NAME_LENGTH, Library
from polly.naming import name_from_words
from polly.trigger import Spoken, Transcript


@pytest.mark.parametrize("sentences, name", [
    (["Look outside.", "The goat has the car keys."], "The goat has the car keys"),
    (["Who put soup in the printer?", "Yeah.", "Oh, okay."], "Who put soup in the printer?"),  # fillers are skipped
    (["he fell off the boat"], "He fell off the boat"),
    (["yo yo yo yo"], "Yo yo yo yo"),  # repeating yourself is real speech
    (["That was amazing. Polly, clip that!"], "That was amazing"),  # clipped with the button while saying it
    (["Look at him go.", "Clip that."], "Look at him go"),
    (["He said *what* to @everyone?"], "He said what to everyone?"),
    (["Nooooooo way!"], "Nooo way!"),
    (["Who did it?", "Ohhhhhhhh", "It is..."], "Who did it?"),
    (["Nobody move.", "Hahahaha!", "It's", "Laughs", "Bwahaha"], "Nobody move"),
    (["Yeah.", "Hm.", "24"], None),
    ([], None),
])
def test_name_from_words(sentences, name):
    assert name_from_words(sentences) == name


def test_long_sentences_are_cut_at_a_whole_word():
    name = name_from_words(["I cannot believe you jumped off the bridge again"])
    assert name == "I cannot believe you jumped off…" and len(name) <= MAX_NAME_LENGTH
    assert len(name_from_words(["abcde" * 10])) == MAX_NAME_LENGTH


def said(user, start, text, each=0.2):
    return [Spoken(user, start + i * each, start + (i + 1) * each, w) for i, w in enumerate(text.split())]


def test_sentences_are_in_the_order_they_were_finished():
    t = Transcript()
    t.words = said(1, 0, "This is a long story. It ends here.") + said(2, 0.5, "What?") + said(3, 0.6, "Secret words.")
    assert t.sentences(0, 10, leave_out={3}) == ["What?", "This is a long story.", "It ends here."]
    assert t.sentences(0, 10, leave_out={3}, cut=(1, 1.0)) == ["What?", "This is a long story."]


@pytest.fixture
def clips(tmp_path):
    lib = Library(tmp_path)

    def new():
        sound = lib.reserve(1, lib.next_clip_name(1), 10)
        lib.finish(sound.id, 5.0)
        preview = mp3_path(tmp_path, sound.name)
        preview.write_bytes(b"mp3")
        return sound, preview

    yield SimpleNamespace(library=lib), new
    lib.close()


def test_clip_gets_its_name_and_its_mp3_too(clips):
    polly, new = clips
    sound, preview = new()
    named, moved = Clipping.name_clip(polly, sound, ["What are you doing?"], preview)
    assert named.name == "What are you doing?" == polly.library.get(1, sound.id).name
    assert moved.name == "What are you doing.mp3" and moved.exists()


def test_same_words_again_get_a_number(clips):
    polly, new = clips
    line = "I cannot believe you jumped off the bridge"
    names = [Clipping.name_clip(polly, s, [line], p)[0].name for s, p in (new(), new(), new())]
    assert names == ["I cannot believe you jumped off…", "I cannot believe you jumped… 2",
                     "I cannot believe you jumped… 3"]


def test_stays_clip_1_without_words_or_if_someone_already_renamed_it(clips):
    polly, new = clips
    sound, preview = new()
    assert Clipping.name_clip(polly, sound, ["Yeah."], preview)[0].name == "clip 1"
    polly.library.rename(1, sound.id, "my name")
    assert Clipping.name_clip(polly, sound, ["What are you doing?"], preview)[0].name == "my name"


@pytest.mark.parametrize("name, file", [("24/7", "247.mp3"), ("Who? Me...", "Who Me.mp3"), ("???", "sound.mp3")])
def test_names_that_files_cant_have(name, file):
    assert mp3_path(Path("x"), name) == Path("x") / file
