"""Check the data panel's window (近 [n] 周):  python3 -m tests.test_portal   (uses an in-memory database)"""
import os; os.environ["EMR_DB"] = ":memory:"
from datetime import date, timedelta
from emr.db import db
from emr.pages.portal import portal, weekly
with db:
    db.execute("INSERT INTO patient(id, name) VALUES(1, 'a'), (2, 'b')")
    for d in (0, 6, 7, 55, 56, 100):  # days ago
        db.execute("INSERT INTO visit(patient_id, created) VALUES(1, ?)", (f"{date.today() - timedelta(d)} 10:00",))
    db.execute("INSERT INTO visit(patient_id, created) VALUES(2, ?)", (f"{date.today()} 09:00",))
import re
def total(weeks):  # the 总共 line's y values -> counts, read back off the chart
    svg = weekly(weeks); top = int(re.search(r"<text x=-12 y=4>(\d+)</text>", svg)[1])
    pts = re.findall(r'stroke="#6b7280" stroke-width=2 points="([^"]+)"', svg)[0].split()
    return [round((100 - float(p.split(",")[1])) * top / 100) for p in pts]
assert total(8) == [1, 0, 0, 0, 0, 0, 1, 3], total(8)  # 55 days ago = oldest week; 56 days ago (outside) no longer lands in this week
assert total(1) == [3] and len(total(20)) == 20 and sum(total(20)) == 7  # all 7 visits
assert 'value=8' in portal({}) and 'value=12' in portal({"weeks": "12"}) and 'value=12' in portal({})  # remembered
for bad in ("0", "999", "x"):
    try: portal({"weeks": bad}); raise AssertionError(bad)
    except ValueError: pass
assert "this.form.requestSubmit()" in portal({})
assert '<a class=addnew href="/p" onclick="newPatient(this)">未找到？点击添加新病人</a>' in portal({})  # the browser checks 1–520 before sending, instead of an error page
db.execute("INSERT INTO visit(patient_id, created) VALUES(1, ?)", (f"{date.today() + timedelta(1)} 10:00",))  # clock was ahead
assert total(8) == [1, 0, 0, 0, 0, 0, 1, 3] and portal({})  # left out, no crash
# second page: 年龄 (5-year buckets, 100 and over together) and 性别 as shares of the patients seen in the window, each counted once
from emr.pages.portal import people
year = date.today().year
db.execute("DELETE FROM ticket"); db.execute("DELETE FROM visit"); db.execute("DELETE FROM patient")
assert people(8).count("暂无数据") == 2  # nobody: no division by zero
for i, (dob, sex, ago) in enumerate([(year - 30, "男", 0), (year - 30, "女", 1), (year - 31, "女", 2), (year - 120, "女", 3), (None, None, 4), (year - 50, "男", 300)], 1):
    db.execute("INSERT INTO patient(id, name, dob, sex) VALUES(?, 'x', ?, ?)", (i, dob and str(dob), sex))
    for _ in range(2):  # two visits, still one patient
        db.execute("INSERT INTO visit(patient_id, created) VALUES(?, ?)", (i, f"{date.today() - timedelta(ago)} 10:00"))
html = people(8)
assert "30–34 岁：75.0%（3 人）" in html and "100 岁及以上：25.0%（1 人）" in html and html.count(" 岁：") == 1
assert "50–54 岁" not in html and "50–54 岁：" in people(60)  # last seen 300 days ago
assert "男：25.0%（1 人）" in html and "女：75.0%（3 人）" in html and html.count("（4 人，另 1 人未填写）") == 2
assert "<div hidden><div class=charts>" in portal({}) and "<div><div class=charts>" in portal({"page": "2"}) and portal({"page": "2"}).count("class=pie ") == portal({"page": "2"}).count("charts people") == 1
# first page: today's patients who have not paid, with the number of the day
from emr.pages.portal import waiting
for t in ("ticket", "visit", "patient"): db.execute(f"DELETE FROM {t}")
today, before = f"{date.today()} 10:00", f"{date.today() - timedelta(1)} 10:00"
for i in (1, 2, 3, 4): db.execute("INSERT INTO patient(id, name) VALUES(?, ?)", (i, "<甲>乙丙丁"[i - 1:] if i > 1 else "<甲>"))
for p, day in ((2, today), (1, today), (2, today), (3, before)): db.execute("INSERT INTO visit(patient_id, created) VALUES(?, ?)", (p, day))
queue = lambda: [(k, i) for k, i, *_ in waiting()]
assert queue() == [(1, 2), (2, 1)]  # once each, in the order they came; not yesterday's
db.execute("UPDATE visit SET paid = ? WHERE patient_id = 2 AND id = (SELECT MIN(id) FROM visit)", (today,)); assert queue() == [(1, 2), (2, 1)]  # one of two paid
db.execute("UPDATE visit SET paid = ? WHERE patient_id = 2", (today,)); assert queue() == [(2, 1)]
db.execute("INSERT INTO visit(patient_id, created) VALUES(4, ?)", (today,)); assert queue() == [(2, 1), (3, 4)]  # a number is never given twice
db.execute("INSERT INTO visit(patient_id, created) VALUES(2, ?)", (today,)); assert queue() == [(1, 2), (2, 1), (3, 4)]  # back again: same number
db.execute("UPDATE patient SET deleted = 1 WHERE id = 4"); assert queue() == [(1, 2), (2, 1)] and "&lt;甲&gt;" in portal({})
db.execute("UPDATE ticket SET day = ?", (before[:10],)); assert queue() == [(1, 2), (2, 1)]  # another day: from 1 again
# with an IV: by how far now is from when they should be back to pay, before or after alike; then the others; 已关闭 last
from datetime import datetime
from emr.pages import portal as p
for t in ("ticket", "visit", "patient"): db.execute(f"DELETE FROM {t}")
db.execute("INSERT INTO drug(id, name, unit, route) VALUES(1, '头孢', 'g', 1), (2, '布洛芬', '粒', 0)")
ago = lambda m: str(datetime.now() - timedelta(minutes=m))[:19]
def add(i, drug=1, ml=300, sent=None, done=None, edited=0):
    db.execute("INSERT INTO patient(id, name) VALUES(?, 'x')", (i,))
    db.execute("INSERT INTO visit(id, patient_id, created, edited, iv_sent, iv_done) VALUES(?, ?, ?, ?, ?, ?)", (i, i, f"{date.today()} 00:00", ago(edited), sent and ago(sent), done and ago(done)))
    db.execute("INSERT INTO rx(visit_id, drug_id, qty, price, fluid_ml) VALUES(?, ?, 1, 1, ?)", (i, drug, ml))
