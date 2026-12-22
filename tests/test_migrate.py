"""Check that a database from before a schema change still opens and gets the new columns:  python3 -m tests.test_migrate"""
import os, sqlite3, tempfile
from pathlib import Path

path = Path(tempfile.mkdtemp()) / "old.db"
old = sqlite3.connect(path)  # the tables as the first release made them, with data
old.executescript("""
CREATE TABLE patient(id INTEGER PRIMARY KEY, name TEXT NOT NULL, sex TEXT, dob TEXT, phone TEXT, address TEXT);
CREATE TABLE combo(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE drug(id INTEGER PRIMARY KEY, name TEXT NOT NULL, maker TEXT, unit TEXT NOT NULL,
    route INTEGER NOT NULL DEFAULT 0, price REAL NOT NULL DEFAULT 0, cost REAL, note TEXT, deleted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE rx(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL, drug_id INTEGER NOT NULL,
    qty REAL NOT NULL, price REAL NOT NULL, fluid INTEGER, fluid_ml INTEGER);
INSERT INTO drug(name, unit) VALUES('头孢', 'g');
INSERT INTO patient(name) VALUES('王芳'); INSERT INTO combo(name) VALUES('炎1');
INSERT INTO rx(visit_id, drug_id, qty, price) VALUES(1, 1, 2, 10);""")
old.close()
os.environ["EMR_DB"] = str(path)
from emr.db import db

assert db.execute("SELECT name, deleted, no_disease, no_allergy, history FROM patient").fetchall() == [("王芳", 0, 0, 0, None)]  # 未填写
assert db.execute("SELECT name, group_id, price, fee FROM combo").fetchall() == [("炎1", None, None, 0)]  # 药价合计, no fee: as before
assert db.execute("SELECT qty, price, covered, unit, spec FROM rx").fetchall() == [(2, 10, 0, "g", None)]  # keeps reading "2g"
assert db.execute("SELECT presets, spec, spec_unit FROM drug").fetchall() == [(None, None, None)]
assert db.execute("SELECT temp, pulse, spo2, bp_sys, bp_dia FROM visit").fetchall() == []  # the columns exist
assert db.execute("SELECT name FROM choice WHERE kind = 'combo_group' ORDER BY id").fetchall() == [("炎🔥",), ("牙🦷",)]
db.close()
import importlib, emr.db  # opening it again: nothing added twice
importlib.reload(emr.db)
assert emr.db.db.execute("SELECT COUNT(*) FROM choice WHERE kind = 'combo_group'").fetchone() == (2,)
print("ok")
