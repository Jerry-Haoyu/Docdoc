"""Daily backups: a consistent copy of the database per day, in backups/ next to it (or $EMR_BACKUPS, e.g. a USB drive).
Made when the server starts and checked every hour after, so a Mac that stays on still gets one a day. The newest KEEP stay.
$EMR_CLOUD (e.g. a Google Drive / 百度网盘 sync folder): also keep there ONE copy, clinic.db, replaced by each day's backup.
Never point EMR_DB itself at a sync folder: syncing a database while it is written corrupts it."""
import os, shutil, sqlite3, threading, time
from datetime import date
from pathlib import Path

from .db import DB_PATH

KEEP = 60  # days


def backup_once(folder, cloud=None):
    folder.mkdir(parents=True, exist_ok=True)
    stem = Path(DB_PATH).stem
    dest = folder / f"{stem}-{date.today()}.db"
    if not dest.exists():
        tmp = dest.with_suffix(".tmp")  # renamed only once complete, so a half-written copy never looks like a backup
        src, out = sqlite3.connect(DB_PATH), sqlite3.connect(tmp)  # own connections: this runs in its own thread
        try:
            src.backup(out)  # SQLite's online backup: a consistent copy even while the server writes
        finally:
            src.close(), out.close()
        tmp.rename(dest)
        for old in sorted(folder.glob(f"{stem}-*.db"))[:-KEEP]:
            old.unlink()
    if cloud:  # copy today's backup there once (a fresh copy is newer than dest, so this skips until tomorrow)
        cloud.mkdir(parents=True, exist_ok=True)
        latest = cloud / f"{stem}.db"
        if not latest.exists() or latest.stat().st_mtime < dest.stat().st_mtime:
            tmp = cloud / f"{stem}.db.tmp"
            shutil.copyfile(dest, tmp)
            os.replace(tmp, latest)  # swap in whole, so the drive never uploads a half-copied file as clinic.db


def start(folder, cloud=None):  # runs for as long as the server does
    def loop():
        while True:
            try:
                backup_once(folder, cloud)
            except Exception as e:  # e.g. disk full: say so in emr.log and try again next hour
                print("backup failed:", e, flush=True)
            time.sleep(3600)
    threading.Thread(target=loop, daemon=True).start()
