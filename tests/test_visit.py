"""Check creating / editing a 病史:  python3 -m tests.test_visit   (uses an in-memory database)"""
import os, re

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

assert save_visit({"id": "1", "site": "呼吸系统", "note": "咳嗽", "t1": "on", "n1": "2", "f1": "0", "m1": "250", "o10": "on", "p10": "80", "n2": "5"}) == "/p?id=1&v=1"
assert lines() == [(1, 2, 10, 0, 250)]  # 布洛芬 has a quantity but no tick: not prescribed
db.execute("UPDATE drug SET price = 99 WHERE id = 1")  # price changes after prescribing
save_visit({"id": "1", "v": "1", "site": "皮肤", "note": "改", "t1": "on", "n1": "3", "f1": "1", "m1": "500", "t2": "on", "n2": "12", "p10": "80"})  # edit: o1 unticked = surgery removed
assert db.execute("SELECT site, note FROM visit").fetchone() == ("皮肤", "诊断：改")
assert lines() == [(1, 3, 99, 1, 500), (2, 12, 1, None, None)]  # not paid yet: today's price
assert db.execute("SELECT COUNT(*) FROM op").fetchone() == (0,)
save_visit({"id": "1", "v": "1", "t1": "on", "n1": "3", "t2": "on", "n2": "12"})  # IV fluid left on 默认
assert lines() == [(1, 3, 99, None, None), (2, 12, 1, None, None)]
# the bill follows the drug's price until paid (a price set after prescribing, e.g. for a drug quick-added at ¥0, counts) ...
from emr.pages.patient import visit_card
card1 = lambda: visit_card(1)
db.execute("UPDATE drug SET price = 20 WHERE id = 1")  # changed again, 病史 not saved again
assert "现金结账 ¥72.00" in card1()  # 头孢 3 × ¥20 + 布洛芬 12 × ¥1
pay({"v": "1", "method": "0"})
# ... and paying freezes what was charged
assert lines() == [(1, 3, 20, None, None), (2, 12, 1, None, None)]
db.execute("UPDATE drug SET price = 500 WHERE id = 1")
assert "已结账（现金）¥72.00" in card1()
pay({"v": "1", "method": "1"})  # paying twice changes nothing
assert "已结账（现金）¥72.00" in card1()
db.execute("UPDATE drug SET price = 99 WHERE id = 1")  # back to what the checks below expect
save_visit({"id": "1", "v": "1", "site": "皮肤", "note": "结账后"})  # paid, sent without the pickers (a page from before): text changes, 处方 stays
assert db.execute("SELECT note FROM visit").fetchone() == ("诊断：结账后",) and len(lines()) == 2
for bad in ({"id": "2", "v": "1"}, {"id": "1", "t2": "on", "n2": "-1"}, {"id": "1", "t2": "on"}, {"id": "1", "t1": "on", "n1": "1", "f1": "9", "m1": "250"}):
    try:
        save_visit(bad)  # another patient's visit / negative quantity / ticked without quantity / unknown IV fluid
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
assert db.execute("SELECT COUNT(*) FROM visit").fetchone() == (1,)  # failed saves left nothing behind
# 规格: the quantity counts units (支), shown with what they hold. Until paid a line follows the drug (a unit or 规格 changed
# from inside the 病史 shows at once); paying freezes it, so a paid 病史 never changes
from emr.pages.drug import save_defaults, save_drug, drug_row_page
import re
from emr.pages import nurse
iv_lines = lambda v: "<br>".join(re.findall(r'<span class=iv style="--bar:#\w{6}">(.*?)</span>', nurse.iv_lines(v)))  # without the colours
from emr.pages.patient import patient_page
save_drug({"name": "头孢呋辛", "route": "静脉注射", "unit": "g", "price": "8"})
cef = db.execute("SELECT id FROM drug WHERE name = '头孢呋辛'").fetchone()[0]
v4 = int(save_visit({"id": "1", f"t{cef}": "on", f"n{cef}": "3"}).split("v=")[1])
card4 = lambda: visit_card(v4)
assert "<td>3g<td>" in card4()
html = patient_page({"id": "1", "v": str(v4), "edit": "1"})  # the name, double-clicked, opens the editor with the drug's settings
assert 'ondblclick="editDrug(this)"' in html and 'data-name="头孢呋辛" data-unit="g" data-per="" data-count=""' in html
assert f'name=d{cef} type=number step=any min=0 placeholder="单位剂量" value="1"' in html  # no 单位剂量: 单位数 × 1
assert save_defaults({"id": str(cef), "unit": "g", "dose": "0.75", "count": "3", "price": "18"}) == f"/drug/row?id={cef}"
assert db.execute("SELECT name, unit, dose, count, price FROM drug WHERE id=?", (cef,)).fetchone() == ("头孢呋辛", "g", 0.75, 3, 18)
row = drug_row_page({"id": str(cef)})  # ticked at the 默认单位数: 0.75g × 3 = 2.25g
assert 'data-per="0.75" data-count="3"' in row and 'placeholder="单位数" value="3"' in row and 'placeholder="单位剂量" value="0.75"' in row and " = <output data-times=1>2.25</output>g" in row and row.index("name=d") < row.index("name=n")
save_visit({"id": "1", "v": str(v4), f"t{cef}": "on", f"n{cef}": "4"})  # × the drug's 单位剂量
assert db.execute("SELECT qty, dose FROM rx WHERE visit_id=?", (v4,)).fetchone() == (3, 0.75)
assert "<td>0.75g × 4 = 3g<td>" in card4() and "现金结账 ¥24.00" in card4()  # ¥18 for 0.75g × 3, so 4 of them ¥24
assert "头孢呋辛 0.75g × 4 = 3g" in iv_lines(v4)  # the nurse sees the same
assert 'placeholder="单位数" value="4"' in patient_page({"id": "1", "v": str(v4), "edit": "1"}).split("<dialog id=edit>")[1]  # editing: as counted
save_visit({"id": "1", "v": str(v4), f"t{cef}": "on", f"n{cef}": "2", f"d{cef}": "1"})  # counted in ones
assert db.execute("SELECT qty, dose FROM rx WHERE visit_id=?", (v4,)).fetchone() == (2, 1) and "<td>1g × 2 = 2g<td>" in card4()
# 单位剂量 changed for this prescription only: the drug keeps its own
save_visit({"id": "1", "v": str(v4), f"t{cef}": "on", f"n{cef}": "2", f"d{cef}": "0.5"})
assert db.execute("SELECT qty, dose FROM rx WHERE visit_id=?", (v4,)).fetchone() == (1, 0.5) and "<td>0.5g × 2 = 1g<td>" in card4()
assert db.execute("SELECT dose FROM drug WHERE id=?", (cef,)).fetchone() == (0.75,) and "0.5g × 2 = 1g" in iv_lines(v4)
html = patient_page({"id": "1", "v": str(v4), "edit": "1"})
assert 'placeholder="单位剂量" value="0.5"' in html.split("<dialog id=edit>")[1] and 'placeholder="单位剂量" value="0.75"' in html.split("<dialog id=edit>")[0]  # 新增病史: the drug's
for bad in ("0", "-1", "nan", "inf", "abc"):
    try:
        save_visit({"id": "1", "v": str(v4), f"t{cef}": "on", f"n{cef}": "2", f"d{cef}": bad})
        raise AssertionError(bad)
    except ValueError:
        pass
