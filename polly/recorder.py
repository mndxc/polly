"""Polly's ears: the last 60 seconds of everyone's voice, ready to clip.

While Polly is in a voice channel, every audio packet people send is kept for
60 seconds, still compressed (about 300 KB per person), then forgotten
(decision 0003). Nothing is decoded or saved until someone clips. Then the
packets in the time window are put in order, decoded, lined up in time and
mixed into one sound.

Why not use the voice add-on's own decoder? It doesn't decrypt Discord's
end-to-end encryption (DAVE), it leaves filler bytes on some packets, and it
throws away packets that arrive a little late (see docs/archive/status-2026-12.md). Keeping
the raw packets and sorting them only when clipping avoids all three.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

RATE = 48000
FRAME_SAMPLES = 960  # 20 ms per packet
KEEP_SECONDS = 60
OPUS_SILENCE = b"\xf8\xff\xfe"  # what Discord sends for a moment of silence; never DAVE-encrypted
MAX_FILLED_GAP = 5  # missing packets in a row that get filled with a smooth guess (100 ms)


@dataclass(frozen=True)
class Packet:
    arrival: float  # time.monotonic() when it arrived
    sequence: int  # counts up by 1 per packet the person sends (wraps at 65536)
    timestamp: int  # counts up by 960 per 20 ms of their audio (wraps at 2**32)
    opus: bytes  # compressed audio, already decrypted


@dataclass
class Counts:
    """What happened to incoming packets, for the log."""
    kept: int = 0
    unknown_speaker: int = 0  # arrived before Discord told us who it was
    left_out: int = 0  # from someone who used /privacy to leave themselves out
    elsewhere: int = 0  # from someone who isn't in Polly's channel (still on their way when Polly moved)
    dave_failed: int = 0
    dave_failed_when: list[float] = field(default_factory=list)  # seconds after listening started (first 200)
    padding_removed: int = 0


@dataclass
class _Stream:
    user_id: int
    packets: deque[Packet] = field(default_factory=deque)


class VoiceBuffer:
    """The last KEEP_SECONDS of audio from everyone in one voice channel. Safe to use from several threads."""

    def __init__(self, keep_seconds: float = KEEP_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.keep_seconds = keep_seconds
        self.clock = clock
        self.counts = Counts()
        self.listening_since: float | None = None
        self._streams: dict[int, _Stream] = {}  # by ssrc (Discord's number for one person's audio stream)
        self._left_out: set[int] = set()
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            self._streams.clear()
            self.listening_since = self.clock()
            self.counts = Counts()

    def stop(self) -> None:
        """Forget everything (Polly left the voice channel)."""
        with self._lock:
            self._streams.clear()
            self.listening_since = None

    def leave_out(self, user_ids: set[int]) -> None:
        """Never keep these people's audio, and forget what was already kept."""
        with self._lock:
            self._left_out = set(user_ids)
            for ssrc in [s for s, stream in self._streams.items() if stream.user_id in self._left_out]:
                del self._streams[ssrc]

    def add(self, ssrc: int, user_id: int, packet: Packet) -> None:
        with self._lock:
            if user_id in self._left_out:
                self.counts.left_out += 1
                return
            stream = self._streams.get(ssrc)
            if stream is None or stream.user_id != user_id:
                stream = self._streams[ssrc] = _Stream(user_id)
            stream.packets.append(packet)
            self.counts.kept += 1
            too_old = packet.arrival - self.keep_seconds
            while stream.packets[0].arrival < too_old:
                stream.packets.popleft()

    def forget_old(self) -> None:
        """Drop everything older than keep_seconds. Called every second, so it also goes for people who went quiet."""
        with self._lock:
            too_old = self.clock() - self.keep_seconds
            for ssrc, stream in list(self._streams.items()):
                while stream.packets and stream.packets[0].arrival < too_old:
                    stream.packets.popleft()
                if not stream.packets:
                    del self._streams[ssrc]

    def snapshot(self) -> list[list[Packet]]:
        """A copy of what's kept right now, one list per audio stream."""
        return [packets for _, packets in self.snapshot_by_user()]

    def snapshot_by_user(self) -> list[tuple[int, list[Packet]]]:
        """A copy of what's kept right now: (whose it is, packets) per audio stream."""
        self.forget_old()
        with self._lock:
            return [(stream.user_id, list(stream.packets)) for stream in self._streams.values()]

    def recent(self, since: float) -> dict[int, list[list[Packet]]]:
        """Packets that arrived after `since`, by person (a list of audio streams each), to listen for "clip that"."""
        with self._lock:
            by_user: dict[int, list[list[Packet]]] = {}
            for stream in self._streams.values():
                newer: list[Packet] = []
                for p in reversed(stream.packets):  # newest first, stop at the first old one
                    if p.arrival <= since:
                        break
                    newer.append(p)
                if newer:
                    newer.reverse()
                    by_user.setdefault(stream.user_id, []).append(newer)
            return by_user


