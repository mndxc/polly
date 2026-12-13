"""Run the real Polly all the time on a Mac (decision 0011).

The live Polly runs from its own copy of the code, a folder next to this one
called polly-live, which always stays on main. Working on a branch here never
changes the live bot. macOS starts it at login, restarts it if it crashes, and
keeps the Mac from sleeping while it runs.

    python tools/live.py setup     make the polly-live copy (once)
    python tools/live.py start     start it, and from now on at every login
    python tools/live.py update    get the latest main and restart
    python tools/live.py restart   restart without updating
    python tools/live.py status    is it running? plus the last lines of its log
    python tools/live.py log       more of its log
    python tools/live.py stop      stop it, and don't start it at login any more

The live copy has its own .env (the REAL Polly bot's token, not your test bot's)
and its own data folder (sounds, database, logs).
"""

from __future__ import annotations

import argparse
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LIVE = HERE.parent / "polly-live"
LABEL = "com.polly.bot"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
LOG = LIVE / "data" / "polly.log"  # Polly's own log (kept to 5 files of 5 MB)
CRASH_LOG = LIVE / "data" / "crashes.log"  # anything printed outside the log, e.g. a crash at startup
PYTHON = LIVE / ".venv" / "bin" / "python"
DOMAIN = f"gui/{os.getuid()}" if hasattr(os, "getuid") else ""


def run(*cmd, check=True, quiet=False, **kw) -> subprocess.CompletedProcess:
    if not quiet:
        print("  $", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=check, text=True, **kw)


def repo_url() -> str:
    return run("git", "-C", HERE, "remote", "get-url", "origin", capture_output=True, quiet=True).stdout.strip()


def token_is_set() -> bool:
    env = LIVE / ".env"
    if not env.exists():
        return False
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("DISCORD_BOT_TOKEN=") and line.split("=", 1)[1].strip():
            return True
    return False


def setup() -> None:
    if not LIVE.exists():
        print(f"Making the live copy in {LIVE} (from main on GitHub)…")
        run("git", "clone", "--branch", "main", repo_url(), LIVE)
    else:
        print(f"The live copy already exists: {LIVE}")
    if not PYTHON.exists():
        print("Making its Python environment…")
        run(sys.executable, "-m", "venv", LIVE / ".venv")
    print("Installing its packages…")
    run(PYTHON, "-m", "pip", "install", "--quiet", "-r", LIVE / "requirements.txt")
    env = LIVE / ".env"
    if not env.exists():
        env.write_text(
            "# The REAL Polly bot's token (Developer Portal → the Polly app → Bot → Reset Token).\n"
            "# Not your test bot's token. This file is never committed.\n"
            "DISCORD_BOT_TOKEN=\n",
            encoding="utf-8",
        )
    print("\nDone.")
    if not token_is_set():
        print(f"Next: put the real Polly bot's token in {env}\n"
              f"  (open it with: open -e {env})\n"
              "Then run: python tools/live.py start")


