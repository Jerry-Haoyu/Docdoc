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
print("ok")
