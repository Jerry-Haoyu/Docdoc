"""Check the nurse's tap (IV set up) and 撤回:  python3 -m tests.test_nurse   (uses an in-memory database)"""
import os, re

os.environ["EMR_DB"] = ":memory:"
from emr.db import db
from emr.pages import nurse

nurse.notify = lambda vid, title: sent.append(title)  # no real Mac notifications in a test
sent = []
with db:
    db.execute("INSERT INTO patient(id, name) VALUES(1, '王芳')")
    db.execute("INSERT INTO visit(id, patient_id, iv_sent) VALUES(1, 1, datetime('now')), (2, 1, datetime('now'))")
    db.execute("UPDATE visit SET iv_done = datetime('now'), paid = datetime('now') WHERE id = 2")
queue = lambda: [v for v, *_ in nurse.iv_queue()]
assert queue() == [1]
nurse.iv_done({"v": "1"})
assert queue() == [] and sent == ["输液已开始"]
nurse.iv_undo({"v": "1"})  # 撤回: back in the queue, doctor told
assert queue() == [1] and sent[-1] == "护士撤回：重新等待注射"
nurse.iv_undo({"v": "2"})  # paid already: stays done, no message
assert len(sent) == 2 and db.execute("SELECT iv_done IS NOT NULL FROM visit WHERE id = 2").fetchone() == (1,)
assert "王芳" in nurse.history_page({})
# 先皮试: red, then orange, then done; only the red card's own button turns it
from emr.pages.patient import patient_page, save_visit, send_iv, visit_card
from emr.pages.portal import station
with db:
    db.execute("INSERT INTO drug(id, name, maker, unit, route) VALUES(1, '头孢', '<厂>', 'g', 1), (2, '地塞米松', NULL, 'mg', 1), (3, '布洛芬', NULL, '粒', 0)")
v = int(save_visit({"id": "1", "t1": "on", "n1": "2", "t2": "on", "n2": "5", "t3": "on", "n3": "6"}).split("v=")[1])
card = lambda: re.split(f"value={v}(?: [^>]*)?>", nurse.nurse_page({}))
skin = lambda: db.execute("SELECT skin, iv_done IS NOT NULL FROM visit WHERE id=?", (v,)).fetchone()
nurse.skin_done({"v": str(v)}); assert skin() == (None, 0)  # not sent yet: nothing to tap
assert "先皮试" in visit_card(v)
send_iv({"v": str(v), "skin": "1"})
assert card()[0].endswith('<button class="card wait skin" formaction=/iv/skin name=v ') and "<p>皮试｜头孢（&lt;厂&gt;）、地塞米松</p>" in card()[1]
assert "等待皮试" in visit_card(v) and "等待皮试" in station({})
nurse.iv_done({"v": str(v)}); assert skin() == (1, 0)  # no IV before the 皮试
n = len(sent)
nurse.skin_done({"v": str(v)}); nurse.skin_done({"v": str(v)})  # tapped twice: still only the 皮试
assert skin() == (2, 0) and sent[n:] == ["皮试通过，等待注射"]
assert card()[0].endswith('<button class="card wait" name=v ') and "头孢（&lt;厂&gt;） 2g" in card()[1] and "皮试通过" in visit_card(v)
nurse.iv_done({"v": str(v)}); assert skin() == (2, 1)
nurse.iv_undo({"v": str(v)}); assert skin() == (2, 0) and "皮试｜" not in nurse.nurse_page({})  # 撤回: orange, no second 皮试
# the 处方 changed while the nurse has it: a drug the 皮试 did not cover is tested first; no IV drug left, no card
db.execute("INSERT INTO drug(id, name, unit, route) VALUES(4, '新加', 'g', 1)")
two = {"id": "1", "v": str(v), "t1": "on", "n1": "2", "t2": "on", "n2": "5"}
save_visit({**two, "n1": "3"}); assert skin() == (2, 0)  # another amount, or one drug fewer: still passed
save_visit({**two, "t4": "on", "n4": "1"}); assert skin() == (1, 0) and "<p>皮试｜头孢（&lt;厂&gt;）、地塞米松、新加</p>" in nurse.nurse_page({})
save_visit({"id": "1", "v": str(v), "t3": "on", "n3": "6"}); assert skin() == (None, 0) and v not in queue()
save_visit(two); assert v not in queue() and "先皮试" in visit_card(v)  # to be sent again
# age, sex, and 护士站提示 by what the name of a 基础疾病 contains, each once
with db:
    db.execute("UPDATE patient SET sex = '女', dob = '1980' WHERE id = 1")
    db.execute("INSERT INTO choice(id, kind, name) VALUES(50, 'disease', '2型糖尿病'), (51, 'disease', '糖尿病足'), (52, 'disease', '高血压'), (53, 'allergy', '前列腺炎')")
    db.executemany("INSERT INTO patient_disease(patient_id, choice_id) VALUES(1, ?)", [(50,), (51,), (52,), (53,)])
