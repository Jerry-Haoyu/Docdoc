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
    db.execute("INSERT INTO choice(id, kind, name) VALUES(10, 'surgery', '清创缝合')")
lines = lambda: db.execute("SELECT drug_id, qty, price, fluid, fluid_ml FROM rx ORDER BY drug_id").fetchall()

assert save_visit({"id": "1", "site": "呼吸系统", "cause": "感染性", "note": "咳嗽", "t1": "on", "q1": "2", "f1": "0", "m1": "250", "o10": "on", "p10": "80", "q2": "5"}) == "/p?id=1&v=1"
assert lines() == [(1, 2, 10, 0, 250)]  # 布洛芬 has a quantity but no tick: not prescribed
db.execute("UPDATE drug SET price = 99 WHERE id = 1")  # price changes after prescribing
save_visit({"id": "1", "v": "1", "site": "皮肤", "note": "改", "t1": "on", "q1": "3", "f1": "1", "m1": "500", "t2": "on", "q2": "12", "p10": "80"})  # edit: o1 unticked = surgery removed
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
# vital signs: empty = 未测量; out of range or half a blood pressure refused
from emr.pages.patient import patient_page, vitals_text
vid = int(save_visit({"id": "1", "temp": "38.5", "pulse": "96", "bp_sys": "130", "bp_dia": "85"}).split("v=")[1])
assert db.execute("SELECT temp, pulse, spo2, bp_sys, bp_dia FROM visit WHERE id=?", (vid,)).fetchone() == (38.5, 96, None, 130, 85)
assert vitals_text(vid) == "体温 <b>38.5°C</b> · 脉搏 <b>96次/分</b> · 血氧饱和度 <small>未测量</small> · 血压 <b>130/85mmHg</b>"
save_visit({"id": "1", "v": str(vid), "spo2": "97"})  # edit: the others now 未测量
assert db.execute("SELECT temp, pulse, spo2, bp_sys, bp_dia FROM visit WHERE id=?", (vid,)).fetchone() == (None, None, 97, None, None)
assert 'name=spo2 type=number step=1 min=50 max=100 placeholder="未测量" value="97"' in patient_page({"id": "1", "v": str(vid), "edit": "1"})
for bad in ({"id": "1", "temp": "385"}, {"id": "1", "spo2": "101"}, {"id": "1", "bp_sys": "120"}):
    try:
        save_visit(bad)  # typo / over 100% / 收缩压 without 舒张压
        raise AssertionError(bad)
    except ValueError:
        pass
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (vid,))  # out of the way of the checks below
# 联合用药 on the bill: 药价合计 + 操作费 adds the fee; a 自定价 replaces its drugs' prices
from emr.pages.patient import delete_patient, patient_page, visit_card
with db:
    db.execute("INSERT INTO combo(id, name, fee) VALUES(1, '炎1', 15), (2, '牙1', 0)")
    db.execute("UPDATE combo SET price = 200 WHERE id = 2")
    db.execute("INSERT INTO combo_drug VALUES(1, 1, 2), (2, 2, 6)")
v2 = int(save_visit({"id": "1", "c1": "on", "t1": "on", "q1": "2", "c2": "on", "t2": "on", "q2": "6"}).split("v=")[1])
card = lambda: visit_card(*db.execute("SELECT id, created, site, cause, note, iv_sent, iv_done, paid, pay_method FROM visit WHERE id=?", (v2,)).fetchone())
assert "结账 ¥413.00" in card() and "含于联合用药" in card()  # 头孢 2 × ¥99 + 操作费 15 + 牙1 ¥200 (布洛芬 included)
assert 'name=c2 onchange="combo(this)" data-fill="[[2, 6.0]]" checked' in patient_page({"id": "1", "v": str(v2), "edit": "1"})  # still ticked
db.execute("UPDATE combo SET price = 300 WHERE id = 2")
save_visit({"id": "1", "v": str(v2), "c2": "on", "t2": "on", "q2": "6"})  # edit: 炎1 dropped; 牙1 keeps the price it was prescribed at
assert "结账 ¥200.00" in card()
db.execute("DELETE FROM combo WHERE id = 2")  # deleting the combo leaves the bill as it was
assert "结账 ¥200.00" in card()
html = patient_page({"id": "1", "v": str(v2), "edit": "1"})
assert 'name=c2 onchange="combo(this)" data-fill="[]" checked' in html and "已删除" in html  # still in the dialog, ticked
save_visit({"id": "1", "v": str(v2), "note": "改错字", "c2": "on", "t2": "on", "q2": "6"})  # re-saved as that dialog sends it
assert "结账 ¥200.00" in card() and "含于联合用药" in card()  # ... and the bill stays
save_visit({"id": "1", "v": str(v2), "t2": "on", "q2": "6"})  # unticked: gone; 布洛芬 now charged by itself (6 × ¥1)
assert "结账 ¥6.00" in card() and "含于联合用药" not in card()
with db:  # a combo switched to 自定价 after it was prescribed: re-saving keeps the way it was prescribed (fee, drugs charged)
    db.execute("INSERT INTO combo(id, name, fee) VALUES(3, '炎2', 10)")
    db.execute("INSERT INTO combo_drug VALUES(3, 2, 6)")
