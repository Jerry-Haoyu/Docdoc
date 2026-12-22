"""Check adding / editing a drug and a 联合用药:  python3 -m tests.test_drug   (uses an in-memory database)"""
import os

os.environ["EMR_DB"] = ":memory:"
from emr.db import db
from emr.pages.combo import delete_combo, save_combo
from emr.pages.drug import drug_page, save_drug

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
# 这个药品不存在，点击添加: made with just a name and a 种类, answered with its row, ticked and waiting for a quantity
from emr.pages.drug import drug_row_page
from emr.pages.rx import drug_pickers
assert "这个药品不存在，点击添加" in drug_pickers("new", {}, combos=True) and drug_pickers("new", {}).count("class=adddrug") == 3
where = save_drug({"name": "阿莫西林", "route": "静脉注射", "fluids": "1"})
did = db.execute("SELECT id FROM drug WHERE name = '阿莫西林'").fetchone()[0]
assert where == f"/drug/row?id={did}&fluids=1"
assert db.execute("SELECT maker, unit, route, price, cost FROM drug WHERE id=?", (did,)).fetchone() == (None, "", 1, 0, None)
html = drug_row_page({"id": str(did), "fluids": "1"})
assert f"name=t{did} onchange=\"tick(this); joinMaybe(this)\" checked" in html and f"name=q{did}" in html and " required" in html and f"name=f{did}" in html
assert f"name=f{did}" not in drug_row_page({"id": str(did), "fluids": "0"})  # in the 联合用药 form: no IV fluid
assert save_drug({"route": "口服", "name": "x"}) == "/"  # the 新增药品 dialog still goes home
# 常用剂量: stored tidy, shown as buttons next to the quantity; a drug added from a picker comes ticked at the first (the default)
from emr.pages.drug import drugs_page
where = save_drug({"name": "地塞米松", "route": "静脉注射", "unit": "mg", "presets": "5， 10、 2.5", "fluids": "1"})
did = int(where.split("id=")[1].split("&")[0])
assert db.execute("SELECT unit, presets FROM drug WHERE id=?", (did,)).fetchone() == ("mg", "5 10 2.5")
html = drug_row_page({"id": str(did), "fluids": "1"})
assert f'name=q{did} type=number step=any min=0 placeholder="mg" value="5"' in html  # ticked at the default
assert html.count("class=chip") == 3 and 'data-qty="2.5" onclick="preset(this)">2.5mg</button>' in html
assert "常用 5mg / 10mg / 2.5mg" in drugs_page({}) and 'name=presets value="5 10 2.5"' in drug_page({"id": str(did)})
save_drug({"id": str(did), "name": "地塞米松", "route": "静脉注射", "unit": "mg"})  # emptied: no 常用剂量, nothing ticked-in
assert db.execute("SELECT presets FROM drug WHERE id=?", (did,)).fetchone() == (None,) and "class=chip" not in drug_row_page({"id": str(did)})
for bad in ("0", "-1 2", "abc", "1 2 3 4 5 6 7 8 9", "nan"):
    try:
        save_drug({"name": "y", "route": "口服", "presets": bad})
        raise AssertionError(bad)
    except ValueError:
        pass
assert combo() == [] and db.execute("SELECT COUNT(*) FROM combo").fetchone() == (0,)
print("ok")