off = lambda: {r[1]: r[6] and round((r[6] - datetime.now()).total_seconds() / 60) for r in p.waiting()}
add(1, drug=2, ml=None); add(2, drug=2, ml=None, edited=30)  # no IV; and 已关闭
add(3, sent=95, done=75)  # 300ml = 100m, + 5: in 30 minutes
add(4, sent=125, done=115)  # 10 minutes late
add(5, sent=50)  # the nurse has not started it: no time yet
add(6, sent=200, done=150)  # 45 late
add(7, ml=None, sent=9, done=.01)  # 默认
assert off() == {4: -10, 3: 30, 6: -45, 7: round(250 / 3 + 5), 1: None, 5: None, 2: None} and list(off()) == [4, 3, 6, 7, 1, 5, 2], off()
db.execute("INSERT INTO rx(visit_id, drug_id, line, qty, price, fluid_ml, bottle) VALUES(3, 1, 1000001, 1, 1, NULL, 1)"); assert off()[3] == 30  # 同瓶: no more volume
db.execute("INSERT INTO rx(visit_id, drug_id, line, qty, price, fluid_ml) VALUES(3, 1, 2000001, 1, 1, 150)"); assert off()[3] == 80  # another bottle
db.execute("UPDATE visit SET paid = ? WHERE id = 4", (ago(0),)); assert list(off())[0] == 6 and 4 not in off()
html = p.queue(); assert (html.count(" data-due"), html.count(" data-open"), html.split("class=unpaid")[1].count("<a class=ticket")) == (3, 5, 6) and "未结账 <small>6 人" in portal({}) and "已结账 <small>1 人" in html
# 已结账: the last to pay first; one with something left to pay, or a deleted 病史 only, is not there
db.execute("UPDATE visit SET paid = ? WHERE id IN (1, 2)", (ago(-1),)); assert [r[1] for r in p.settled()] == [2, 1, 4] and not {1, 2, 4} & set(off())
db.execute("INSERT INTO visit(id, patient_id, created) VALUES(20, 2, ?)", (f"{date.today()} 00:00",)); assert [r[1] for r in p.settled()] == [1, 4] and 2 in off()
db.execute("UPDATE visit SET deleted = 1 WHERE id = 1"); assert [r[1] for r in p.settled()] == [4]
for i, late in ((31, 12), (32, 20), (33, 0), (34, -13)): add(i, done=105 + late)  # within 15 minutes of now: alike, so by number, not the nearest first; 20 late comes after them
assert list(off())[:4] == [31, 33, 34, 32], off()
assert 'href="/drugs"' not in portal({}) and "<dialog" not in portal({})  # in 设置 now
from emr.pages.settings import save_flow, settings_page  # 输液速度
save_flow({"flow": "6"}); assert off()[3] == 5 and 'value="6"' in settings_page({})  # 450ml: 75m + 5, 75 gone
for bad in ("0", "nan", "x", "51"):
    try: save_flow({"flow": bad}); raise AssertionError(bad)
    except ValueError: pass
# the search beside the tabs
db.execute("UPDATE patient SET name = '<王芳>', dob = '1980' WHERE id = 1")
assert "&lt;王芳&gt;" in p.find_patients({"q": "王"}) and "data-id=1>" in p.find_patients({"q": "王方"}) and p.find_patients({}) == ""
print("ok")
