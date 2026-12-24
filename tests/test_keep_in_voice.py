"""keep_in_voice: Polly gets back into voice when its connection drops and nobody moves."""
import asyncio
from types import SimpleNamespace

from polly.presence import VOICE_STUCK_CHECKS, Presence


class FakeVoice:
    def __init__(self, guild, connected=True, people=1):
        self.guild = guild
        self.connected = connected
        self.channel = SimpleNamespace(name="General", members=[SimpleNamespace(bot=False)] * people)
        self.disconnected = False

    def is_connected(self):
        return self.connected

    async def disconnect(self, force=False):
        self.disconnected = True
        self.guild.voice_client = None


def make(vc_state=None, people=1, auto_join=True, sent_away=False):
    """A fake Polly and server. vc_state: None (not in voice), "connected" or "reconnecting"."""
    channel = SimpleNamespace(name="General", members=[SimpleNamespace(bot=False)] * people)
    guild = SimpleNamespace(id=1, name="Lab", voice_client=None, afk_channel=None,
                            voice_channels=[SimpleNamespace(members=channel.members,
                                                            permissions_for=lambda me: SimpleNamespace(connect=True))],
                            me=None)
    if vc_state:
        guild.voice_client = FakeVoice(guild, connected=vc_state == "connected", people=people)
    calls = []

    async def follow_people(g):
        calls.append("follow")

    def start_listening(vc):
        calls.append("listen")
        return False

    bot = SimpleNamespace(library=SimpleNamespace(auto_join=lambda gid: auto_join),
                          sent_away={1} if sent_away else set(),
                          follow_people=follow_people, start_listening=start_listening)
    return bot, guild, calls


def check(bot, guild, stuck):
    asyncio.run(Presence.check_voice(bot, guild, stuck))


def test_rejoins_when_dropped_and_people_are_still_there():
    bot, guild, calls = make(vc_state=None)
    check(bot, guild, {})
    assert calls == ["follow"]


def test_stays_out_after_leave_or_with_autojoin_off_or_nobody_there():
    for kwargs in ({"sent_away": True}, {"auto_join": False}, {"people": 0}):
        bot, guild, calls = make(vc_state=None, **kwargs)
        check(bot, guild, {})
        assert calls == [], kwargs


def test_connected_keeps_listening_and_leaves_alone_when_people_are_there():
    bot, guild, calls = make(vc_state="connected")
    check(bot, guild, {})
    assert calls == ["listen"]


def test_gives_a_reconnect_time_then_joins_afresh():
    bot, guild, calls = make(vc_state="reconnecting")
    vc, stuck = guild.voice_client, {}
    for _ in range(VOICE_STUCK_CHECKS - 1):
        check(bot, guild, stuck)
        assert calls == [] and not vc.disconnected
    check(bot, guild, stuck)
    assert vc.disconnected and calls == ["follow"] and stuck == {}