from datetime import date
nurse.iv_undo({"v": "1"}); send_iv({"v": str(v)}); page = nurse.nurse_page({})
assert f"女 {date.today().year - 1980}岁" in page and page.count(">糖</span>") == 1 + (v in queue()) and ">前</span>" not in page and ">敏</span>" in page
orange = '<span class=mark style="--c:#ea580c">糖</span>'
assert orange in nurse.history_page({})
# weight; 重症 of this 病史, red; an allergy by its 设置 circle and colour, 敏 without one; the same on the main page
from emr.pages.settings import save_settings, settings_page
save_settings({"kind": "allergy_mark", "name": "前列腺", "mark": "过", "color": "#123456"})
db.execute("UPDATE patient SET weight = 60.5 WHERE id = 1")
save_visit({**two, "intensive": "1"})
for html in (nurse.nurse_page({}), station({})):
    mine = next(c for c in re.split("<button class=\"card|<div class=\"card", html) if nurse.HEAVY in c)
    assert html.count(nurse.HEAVY) == 1 and "岁 60.5kg</small>" in mine and orange in mine and '--c:#123456">过</span>' in mine and "敏" not in mine
assert nurse.HEAVY in visit_card(v) and "name=intensive value=1 checked" in patient_page({"id": "1", "v": str(v), "edit": "1"})
i, = db.execute("SELECT id FROM choice WHERE kind = 'allergy_mark'").fetchone()
save_settings({"kind": "allergy_mark", "id": str(i), "color": "#abcdef"}); assert "--c:#abcdef" in station({}) and 'value="#abcdef"' in settings_page({"tab": "nurse"})
for bad in ("red", "#12345", '#123456"'):
    try:
        save_settings({"kind": "allergy_mark", "id": str(i), "color": bad}); raise AssertionError(bad)
    except ValueError:
        pass