db.execute("UPDATE drug SET maker = '<厂>' WHERE id=?", (cef,))  # 厂商: in the record, for the nurse, and in the pickers
assert "头孢呋辛 <small>&lt;厂&gt;</small>" in card4() and "头孢呋辛（&lt;厂&gt;） 0.5g × 2" in iv_lines(v4)
assert "<br><small>&lt;厂&gt;</small>" in drug_row_page({"id": str(cef)})
db.execute("UPDATE drug SET maker = NULL WHERE id=?", (cef,))
save_visit({"id": "1", "v": str(v4), f"t{cef}": "on", f"n{cef}": "4"})
pay({"v": str(v4), "method": "1"})
save_drug({"id": str(cef), "name": "头孢呋辛", "route": "静脉注射", "unit": "mg", "dose": "1.5", "price": "30"})  # changed after paying
assert "<td>0.75g × 4 = 3g<td>" in card4() and "已结账（电子）¥24.00" in card4() and "0.75g × 4 = 3g" in iv_lines(v4)  # frozen
for bad in ({"dose": "0"}, {"count": "-1"}, {"dose": "nan"}, {"count": "inf"}, {"dose": "abc"}):
    for save in (save_defaults, save_drug):
        try:
            save({"id": str(cef), "name": "z", "route": "口服", **bad})
            raise AssertionError(bad)
        except ValueError:
            pass
try:
    save_defaults({"id": "999", "unit": "支"})
    raise AssertionError("no such drug")
except KeyError:
    pass
try:  # 单位数 must be above 0 too
    save_visit({"id": "1", f"t{cef}": "on", f"n{cef}": "0"})
    raise AssertionError("0 units")
except ValueError:
    pass
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (v4,))  # out of the way of the checks below
# IV: several drugs in one bottle (同瓶: b<id> = the drug whose bottle it shares), sharing that drug's fluid
with db:
    db.execute("INSERT INTO drug(id, name, unit, route, price) VALUES(31, '地塞米松', 'mg', 1, 1), (32, '维生素C', 'g', 1, 2), (33, '利巴韦林', '支', 1, 3)")
bv = int(save_visit({"id": "1", "t1": "on", "n1": "2", "f1": "0", "m1": "250",
                     "t31": "on", "n31": "5", "b31": "1", "f31": "3", "m31": "500",  # its own fluid is ignored: it shares 头孢's
                     "t32": "on", "n32": "1", "b32": "31",                          # into 地塞米松's, which is 头孢's: 头孢's
                     "t33": "on", "n33": "1", "f33": "1", "m33": "100"}).split("v=")[1])
assert db.execute("SELECT drug_id, fluid, fluid_ml, bottle FROM rx WHERE visit_id=? ORDER BY drug_id", (bv,)).fetchall() == \
    [(1, 0, 250, None), (31, 0, 250, 1), (32, 0, 250, 1), (33, 1, 100, None)]
assert iv_lines(bv) == "0.9%氯化钠 250ml + 头孢 2g + 地塞米松 5mg + 维生素C 1g<br>5%葡萄糖 100ml + 利巴韦林 1支"  # one line per bottle
cardb = visit_card(bv)
assert "<tr><td>头孢<td>2g<td>0.9%氯化钠<td>250ml" in cardb and "<tr><td>↳ 地塞米松<td>5mg<td colspan=2><small>↑ 同瓶</small>" in cardb
html = patient_page({"id": "1", "v": str(bv), "edit": "1"}).split("<dialog id=edit>")[1]  # editing: still together
assert "<tr data-id=31 data-bottle=1 class=member data-drug=31>" in html and "<input type=hidden name=b31 value=1>" in html
assert "<tr data-id=1 data-drug=1>" in html and "name=b1 " not in html  # 头孢 is the bottle's first
for odd in ({"b31": "2"}, {"b31": "33"}, {"b31": "31"}):  # into a drug that's not IV (布洛芬) / not ticked / itself: its own bottle
    save_visit({"id": "1", "v": str(bv), "t1": "on", "n1": "2", "t31": "on", "n31": "5", "f31": "3", "m31": "500", **odd})
    assert db.execute("SELECT fluid, fluid_ml, bottle FROM rx WHERE visit_id=? AND drug_id = 31", (bv,)).fetchone() == (3, 500, None), odd
