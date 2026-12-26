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
INSERT INTO patient(name, address) VALUES('王芳', '济南市历城区港沟镇神武村12号'); INSERT INTO combo(name) VALUES('炎1');
INSERT INTO rx(visit_id, drug_id, qty, price) VALUES(1, 1, 2, 10);""")
old.close()
os.environ["EMR_DB"] = str(path)
from emr.db import db

assert db.execute("SELECT name, deleted, no_disease, no_allergy, history, origin FROM patient").fetchall() == [("王芳", 0, 0, 0, None, None)]  # 未填写
assert db.execute("SELECT area, origin_area FROM patient").fetchall() == [("济南市历城区港沟镇神武村", None)]  # read from the old addresses
from emr.db import area
for text, want in {"山东省济南市历城区港沟街道神武村12号": "山东省济南市历城区港沟街道神武村", "海淀区中关村大街5号": "海淀区", "朝阳区建国路88号": "朝阳区",
                   "河南省新乡市": "河南省新乡市", "江西省景德镇市珠山区": "江西省景德镇市珠山区", "江苏镇江": "江苏镇江", "河北省石家庄市": "河北省石家庄市",
                   "历城区幸福小区3号楼": "历城区", "易县 港沟镇政府": "易县港沟镇", "神武村民委员会": "神武村民委员会", "山东济南": "山东济南",
                   "建国路12号": None, "": None, None: None, "12号": None, '历城区"><b>村': "历城区b村"}.items():
    assert area(text) == want, (text, area(text))
assert db.execute("SELECT name, group_id, price, fee FROM combo").fetchall() == [("炎1", None, None, 0)]  # 药价合计, no fee: as before
assert db.execute("SELECT qty, price, covered, unit, dose FROM rx").fetchall() == [(2, 10, 0, "g", None)]  # keeps reading "2g"
assert db.execute("SELECT unit, dose, count FROM drug").fetchall() == [("g", None, None)]
assert db.execute("SELECT temp, pulse, spo2, bp_sys, bp_dia FROM visit").fetchall() == []  # the columns exist
assert db.execute("SELECT name FROM choice WHERE kind = 'combo_group' ORDER BY id").fetchall() == [("炎🔥",), ("牙🦷",)]
db.close()
import importlib, emr.db  # opening it again: nothing added twice
importlib.reload(emr.db)
assert emr.db.db.execute("SELECT COUNT(*) FROM choice WHERE kind = 'combo_group'").fetchone() == (2,)

# A database from the 规格 / 常用剂量 days (unit 支, 规格 0.75 g per 支, quantities counting 支, price per 支) gets 单位剂量 in g,
# 总量 in g and prices per g: every 病史 reads and costs what it did
emr.db.db.close()
spec = Path(tempfile.mkdtemp()) / "spec.db"
sqlite3.connect(spec).executescript("""
CREATE TABLE drug(id INTEGER PRIMARY KEY, name TEXT NOT NULL, maker TEXT, unit TEXT NOT NULL, route INTEGER NOT NULL DEFAULT 0,
    price REAL NOT NULL DEFAULT 0, cost REAL, note TEXT, deleted INTEGER NOT NULL DEFAULT 0, presets TEXT, spec REAL, spec_unit TEXT);
CREATE TABLE visit(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, created TEXT, paid TEXT);
CREATE TABLE rx(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL, drug_id INTEGER NOT NULL, qty REAL NOT NULL, price REAL NOT NULL,
    fluid INTEGER, fluid_ml INTEGER, unit TEXT, spec REAL, spec_unit TEXT);
