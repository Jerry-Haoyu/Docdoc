"""Check the daily backup:  python3 -m tests.test_backup   (uses a temporary folder)"""
import os, sqlite3, tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["EMR_DB"] = str(tmp / "clinic.db")
from emr import backup
from emr.db import db

with db:
    db.execute("INSERT INTO patient(name) VALUES('王芳')")
backup.backup_once(tmp / "backups")
backup.backup_once(tmp / "backups")  # same day: no second copy
copies = list((tmp / "backups").iterdir())
assert [p.name[:7] for p in copies] == ["clinic-"] and copies[0].suffix == ".db", copies
assert sqlite3.connect(copies[0]).execute("SELECT name FROM patient").fetchall() == [("王芳",)]  # a real, readable copy
for day in range(1, 70):  # old copies beyond KEEP are removed, newest kept
    (tmp / "backups" / f"clinic-2000-01-{day:02d}.db").touch()
(tmp / "backups" / copies[0].name).unlink()
backup.backup_once(tmp / "backups")
left = sorted(p.name for p in (tmp / "backups").glob("clinic-*.db"))
assert len(left) == backup.KEEP and left[-1] == copies[0].name, left[-3:]
backup.backup_once(tmp / "backups", tmp / "cloud")  # the cloud folder: one clinic.db, nothing else
backup.backup_once(tmp / "backups", tmp / "cloud")
assert [p.name for p in (tmp / "cloud").iterdir()] == ["clinic.db"]
assert sqlite3.connect(tmp / "cloud" / "clinic.db").execute("SELECT name FROM patient").fetchall() == [("王芳",)]
print("ok")