def render(streams: list[list[Packet]], start: float, end: float,
           make_decoder: Callable[[], Any]) -> np.ndarray:
    """Mix the audio between two moments (time.monotonic() values) into float samples, shape (n, 2)."""
    length = max(0, int(round((end - start) * RATE)))
    mix = np.zeros((length, 2), dtype=np.float32)
    for packets in streams:
        decoder = make_decoder()
        for burst in _bursts(packets):
            anchor = _burst_start(burst)
            if anchor + (burst[-1][1] + FRAME_SAMPLES) / RATE < start or anchor > end:
                continue  # entirely outside the window
            for offset, pcm in _decode_burst(burst, decoder):
                frame = np.frombuffer(pcm, dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768
                at = int(round((anchor - start) * RATE)) + offset
                lo, hi = max(at, 0), min(at + len(frame), length)
                if lo < hi:
                    mix[lo:hi] += frame[lo - at : hi - at]
    return mix


# A "burst" is one stretch of someone talking. Discord stops sending when you're
# quiet, and when you start again the packet counter carries on (+1) but the audio
# clock jumps ahead by however long you were quiet. Within a burst, packets are
# placed exactly by the audio clock. Each burst is pinned to real time by its
# least-delayed packet, so people stay in sync even if their clocks drift.

_Item = tuple[int, int, Packet]  # (sequence counted past 65535, samples since the burst started, packet)


def _bursts(packets: list[Packet]) -> list[list[_Item]]:
    if not packets:
        return []
    # count sequence numbers past 65535, in arrival order (late packets are only a little behind)
    unwrapped: dict[int, Packet] = {}
    last = None
    for p in sorted(packets, key=lambda p: p.arrival):
        seq = p.sequence if last is None else last + ((p.sequence - last % 65536 + 32768) % 65536 - 32768)
        unwrapped.setdefault(seq, p)  # a packet that came twice is used once
        last = seq if last is None else max(last, seq)
    ordered = sorted(unwrapped.items())
    bursts: list[list[_Item]] = []
    prev_seq = prev_ts = 0
    burst_ts = 0
    for seq, p in ordered:
        expected = None if not bursts else (prev_ts + (seq - prev_seq) * FRAME_SAMPLES) % 2**32
        if expected is None or p.timestamp != expected or seq - prev_seq > 50:
            bursts.append([])
            burst_ts = p.timestamp
        bursts[-1].append((seq, (p.timestamp - burst_ts) % 2**32, p))
        prev_seq, prev_ts = seq, p.timestamp
    return bursts


def _burst_start(burst: list[_Item]) -> float:
    return min(p.arrival - (samples + FRAME_SAMPLES) / RATE for _, samples, p in burst)


def _decode_burst(burst: list[_Item], decoder: Any):
    """Yield (sample offset in the burst, pcm) in order, guessing short runs of missing packets."""
    prev_seq = None
    for seq, samples, p in burst:
        if prev_seq is not None:
            missing = seq - prev_seq - 1
            for i in range(min(missing, MAX_FILLED_GAP)):
                guess = decoder.decode(p.opus, fec=True) if i == missing - 1 else decoder.decode(None)
                yield samples - (missing - i) * FRAME_SAMPLES, guess
        try:
            yield samples, decoder.decode(p.opus)
        except Exception as e:  # a damaged packet: skip it, keep the rest
            log.debug("Couldn't decode a packet: %s", e)
        prev_seq = seq


# --- hooking into a voice connection ---


class _ReaderOnItsOwn:
    """Stands in for the add-on's reader in that reader's own threads.

    When one of them ends, it tells the voice connection to stop listening. If Polly has started listening again by
    then, that would stop the new reader, and Polly would go deaf. This only lets a reader stop itself.
    """

    def __init__(self, vc, reader):
        self.__dict__.update(_vc=vc, _reader=reader, voice_client=self)

    def stop_listening(self) -> None:
        if self._vc._reader is self._reader:
            self._vc.stop_listening()

    def __getattr__(self, name):  # everything else is the reader's
        return getattr(self._reader, name)

    def __setattr__(self, name, value) -> None:  # the threads report their errors on it
        setattr(self._reader, name, value)


def _end_timer(timer) -> None:
    """End the add-on's speaking-timer thread. Its own way only wakes the thread for an instant, which it often
    missed when nobody had spoken: then it stayed around forever, holding on to the whole old connection."""
    timer._end_thread.set()
    timer.speaking_timer_event.set()


def listen(vc, buffer: VoiceBuffer) -> None:
    """Start keeping audio from this voice connection (a voice_recv.VoiceRecvClient) in the buffer."""
    from discord.ext import voice_recv
    from discord.ext.voice_recv.reader import UDPKeepAlive

    # The add-on's keepalive sends in a way macOS refuses on discord.py's connected socket, then tries again at once,
    # forever: a whole processor core for as long as the call lasts. Elsewhere it sleeps 83 minutes at a time, so it
    # outlives the call. discord.py keeps the connection alive itself, so this one never runs.
    UDPKeepAlive.run = lambda self: None  # type: ignore[method-assign]

    class NoSink(voice_recv.AudioSink):  # the add-on wants one, but packets never reach it
        def wants_opus(self) -> bool:
            return True

        def write(self, user, data) -> None:
            pass

        def cleanup(self) -> None:
            pass

    buffer.start()
    vc.listen(NoSink())
    reader = vc._reader
    reader.packet_router.reader = reader.event_router.reader = _ReaderOnItsOwn(vc, reader)
    reader.speaking_timer.stop = lambda: _end_timer(reader.speaking_timer)
    # Take each packet straight after transport decryption, before the add-on's reorder buffer and decoder.
    reader.packet_router.feed_rtp = lambda packet: _receive(vc, buffer, packet)


def _receive(vc, buffer: VoiceBuffer, packet) -> None:
    try:
        data = packet.decrypted_data
        if not data:
            return
        if getattr(packet, "padding", False):
            # RTP padding: filler at the end, the last byte says how much. The add-on forgets to remove it,
            # and DAVE looks for its marker at the very end, so it has to go first.
            n = data[-1]
            if 0 < n <= len(data):
                data = data[:-n]
                buffer.counts.padding_removed += 1
        user_id = vc._ssrc_to_id.get(packet.ssrc)
        if user_id is None:
            buffer.counts.unknown_speaker += 1
            return
        state = vc.guild._voice_state_for(user_id)
        if state is not None and state.channel is not None and state.channel != vc.channel:
            buffer.counts.elsewhere += 1  # Polly just moved: the last of the old channel's audio
            return
        session = vc._connection.dave_session
        if session is not None and vc._connection.dave_protocol_version and data != OPUS_SILENCE:
            import davey

            try:
                data = session.decrypt(user_id, davey.MediaType.audio, data)
            except Exception as e:
                buffer.counts.dave_failed += 1
                if len(buffer.counts.dave_failed_when) < 200 and buffer.listening_since is not None:
                    buffer.counts.dave_failed_when.append(time.monotonic() - buffer.listening_since)
                log.debug("DAVE couldn't decrypt a packet from %s: %s", user_id, e)
                return
        buffer.add(packet.ssrc, user_id, Packet(time.monotonic(), packet.sequence, packet.timestamp, bytes(data)))
    except Exception:  # never let one bad packet stop listening
        log.exception("Problem with an incoming audio packet")