save_visit({"id": "1", "v": str(bv), "t1": "on", "n1": "2", "b1": "31", "t31": "on", "n31": "5", "b31": "1"})  # each in the other's: no loop
assert sorted(db.execute("SELECT drug_id, bottle FROM rx WHERE visit_id=?", (bv,)).fetchall()) in ([(1, 31), (31, None)], [(1, None), (31, 1)])
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (bv,))  # out of the way of the checks below
# 疾病成因, no longer asked: an old one is kept, not shown
db.execute("UPDATE visit SET cause = '感染性' WHERE id = 1"); save_visit({"id": "1", "v": "1", "site": "皮肤", "note": "改", "t1": "on", "n1": "3"})
assert db.execute("SELECT cause FROM visit WHERE id = 1").fetchone() == ("感染性",) and "感染性" not in visit_card(1)
# vital signs: empty = 未测量; out of range or half a blood pressure refused
from emr.pages.patient import patient_page, vitals_cards
vid = int(save_visit({"id": "1", "temp": "38.5", "pulse": "96", "glucose": "7.8", "bp_sys": "130", "bp_dia": "85"}).split("v=")[1])  # typed, no Enter: measured now
read = lambda i=None: db.execute("SELECT temp, pulse, spo2, glucose, bp_sys, bp_dia FROM vital WHERE visit_id=? ORDER BY at, id", (i or vid,)).fetchall()
assert read() == [(38.5, None, None, None, None, None), (None, 96, None, None, None, None), (None, None, None, 7.8, None, None), (None, None, None, None, 130, 85)]
table = lambda: [re.sub("<[^>]+>", "|", x).removesuffix("||✕||") for x in re.findall(r"<tr><td>(.*?)(?=<tr>|</tbody>)", vitals_cards(vid))]
assert vitals_cards(vid).count("<svg") == 4 and visit_card(vid).count("name=temp ") == 1  # to be changed in the 病史 on the page too
today = db.execute("SELECT date(created) FROM visit WHERE id=?", (vid,)).fetchone()[0]
several = {"id": "1", "v": str(vid), "vital7": f"{today} 14:30 temp=37.2", "vital2": f"{today} 08:05 temp=39", "vital3": f"{today} 09:00 bp_sys=120 bp_dia=80"}
save_visit(several); assert table() == ["08:05||39|°C", "14:30||37.2|°C", "09:00||120|mmHg||80|mmHg"]  # by time
again = dict(re.findall(r'name=(vital\d+) value="([^"]+)"', patient_page({"id": "1", "v": str(vid), "edit": "1"})))
save_visit({"id": "1", "v": str(vid), **again}); assert len(again) == 3 and len(table()) == 3  # as the window sends them back
save_visit({"id": "1", "v": str(vid), "vital1": "2020-01-02 10:00 spo2=97"}); assert table() == ["01-02 10:00||97|%|"]  # another day: said
for bad in ("14:30 temp=37", "2025-02-30 14:30 temp=37", f"{today} 14:30 temp=385", f"{today} 14:30 bp_sys=120", f"{today} 14:30 note=3", f"{today} 14:30", f"{today} 14:30 temp=3.7.1"):
    try:
        save_visit({"id": "1", "v": str(vid), "vital1": bad}); raise AssertionError(bad)
    except (ValueError, KeyError):
        pass
assert len(table()) == 1  # nothing lost by those
for bad in ({"id": "1", "temp": "385"}, {"id": "1", "spo2": "101"}, {"id": "1", "bp_sys": "120"}, {"id": "1", "glucose": "56"}):
    try:
        save_visit(bad)  # typo / over 100% / 收缩压 without 舒张压
        raise AssertionError(bad)
    except ValueError:
        pass
# from the page: the measurements alone, all else as it was
from emr.pages.patient import save_vitals
rest = lambda: (db.execute("SELECT note, site, paid, created FROM visit WHERE id=?", (vid,)).fetchall(), db.execute("SELECT * FROM rx WHERE visit_id=?", (vid,)).fetchall())
save_visit({"id": "1", "v": str(vid), "note3": "留着", "t1": "on", "n1": "2"}); before = rest(); assert before[1]
assert save_vitals({"v": str(vid), "vital1": f"{today} 14:30 temp=37.2", "pulse": "70"}) == f"/p?id=1&v={vid}" and {x[:2] for x in read()} == {(37.2, None), (None, 70)} and rest() == before
for bad in ({"v": str(vid), "temp": "385"}, {"v": "99999", "temp": "37"}):
    try: save_vitals(bad); raise AssertionError(bad)
    except (ValueError, KeyError): pass
assert len(read()) == 2; save_vitals({"v": str(vid)}); assert read() == [] and rest() == before  # the last ✕
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (vid,))  # out of the way of the checks below
# 联合用药 on the bill: 药价合计 + 操作费 adds the fee; a 自定价 replaces its drugs' prices
from emr.pages.patient import delete_patient, patient_page, visit_card
with db:
    db.execute("INSERT INTO combo(id, name, fee) VALUES(1, '炎1', 15), (2, '牙1', 0)")
    db.execute("UPDATE combo SET price = 200 WHERE id = 2")
    db.execute("INSERT INTO combo_drug(combo_id, drug_id, line, qty) VALUES(1, 1, 1, 2), (2, 2, 2, 6)")
