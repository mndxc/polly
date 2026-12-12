"""The rolling buffer and turning kept packets into a clip.

A fake decoder stands in for Opus: each "packet" is 2 bytes holding a level,
and decodes to 20 ms of that level, so tests can see where each packet landed.
"""

import struct

import numpy as np

from polly.recorder import FRAME_SAMPLES, RATE, Packet, VoiceBuffer, render


class FakeDecoder:
    def __init__(self):
        self.guesses = 0  # missing packets filled in

    def decode(self, data, *, fec=False):
        if data is None or fec:
            self.guesses += 1
            level = 0
        else:
            (level,) = struct.unpack("<h", data)
        return np.full((FRAME_SAMPLES, 2), level, "<i2").tobytes()


def packets(levels, start_seq=0, start_ts=0, arrival=10.0):
    """One packet per level, sent 20 ms apart, each arriving right on time."""
    return [
        Packet(arrival + (i + 1) * 0.02, (start_seq + i) % 65536, (start_ts + i * FRAME_SAMPLES) % 2**32,
               struct.pack("<h", level))
        for i, level in enumerate(levels)
    ]


def levels_at(mix, start, seconds):
    """The level heard at a moment, in the fake decoder's units."""
    return round(float(mix[int((seconds - start) * RATE) + 10, 0]) * 32768)


def test_packets_are_placed_in_time():
    p = packets([100, 200, 300], arrival=10.0)
    mix = render([p], 10.0, 11.0, FakeDecoder)
    assert len(mix) == RATE
    assert levels_at(mix, 10.0, 10.00) == 100
    assert levels_at(mix, 10.0, 10.02) == 200
    assert levels_at(mix, 10.0, 10.04) == 300
    assert levels_at(mix, 10.0, 10.5) == 0


def test_late_packet_is_not_lost():
    p = packets([100, 200, 300, 400])
    late = p.pop(1)
    p.insert(2, Packet(late.arrival + 0.05, late.sequence, late.timestamp, late.opus))  # arrives after the third
    decoder = FakeDecoder()
    mix = render([p], 10.0, 11.0, lambda: decoder)
    assert [levels_at(mix, 10.0, 10.0 + i * 0.02) for i in range(4)] == [100, 200, 300, 400]
    assert decoder.guesses == 0


def test_missing_packet_is_guessed():
    p = packets([100, 200, 300])
    del p[1]
    decoder = FakeDecoder()
    mix = render([p], 10.0, 11.0, lambda: decoder)
    assert levels_at(mix, 10.0, 10.04) == 300  # still in the right place
    assert decoder.guesses == 1


def test_two_people_are_mixed_in_sync_whatever_their_counters():
    a = packets([100] * 5, start_seq=500, start_ts=123456, arrival=10.0)
    b = packets([1000] * 5, start_seq=9, start_ts=999, arrival=10.04)  # starts 40 ms later
    mix = render([a, b], 10.0, 11.0, FakeDecoder)
    assert levels_at(mix, 10.0, 10.00) == 100
    assert levels_at(mix, 10.0, 10.05) == 1100  # both talking
    assert levels_at(mix, 10.0, 10.13) == 1000  # a has stopped


def test_pause_between_bursts_is_kept():
    # Discord sends nothing while you're quiet; the packet counter carries on, the audio clock jumps
    first = packets([100] * 3, start_seq=0, start_ts=0, arrival=10.0)
    second = packets([200] * 3, start_seq=3, start_ts=3 * FRAME_SAMPLES + 2 * RATE, arrival=12.06)
    mix = render([first + second], 10.0, 13.0, FakeDecoder)
    assert levels_at(mix, 10.0, 10.02) == 100
    assert levels_at(mix, 10.0, 11.0) == 0
    assert levels_at(mix, 10.0, 12.08) == 200


def test_a_delayed_first_packet_doesnt_shift_the_burst():
    p = packets([100] * 5, arrival=10.0)
    p[0] = Packet(p[0].arrival + 0.06, p[0].sequence, p[0].timestamp, p[0].opus)  # stuck in traffic
    mix = render([p], 10.0, 11.0, FakeDecoder)
    assert levels_at(mix, 10.0, 10.0) == 100


def test_counter_wraparound():
    p = packets([100, 200, 300, 400], start_seq=65534, start_ts=2**32 - FRAME_SAMPLES * 2)
    mix = render([p], 10.0, 11.0, FakeDecoder)
    assert [levels_at(mix, 10.0, 10.0 + i * 0.02) for i in range(4)] == [100, 200, 300, 400]


def test_only_the_window_is_rendered():
    p = packets([100] * 100, arrival=10.0)  # 10.0 to 12.0
    mix = render([p], 11.0, 11.5, FakeDecoder)
    assert len(mix) == RATE // 2 and levels_at(mix, 11.0, 11.0) == 100


def test_buffer_keeps_only_the_last_60_seconds():
    now = [0.0]
    buf = VoiceBuffer(clock=lambda: now[0])
    buf.start()
    for i in range(70 * 50):  # 70 s of packets
        now[0] = i * 0.02
        buf.add(1, 42, Packet(now[0], i % 65536, i * FRAME_SAMPLES, b"xx"))
    (kept,) = buf.snapshot()
    assert now[0] - kept[0].arrival <= 60
    assert len(kept) == 60 * 50 or len(kept) == 60 * 50 + 1
    now[0] += 61  # everyone went quiet a minute ago
    assert buf.snapshot() == []


def test_people_left_out_are_never_kept():
    buf = VoiceBuffer(clock=lambda: 0.0)
    buf.add(1, 42, Packet(0.0, 0, 0, b"xx"))
    buf.add(2, 43, Packet(0.0, 0, 0, b"xx"))
    buf.leave_out({42})  # forgets what was kept
    buf.add(1, 42, Packet(0.0, 1, 960, b"xx"))  # and keeps nothing new
    assert [len(s) for s in buf.snapshot()] == [1]
    buf.stop()
    assert buf.snapshot() == []
