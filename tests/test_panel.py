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
    assert "/upload" in text