v2 = int(save_visit({"id": "1", "c1": "on", "t1": "on", "n1": "2", "c2": "on", "t2": "on", "n2": "6"}).split("v=")[1])
card = lambda: visit_card(v2)
assert "结账 ¥413.00" in card() and "含于联合用药" in card()  # 头孢 2 × ¥99 + 操作费 15 + 牙1 ¥200 (布洛芬 included)
assert 'name=c2 onchange="combo(this)" data-fill="[[2, 6.0, 1, null, null, null]]" checked' in patient_page({"id": "1", "v": str(v2), "edit": "1"})  # still ticked
db.execute("UPDATE combo SET price = 300 WHERE id = 2")
save_visit({"id": "1", "v": str(v2), "c2": "on", "t2": "on", "n2": "6"})  # edit: 炎1 dropped; 牙1 keeps the price it was prescribed at
assert "结账 ¥200.00" in card()
db.execute("DELETE FROM combo WHERE id = 2")  # deleting the combo leaves the bill as it was
assert "结账 ¥200.00" in card()
html = patient_page({"id": "1", "v": str(v2), "edit": "1"})
assert 'name=c2 onchange="combo(this)" data-fill="[]" checked' in html and "已删除" in html  # still in the dialog, ticked
save_visit({"id": "1", "v": str(v2), "note": "改错字", "c2": "on", "t2": "on", "n2": "6"})  # re-saved as that dialog sends it
assert "结账 ¥200.00" in card() and "含于联合用药" in card()  # ... and the bill stays
save_visit({"id": "1", "v": str(v2), "t2": "on", "n2": "6"})  # unticked: gone; 布洛芬 now charged by itself (6 × ¥1)
assert "结账 ¥6.00" in card() and "含于联合用药" not in card()
with db:  # a combo switched to 自定价 after it was prescribed: re-saving keeps the way it was prescribed (fee, drugs charged)
    db.execute("INSERT INTO combo(id, name, fee) VALUES(3, '炎2', 10)")
    db.execute("INSERT INTO combo_drug(combo_id, drug_id, line, qty) VALUES(3, 2, 2, 6)")
save_visit({"id": "1", "v": str(v2), "c3": "on", "t2": "on", "n2": "6"})
assert "结账 ¥16.00" in card()
db.execute("UPDATE combo SET price = 50 WHERE id = 3")
save_visit({"id": "1", "v": str(v2), "c3": "on", "t2": "on", "n2": "6"})
assert "结账 ¥16.00" in card() and "含于联合用药" not in card()
# 新病人 from the home page's search: the typed name is filled in
from emr.pages.patient import patient_form
assert '<input name=name required value="张伟">' in patient_page({"name": "张伟"}) and '<input name=name required autofocus value="">' in patient_page({})
# the 病史's four text boxes
from emr.pages.patient import save_history
html = patient_page({"id": "1"})
boxes = lambda html: re.findall(r"<label>(\w+)<textarea class=grow name=(note\d) rows=1[^>]*>([^<]*)</textarea>", html)
assert boxes(html) == [("主诉", "note0", ""), ("现病史", "note1", ""), ("体格检查", "note2", ""), ("诊断", "note3", "")]
assert html.index("基础疾病：") < html.index("药物过敏：") < html.index("其他病史：") < html.index("单击打开")  # own row, above the timeline
v3 = int(save_visit({"id": "1", "note": "主诉：\r\n\r\n体格检查：\r\n\r\n诊断：\r\n"}).split("v=")[1])  # sent back untouched (browsers: \r\n)
assert db.execute("SELECT note FROM visit WHERE id=?", (v3,)).fetchone() == ("",)  # counts as nothing written
save_visit({"id": "1", "v": str(v3), "note": "主诉：咳嗽3天\r\n\r\n体格检查：咽红\r\n\r\n诊断：上感\r\n"})
assert db.execute("SELECT note FROM visit WHERE id=?", (v3,)).fetchone() == ("主诉：咳嗽3天\n\n体格检查：咽红\n\n诊断：上感",)
edit3 = lambda: [text for *_, text in boxes(patient_page({"id": "1", "v": str(v3), "edit": "1"}).split("<dialog id=edit>")[1])]
assert edit3() == ["咳嗽3天", "", "咽红", "上感"]  # one text from before: in its boxes
save_visit({"id": "1", "v": str(v3), "note0": "咳嗽", "note1": "3天前受凉\r\n\r\n夜间加重 ", "note3": "  上感"})
assert db.execute("SELECT note FROM visit WHERE id=?", (v3,)).fetchone() == ("主诉：咳嗽\n\n现病史：3天前受凉\n\n夜间加重\n\n诊断：上感",)
assert edit3() == ["咳嗽", "3天前受凉\n\n夜间加重", "", "上感"]
from emr.pages.patient import note_parts
assert list(note_parts("急性胃肠炎\n腹泻").values()) == ["", "", "", "急性胃肠炎\n腹泻"]  # no headings: nothing lost
assert list(note_parts("发热\n主诉:咳嗽\n诊断：上感\n体格检查：咽红\n鉴别诊断：流感").values()) == ["咳嗽", "", "咽红\n鉴别诊断：流感", "发热\n上感"]
assert not any(note_parts(None).values())
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (v3,))  # out of the way of the checks below
# 其他病史: one text per type; the types written show in full, the others are hidden until ＋
shown = lambda html: re.findall(r'<form id=hist\d [^>]*data-autosave=on>\s*<input[^>]*><input type=hidden name=kind value=(\w+)>', html)
assert "未填写" in html.split("其他病史：")[1].split("病史 <small>")[0] and shown(html) == []
save_history({"id": "1", "kind": "家族史", "text": "父亲高血压\r\n<b>"})
save_history({"id": "1", "kind": "手术史", "text": "2019 阑尾切除"})
save_history({"id": "1", "kind": "手术史", "text": "2020 阑尾切除"})
hist = lambda: db.execute("SELECT kind, text FROM patient_history WHERE patient_id = 1 ORDER BY kind").fetchall()
assert hist() == [("家族史", "父亲高血压\n<b>"), ("手术史", "2020 阑尾切除")]
html = patient_page({"id": "1"})
assert shown(html) == ["家族史", "手术史"] and ">父亲高血压\n&lt;b&gt;</textarea>" in html and html.count("name=kind value=") == 6  # 4 types + 基础疾病, 药物过敏
save_history({"id": "1", "kind": "手术史"})  # emptied: gone
assert hist() == [("家族史", "父亲高血压\n<b>")] and shown(patient_page({"id": "1"})) == ["家族史"]
for bad in ({"id": "1", "text": "x"}, {"id": "1", "kind": "别的", "text": "x"}, {"id": "999", "kind": "家族史", "text": "x"}):
    try:
        save_history(bad)
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
# autosave: new, on, and only on closing once the nurse has it (until paid)
modes = lambda v: re.findall(r"action=/visit data-autosave=(\w+)", patient_page({"id": "1", "v": str(v), "edit": "1"}))
av = int(save_visit({"id": "1", "note": "x"}).split("v=")[1])
assert modes(av) == ["new", "on"]
db.execute("UPDATE visit SET iv_sent = '2026-01-01 10:00' WHERE id=?", (av,)); assert modes(av) == ["new", "close"]
db.execute("UPDATE visit SET paid = '2026-01-01 11:00' WHERE id=?", (av,)); assert modes(av) == ["new", "close"]
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (av,))
# 修改信息: basic info changed in place; an age-only birthday shows as the age again
from emr.pages.patient import delete_visit, edit_diseases
add_patient({"id": "1", "name": "王芳", "sex": "女", "age": "30", "phone": "138", "address": "新地址", "origin": "山东济南"})
assert db.execute("SELECT name, sex, dob, phone, address FROM patient WHERE id = 1").fetchone() == ("王芳", "女", str(date.today().year - 30), "138", "新地址")
assert re.search('name=origin [^>]*value="山东济南"', patient_page({"id": "1", "info": "1"})) and "籍贯：山东济南" in patient_page({"id": "1"})
assert 'value="30"' in patient_page({"id": "1", "info": "1"}) and 'value="新地址"' in patient_page({"id": "1", "info": "1"})
# 身高, 职业, 工作单位; where patients live and come from, without the street and number, is suggested for the next one
q = add_patient({"name": "丁", "height": "170", "weight": "65", "job": "教师", "employer": "小学", "address": "济南市历城区港沟镇神武村12号", "origin": "山东济南"}).split("=")[1]
assert "身高：170cm · 体重：65kg · BMI：22.5" in patient_page({"id": q}) and "职业：教师 · 工作单位：小学" in patient_page({"id": q})
from emr.search import match
import json
found = lambda text, box="address": json.loads(match({"kind": box, "q": text})[0])
assert found("港沟") == found("jinan")[:1] == ["济南市历城区港沟镇神武村"] and found("sdjn", "origin") == ["山东济南"]
assert found("sdjn") == found("港沟", "origin") == []  # each its own list
assert patient_page({}).count('<tr data-id="济南市历城区港沟镇神武村">') == 1  # under 住址, not 籍贯
add_patient({"id": q, "name": "丁", "address": "历城区王舍人镇8号"}); assert found("港沟") == [] and found("王舍人") == ["历城区王舍人镇"]  # moved
for bad in ("0", "1.7", "nan"):
    try: add_patient({"name": "x", "height": bad}); raise AssertionError(bad)
    except ValueError: pass
