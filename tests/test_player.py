from types import SimpleNamespace

from polly import player


def channel(name, people=0, bots=0, can_connect=True):
    members = [SimpleNamespace(bot=False)] * people + [SimpleNamespace(bot=True)] * bots
    perms = SimpleNamespace(connect=can_connect)
    return SimpleNamespace(name=name, members=members, permissions_for=lambda me: perms)


def guild(*channels, afk=None):
    return SimpleNamespace(voice_channels=list(channels), afk_channel=afk, me=object())


def test_busiest_channel_picks_where_most_people_are():
    a, b = channel("a", people=1), channel("b", people=2, bots=3)
    assert player.busiest_channel(guild(a, b)) is b


def test_busiest_channel_skips_empty_afk_and_locked_channels():
    afk = channel("afk", people=5)
    locked = channel("locked", people=4, can_connect=False)
    only_bots = channel("bots", bots=2)
    assert player.busiest_channel(guild(afk, locked, only_bots, afk=afk)) is None
    ok = channel("ok", people=1)
    assert player.busiest_channel(guild(afk, locked, ok, afk=afk)) is ok


def test_only_bots_left():
    assert player.only_bots_left(channel("x", bots=1))
    assert not player.only_bots_left(channel("x", people=1, bots=1))
