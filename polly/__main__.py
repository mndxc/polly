"""Start Polly: python -m polly"""

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from . import activity
from .bot import Polly
from .library import Library
from .voice import load_opus

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    load_dotenv(ROOT / ".env")
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        sys.exit("DISCORD_BOT_TOKEN is missing. Copy .env.example to .env and put your test bot's token in it.")
    data_dir = Path(os.getenv("POLLY_DATA_DIR") or ROOT / "data")
    sync = os.getenv("POLLY_SYNC_COMMANDS", "on").lower() not in ("off", "0", "false", "no")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # The voice add-on mentions every timing report Discord sends (once a second): harmless, hide it
    logging.getLogger("discord.ext.voice_recv.reader").setLevel(logging.WARNING)
    activity.log_to_file(data_dir)
    load_opus()
    library = Library(data_dir)
    try:
        Polly(library, sync_commands=sync).run(token, log_handler=None)
    finally:
        library.close()


if __name__ == "__main__":
    main()
