from polly import panel
from polly.library import Sound


def sounds(n):
    return [Sound(i, 1, f"sound {i}", 1.0, 10, 0) for i in range(1, n + 1)]


def test_pages():
    assert panel.pages([]) == [[]]
    assert [len(p) for p in panel.pages(sounds(25))] == [25]
    assert [len(p) for p in panel.pages(sounds(60))] == [25, 25, 10]


def test_button_ids_round_trip():
    assert panel.parse_button_id(panel.BUTTON_ID.format(sound_id=42)) == 42
    assert panel.parse_button_id("clip:play:42:1") is None  # the clip bot's buttons aren't ours
    assert panel.parse_button_id("polly:play:abc") is None


async def test_built_panel_fits_discord_limits():
    text, view = panel.build(sounds(25), 0, 1)
    assert len(view.children) == 25
    ids = [b.item.custom_id for b in view.children]
    assert len(set(ids)) == 25 and all(len(i) <= 100 for i in ids)
    long_name = [Sound(1, 1, "x" * 200, 1.0, 10, 0)]
    _, view = panel.build(long_name, 0, 1)
    assert len(view.children[0].item.label) <= 80
    text, _ = panel.build([], 0, 1)
    assert "Add a sound" in text


def test_pages_are_sorted_a_to_z():
    names = ["zebra", "Apple", "mango"]
    board = [Sound(i, 1, n, 1.0, 10, 0) for i, n in enumerate(names)]
    assert [s.name for s in panel.pages(board)[0]] == ["Apple", "mango", "zebra"]


async def test_page_titles_show_letters():
    board = [Sound(i, 1, n, 1.0, 10, 0) for i, n in enumerate(["air horn", "bruh", "cow"])]
    text, _ = panel.build(board, 0, 2)
    assert "A–C" in text and "page 1 of 2" in text


async def test_start_buttons_keep_fixed_ids():
    view = panel.StartView()
    ids = {b.custom_id for b in view.children}
    assert ids == {panel.CLIP_ID, panel.ADD_ID, panel.STOP_ID, panel.HELP_ID}
    assert view.is_persistent()


async def test_add_sound_form_has_a_file_box():
    form = panel.AddSoundForm()
    assert isinstance(form.file.component, __import__("discord").ui.FileUpload)
    assert len(panel.HELP_TEXT) <= 2000 and len(panel.start_text(True)) <= 2000


def test_start_message_says_always_on_and_explains_tidying():
    assert "always on" in panel.start_text(False)
    assert "disappears after a minute" in panel.start_text(True)
    assert "disappears" not in panel.start_text(False)
