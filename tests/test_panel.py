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


async def test_buttons_stay_where_they_are():
    board = [Sound(i, 1, n, 1.0, 10, 0) for i, n in enumerate(["zebra", "Apple", "mango"], start=1)]
    _, view = panel.build(panel.pages(board)[0], 0, 1)
    assert [b.item.label for b in view.children] == ["zebra", "Apple", "mango"]  # the order they were added
    _, view = panel.pick_list(board)  # but a list to look a name up in is A to Z
    assert [o.label for o in view.children[0].item.options] == ["Apple", "mango", "zebra"]


async def test_page_titles_show_the_page():
    text, _ = panel.build(sounds(3), 0, 2)
    assert "page 1 of 2" in text


async def test_start_buttons_keep_fixed_ids():
    view = panel.StartView()
    ids = {b.custom_id for b in view.children}
    assert ids == {panel.CLIP_ID, panel.ADD_ID, panel.STOP_ID, panel.EDIT_ID, panel.HELP_ID}
    assert view.is_persistent()


async def test_add_sound_form_has_a_file_box():
    form = panel.AddSoundForm()
    assert isinstance(form.file.component, __import__("discord").ui.FileUpload)
    assert len(panel.HELP_TEXT) <= 2000 and len(panel.start_text(True)) <= 2000


def test_start_message_says_always_on_and_explains_tidying():
    assert "always on" in panel.start_text(False)
    assert "disappears after a minute" in panel.start_text(True)
    assert "disappears" not in panel.start_text(False)


def test_trim_buttons_move_start_and_end():
    assert panel.moved_cuts((0, 0), "start", 1) == (1, 0)      # start later: more cut off the start
    assert panel.moved_cuts((1, 0), "start", -3) == (0, 0)     # never before the whole clip's beginning
    assert panel.moved_cuts((0, 0), "end", -3) == (0, 3)       # end earlier: more cut off the end
    assert panel.moved_cuts((0, 3), "end", 0.25) == (0, 2.75)
    assert panel.moved_cuts((2, 3), "undo", 0) == (0, 0)


async def test_clip_controls_fit_discord_limits():
    view = panel.clip_buttons(42, 15.0, (3.5, 2.5))
    ids = [c.item.custom_id for c in view.children]
    assert len(set(ids)) == len(ids) and all(len(i) <= 100 for i in ids)
    rows = [c.item.row for c in view.children]
    assert rows == [0, 1, 2, 2, 2, 2, 3, 3, 3, 3]
    menus = [c for c in view.children if isinstance(c, panel.TrimAtMenu)]
    assert [m.item.placeholder.split("  ")[0] for m in menus] == ["Starts at 3.5 s", "Ends at 12.5 s"]
    assert all(len(m.item.options) <= 25 for m in menus)
    import re
    for c in view.children:
        if isinstance(c, panel.TrimButton):
            m = re.fullmatch(panel.TRIM_ID_PATTERN, c.item.custom_id)
            assert (int(m["sound_id"]), m["edge"], int(m["step"])) == (42, c.edge, c.step)
        if isinstance(c, panel.RenameButton):
            assert int(re.fullmatch(panel.RENAME_ID_PATTERN, c.item.custom_id)["sound_id"]) == 42
        if isinstance(c, panel.TrimAtMenu):
            m = re.fullmatch(panel.TRIM_AT_ID_PATTERN, c.item.custom_id)
            assert (int(m["sound_id"]), m["edge"]) == (42, c.edge)


def test_menu_times():
    assert panel.trim_choices(15.0, "start") == [x / 2 for x in range(25)]  # 0 to 12 s
    assert panel.trim_choices(15.0, "end") == [x / 2 for x in range(6, 31)]  # 3 to 15 s
    assert panel.trim_choices(4.3, "start")[:3] == [0.0, 0.5, 1.0] and panel.trim_choices(4.3, "end")[-1] == 4.3
    long = panel.trim_choices(60.0, "end")
    assert len(long) <= 25 and long[-1] == 60.0 and long[-2] == 57.5


def test_menus_only_offer_times_that_make_sense():
    # A 15 s clip that now starts at 12.5 s: no scrolling past ends that come before it
    assert panel.trim_choices(15.0, "end", (12.5, 0)) == [13.0, 13.5, 14.0, 14.5, 15.0]
    assert panel.trim_choices(15.0, "start", (0, 12.0)) == [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]  # it ends at 3 s
    assert panel.trim_choices(15.0, "end", (12.75, 0))[0] == 13.0  # after a ¼ s nudge
    # There's less of a long clip to cover once it's trimmed, so the times get closer together
    assert panel.trim_choices(60.0, "end", (50.0, 0))[:3] == [50.5, 51.0, 51.5]


def test_every_offered_time_leaves_a_clip():
    for whole in (0.5, 4.3, 15.0, 60.0):
        for start in (0.0, 0.1, whole / 3, whole - 0.25):
            for end in (0.0, 0.05, (whole - start) / 2):
                if whole - start - end < panel.SHORTEST_CLIP:
                    continue
                starts, ends = (panel.trim_choices(whole, e, (start, end)) for e in ("start", "end"))
                assert 1 <= len(starts) <= 25 and 1 <= len(ends) <= 25
                assert all(whole - end - t >= panel.SHORTEST_CLIP - 1e-9 for t in starts)
                assert all(t - start >= panel.SHORTEST_CLIP - 0.006 for t in ends)


def test_edit_sounds_list_fits_discord_limits():
    import re
    board = [Sound(i, 1, f"sound {i:03}", 2.0, 10, 0) for i in range(1, 140)]
    text, view = panel.pick_list(board)
    menus = view.children
    assert len(menus) == panel.MAX_PICK_MENUS and all(len(m.item.options) <= 25 for m in menus)
    assert "/rename" in text  # 139 sounds: the last 14 don't fit
    assert len({m.item.custom_id for m in menus}) == len(menus)
    assert panel.pick_list([]) == ("No sounds yet.", None)
    text, view = panel.sound_card(board[0])
    assert "sound 001" in text
    ids = [getattr(c, "item", c).custom_id for c in view.children]
    assert ids == ["polly:play:1", "polly:brename:1", "polly:delete:1:ask", panel.EDIT_ID]
    yes, no = panel.confirm_delete(7).children
    assert re.fullmatch(panel.DELETE_ID_PATTERN, yes.item.custom_id)["step"] == "yes"
    assert re.fullmatch(panel.DELETE_ID_PATTERN, no.item.custom_id)["step"] == "no"
