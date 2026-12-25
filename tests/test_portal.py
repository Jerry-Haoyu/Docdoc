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
assert '<div class="charts people" hidden>' in portal({}) and '<div class="charts people">' in portal({"page": "3"}) and "<div class=charts>" in portal({"page": "2"})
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
print("ok")
