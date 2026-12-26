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
save_combo({"name": "炎1", "t1": "on", "n1": "2", "t2": "on", "n2": "12"})  # no IV fluid in a combo
combo = lambda: db.execute("SELECT drug_id, qty FROM combo_drug ORDER BY drug_id").fetchall()
assert combo() == [(1, 2), (2, 12)]
save_combo({"id": "1", "name": "炎1", "t2": "on", "n2": "6"})  # edit: 碘伏 dropped
assert combo() == [(2, 6)]
for bad in ({"name": "空"}, {"id": "9", "name": "x", "t2": "on", "n2": "1"}):
    try:
        save_combo(bad)  # no drugs / no such combo
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
# groups (炎🔥 / 牙🦷 to start) and the two ways to price a combo
from emr.pages.combo import combos, combos_page
yan, ya = [i for i, in db.execute("SELECT id FROM choice WHERE kind = 'combo_group' ORDER BY id")]
save_combo({"name": "牙1", "group": str(ya), "mode": "sum", "fee": "10", "t2": "on", "n2": "6"})  # 布洛芬 6 × ¥1 + 10
save_combo({"name": "牙2", "group": str(ya), "mode": "custom", "price": "200", "t2": "on", "n2": "6"})
assert [(n, total, how) for _, n, _, total, how, _ in combos()] == [("炎1", 6, ""), ("牙1", 16, "含操作费 ¥10.00"), ("牙2", 200, "自定价")]
html = combos_page({})
assert html.index("炎🔥") < html.index("牙🦷") < html.index("牙1") < html.index("未分类") < html.index("炎1")  # 炎1 has no group
for bad in ({"name": "x", "mode": "custom", "t2": "on", "n2": "1"}, {"name": "x", "group": "999", "t2": "on", "n2": "1"},
            {"name": "x", "fee": "-1", "t2": "on", "n2": "1"}):
    try:
        save_combo(bad)  # 自定价 left empty / no such group / negative fee
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
db.execute("DELETE FROM combo WHERE id > 1")
delete_combo({"id": "1"})
# 同瓶 in a combo: saved, shown again when edited, and passed on to the 病史 picker
import html as h, json, re
from emr.pages.combo import combo_page
db.execute("INSERT INTO drug(id, name, unit, route, dose) VALUES(51, '甲', 'g', 1, 0.75), (52, '乙', 'mg', 1, NULL), (53, '丙', 'g', 1, NULL), (54, '丁', 'g', 1, NULL)")
save_combo({"name": "瓶", "t51": "on", "n51": "3", "t52": "on", "n52": "5", "b52": "51", "t53": "on", "n53": "1", "b53": "52", "t54": "on", "n54": "1", "t2": "on", "n2": "6", "b2": "51", "f51": "1", "m51": "250", "f52": "0", "f54": "2"})
cid, = db.execute("SELECT id FROM combo WHERE name = '瓶'").fetchone()
assert db.execute("SELECT drug_id, qty, bottle, fluid, fluid_ml FROM combo_drug WHERE combo_id=? ORDER BY drug_id", (cid,)).fetchall() == \
    [(2, 6, None, None, None), (51, 2.25, None, 1, 250), (52, 5, 51, 1, 250), (53, 1, 51, 1, 250), (54, 1, None, 2, None)]  # 布洛芬 is not IV: in no bottle; a bottle has its first drug's fluid