save_visit(two); assert nurse.HEAVY not in station({})  # unticked again
# a sent 处方 changed: the nurse is told what, once, until tapped or for 10 minutes
from emr.pages.patient import swap_bottles
toast = lambda: re.sub("<[^>]*>", "|", nurse.nurse_page({}).partition("<div class=toasts>")[2])
at = lambda: db.execute("SELECT iv_changed FROM visit WHERE id=?", (v,)).fetchone()[0]
import re
assert v in queue() and not toast()
save_visit({**two, "note3": "只改诊断"}); assert at() is None and not toast()
save_visit({**two, "n1": "3"}); assert "改了药品：头孢（&lt;厂&gt;） 2g → 3g" in toast() and "顺序" not in toast() and "溶媒" not in toast()
import time
first = at(); time.sleep(.01); save_visit({**two, "n1": "3", "f1": "0", "m1": "250"}); assert "2g → 3g" in toast() and "改了溶媒：头孢（&lt;厂&gt;） 默认 → 0.9%氯化钠 250ml" in toast()  # both, told together
nurse.seen({"seen": f"{v} {first}"}); assert toast()  # changed again since that message
nurse.seen({"seen": f"{v} {at()}"}); assert not toast()
swap_bottles({"v": str(v), "a": "1", "b": "2"}); assert "改了顺序" in toast() and "改了药品" not in toast()
swap_bottles({"v": str(v), "a": "1", "b": "2"}); assert not toast()  # back as it was: nothing to tell
swap_bottles({"v": str(v), "a": "1", "b": "2"}); db.execute("UPDATE visit SET iv_changed = strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime', '-601 seconds') WHERE id=?", (v,)); assert not toast()
save_visit({**two, "b2": "1", "t4": "on", "n4": "1"}); assert all(x in toast() for x in ("加 新加 1g", "改了同瓶", "3g → 2g"))
save_visit({"id": "1", "v": str(v), "t4": "on", "n4": "1"}); assert "去掉 头孢" in toast()
save_visit({"id": "1", "v": str(v), "t3": "on", "n3": "6"}); assert "已取消静脉注射" in toast() and v not in queue()
# 历史 and 查询病人: a patient's 处方, newest first. Open to the whole Wi-Fi, so nothing else is in it
from emr.__main__ import OPEN
from emr.pages.patient import nurse_records
with db:
    db.execute("INSERT INTO patient(id, name, sex, dob, phone, weight) VALUES(2, '李四', '男', '1980', '13912345678', 71)")
    db.execute("INSERT INTO patient(id, name, deleted) VALUES(3, '赵六', 0), (4, '李删', 1)")
    db.execute("""INSERT INTO visit(id, patient_id, created, site, note, iv_sent, deleted) VALUES(70, 2, '2025-01-02 10:00', '皮肤', '诊断：旧病', NULL, 0),
        (71, 2, '2025-03-04 10:00', NULL, '诊断：新病', datetime('now', 'localtime'), 0), (72, 2, '2025-02-03 10:00', NULL, '诊断：删了', NULL, 1), (73, 2, '2025-02-05 10:00', NULL, '诊断：没开药', NULL, 0)""")
    db.execute("INSERT INTO rx(visit_id, drug_id, qty, price) VALUES(70, 3, 6, 98.7), (71, 1, 2, 98.7), (72, 4, 1, 1)")
    db.execute("INSERT INTO choice(id, kind, name) VALUES(60, 'surgery', '缝合')"); db.execute("INSERT INTO op(visit_id, choice_id, price) VALUES(70, 60, 1)")
    db.execute("INSERT INTO patient_disease(patient_id, choice_id) VALUES(2, 50), (2, 53)")
assert {"/nurse/search", "/nurse/patient"} <= OPEN and not {"/patients", "/match", "/p"} & OPEN
assert "/nurse/patient" not in nurse.nurse_page({})  # still waiting: a tap there finishes
nurse.iv_done({"v": "71"}); assert 'href="/nurse/patient?id=2&v=71"' in nurse.history_page({})
words = lambda html: re.sub(r"\s+", " ", re.sub("<[^>]*>", " ", "<body" + html.split("<body")[1])).strip()
only = f"李四 男 {date.today().year - 1980}岁 ← 返回 2025-03-04 头孢（&lt;厂&gt;） 2g 2025-01-02 口服｜布洛芬 6粒"
for q in ({"id": "2", "v": "71"}, {"id": "2", "q": "李"}):
    assert words(nurse_records(q)) == only and "<form" not in nurse_records(q), words(nurse_records(q))
assert 'href="/nurse/search?q=%E6%9D%8E"' in nurse_records({"id": "2", "q": "李"}) and "还没有处方" in nurse_records({"id": "3"})
try: nurse_records({"id": "4"}); raise AssertionError("deleted")
except KeyError: pass
find = lambda text: nurse.search_page({"q": text}).split("<div id=found>")[1]
assert words("<body>" + find("ls")) == f"李四 男 {date.today().year - 1980}岁" and "李删" not in find("李") and find("") == "</div>"
assert "没有找到" in find("13912345678") and "没有找到" in find("139")  # a phone number is not confirmed either
assert "/nurse/patient?id=2&q=%E6%9D%8E" in find("李") and "<b>" not in nurse.search_page({"q": '"><b>'}).split("<input")[1].split("<div")[0]
print("ok")