delete_patient({"id": q})
assert found("王舍人") == []
# 药物过敏 sits beside 基础疾病, each with its own list
with db:
    db.execute("INSERT INTO choice(id, kind, name) VALUES(20, 'allergy', '青霉素'), (21, 'disease', '高血压')")
edit_diseases({"id": "1", "c": "20"})
edit_diseases({"id": "1", "c": "10"})  # a surgery is not a 基础疾病 or allergy: ignored
html = patient_page({"id": "1"})
assert html.index("基础疾病：") < html.index("药物过敏：") < html.index("青霉素") and "<li>青霉素" in html and "<li>清创缝合" not in html
assert "<b>⚠️ 药物过敏：" in html and "⚠️ 基础疾病" not in html
assert '<button name=c value=21>高血压' in html.split("药物过敏：")[0]  # 高血压 offered under 基础疾病 only
# 未填写 (never asked) / 无 (asked: none); adding an entry ends 无
html = patient_page({"id": "1"}).split("基础疾病：")[1]
assert "未填写" in html.split("药物过敏：")[0] and "未填写" not in html.split("药物过敏：")[1].split("其他病史：")[0]  # 基础疾病 empty; allergy has 青霉素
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
# a picture: ✕ really deletes it (after a confirm saying so)
with db:
    pic = db.execute("INSERT INTO photo(visit_id, mime, data) VALUES(1, 'image/jpeg', x'ff')").lastrowid
html = photo.photos({"v": "1"})
assert f'name=id value={pic}>' in html and "删除后无法恢复" in html
assert photo.delete_photo({"id": str(pic)}) == "/photos?v=1"
assert db.execute("SELECT COUNT(*) FROM photo").fetchone() == (0,) and "暂无图片" in photo.photos({"v": "1"})
# 使用上次相同处方: the latest 病史 with a 处方, in 新增病史 only
import html as h, json
from emr.pages.patient import past_rx
with db:
    db.execute("INSERT INTO patient(id, name) VALUES(70, '同方')")
    db.executemany("INSERT INTO drug(id, name, unit, route, dose, deleted) VALUES(?,?,?,?,?,0)", [(71, "甲<", "g", 1, 0.75), (72, "乙", "mg", 1, None), (73, "丙", "mg", 1, None), (74, "丁", "粒", 0, None)])
    db.execute("INSERT INTO combo(id, name, price) VALUES(70, '套', 100)"); db.execute("INSERT INTO combo_drug(combo_id, drug_id, line, qty) VALUES(70, 74, 74, 6)")