page = combo_page({"id": str(cid)})
assert "data-id=52 data-bottle=51 class=member" in page and "name=b53 value=51" in page and re.search(r"<select name=f51 .*?</select>", page)[0].count("<option value=\"1\" selected>5%葡萄糖") == 1 and "<option value=\"250\" selected>" in page
fill = lambda k=3: {i: x[k - 1] for i, *x in json.loads(h.unescape(re.search(rf'name=c{cid} onchange="combo\(this\)" data-fill="([^"]*)"', drug_pickers("new", {}, combos=True))[1]))}
from emr.pages.rx import drug_pickers
assert fill() == {51: None, 52: 51, 53: 51, 54: None, 2: None} and "↳ 乙 5mg<br>" in drug_pickers("new", {}, combos=True)
assert fill(4) == {51: 1, 52: 1, 53: 1, 54: 2, 2: None} and fill(5)[51] == 250 and "甲 2.25g 5%葡萄糖 250ml<br>" in drug_pickers("new", {}, combos=True)
db.execute("UPDATE drug SET deleted = 1 WHERE id = 51")  # the bottle's first drug deleted since: the others stay together
assert sorted(fill().items(), key=str) in ([(2, None), (52, None), (53, 52), (54, None)], [(2, None), (52, 53), (53, None), (54, None)])
delete_combo({"id": str(cid)})
# the edit page speaks in the drug's own unit, example included
db.execute("INSERT INTO drug(id, name, unit, route) VALUES(61, '戊', '<片>', 0)")
page = drug_page({"id": "61"})
assert page.count("<span class=pack>1&lt;片&gt;</span>") == 2 and "可不填\"><small>阿奇霉素：0.5(g)*3</small></div>" in page  # 单价, 成本
db.execute("DELETE FROM drug WHERE id = 61")
# ➕未找到需要的药物？添加, always next to each drug picker's search box: made with just a name and a 种类, answered with its row, ticked and waiting for a quantity
from emr.pages.drug import drug_row_page
from emr.pages.rx import drug_pickers
assert drug_pickers("new", {}).count(">➕未找到需要的药物？添加</button>") == 3 and "openDrug(this, 'new', '静脉注射')" in drug_pickers("new", {})
where = save_drug({"name": "阿莫西林", "route": "静脉注射", "row": "1"})
did = db.execute("SELECT id FROM drug WHERE name = '阿莫西林'").fetchone()[0]
assert where == f"/drug/row?id={did}"
assert db.execute("SELECT maker, unit, route, price, cost FROM drug WHERE id=?", (did,)).fetchone() == (None, "", 1, 0, None)
html = drug_row_page({"id": str(did)})
assert f"name=t{did} onchange=\"tick(this)\" checked" in html and f"name=n{did}" in html and f"name=d{did}" in html and " required" in html and f"name=f{did}" in html
assert save_drug({"route": "口服", "name": "x"}) == "/settings?tab=drugs"  # the 新增药品 dialog goes back to 药房
# 单位剂量 / 默认单位数: a drug added from a picker comes ticked at its 默认单位数
from emr.pages.drug import drugs_page
where = save_drug({"name": "地塞米松", "route": "静脉注射", "unit": "mg", "count": "5", "row": "1"})
did = int(where.split("id=")[1].split("&")[0])
assert db.execute("SELECT unit, dose, count FROM drug WHERE id=?", (did,)).fetchone() == ("mg", None, 5)
html = drug_row_page({"id": str(did)})
assert f'name=n{did} type=number step=any min=0 placeholder="单位数" value="5"' in html and 'placeholder="单位剂量" value="1"' in html  # no 单位剂量: 1mg × 5
save_drug({"id": str(did), "name": "地塞米松", "route": "静脉注射", "unit": "g", "dose": "0.75", "count": "3"})
# the price is for 单位剂量 × 默认单位数, not per unit
save_drug({"name": "阿莫西林胶囊", "route": "口服", "unit": "mg", "dose": "250", "count": "24", "price": "12"})
amo, = db.execute("SELECT id FROM drug WHERE name = '阿莫西林胶囊'").fetchone()
assert "¥12.00 / 250mg × 24" in drugs_page({}) and drug_page({"id": str(amo)}).count("<span class=pack>250mg × 24</span>") == 2
save_combo({"name": "盒", "t%d" % amo: "on", "n%d" % amo: "12", "fee": "1"})
assert [t for _, n, _, t, *_ in combos() if n == "盒"] == [7] and "联合用药 ¥7.00" in drug_pickers("new", {}, combos=True)  # half a box + 1
from emr.pages.drug import save_defaults
save_defaults({"id": str(amo), "unit": "mg", "dose": "250", "count": "12", "price": "6"})  # the double-click popup
assert db.execute("SELECT count, price FROM drug WHERE id=?", (amo,)).fetchone() == (12, 6)
save_defaults({"id": str(amo), "unit": "mg", "dose": "250", "count": "12"}); assert db.execute("SELECT price FROM drug WHERE id=?", (amo,)).fetchone() == (6,)
db.execute("DELETE FROM combo WHERE name = '盒'"); db.execute("DELETE FROM drug WHERE id=?", (amo,))
assert "单位剂量 0.75g" in drugs_page({}) and "默认 0.75g × 3 = 2.25g" in drugs_page({})
assert 'name=dose oninput="showUnit(this)" type=number step=any min=0 value="0.75"' in drug_page({"id": str(did)})
save_drug({"id": str(did), "name": "地塞米松", "route": "静脉注射", "unit": "mg"})  # emptied: ticked with nothing filled in
assert db.execute("SELECT dose, count FROM drug WHERE id=?", (did,)).fetchone() == (None, None)
assert 'placeholder="单位数" value=""' in drug_row_page({"id": str(did)})
# ➕未找到需要的药物？添加: the full board, from the pickers of 新增病史 / 修改病史, a paid one too; every field is saved
from emr.pages.patient import patient_page
db.execute("INSERT INTO patient(id, name) VALUES(1, '王芳')")
db.execute("INSERT INTO visit(id, patient_id) VALUES(1, 1)")
html = patient_page({"id": "1", "v": "1", "edit": "1"})
assert html.count(">➕未找到需要的药物？添加</button>") == 6 and html.count("<dialog id=newdrug>") == 1 and "openDrug(this, 'edit', " in html
db.execute("UPDATE visit SET paid = '2026-01-01', pay_method = 0")
assert patient_page({"id": "1", "v": "1", "edit": "1"}).count(">➕未找到需要的药物？添加</button>") == 6
where = save_drug({"name": "全", "route": "外用", "maker": "厂", "price": "2", "cost": "1", "unit": "支", "dose": "5", "count": "2", "note": "饭后", "row": "1"})
assert where.startswith("/drug/row?") and db.execute("SELECT maker, price, cost, unit, dose, count, note FROM drug WHERE name = '全'").fetchone() == \
    ("厂", 2, 1, "支", 5, 2, "饭后")
