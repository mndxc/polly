"""Milestone 3, step 1: can Polly (Python) record voice through Discord's encryption (DAVE)?

How to run (Polly itself must NOT be running, and the test clip bot must not be in voice):
    macOS:   .venv/bin/python tools/record_test.py
    Windows: .venv\\Scripts\\python tools\\record_test.py

It logs in with the token in .env, waits until someone joins a voice channel,
joins them, records for 60 seconds, then leaves and saves:
    data/record-test/<time>/<person>.wav   one file per person
    data/record-test/<time>/everyone.wav   everyone mixed, in time order
and prints a short report: how many audio packets came in, and how many
couldn't be decrypted or decoded. Then listen to the files.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import time
import wave
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import discord
import numpy as np
from discord.ext import voice_recv
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from polly.voice import load_opus  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RATE = 48000
OPUS_SILENCE = b"\xf8\xff\xfe"

log = logging.getLogger("record_test")


class Counts:
    def __init__(self) -> None:
        self.packets: dict[int, int] = defaultdict(int)  # per user id
        self.dave_ok = 0
        self.dave_failed = 0
        self.dave_failed_examples: list[str] = []
        self.unencrypted = 0  # packets that came without DAVE encryption (replaced by silence)
        self.padding_removed = 0  # packets with filler bytes at the end that the add-on forgot to remove
        self.unencrypted_examples: list[str] = []
        self.unencrypted_times: list[float] = []
        self.unknown_speaker = 0
        self.opus_errors = 0
        self.reorder_lost = 0  # packets the add-on threw away while putting late packets back in order
        self.misplaced = 0  # packets whose timestamp made no sense


def add_dave_decryption(vc: voice_recv.VoiceRecvClient, counts: Counts) -> None:
    """The add-on removes Discord's transport encryption but not DAVE's. Add that layer.

    discord.py already keeps the DAVE keys (vc._connection.dave_session) and davey can
    decrypt with them; the add-on just never asks. So wrap its decrypt step.
    """
    import davey

    decryptor = vc._reader.decryptor
    transport_decrypt = decryptor.decrypt_rtp
    start = time.monotonic()

    def decrypt_rtp(packet):
        data = transport_decrypt(packet)
        if getattr(packet, "padding", False) and data:
            # RTP padding: filler bytes at the end, the last byte says how many. Discord does use it,
            # and DAVE looks for its marker at the very end, so the filler has to go first.
            n = data[-1]
            if 0 < n <= len(data):
                data = data[:-n]
                counts.padding_removed += 1
        session = vc._connection.dave_session
        if session is None or not vc._connection.dave_protocol_version or data == OPUS_SILENCE:
            return data  # DAVE not in use for this call, or a silence frame (never DAVE-encrypted)
        user_id = vc._ssrc_to_id.get(packet.ssrc)
        if user_id is None:
            counts.unknown_speaker += 1  # we don't know who it is yet, so we can't pick their key
            return OPUS_SILENCE
        try:
            out = session.decrypt(user_id, davey.MediaType.audio, data)
            counts.dave_ok += 1
            return out
        except Exception as e:
            if "UnencryptedWhenPassthroughDisabled" in str(e):
                # No DAVE marker. Don't feed it to the decoder (if it's garbage, that stops recording).
                counts.unencrypted += 1
                counts.unencrypted_times.append(time.monotonic() - start)
                if len(counts.unencrypted_examples) < 4:
                    counts.unencrypted_examples.append(
                        f"{len(data)} bytes, starts {data[:3].hex(' ')}, ends {data[-6:].hex(' ')}, "
                        f"RTP padding flag={getattr(packet, 'padding', '?')}"
                    )
                return OPUS_SILENCE
            counts.dave_failed += 1
            if len(counts.dave_failed_examples) < 3:
                counts.dave_failed_examples.append(repr(e))
            return OPUS_SILENCE

    decryptor.decrypt_rtp = decrypt_rtp


class Recorder(voice_recv.AudioSink):
    """Keeps each person's decoded audio, placed by its RTP timestamp so pauses stay pauses."""

    def __init__(self, counts: Counts) -> None:
        super().__init__()
        self.counts = counts
        self.start = time.monotonic()
        self.chunks: dict[int, list[tuple[int, bytes]]] = defaultdict(list)  # user id -> (sample offset, pcm)
        self.names: dict[int, str] = {}
        self._origin: dict[int, tuple[int, int]] = {}  # ssrc -> (first rtp timestamp, its sample offset)

    def wants_opus(self) -> bool:
        return False

    def write(self, user, data) -> None:
        if user is None or data.pcm is None:
            return
        self.counts.packets[user.id] += 1
        self.names[user.id] = user.display_name
        ssrc, ts = data.packet.ssrc, data.packet.timestamp
        if ssrc not in self._origin:
            self._origin[ssrc] = (ts, int((time.monotonic() - self.start) * RATE))
        first_ts, first_offset = self._origin[ssrc]
        diff = (ts - first_ts) & 0xFFFFFFFF
        if diff >= 2**31:  # a packet from slightly *before* the first one (they can arrive out of order)
            diff -= 2**32
        offset = first_offset + diff
        if offset < 0 or offset > (time.monotonic() - self.start + 10) * RATE:
            self.counts.misplaced += 1
            return
        self.chunks[user.id].append((offset, data.pcm))

    def cleanup(self) -> None:
        pass

    def save(self, folder: Path) -> list[Path]:
        folder.mkdir(parents=True, exist_ok=True)
        tracks: dict[int, np.ndarray] = {}
        for user_id, chunks in self.chunks.items():
            end = max(o + len(p) // 4 for o, p in chunks)
            track = np.zeros((end, 2), dtype=np.int32)
            for offset, pcm in chunks:
                frame = np.frombuffer(pcm, dtype="<i2").reshape(-1, 2)
                track[offset : offset + len(frame)] = frame
            tracks[user_id] = track
        saved = []
        for user_id, track in tracks.items():
            name = "".join(c if c.isalnum() else "_" for c in self.names[user_id]) or str(user_id)
            saved.append(write_wav(folder / f"{name}.wav", track))
        if tracks:
            length = max(len(t) for t in tracks.values())
            mix = np.zeros((length, 2), dtype=np.int32)
            for track in tracks.values():
                mix[: len(track)] += track
            saved.append(write_wav(folder / "everyone.wav", mix))
        return saved


def write_wav(path: Path, samples: np.ndarray) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.clip(samples, -32768, 32767).astype("<i2").tobytes())
    return path