filled = lambda: json.loads(h.unescape(re.search('data-fill="([^"]*)" onclick="sameRx', past_rx(70))[1]))
assert past_rx(70) == "" and "sameRx(this)" not in patient_page({"id": "70"})
lv = int(save_visit({"id": "70", "t71": "on", "n71": "4", "d71": "0.5", "f71": "1", "m71": "250", "t72": "on", "n72": "5", "b72": "71", "t73": "on", "n73": "1", "b73": "71", "t74": "on", "n74": "6", "c70": "on"}).split("v=")[1])
save_visit({"id": "70", "note3": "没有处方"})  # newer, nothing prescribed: skipped
assert filled() == [[[71, 4, 0.5, None, 1, 250], [74, 6, 1, None, None, None], [72, 5, 1, 71, 1, 250], [73, 1, 1, 71, 1, 250]], [70]]
assert "甲&lt;、丁、乙、丙、套" in past_rx(70) and "class=warn" not in past_rx(70)
assert patient_page({"id": "70", "v": str(lv), "edit": "1"}).count("sameRx(this)") == 1
early = int(save_visit({"id": "70", "created": "2020-1-2", "t74": "on", "n74": "3", "note3": "<早>"}).split("v=")[1])  # every day with a 处方, oldest first
day, data = re.findall('data-day=(\S+) data-fill="([^"]*)"', past_rx(70))[0]
assert day == "2020-01-02" and json.loads(h.unescape(data)) == [[[74, 3, 1, None, None, None]], []] and past_rx(70).count("sameRx(this)") == 2 and "&lt;早&gt;" in past_rx(70)
delete_visit({"v": str(early)}); assert past_rx(70).count("sameRx(this)") == 1
pay({"v": str(lv), "method": "0"})
db.execute("UPDATE drug SET deleted = 1 WHERE id IN (71, 74)"); db.execute("UPDATE drug SET unit = 'g' WHERE id = 73")
assert filled() == [[[72, 5, 1, None, 1, 250], [73, "", 1, 72, 1, 250]], []]  # bottle and fluid live on; 1 mg does not become 1 g
assert "已删除，不会填入：甲&lt;、丁、套。单位已改，请核对用量：丙。" in past_rx(70)
db.execute("UPDATE visit SET deleted = 1 WHERE id=?", (lv,)); assert past_rx(70) == ""
# a paid 病史 can be changed: what was there keeps its price and unit, new drugs cost today's, and the difference is shown
with db:
    db.execute("INSERT INTO patient(id, name) VALUES(80, '改')")
    db.execute("INSERT INTO drug(id, name, unit, route, price) VALUES(81, '子', 'g', 1, 10), (82, '丑', '粒', 0, 2)")
pv = int(save_visit({"id": "80", "rx": "1", "t81": "on", "n81": "3"}).split("v=")[1])
pay({"v": str(pv), "method": "0"})
db.execute("UPDATE drug SET price = 500, unit = 'mg' WHERE id = 81")
edit = patient_page({"id": "80", "v": str(pv), "edit": "1"}).split("<dialog id=edit>")[1]
assert "已结账：关闭时才保存" in edit and "= <output data-times=1>3</output>g</span>" in edit and "<output data-times=1>—</output>粒" in edit
same = {"id": "80", "v": str(pv), "rx": "1", "t81": "on", "n81": "3"}
save_visit(same); assert "已结账（现金）¥30.00" in visit_card(pv) and "修改后" not in visit_card(pv)
save_visit({**same, "n81": "4", "t82": "on", "n82": "5"})
assert db.execute("SELECT price, unit FROM rx WHERE visit_id=? ORDER BY drug_id", (pv,)).fetchall() == [(10, "g"), (2, "粒")]
assert "已结账（现金）¥30.00" in visit_card(pv) and "修改后合计 ¥50.00，需补收 ¥20.00" in visit_card(pv)
save_visit({**same, "n81": "1"}); assert "修改后合计 ¥10.00，需退 ¥20.00" in visit_card(pv)  # still against what was paid
save_visit(same); assert "修改后" not in visit_card(pv)  # back to what it was
save_visit({**same, "n81": "1"}); pay({"v": str(pv), "settle": "1"}); assert "已结账（现金）¥10.00" in visit_card(pv) and "修改后" not in visit_card(pv)
# 日期: the minute shown = unchanged; any time in the past; no such day, the future or nonsense refused
from emr.pages.patient import when
now = "2026-01-02 03:04:05"
assert when("2026-01-02 03:04", now) == now and when(" 2025-3-5 ", now) == "2025-03-05 00:00:00" and when("2025年3月5日 14：30", now) == "2025-03-05 14:30:00"
for bad in ("", "昨天", "2025-3", "2025-2-30", "2025-13-1", "2025-3-5 25:00", "2025-3-5 14", "2999-1-1", "0001-1-1"):
    try:
        when(bad, now)
        raise AssertionError(bad)
    except ValueError:
        pass
