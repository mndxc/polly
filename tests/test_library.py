import pytest

from polly.library import MAX_NAME_LENGTH, InvalidName, Library


@pytest.fixture
def lib(tmp_path):
    library = Library(tmp_path)
    yield library
    library.close()


def add(lib, name, guild=1, user=10, duration=1.0):
    sound = lib.reserve(guild, name, user)
    lib.sound_path(guild, sound.id).parent.mkdir(parents=True, exist_ok=True)
    lib.sound_path(guild, sound.id).write_bytes(b"x")
    lib.finish(sound.id, duration)
    return sound


def test_add_list_find(lib):
    add(lib, "bruh")
    add(lib, "yo yo yo")
    assert [s.name for s in lib.sounds(1)] == ["bruh", "yo yo yo"]
    assert lib.find(1, "BRUH").name == "bruh"  # names match ignoring case
    assert lib.sounds(2) == []  # other servers don't see them


def test_names_are_unique_per_server_ignoring_case(lib):
    add(lib, "Bruh")
    with pytest.raises(InvalidName):
        lib.reserve(1, "bruh", 10)
    add(lib, "bruh", guild=2)  # fine in another server


def test_names_are_tidied_and_checked(lib):
    assert add(lib, "  big   bruh \n").name == "big bruh"
    with pytest.raises(InvalidName):
        lib.reserve(1, "   ", 10)
    with pytest.raises(InvalidName):
        lib.reserve(1, "x" * (MAX_NAME_LENGTH + 1), 10)


def test_unfinished_uploads_are_hidden_then_cleaned_up(tmp_path):
    lib = Library(tmp_path)
    lib.reserve(1, "half", 10)
    assert lib.sounds(1) == [] and lib.find(1, "half") is None
    lib.close()
    lib = Library(tmp_path)  # restart
    lib.reserve(1, "half", 10)  # the name is free again
    lib.close()


def test_rename_and_delete(lib):
    s = add(lib, "old")
    add(lib, "taken")
    with pytest.raises(InvalidName):
        lib.rename(1, s.id, "TAKEN")
    assert lib.rename(1, s.id, "new") == "new"
    path = lib.sound_path(1, s.id)
    lib.delete(1, s.id)
    assert lib.find(1, "new") is None and not path.exists()


def test_play_count(lib):
    s = add(lib, "bruh")
    lib.count_play(s.id)
    lib.count_play(s.id)
    assert lib.get(1, s.id).plays == 2


def test_panels(lib):
    lib.add_panel(1, 100, 1000, 0)
    lib.add_panel(1, 100, 1001, 1)
    lib.add_panel(2, 200, 2000, 0)
    assert [p.message_id for p in lib.panels(1)] == [1000, 1001]
    lib.remove_panel(1000)
    assert [p.message_id for p in lib.panels(1)] == [1001]


def test_clip_names_count_up(lib):
    assert lib.next_clip_name(1) == "clip 1"
    add(lib, "clip 1")
    add(lib, "Clip 7")
    add(lib, "clip that")
    assert lib.next_clip_name(1) == "clip 8"
    assert lib.next_clip_name(2) == "clip 1"


def test_delete_removes_the_untrimmed_original_too(lib):
    s = add(lib, "long")
    lib.original_path(1, s.id).write_bytes(b"x")
    lib.delete(1, s.id)
    assert not lib.original_path(1, s.id).exists()


def test_left_out_of_clips(lib):
    lib.set_left_out(1, 10, True)
    lib.set_left_out(1, 10, True)
    lib.set_left_out(2, 11, True)
    assert lib.left_out(1) == {10}
    lib.set_left_out(1, 10, False)
    assert lib.left_out(1) == set()


def test_tidy_channels_and_start_message(lib):
    lib.add_panel(1, 100, 1000, -1)  # the start message
    lib.add_panel(1, 100, 1001, 0)
    assert lib.start_message(100) == 1000 and lib.start_message(200) is None
    assert lib.is_panel_message(1001) and not lib.is_panel_message(5)
    assert not lib.is_tidy(100)
    lib.set_tidy(1, 100, True)
    assert lib.is_tidy(100)
    lib.set_tidy(1, 100, False)
    assert not lib.is_tidy(100)


def test_auto_join_is_on_unless_turned_off(lib):
    assert lib.auto_join(1)
    lib.set_auto_join(1, False)
    assert not lib.auto_join(1) and lib.auto_join(2)
    lib.set_auto_join(1, True)
    assert lib.auto_join(1)


def test_voice_trigger_is_on_unless_turned_off(lib):
    assert lib.voice_trigger(1)
    lib.set_voice_trigger(1, False)
    assert not lib.voice_trigger(1) and lib.voice_trigger(2)
    lib.set_voice_trigger(1, True)
    assert lib.voice_trigger(1)


def test_trim_cuts_are_remembered_and_forgotten(lib):
    s = add(lib, "long")
    assert lib.cuts(s.id) == (0.0, 0.0)
    lib.set_cuts(s.id, 1.25, 3.0)
    assert lib.cuts(s.id) == (1.25, 3.0)
    lib.set_cuts(s.id, 0, 0)
    assert lib.cuts(s.id) == (0.0, 0.0)
    lib.set_cuts(s.id, 2, 0)
    lib.delete(1, s.id)
    assert lib.cuts(s.id) == (0.0, 0.0)
