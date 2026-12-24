"""How people use Polly: a summary of data/activity.log.

    python tools/usage.py             the always-on Polly (../polly-live), all of its log
    python tools/usage.py --days 7    only the last 7 days
    python tools/usage.py data        another data folder

Only reads the log and prints; nothing is sent anywhere. It shows what people did, not whether they liked it.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

LIVE_DATA = Path(__file__).resolve().parents[2] / "polly-live" / "data"

LINE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.+?) \| (.+?) \| (.*)")
DETAILS = re.compile(r" \[(\d+\.\d) s, (?:(\d+) in call|not in call)\]$")  # not in lines from before 2026-12-24
CLIPPED = re.compile(r"→ “(.+)” \([\d.]+ s\) in #")


@dataclass
class Event:
    when: datetime
    server: str
    person: str  # "Polly" for what it did by itself
    action: str
    took: float | None = None
    in_call: int | None = None


@dataclass
class Clip:
    trims: list[datetime] = field(default_factory=list)
    length: float = 0.0  # after its last trim
    renamed: bool = False
    deleted: bool = False
    plays: int = 0


def read(lines: list[str]) -> list[Event]:
    events = []
    for line in lines:
        if not (m := LINE.fullmatch(line.rstrip("\n"))):
            continue
        when, server, person, action = m.groups()
        event = Event(datetime.fromisoformat(when), server, person.split(" (")[0], action)
        if d := DETAILS.search(action):
            event.action = action[: d.start()]
            event.took, event.in_call = float(d[1]), int(d[2] or 0)
        events.append(event)
    return events


def follow_clips(events: list[Event]) -> list[Clip]:
    """What became of each clip made in these events, following it through renames."""
    clips: list[Clip] = []
    named: dict[str, Clip] = {}
    for e in events:
        if " REFUSED: " in e.action or " FAILED: " in e.action:
            continue
        if m := CLIPPED.search(e.action):
            named[m[1]] = Clip()
            clips.append(named[m[1]])
        elif (m := re.match(r"(?:/?rename) “(.+)” → “(.+)”$", e.action)) and m[1] in named:
            named[m[2]] = named.pop(m[1])
            named[m[2]].renamed = True
        elif (m := re.match(r"(?:/?trim) “(.+)”.* → ([\d.]+) s", e.action)) and m[1] in named:
            named[m[1]].trims.append(e.when)
            named[m[1]].length = float(m[2])
        elif (m := re.match(r"/?play “(.+)” \(.*\) in #", e.action)) and m[1] in named:
            named[m[1]].plays += 1
        elif (m := re.match(r"/?delete “(.+)” \(", e.action)) and m[1] in named:
            named.pop(m[1]).deleted = True
    return clips


def summary(server: str, events: list[Event]) -> str:
    out = [f"=== {server}: {events[0].when:%Y-%m-%d} to {events[-1].when:%Y-%m-%d} ==="]
    days: dict[str, set] = defaultdict(set)
    plays: Counter[str] = Counter()
    people: dict[str, Counter[str]] = defaultdict(Counter)
    problems: Counter[str] = Counter()
    took: dict[str, list[float]] = defaultdict(list)
    listeners: list[int] = []
    for e in events:
        spoken = re.match(r"(\S+) \(\d+\) said “clip that”", e.action)
        person = spoken[1] if spoken else e.person
        if person != "Polly":
            days[person].add(e.when.date())
            people[person]["actions"] += 1
        if " REFUSED: " in e.action or " FAILED: " in e.action or "ignored, " in e.action:
            problems[re.sub(r"“(?!clip that)[^”]*”|#\d+", "…", re.sub(r"^\S+ \(\d+\) ", "", e.action))] += 1
            continue
        kind = ""
        if m := re.match(r"/?play “(.+)” \(.*\) in #", e.action):
            kind = "play a sound"
            plays[m[1]] += 1
            people[person]["plays"] += 1
            if e.in_call is not None:
                listeners.append(e.in_call)
        elif CLIPPED.search(e.action):
            kind = "make a clip"
            people[person]["clips"] += 1
        elif re.match(r"/?trim “", e.action):
            kind = "trim"
        if kind and e.took is not None:
            took[kind].append(e.took)

    out.append("People:")
    out += [f"  {p}: {c['actions']} actions on {len(days[p])} day(s), {c['plays']} plays, {c['clips']} clips"
            for p, c in sorted(people.items(), key=lambda x: -x[1]["actions"])]
    if plays:
        out.append("Most played: " + ", ".join(f"{name} ({n})" for name, n in plays.most_common(5)))
    if listeners:
        out.append(f"In the call when a sound played: usually {median(listeners):g}, at most {max(listeners)}")

    if clips := follow_clips(events):
        trimmed = [c for c in clips if c.trims]
        out.append(f"Clips made: {len(clips)}. Played {sum(c.plays > 0 for c in clips)}, trimmed {len(trimmed)}, "
                   f"renamed {sum(c.renamed for c in clips)}, deleted {sum(c.deleted for c in clips)}")
        if trimmed:
            steps = [len(c.trims) for c in trimmed]
            time = median((c.trims[-1] - c.trims[0]).total_seconds() for c in trimmed)
            out.append(f"Trimming: usually {median(steps):g} steps over {time:.0f} s (most: {max(steps)} steps), "
                       f"down to {median(c.length for c in trimmed):.1f} s")

    actions = Counter(re.sub(r" “.*", "", e.action) for e in events)
    for form, sent, what in (("opened the rename form for", ("rename", "kept the name"), "Rename forms"),
                             ("opened the Add a sound form", ("upload",), "Add a sound forms"),
                             ("asked to delete", ("delete", "kept"), "Delete questions")):
        if opened := actions[form]:
            left = max(0, opened - sum(actions[s] for s in sent))
            out.append(f"{what}: {opened} opened, {left} left without an answer")
    for kind, times in took.items():
        out.append(f"Time to {kind}: usually {median(times):.1f} s, slowest {max(times):.1f} s")
    if problems:
        out.append("Didn't work:")
        out += [f"  {n}× {what}" for what, n in problems.most_common(8)]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sum up how people use Polly, from its activity log.")
    parser.add_argument("data", nargs="?", type=Path, default=LIVE_DATA, help="the data folder (default: polly-live's)")
    parser.add_argument("--days", type=int, help="only the last this many days")
    args = parser.parse_args()
    files = sorted(args.data.glob("activity.log*"), key=lambda p: p.stat().st_mtime)  # oldest first
    events = read([line for f in files for line in f.read_text(encoding="utf-8").splitlines()])
    if args.days:
        events = [e for e in events if e.when >= datetime.now() - timedelta(days=args.days)]
    if not events:
        print("Nothing in the activity log.")
    for server in dict.fromkeys(e.server for e in events):
        print(summary(server, [e for e in events if e.server == server]) + "\n")


if __name__ == "__main__":
    main()