class AddOnProblemCounter(logging.Handler):
    """Counts the add-on's warnings and errors for the report."""

    def __init__(self, counts: Counts) -> None:
        super().__init__(logging.WARNING)
        self.counts = counts

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR:
            self.counts.opus_errors += 1
            if record.name.endswith(".opus"):  # the others already print through the normal log
                print(f"ERROR: {record.getMessage()}")
        elif "lost being flushed" in record.msg:
            self.counts.reorder_lost += int(record.args[0])  # type: ignore[index, arg-type]


async def run(client: discord.Client, seconds: int, counts: Counts) -> None:
    await client.wait_until_ready()
    print(f"\nLogged in as {client.user}. Waiting for someone to join a voice channel…")
    channel = None
    while channel is None:
        for guild in client.guilds:
            for vc_channel in guild.voice_channels:
                if any(not m.bot for m in vc_channel.members):
                    channel = vc_channel
        if channel is None:
            await asyncio.sleep(1)
    print(f"Joining “{channel.name}” in {channel.guild.name}…")
    vc = None
    for attempt in (1, 2):
        # If an earlier run crashed, Discord may still think the bot is in voice and not answer
        # a new join. Telling it "not in any channel" first clears that.
        await channel.guild.change_voice_state(channel=None)
        await asyncio.sleep(2)
        try:
            vc = await channel.connect(cls=voice_recv.VoiceRecvClient, timeout=20, reconnect=False)
            break
        except (TimeoutError, discord.ClientException) as e:
            if channel.guild.voice_client is not None:
                await channel.guild.voice_client.disconnect(force=True)
            print(f"   Discord didn't let it join ({type(e).__name__})."
                  + (" Trying once more…" if attempt == 1 else ""))
    if vc is None:
        print("\n❌ Couldn't join voice. In Discord, if “Polly Test” still shows in the voice channel, "
              "right-click it → Disconnect. Then wait a minute and run this again.")
        return
    for _ in range(50):  # wait up to 5 s for the encryption handshake
        if vc._connection.dave_session is None or vc._connection.dave_session.ready:
            break
        await asyncio.sleep(0.1)
    dave = vc._connection.dave_protocol_version
    print(f"Connected. DAVE encryption: {f'ON (version {dave})' if dave else 'off'}")
    recorder = Recorder(counts)
    vc.listen(recorder)
    add_dave_decryption(vc, counts)
    print(f"\n🔴 RECORDING for {seconds} seconds. Talk normally!\n")
    for left in range(seconds, 0, -1):
        if left % 10 == 0 or left <= 5:
            print(f"   {left} s left…")
        await asyncio.sleep(1)
    vc.stop_listening()
    await vc.disconnect()

    folder = ROOT / "data" / "record-test" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    files = await asyncio.to_thread(recorder.save, folder)  # off the main loop, so Discord isn't kept waiting
    report(recorder, counts, files, folder)


