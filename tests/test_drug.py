"""Check adding / editing a drug and a 联合用药:  python3 -m tests.test_drug   (uses an in-memory database)"""
import os

os.environ["EMR_DB"] = ":memory:"
from emr.db import db
from emr.pages.combo import delete_combo, save_combo
from emr.pages.drug import save_drug

row = lambda: db.execute("SELECT name, maker, unit, route, price, cost FROM drug").fetchone()
save_drug({"route": "外用", "name": "碘伏"})  # the dialog with only the two required boxes
assert row() == ("碘伏", None, "", 2, 0, None)
save_drug({"id": "1", "route": "静脉注射", "name": "碘伏", "unit": "瓶", "price": "8", "cost": "5.5"})
assert row() == ("碘伏", None, "瓶", 1, 8, 5.5)
for bad in ({"route": "吸入", "name": "x"}, {"route": "口服", "name": "x", "cost": "-1"}, {"route": "口服"}):
    try:
        save_drug(bad)  # unknown 种类 / negative cost / no name
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
assert db.execute("SELECT COUNT(*) FROM drug").fetchone() == (1,)

save_drug({"route": "口服", "name": "布洛芬", "unit": "粒", "price": "1"})
save_combo({"name": "炎1", "t1": "on", "q1": "2", "t2": "on", "q2": "12"})  # no IV fluid in a combo
combo = lambda: db.execute("SELECT drug_id, qty FROM combo_drug ORDER BY drug_id").fetchall()
assert combo() == [(1, 2), (2, 12)]
save_combo({"id": "1", "name": "炎1", "t2": "on", "q2": "6"})  # edit: 碘伏 dropped
assert combo() == [(2, 6)]
for bad in ({"name": "空"}, {"id": "9", "name": "x", "t2": "on", "q2": "1"}):
    try:
        save_combo(bad)  # no drugs / no such combo
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
# groups (炎🔥 / 牙🦷 to start) and the two ways to price a combo
from emr.pages.combo import combos, combos_page
yan, ya = [i for i, in db.execute("SELECT id FROM choice WHERE kind = 'combo_group' ORDER BY id")]
save_combo({"name": "牙1", "group": str(ya), "mode": "sum", "fee": "10", "t2": "on", "q2": "6"})  # 布洛芬 6 × ¥1 + 10
save_combo({"name": "牙2", "group": str(ya), "mode": "custom", "price": "200", "t2": "on", "q2": "6"})
assert [(n, total, how) for _, n, _, total, how, _ in combos()] == [("炎1", 6, ""), ("牙1", 16, "含操作费 ¥10.00"), ("牙2", 200, "自定价")]
html = combos_page({})
assert html.index("炎🔥") < html.index("牙🦷") < html.index("牙1") < html.index("未分类") < html.index("炎1")  # 炎1 has no group
for bad in ({"name": "x", "mode": "custom", "t2": "on", "q2": "1"}, {"name": "x", "group": "999", "t2": "on", "q2": "1"},
            {"name": "x", "fee": "-1", "t2": "on", "q2": "1"}):
    try:
        save_combo(bad)  # 自定价 left empty / no such group / negative fee
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
db.execute("DELETE FROM combo WHERE id > 1")
delete_combo({"id": "1"})
assert combo() == [] and db.execute("SELECT COUNT(*) FROM combo").fetchone() == (0,)
print("ok")