old = int(save_visit({"id": "80", "created": "2020/5/6 7:08"}).split("v=")[1])
assert db.execute("SELECT created FROM visit WHERE id=?", (old,)).fetchone() == ("2020-05-06 07:08:00",)
assert [int(x) for x in re.findall(r"/p\?id=80&v=(\d+)&edit=1\">", patient_page({"id": "80"}))] == [old, pv]  # in its place on the timeline
# 20 minutes without an edit: closed, unless paid or with the nurse; an edit opens it again
at = lambda m, **c: db.execute(f"UPDATE visit SET edited = datetime('now', 'localtime', '-{m} minutes'){''.join(f', {k} = {x!r}' for k, x in c.items())} WHERE id=?", (old,))
assert "等待治疗" in visit_card(old)  # just written, though dated 2020
at(19); assert "等待治疗" in visit_card(old)
at(21); assert "已关闭·未结账" in visit_card(old) and "现金结账" in visit_card(old)
save_visit({"id": "80", "v": str(old), "note3": "x"}); assert "等待治疗" in visit_card(old)
at(99, iv_sent="2026-01-01 10:00"); assert "等待注射" in visit_card(old)
at(99, iv_done="2026-01-01 10:30"); assert "治疗中" in visit_card(old)
at(99, paid="2026-01-01 11:00"); assert "已完成" in visit_card(old)
# deleting a patient hides them, records kept
before = db.execute("SELECT COUNT(*) FROM visit WHERE patient_id = 1").fetchone()
delete_patient({"id": "1"})
try:
    patient_page({"id": "1"})
    raise AssertionError("deleted patient shown")
except KeyError:
    pass
assert db.execute("SELECT COUNT(*) FROM visit WHERE patient_id = 1").fetchone() == before  # every 病史 still there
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
# a 总量 without its own 单位剂量 (from before, or a 联合用药's): in the drug's if that comes out even, else in ones; never another 总量
from emr.pages.rx import split
assert split(2.25, 0.75) == (3, 0.75) and split(2, 0.75) == (2, 1) and split(12, None) == (12, 1) and split(0.1, 0.3) == (0.1, 1)
# a timeline box shows the 诊断, wherever it is in the note
from emr.pages.patient import preview
assert preview("主诉：咳嗽3天伴发热\n\n体格检查：咽红，双肺呼吸音清\n\n诊断：上感\n支气管炎") == "上感 支气管炎"
assert preview("主诉：咳嗽\n诊断：上感\n体格检查：咽红") == "上感"  # the old order
assert preview("主诉：咳嗽\n\n体格检查：\n\n诊断：") == "主诉：咳嗽 体格检查： 诊断：" and preview("随便写的") == "随便写的" and preview("") == ""
# a 处方 keeps the order of the form; fluids no longer offered stay readable, and selected where they were chosen
from emr.db import FLUIDS
with db:
    db.execute("INSERT INTO drug(id, name, unit, route, price) VALUES(90, '甲', 'g', 1, 1), (91, '乙', 'g', 1, 1), (92, '丙', 'g', 1, 1)")
    db.execute("INSERT INTO patient(id, name) VALUES(90, '序')")
v90 = int(save_visit({"id": "90", "t92": "on", "n92": "1", "f92": "2", "t90": "on", "n90": "1", "b90": "92", "t91": "on", "n91": "1", "f91": "4"}).split("v=")[1])
assert iv_lines(v90) == "10%葡萄糖 + 丙 1g + 甲 1g<br>5%葡萄糖氯化钠 + 乙 1g"
card = visit_card(v90); assert card.index("丙") < card.index("甲") < card.index("乙")
assert FLUIDS[:4] == ["0.9%氯化钠", "5%葡萄糖", "10%葡萄糖", "葡萄糖氯化钠"]  # stored by number: never renumbered
from emr.pages.rx import drug_row
assert "<option value=\"2\" hidden selected>" in drug_row(90, "甲", "", "g", 1, (1, 2, None, None, None)) and "<option value=\"3\" hidden>" in drug_row(90, "甲", "", "g", 1, None)
# the IV as bottles: swapped whole, 口服 stays where it is; the nurse sees the new order
from emr.pages.patient import swap_bottles
v91 = int(save_visit({"id": "90", "t92": "on", "n92": "1", "f92": "1", "m92": "250", "t90": "on", "n90": "1", "b90": "92", "t2": "on", "n2": "6", "t91": "on", "n91": "1"}).split("v=")[1])
cards = lambda: [(int(i), re.findall(r"<text[^>]*>([^<]*)", c), [n.strip() for n in re.findall(r"<li>([^<]+)", c)]) for i, c in re.findall(r"<div class=ivcard data-id=(\d+)(.*?)</ul>", visit_card(v91), re.S)]
first, second = (92, ["5%葡萄糖", "250ml"], ["丙", "甲"]), (91, ["默认", ""], ["乙"])
assert cards() == [first, second]
total = lambda: db.execute("SELECT COUNT(*), SUM(qty), MIN(id) > 0 FROM rx").fetchone()
before = total()
assert swap_bottles({"v": str(v91), "a": "92", "b": "91"}) == f"/p?id=90&v={v91}" and cards() == [second, first] and total() == before
assert iv_lines(v91) == "乙 1g<br>5%葡萄糖 250ml + 丙 1g + 甲 1g" and "<svg" not in iv_lines(v91)
assert [d for d, in db.execute("SELECT drug_id FROM rx WHERE visit_id=? ORDER BY id", (v91,))] == [91, 92, 2, 90]
for a, b in (("90", "91"), ("2", "91"), ("999", "91")):  # in another's bottle / not an IV / not there
    try:
        swap_bottles({"v": str(v91), "a": a, "b": b})
        raise AssertionError((a, b))
    except ValueError:
        pass
