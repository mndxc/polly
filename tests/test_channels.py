from types import SimpleNamespace

from polly.bot import channel_key, find_text_channel


def test_channel_names_match_whatever_the_decoration():
    for name in ["clips", "Clips", "🎬-clips", "🎬・clips", "clips-"]:
        assert channel_key(name) == "clips"
    assert channel_key("old-clips-2") != "clips"
    assert channel_key("sound-board") == "soundboard"


def test_find_text_channel_takes_the_first_match():
    channels = [SimpleNamespace(name="general"), SimpleNamespace(name="🎬-clips"), SimpleNamespace(name="clips")]
    guild = SimpleNamespace(text_channels=channels)
    assert find_text_channel(guild, "clips") is channels[1]
    assert find_text_channel(guild, "soundboard") is None


def test_the_test_bot_uses_its_own_channels():
    channels = [SimpleNamespace(name="clips"), SimpleNamespace(name="🧪-test-clips"), SimpleNamespace(name="soundboard")]
    guild = SimpleNamespace(text_channels=channels)
    assert find_text_channel(guild, "test" + "clips") is channels[1]
    assert find_text_channel(guild, "test" + "soundboard") is None  # never falls back to the real Polly's channel