count = lambda: db.execute("SELECT COUNT(*) FROM drug").fetchone()[0]
n = count()
assert save_drug({"name": "全", "route": "外用", "maker": "厂", "price": "2", "cost": "1", "unit": "支", "dose": "5", "count": "2", "note": "饭后", "row": "1"}) == where
assert count() == n  # 添加 pressed again after a lost answer: the same drug
assert save_drug({"name": "全", "route": "外用", "maker": "另一厂", "row": "1"}) != where and count() == n + 1  # same name, other 厂商
from emr.pages.combo import combo_page
assert combos_page({}).count("<dialog id=newdrug>") == 1  # the 联合用药 pickers open it too
assert combo() == [] and db.execute("SELECT COUNT(*) FROM combo").fetchone() == (0,)
# a unit that is an amount itself: 160万 × 4 is 640万, never 4160万
from emr.pages.combo import combo_page
from emr.pages.drug import pack, save_drug
from emr.pages.rx import drug_row
from emr.ui import dose, num
for unit in ("160万", "（160万）", "(160万)"):
    assert dose(4, unit, 1) == dose(4, unit) == "160万 × 4 = 640万" and dose(2, unit, 0.5) == "80万 × 4 = 320万" and pack(unit, 1, 4) == pack(unit, None, 4) == "160万 × 4"
    picker = drug_row(1, "青霉素钠", "", unit, 1, (4, None, None, None, 1))
    assert "<output data-times=160>640</output>万" in picker and ">（160万） × " in picker
assert dose(2.25, "g", 0.75) == "0.75g × 3 = 2.25g" and dose(12, "粒") == "12粒" and dose(2, "10ml:0.5g") == "2（10ml:0.5g）" and dose(2, None) == "2" and pack("", None, None) == "1单位"
assert num(1600000) == "1600000" and num(0.1 + 0.2) == "0.3"
# 另存为新: a new one, and the old one stays as it was
names = lambda t: [n for n, in db.execute(f"SELECT name FROM {t} ORDER BY id")]
save_drug({"name": "原药", "route": "口服", "price": "3"})
old = db.execute("SELECT * FROM drug WHERE name = '原药'").fetchone()
assert save_drug({"id": str(old[0]), "new": "1", "name": "新药", "route": "口服", "price": "4"}) == "/drugs"
assert db.execute("SELECT * FROM drug WHERE id=?", (old[0],)).fetchone() == old and names("drug")[-1] == "新药"
save_combo({"name": "组1", "t2": "on", "n2": "6"})
cid = db.execute("SELECT id FROM combo WHERE name = '组1'").fetchone()[0]
of = lambda n: db.execute("SELECT drug_id, qty FROM combo_drug JOIN combo ON combo.id = combo_id WHERE name=?", (n,)).fetchall()
with db: db.execute("INSERT INTO visit(id, patient_id) VALUES(901, 1)")
assert save_combo({"id": str(cid), "new": "1", "name": "组2", "t2": "on", "n2": "9", "p": "1", "v": "901", "edit": "1"}) == "/p?id=1&v=901&edit=1"  # back to the 病史 it came from
assert of("组1") == [(2, 6)] and of("组2") == [(2, 9)]
from emr.pages.combo import delete_combo
with db: last = db.execute("SELECT MAX(id) FROM combo").fetchone()[0]; db.execute("INSERT INTO visit(id, patient_id) SELECT 900, MIN(id) FROM patient"); db.execute("INSERT INTO visit_combo SELECT 900, id, name, 0 FROM combo WHERE id=?", (last,))
delete_combo({"id": str(last)}); save_combo({"name": "组3", "t2": "on", "n2": "1"})
assert db.execute("SELECT id FROM combo WHERE name = '组3'").fetchone()[0] == last + 1  # the id a 病史 still has is not given again
assert 'data-back="/p?id=1&amp;v=901"' in combo_page({"id": str(cid), "p": "1", "v": "901"}) and 'data-back="/combos"' in combo_page({"id": str(cid)})
assert 'data-back="/combos"' in combo_page({"id": str(cid), "p": "1", "v": "999"})  # that 病史 is gone
before = names("combo")
try:
    save_combo({"name": "坏", "t2": "on", "n2": "1", "p": "1", "v": "x"})
    raise AssertionError("bad v")
except ValueError:
    assert names("combo") == before  # refused, and nothing saved
print("ok")