save_visit({"id": "1", "v": str(v2), "c3": "on", "t2": "on", "q2": "6"})
assert "结账 ¥16.00" in card()
db.execute("UPDATE combo SET price = 50 WHERE id = 3")
save_visit({"id": "1", "v": str(v2), "c3": "on", "t2": "on", "q2": "6"})
assert "结账 ¥16.00" in card() and "含于联合用药" not in card()
# 修改信息: basic info changed in place; an age-only birthday shows as the age again
from emr.pages.patient import delete_visit, edit_diseases
add_patient({"id": "1", "name": "王芳", "sex": "女", "age": "30", "phone": "138", "address": "新地址"})
assert db.execute("SELECT name, sex, dob, phone, address FROM patient WHERE id = 1").fetchone() == ("王芳", "女", str(date.today().year - 30), "138", "新地址")
assert 'value="30"' in patient_page({"id": "1", "info": "1"}) and 'value="新地址"' in patient_page({"id": "1", "info": "1"})
# 药物过敏 sits beside 基础疾病, each with its own list
with db:
    db.execute("INSERT INTO choice(id, kind, name) VALUES(20, 'allergy', '青霉素'), (21, 'disease', '高血压')")
edit_diseases({"id": "1", "c": "20"})
edit_diseases({"id": "1", "c": "10"})  # a surgery is not a 基础疾病 or allergy: ignored
html = patient_page({"id": "1"})
assert html.index("基础疾病：") < html.index("药物过敏：") < html.index("青霉素") and "<li>青霉素" in html and "<li>清创缝合" not in html
assert '<option value="21">高血压' in html.split("药物过敏：")[0]  # 高血压 offered under 基础疾病 only
# 未填写 (never asked) / 无 (asked: none); adding an entry ends 无
html = patient_page({"id": "1"}).split("基础疾病：")[1]
assert "未填写" in html.split("药物过敏：")[0] and "未填写" not in html.split("药物过敏：")[1]  # 基础疾病 empty; allergy has 青霉素
edit_diseases({"id": "1", "kind": "disease", "none": "1"})
assert "<li class=none>无" in patient_page({"id": "1"}).split("药物过敏：")[0]
edit_diseases({"id": "1", "c": "21"})  # 高血压 added: no longer 无
assert db.execute("SELECT no_disease FROM patient WHERE id = 1").fetchone() == (0,)
for bad in ({"id": "1", "kind": "surgery", "none": "1"}, {"id": "1", "kind": "disease", "none": "2"}):
    try:
        edit_diseases(bad)
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
# ✕ on a timeline box: that 病史 is hidden, the page opens on the latest one left
assert delete_visit({"v": str(v2)}) == "/p?id=1"
html = patient_page({"id": "1"})
assert f"v={v2}" not in html and "v=1" in html
assert db.execute("SELECT COUNT(*) FROM visit WHERE id = ?", (v2,)).fetchone() == (1,)  # kept in the database
for bad in ({"id": "1", "v": str(v2)}, ):
    try:
        patient_page(bad)  # a deleted 病史 can't be opened by its address either
        raise AssertionError(bad)
    except KeyError:
        pass
# the phone's upload target: cleared by a patient with no 病史 yet, so it can't be the last patient's record
from emr.pages import photo
patient_page({"id": "1"})
assert photo.open_visit is not None
db.execute("INSERT INTO patient(id, name) VALUES(9, ?)", ("O'Brien",))
html = patient_page({"id": "9"})
assert photo.open_visit is None
# a name with a quote reaches 删除病人's confirm() as data, so the confirm still appears (and no script can be slipped in)
assert 'data-name="O&#x27;Brien"' in html and "确定删除病人 ' + this.dataset.name + '？" in html and "确定删除病人 O" not in html
# deleting a patient hides them, records kept
delete_patient({"id": "1"})
try:
    patient_page({"id": "1"})
    raise AssertionError("deleted patient shown")
except KeyError:
    pass
assert db.execute("SELECT COUNT(*) FROM visit WHERE patient_id = 1").fetchone() == (3,)  # deleted ones included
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