CREATE TABLE combo_drug(combo_id INTEGER NOT NULL, drug_id INTEGER NOT NULL, qty REAL NOT NULL, PRIMARY KEY (combo_id, drug_id));
INSERT INTO drug VALUES(1, '头孢', NULL, '支', 1, 6, 3, NULL, 0, '3 4', 0.75, 'g'), (2, '布洛芬', NULL, '粒', 0, 1, NULL, NULL, 0, '2 4', NULL, NULL);
INSERT INTO visit VALUES(1, 1, '2026-12-01', '2026-12-01 10:00'), (2, 1, '2026-12-02', NULL);
INSERT INTO rx VALUES(1, 1, 1, 4, 8, NULL, NULL, '支', 0.5, 'g'),    -- paid, at the 规格 and price of the time: 4支 × 0.5g, ¥8/支
                     (2, 2, 1, 3, 0, NULL, NULL, '支', NULL, NULL),  -- unpaid: follows the drug: 3支 × 0.75g, ¥6/支
                     (3, 2, 2, 2, 0, NULL, NULL, '粒', NULL, NULL);
INSERT INTO combo_drug VALUES(1, 1, 2), (1, 2, 6);""")
os.environ["EMR_DB"] = str(spec)
importlib.reload(emr.db)
assert emr.db.db.execute("SELECT drug_id, line FROM combo_drug ORDER BY rowid").fetchall() == [(1, 1), (2, 2)] and emr.db.db.execute("PRAGMA foreign_keys").fetchone() == (1,)  # its key: a drug more than once
from emr.db import RX_LINE
d = emr.db.db
assert d.execute("SELECT unit, dose, count, price, cost FROM drug ORDER BY id").fetchall() == [("g", 0.75, 3, 18, 9), ("粒", None, 2, 2, None)]  # priced for 0.75g × 3 / 2粒
lines = d.execute(f"SELECT rx.qty, {RX_LINE} FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id ORDER BY rx.id").fetchall()
assert lines == [(2, 16, "g", 0.5), (2.25, 8, "g", 0.75), (2, 1, "粒", None)]  # 0.5g × 4 = 2g, 0.75g × 3 = 2.25g, 2粒
assert [q * p for q, p, *_ in lines] == [32, 18, 2]  # what they cost before: 4 × ¥8, 3 × ¥6, 2 × ¥1
assert d.execute("SELECT qty, bottle FROM combo_drug ORDER BY drug_id").fetchall() == [(1.5, None), (6, None)]  # 2支 -> 1.5g
PRICES = d.execute("SELECT price, cost FROM drug ORDER BY id").fetchall()
# 其他病史 as one text (before patient_history) goes to its types, once; the old text is kept
d.executescript("""DROP TABLE patient_history; DELETE FROM patient;
INSERT INTO patient(id, name, history) VALUES(1, 'a', '家族史：父亲高血压
母亲糖尿病
手术或者外伤史：2019 阑尾'), (2, 'b', '哮喘
家族史:无'), (3, 'c', '家族史：
手术或者外伤史：'), (4, 'd', NULL);""")
d.close()
for _ in range(2):  # opened twice: no second conversion
    importlib.reload(emr.db)
    assert emr.db.db.execute("SELECT * FROM patient_history ORDER BY patient_id, kind").fetchall() == \
        [(1, "家族史", "父亲高血压\n母亲糖尿病"), (1, "手术史", "2019 阑尾"), (2, "家族史", "无"), (2, "过往病史", "哮喘")]
    assert emr.db.db.execute("SELECT history FROM patient WHERE id = 2").fetchone() == ("哮喘\n家族史:无",)
    assert emr.db.db.execute("SELECT price, cost FROM drug ORDER BY id").fetchall() == PRICES  # nor of the prices
    emr.db.db.close()
# the one measurement a 病史 had: a line at the time of the 病史, once
d = sqlite3.connect(os.environ["EMR_DB"])
d.execute("DROP TABLE vital"); d.execute("INSERT INTO visit(id, patient_id, created, temp, bp_sys, bp_dia) VALUES(9, 1, '2025-03-05 14:30:21', 37, 120, 80), (10, 1, '2025-03-06 08:00:00', NULL, NULL, NULL)"); d.commit(); d.close()
for _ in range(2):
    importlib.reload(emr.db)
    assert emr.db.db.execute("SELECT visit_id, at, temp, pulse, bp_sys, bp_dia FROM vital").fetchall() == [(9, "2025-03-05 14:30", 37, None, 120, 80)]
    emr.db.db.close()
print("ok")
