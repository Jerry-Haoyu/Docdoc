"""Daily backups: a consistent copy of the database per day, in backups/ next to it (or $EMR_BACKUPS, e.g. a USB drive).
Made when the server starts and checked every hour after, so a Mac that stays on still gets one a day. The newest KEEP stay."""
import sqlite3, threading, time
from datetime import date
from pathlib import Path

from .db import DB_PATH

KEEP = 60  # days


def backup_once(folder):
    folder.mkdir(parents=True, exist_ok=True)
    stem = Path(DB_PATH).stem
    dest = folder / f"{stem}-{date.today()}.db"
    if dest.exists():
        return
    tmp = dest.with_suffix(".tmp")  # renamed only once complete, so a half-written copy never looks like a backup
    src, out = sqlite3.connect(DB_PATH), sqlite3.connect(tmp)  # own connections: this runs in its own thread
    try:
        src.backup(out)  # SQLite's online backup: a consistent copy even while the server writes
    finally:
        src.close(), out.close()
    tmp.rename(dest)
    for old in sorted(folder.glob(f"{stem}-*.db"))[:-KEEP]:
        old.unlink()


def start(folder):  # runs for as long as the server does
    def loop():
        while True:
            try:
                backup_once(folder)
            except Exception as e:  # e.g. disk full: say so in emr.log and try again next hour
                print("backup failed:", e, flush=True)
            time.sleep(3600)
    threading.Thread(target=loop, daemon=True).start()