def write_plist() -> bool:
    """Write the launch agent's settings. Returns True if they changed."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": LABEL,
        # Polly runs directly (not under caffeinate) so "stop" reaches it and it can leave voice first;
        # POLLY_KEEP_AWAKE makes it keep the Mac awake itself (on power, lid open) while it runs
        "ProgramArguments": [str(PYTHON), "-u", "-m", "polly"],
        "WorkingDirectory": str(LIVE),
        "RunAtLoad": True,  # start at login
        "KeepAlive": True,  # restart if it stops for any reason
        "ThrottleInterval": 30,  # but wait 30 s between restarts
        "EnvironmentVariables": {"POLLY_LOG_FILE": LOG.name, "POLLY_KEEP_AWAKE": "on"},
        "ExitTimeOut": 20,  # seconds Polly gets to leave voice when stopped, before macOS forces it
        "StandardOutPath": str(CRASH_LOG),
        "StandardErrorPath": str(CRASH_LOG),
        "ProcessType": "Interactive",  # don't let macOS slow it down in the background
    }
    new = plistlib.dumps(plist)
    if PLIST.exists() and PLIST.read_bytes() == new:
        return False
    PLIST.write_bytes(new)
    return True


def is_loaded() -> bool:
    return run("launchctl", "print", f"{DOMAIN}/{LABEL}", check=False, quiet=True,
               capture_output=True).returncode == 0


def wait_until_unloaded(limit: float = 40) -> None:
    """bootout returns before macOS has finished stopping Polly (it gets up to 20 s to
    leave voice). Starting it again too early fails with "error 5", so wait."""
    end = time.monotonic() + limit
    while is_loaded() and time.monotonic() < end:
        time.sleep(0.5)


def bootstrap(tries: int = 5) -> None:
    for attempt in range(1, tries + 1):
        result = run("launchctl", "bootstrap", DOMAIN, PLIST, check=False, quiet=attempt > 1)
        if result.returncode == 0 or is_loaded():
            return
        if attempt < tries:
            print(f"macOS isn't ready to start Polly yet; trying again in 3 s ({attempt}/{tries})…")
            time.sleep(3)
    sys.exit("Couldn't start Polly. Try: python tools/live.py start")


def start() -> None:
    if not PYTHON.exists():
        sys.exit("There's no live copy yet. Run: python tools/live.py setup")
    if not token_is_set():
        sys.exit(f"The live copy has no bot token yet. Put the REAL Polly bot's token in {LIVE / '.env'}")
    write_plist()
    if is_loaded():
        run("launchctl", "bootout", f"{DOMAIN}/{LABEL}", check=False)
        wait_until_unloaded()
    bootstrap()
    print("\nPolly is starting, and will start by itself whenever you log in. Check with: python tools/live.py status")


def stop() -> None:
    if is_loaded():
        run("launchctl", "bootout", f"{DOMAIN}/{LABEL}")
    PLIST.unlink(missing_ok=True)
    print("Polly is stopped and won't start at login. Start it again with: python tools/live.py start")


def restart() -> None:
    if not is_loaded():
        sys.exit("Polly isn't set up to run. Use: python tools/live.py start")
    run("launchctl", "kickstart", "-k", f"{DOMAIN}/{LABEL}")
    print("Restarted.")


def update() -> None:
    print("Getting the latest main…")
    run("git", "-C", LIVE, "checkout", "main")
    run("git", "-C", LIVE, "pull", "--ff-only")
    run(PYTHON, "-m", "pip", "install", "--quiet", "-r", LIVE / "requirements.txt")
    if is_loaded():
        if write_plist():
            start()  # the launch agent's settings changed, so reload them
        else:
            restart()
    else:
        print("Updated. It isn't running; start it with: python tools/live.py start")


def tail(lines: int) -> None:
    if LOG.exists():
        text = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
        print("\n".join(text[-lines:]))
    else:
        print("(no log yet)")


def status() -> None:
    if not is_loaded():
        print("❌ Polly is not set up to run (python tools/live.py start).")
    else:
        info = run("launchctl", "print", f"{DOMAIN}/{LABEL}", capture_output=True, quiet=True).stdout
        state = next((l.split("=", 1)[1].strip() for l in info.splitlines() if l.strip().startswith("state =")), "?")
        pid = next((l.split("=", 1)[1].strip() for l in info.splitlines() if l.strip().startswith("pid =")), None)
        print(("✅ Polly is running" + (f" (process {pid})" if pid else "")) if state == "running"
              else f"⚠️ Polly is set up but not running right now (state: {state}). It retries every 30 s; see the log.")
    commit = run("git", "-C", LIVE, "log", "-1", "--format=%h %s (%cr)", capture_output=True, quiet=True,
                 check=False).stdout.strip()
    if commit:
        print(f"Live code: {commit}")
    print("\nLast lines of its log:")
    tail(15)
    if CRASH_LOG.exists() and CRASH_LOG.stat().st_size:
        print(f"\n⚠️ Something was printed outside the log (often a crash): see {CRASH_LOG}")


def main() -> None:
    if sys.platform != "darwin":
        sys.exit("This runs Polly on a Mac. On other computers, run it with: python -m polly")
    parser = argparse.ArgumentParser(description="Run the real Polly all the time on this Mac.")
    parser.add_argument("command", choices=["setup", "start", "stop", "restart", "update", "status", "log"])
    args = parser.parse_args()
    {"setup": setup, "start": start, "stop": stop, "restart": restart, "update": update, "status": status,
     "log": lambda: tail(80)}[args.command]()


if __name__ == "__main__":
    main()
