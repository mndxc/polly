"""Finding the opus audio library that discord.py needs for voice."""

import ctypes.util
import sys

import discord


def load_opus() -> None:
    """discord.py includes opus on Windows. On macOS and Linux it has to be installed."""
    if discord.opus.is_loaded():
        return
    candidates = [
        ctypes.util.find_library("opus"),
        "/opt/homebrew/lib/libopus.dylib",  # macOS on Apple silicon (brew install opus)
        "/usr/local/lib/libopus.dylib",  # macOS on Intel
        "libopus.so.0",  # Linux (apt install libopus0)
    ]
    for name in candidates:
        if not name:
            continue
        try:
            discord.opus.load_opus(name)
            return
        except OSError:
            continue
    sys.exit("Couldn't find the opus audio library. macOS: brew install opus. Linux: apt install libopus0.")