assert cards() == [second, first]
# bottles: the liquid is as high as its volume; one left to the nurse (默认) is dashed
from emr.pages.patient import bottle
high = lambda ml: float(re.search(r'class=liquid .*? height="([\d.]+)"', bottle("5%葡萄糖", ml))[1])
assert high("500ml") == 2 * high("250ml") == 5 * high("100ml") == 10 * high("50ml") and "dasharray" in bottle("默认", "") and "dasharray" not in bottle("5%葡萄糖", "250ml")
# an age goes up with the years: only the birth year is stored, also after 修改信息 is saved next year
from unittest.mock import patch
class NextYear(date):
    @classmethod
    def today(cls): return cls(date.today().year + 1, 1, 2)
aged = add_patient({"name": "龄", "age": "30"}).split("id=")[1]
assert "· 30岁 ·" in patient_page({"id": aged})
with patch("emr.ui.date", NextYear), patch("emr.pages.patient.date", NextYear):
    assert "· 31岁 ·" in patient_page({"id": aged}) and 'value="31"> 岁' in patient_page({"id": aged, "info": "1"})
    add_patient({"id": aged, "name": "龄", "age": "31"})
    assert "· 31岁 ·" in patient_page({"id": aged})
assert "· 30岁 ·" in patient_page({"id": aged})
# 默认量: a drug without an amount, charged as one 默认总量 (what its price is for)
from emr.pages.combo import combos, save_combo
from emr.pages.rx import drug_pickers
with db: db.execute("INSERT INTO drug(id, name, unit, route, price, dose, count) VALUES(95, '开', 'g', 1, 30, 0.5, 6), (96, '定', 'g', 1, 8, NULL, NULL)")
o = int(save_visit({"id": "90", "t95": "on", "u95": "1", "t96": "on", "n96": "2"}).split("v=")[1])
line = lambda: db.execute("SELECT qty, price FROM rx WHERE visit_id=? AND drug_id = 95", (o,)).fetchone()
assert line() == (0, 30) and "<td>默认量" in visit_card(o) and "现金结账 ¥46.00" in visit_card(o) and iv_lines(o) == "开 默认量<br>定 2g"
assert re.search(r"name=u95 [^>]*checked", patient_page({"id": "90", "v": str(o), "edit": "1"})) and not re.search(r"name=u96 [^>]*checked", patient_page({"id": "90", "v": str(o), "edit": "1"}))
assert "[95, 0.0, 0.5, null, null, null]" in patient_page({"id": "90"}).replace("[95, 0,", "[95, 0.0,")  # 使用上次相同处方
db.execute("UPDATE drug SET price = 36 WHERE id = 95"); assert "¥52.00" in visit_card(o)  # follows the price until paid ...
pay({"v": str(o), "method": "0"}); db.execute("UPDATE drug SET price = 99 WHERE id = 95"); assert line() == (0, 36) and "已结账（现金）¥52.00" in visit_card(o)  # ... then not
save_visit({"id": "90", "v": str(o), "rx": "1", "t95": "on", "u95": "1", "t96": "on", "n96": "2"}); assert line() == (0, 36) and "修改后合计" not in visit_card(o)
save_visit({"id": "90", "v": str(o), "rx": "1", "t95": "on", "n95": "2", "t96": "on", "n96": "2"}); assert line() == (1, 33) and "修改后合计 ¥49.00" in visit_card(o)  # 1g at today's price
save_combo({"name": "开方", "t95": "on", "u95": "1", "t96": "on", "n96": "1"}); assert [x[3] for x in combos() if x[1] == "开方"] == [107]
assert "开 默认量" in drug_pickers("x", {}, combos=True)
for bad in ({"t95": "on"}, {"t95": "on", "n95": "0"}):  # neither an amount nor 默认
    try:
        save_visit({"id": "90", **bad})
        raise AssertionError(bad)
    except (KeyError, ValueError):
        pass
# the same drug in two bottles: two lines, two charges, each in its bottle; swapped and re-saved without mixing them up
from emr.db import COPY, LINE
from emr.pages.nurse import bottles
two = str(92 + COPY)
f2 = {"id": "90", "rx": "1", "t90": "on", "n90": "1", "f90": "0", "t92": "on", "n92": "1", "b92": "90", "t91": "on", "n91": "1", "f91": "1", f"t{two}": "on", f"n{two}": "3", f"b{two}": "91"}
v2x = save_visit(f2).split("v=")[1]
inside = lambda: [[(k, a) for k, _, a in drugs] for _, drugs in bottles(int(v2x))]
assert inside() == [[(90, "1g"), (92, "1g")], [(91, "1g"), (92 + COPY, "3g")]]
swap_bottles({"v": v2x, "a": "90", "b": "91"}); assert inside() == [[(91, "1g"), (92 + COPY, "3g")], [(90, "1g"), (92, "1g")]]
html = patient_page({"id": "90", "v": v2x, "edit": "1"})
assert f"name=t{two} " in html and f"name=b{two} value=91" in html and f"name=t{92 + 2 * COPY} " in html.split("id=editivfind")[1].split("</tbody>")[0]  # and a third to be found
# a 自定价 联合用药 pays for the line it put in, not for one added by hand
with db:
    db.execute("INSERT INTO combo(id, name, price) VALUES(95, '定', 9)"); db.execute("INSERT INTO combo_drug(combo_id, drug_id, line, qty) VALUES(95, 92, 92, 3)")
covers = lambda: db.execute(f"SELECT {LINE}, covered FROM rx WHERE visit_id=? AND drug_id = 92 ORDER BY line", (v2x,)).fetchall()
save_visit({**f2, "v": v2x, "c95": "on", f"k{two}": "95"}); assert covers() == [(92, 0), (92 + COPY, 95)]
save_visit({**f2, "v": v2x, "c95": "on"}); assert covers() == [(92, 95), (92 + COPY, 0)]  # none says so: the first only
print("ok")