def report(recorder: Recorder, counts: Counts, files: list[Path], folder: Path) -> None:
    print("\n========== RESULT ==========")
    if not counts.packets:
        print("❌ No audio came in at all. Were you unmuted and talking?")
    for user_id, n in counts.packets.items():
        print(f"• {recorder.names[user_id]}: {n} audio packets ({n * 0.02:.0f} s of sound)")
    total = counts.dave_ok + counts.dave_failed + counts.unencrypted
    if total:
        print(f"• Encryption (DAVE): {counts.dave_ok} decrypted, {counts.dave_failed} failed")
    for example in counts.dave_failed_examples:
        print(f"    e.g. {example}")
    if counts.unencrypted:
        times = counts.unencrypted_times
        buckets: dict[int, int] = defaultdict(int)
        for t in times:
            buckets[int(t // 10) * 10] += 1
        when = ", ".join(f"{b}–{b + 10} s: {n}" for b, n in sorted(buckets.items()))
        print(f"• Came WITHOUT DAVE encryption (replaced by silence): {counts.unencrypted}")
        print(f"    when: {when}")
        for example in counts.unencrypted_examples:
            print(f"    e.g. {example}")
    if counts.unknown_speaker:
        print(f"• {counts.unknown_speaker} packets arrived before Discord said who was talking (normal if a few)")
    if counts.padding_removed:
        print(f"• Filler bytes removed from {counts.padding_removed} packets (the add-on's bug, fixed here)")
    received = sum(counts.packets.values())
    if received:
        print(f"• Lost while reordering late packets: {counts.reorder_lost} "
              f"({counts.reorder_lost / received:.1%}, about {counts.reorder_lost * 0.02:.1f} s)")
    if counts.misplaced:
        print(f"• Packets with impossible timing, skipped: {counts.misplaced}")
    print(f"• Audio decoding errors: {counts.opus_errors}")
    failed = counts.dave_failed + counts.unencrypted
    if counts.opus_errors:
        print("\n❌ The audio decoder hit an error, which can stop the recording. Send this whole report to Claude.")
    elif counts.packets and failed <= max(5, total // 100):
        print("\n✅ Looks good on paper. Now LISTEN to the files: is it clean, or choppy/robotic/silent?")
    elif counts.packets:
        print("\n⚠️ Too many errors. Send this whole report to Claude.")
    print(f"\nFiles are in: {folder}")
    for f in files:
        print(f"   {f.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=60, help="how long to record (default 60)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        sys.exit("DISCORD_BOT_TOKEN is missing from .env.")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    counts = Counts()
    problems = AddOnProblemCounter(counts)
    logging.getLogger("discord.ext.voice_recv").addHandler(problems)  # e.g. the decoder thread crashing
    opus_log = logging.getLogger("discord.ext.voice_recv.opus")
    opus_log.addHandler(problems)
    opus_log.propagate = False  # its warnings go in the report instead of flooding the screen
    load_opus()

    intents = discord.Intents.default()
    client = discord.Client(intents=intents)

    @client.event
    async def on_voice_state_update(member, before, after):
        # Discord's answer part 1: where it thinks the bot (or you) is in voice
        if before.channel != after.channel:
            who = "The bot" if client.user and member.id == client.user.id else member.display_name
            where = f"is now in “{after.channel.name}”" if after.channel else "left voice"
            print(f"   Discord says: {who} {where}")

    async def on_socket_event_type(event_type: str) -> None:
        # Discord's answer part 2: which voice server to connect to
        if event_type == "VOICE_SERVER_UPDATE":
            print("   Discord says: here's the voice server to connect to")

    client.event(on_socket_event_type)

    async def go() -> None:
        async with client:
            task = asyncio.create_task(run(client, args.seconds, counts))
            login = asyncio.create_task(client.start(token))
            done, _ = await asyncio.wait({task, login}, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                t.result()  # show the error if something broke

    try:
        asyncio.run(go())
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
