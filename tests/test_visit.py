"""Check creating / editing a 病史:  python3 -m tests.test_visit   (uses an in-memory database)"""
import os

os.environ["EMR_DB"] = ":memory:"
from emr.db import db
from datetime import date

from emr.pages.patient import add_patient, pay, save_visit
from emr.ui import age

with db:
    db.execute("INSERT INTO patient(id, name) VALUES(1, '王芳')")
    db.execute("INSERT INTO drug(id, name, unit, route, price) VALUES(1, '头孢', 'g', 1, 10), (2, '布洛芬', '粒', 0, 1)")
    db.execute("INSERT INTO choice(id, kind, name) VALUES(1, 'surgery', '清创缝合')")
lines = lambda: db.execute("SELECT drug_id, qty, price, fluid, fluid_ml FROM rx ORDER BY drug_id").fetchall()

assert save_visit({"id": "1", "site": "呼吸系统", "cause": "感染性", "note": "咳嗽", "t1": "on", "q1": "2", "f1": "0", "m1": "250", "o1": "on", "p1": "80", "q2": "5"}) == "/p?id=1&v=1"
assert lines() == [(1, 2, 10, 0, 250)]  # 布洛芬 has a quantity but no tick: not prescribed
db.execute("UPDATE drug SET price = 99 WHERE id = 1")  # price changes after prescribing
save_visit({"id": "1", "v": "1", "site": "皮肤", "note": "改", "t1": "on", "q1": "3", "f1": "1", "m1": "500", "t2": "on", "q2": "12", "p1": "80"})  # edit: o1 unticked = surgery removed
assert db.execute("SELECT site, cause, note FROM visit").fetchone() == ("皮肤", "", "改")
assert lines() == [(1, 3, 10, 1, 500), (2, 12, 1, None, None)]  # 头孢 keeps the price it was prescribed at
assert db.execute("SELECT COUNT(*) FROM op").fetchone() == (0,)
save_visit({"id": "1", "v": "1", "t1": "on", "q1": "3", "t2": "on", "q2": "12"})  # IV fluid left on 默认
assert lines() == [(1, 3, 10, None, None), (2, 12, 1, None, None)]
pay({"v": "1", "method": "0"})
save_visit({"id": "1", "v": "1", "site": "皮肤", "note": "结账后"})  # paid: text changes, 处方 stays
assert db.execute("SELECT note FROM visit").fetchone() == ("结账后",) and len(lines()) == 2
for bad in ({"id": "2", "v": "1"}, {"id": "1", "t2": "on", "q2": "-1"}, {"id": "1", "t2": "on"}, {"id": "1", "t1": "on", "q1": "1", "f1": "9", "m1": "250"}):
    try:
        save_visit(bad)  # another patient's visit / negative quantity / ticked without quantity / unknown IV fluid
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
assert db.execute("SELECT COUNT(*) FROM visit").fetchone() == (1,)  # failed saves left nothing behind
# new patient: an age instead of a birthday is kept as the birth year
add_patient({"name": "张三", "age": "40"})
assert db.execute("SELECT dob FROM patient WHERE name = '张三'").fetchone() == (str(date.today().year - 40),)
assert age(str(date.today().year - 40)) == 40 and age("") == ""
add_patient({"name": "李四", "age": "40", "dob": "2000-02-29"})  # both: the birthday wins
assert db.execute("SELECT dob FROM patient WHERE name = '李四'").fetchone() == ("2000-02-29",)
for bad in ({"name": "x", "age": "-1"}, {"name": "x", "age": "200"}, {"name": "x", "dob": "1990-13-01"}):
    try:
        add_patient(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("ok")
