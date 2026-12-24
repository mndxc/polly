"""Start Polly: python -m polly"""

import logging
import os
import subprocess
import sys
from logging.handlers import RotatingFileHandler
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
        sys.exit("DISCORD_BOT_TOKEN is missing. To try this copy as the real Polly, run: python tools/live.py try")
    data_dir = Path(os.getenv("POLLY_DATA_DIR") or ROOT / "data")
    sync = os.getenv("POLLY_SYNC_COMMANDS", "on").lower() not in ("off", "0", "false", "no")
    log_format = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    if os.getenv("POLLY_LOG_FILE"):  # the always-on Polly: a log file that can't grow forever (5 × 5 MB)
        data_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(data_dir / os.environ["POLLY_LOG_FILE"], maxBytes=5_000_000, backupCount=4,
                                      encoding="utf-8")
        logging.basicConfig(level=logging.INFO, format=log_format, handlers=[handler])
    else:
        logging.basicConfig(level=logging.INFO, format=log_format)
    # The voice add-on mentions every timing report Discord sends (once a second): harmless, hide it
    logging.getLogger("discord.ext.voice_recv.reader").setLevel(logging.WARNING)
    activity.log_to_file(data_dir)
    load_opus()
    if os.getenv("POLLY_KEEP_AWAKE") and sys.platform == "darwin":
        # the always-on Polly: keep the Mac awake (on power, lid open) until this program ends
        subprocess.Popen(["/usr/bin/caffeinate", "-is", "-w", str(os.getpid())])
    library = Library(data_dir)
    try:
        Polly(library, sync_commands=sync).run(token, log_handler=None)
    finally:
        library.close()


if __name__ == "__main__":
    main()
