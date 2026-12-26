"""Check the clinic address setting:  python3 -m tests.test_settings   (uses an in-memory database)"""
import os

os.environ["EMR_DB"] = ":memory:"
from emr.db import setting
from emr.pages.patient import patient_form as new_patient_form
from emr.pages import settings
from emr.pages.settings import PANELS, save_clinic

settings_page = lambda q: settings.settings_page(q) if q else "".join(settings.settings_page({"tab": t}) for t in PANELS)  # {}: every panel
# each setting in its own panel
for tab, has in {"drugs": ["<h3>输液溶媒颜色", "<h3>输液速度", "<h3>联合用药分类", "<h3>简单普通外科手术", "id=drows", "id=crows", "id=newdrug", "id=newcombo"],
                 "conditions": ["<h3>基础疾病<", "<h3>药物过敏"], "nurse": ["<h3>护士站提示", "<h3>护士站过敏提示"], "misc": ["<h3>医院地址", "<h3>⌨ 快捷键"]}.items():
    assert [t for t in PANELS for x in has if x in settings_page({"tab": t})] == [tab] * len(has), tab
assert "id=drows" in settings.settings_page({}) and "<h3>药物过敏" in settings_page({"add": "allergy"})

assert setting("clinic_address") == ""
save_clinic({"address": '北京市朝阳区建国路 "</script>', "lat": "39.9066", "lon": "116.4806"})
assert setting("clinic_lat") == "39.9066"
assert "<div class=addrmap" not in new_patient_form() and "onchange=\"locate" not in new_patient_form()  # no map of a patient's address
html = settings_page({})
assert "showMap(" in html and "</script>\"" not in html and "&quot;&lt;/script&gt;" in html  # the address is escaped
save_clinic({"address": "某地"})  # not found on the map: no position
for bad in ({"lat": "999", "lon": "0"}, {"lon": "0"}, {"lat": "1", "lon": '"><script>alert(1)</script>'}, {"lat": "nan", "lon": "0"}):
    try:
        save_clinic({"address": "x", **bad})  # out of range / one without the other / not a number
        raise AssertionError(bad)
    except ValueError:
        pass
assert setting("clinic_lon") == ""  # nothing was stored
# 基础疾病 in user-made classes: shown class by class in the patient's search box, 未分类 last; no classes, no headings
import json, re
from emr.db import db
from emr.pages.patient import choices, edit_diseases
from emr.pages.settings import save_settings
from emr.search import match
db.execute("INSERT INTO patient(id, name) VALUES(1, 'a')")
for n in ("高血压", "哮喘", "痛风"): save_settings({"kind": "disease", "name": n})
ids = dict(db.execute("SELECT name, id FROM choice WHERE kind = 'disease'"))
listed = lambda: re.findall(r"<tr class=class[^>]*><td>([^<]+)|name=c value=\d+>([^<]+)</button>", choices(1, "disease", "基础疾病"))
assert [b for _, b in listed()] == ["哮喘", "痛风", "高血压"]
for n in ("心血管<", "呼吸"): save_settings({"kind": "disease_class", "name": n})
heart, lung = (i for i, in db.execute("SELECT id FROM choice WHERE kind = 'disease_class' ORDER BY id"))
save_settings({"kind": "disease", "id": str(ids["高血压"]), "class": str(heart)}); save_settings({"kind": "disease", "id": str(ids["哮喘"]), "class": str(lung)})
save_settings({"kind": "disease", "name": "冠心病", "class": str(heart)})
assert ["".join(x) for x in listed()] == ["心血管&lt;", "冠心病", "高血压", "呼吸", "哮喘", "未分类", "痛风"]
assert f"<option value=\"{heart}\" selected>心血管&lt;" in settings_page({})
found = lambda q: json.loads(match({"kind": "disease", "q": q})[0])
assert found("gxy")[0] == ids["高血压"] and ids["高血压"] in found("心血管") and len(found("心血管")) == 2  # by pinyin; by class
assert edit_diseases({"id": "1", "kind": "disease", "c": str(ids["高血压"])}) == f"/p?id=1&add=disease&care={ids['高血压']}" and "高血压" not in ["".join(x) for x in listed()]
save_settings({"kind": "disease_class", "del": str(lung)}); assert ["".join(x) for x in listed()] == ["心血管&lt;", "冠心病", "未分类", "哮喘", "痛风"]
save_settings({"kind": "disease", "id": str(ids["哮喘"])}); assert db.execute("SELECT class_id FROM choice WHERE id=?", (ids["哮喘"],)).fetchone() == (None,)
n = lambda: db.execute("SELECT COUNT(*) FROM choice").fetchone()[0]
before = n()
assert save_settings({"kind": "disease", "name": " 痛风 ", "class": str(heart)}) == f"/settings?add=disease&class={heart}" and n() == before  # there already
page = settings_page({"add": "disease", "class": str(heart)}); assert page.count("autofocus placeholder=") == 1 and "⊕ 添加" not in page
try:
    save_settings({"kind": "disease", "name": "  "})
    raise AssertionError("blank name")
except ValueError:
    pass
for bad in ({"id": str(ids["哮喘"]), "class": "999"}, {"id": str(ids["哮喘"]), "class": str(ids["痛风"])}, {"id": "999", "class": str(heart)}):
    try:
        save_settings({"kind": "disease", **bad})
        raise AssertionError(bad)
    except KeyError:
        pass
# 设置's tree: each class with its own diseases and its own box
def tree(q={}):
    return {re.search(r"<summary>(.*?) <small>", d)[1]: (d.startswith(" open"), re.findall(r"value=\d+>\s+(\S+) <select", d)) for d in settings_page(q).split("<details class=tree")[1:]}
assert tree() == {"心血管&lt;": (False, ["冠心病", "痛风", "高血压"]), "未分类": (False, ["哮喘"])}  # 痛风 was 未分类: adding it in a class moved it
skin = int(save_settings({"kind": "disease_class", "name": "皮肤"}).split("class=")[1])  # a new class: open, ready for its diseases
assert tree({"add": "disease", "class": str(skin)})["皮肤"] == (True, [])
assert save_settings({"kind": "disease", "name": "痛风", "class": str(skin)}) == f"/settings?add=disease&class={heart}"  # in another class: shown there, not moved
assert save_settings({"kind": "disease", "id": str(ids["哮喘"]), "class": str(skin)}) == f"/settings?add=disease&class={skin}" and tree()["皮肤"][1] == ["哮喘"]
assert save_settings({"kind": "disease", "del": str(ids["哮喘"])}) == f"/settings?add=disease&class={skin}" and tree()["皮肤"][1] == []
assert save_settings({"kind": "disease_class", "del": str(heart)}) == "/settings?add=disease" and tree({"add": "disease"})["未分类"] == (True, ["冠心病", "痛风", "高血压"])
# 护士站提示: a character for a condition; the shortcuts
from emr.pages.settings import save_keys
save_settings({"kind": "nurse_mark", "name": "高血压", "mark": "高"}); save_settings({"kind": "nurse_mark", "name": "高血压", "mark": "压"})
assert db.execute("SELECT mark FROM choice WHERE kind = 'nurse_mark' AND NOT deleted ORDER BY id").fetchall() == [("糖",), ("前",), ("压",)] and "高血压 → 压" in settings_page({})
other = {"older": "F3", "newer": "F4", "left": "F5", "right": "F6", "save": "Double+Enter"}
save_keys({"home": "Meta+Shift+KeyH", "back": "F2", **other}); assert '"home": "Meta+Shift+KeyH", "back": "F2"' in settings_page({})
for bad in ({"home": "KeyH", "back": "F2"}, {"home": "Shift+KeyH", "back": "F2"}, {"home": "F2", "back": "F2"}, {"home": "Alt+</script>", "back": "F2"}, {"home": "Alt+KeyH"}, {"home": "Double+Enter", "back": "F2", "save": "F7"}, {"home": "F1", "back": "F2", "save": "Enter"}):
    try: save_keys({**other, **bad}); raise AssertionError(bad)
    except (ValueError, KeyError): pass
assert '"home": "Meta+Shift+KeyH"' in settings_page({}); save_keys({"reset": "1"}); assert '"home": "Meta+ArrowLeft"' in settings_page({})
assert save_settings({"kind": "nurse_mark", "del": "999"}) == "/settings?tab=nurse" and save_settings({"kind": "surgery", "del": "999"}) == "/settings?tab=drugs"
try: settings_page({"tab": "x"}); raise AssertionError("no such panel")
except KeyError: pass
# 体重: optional, a plausible number
from emr.pages.patient import add_patient, patient_page
p = add_patient({"name": "重", "weight": "3.25"}).split("=")[1]; assert "体重：3.25kg" in patient_page({"id": p}) and 'value="3.25"' in patient_page({"id": p, "info": "1"})
for bad in ("0.4", "301", "nan", "x"):
    try: add_patient({"id": p, "name": "重", "weight": bad}); raise AssertionError(bad)
    except ValueError: pass
add_patient({"id": p, "name": "重"}); assert "体重： ·" in patient_page({"id": p})
# the IV fluids' colours: on the bottle, in the main page's 护士站 and on the nurse's phone
from emr.pages.nurse import nurse_page
from emr.pages.patient import save_visit, send_iv, visit_card
from emr.pages.portal import station
from emr.pages.settings import save_colors
db.execute("INSERT INTO drug(id, name, unit, route) VALUES(70, '甲', 'g', 1), (71, '乙', 'g', 1)")
v = save_visit({"id": p, "t70": "on", "n70": "1", "f70": "4", "m70": "250", "t71": "on", "n71": "1"}).split("v=")[1]; send_iv({"v": v})
colors = lambda: [re.findall(r'(?:--bar:|class=fluidbar .*?fill=")(#\w+)', page) for page in (visit_card(v), station({}), nurse_page({}))]
assert colors() == [["#db2777", "#9ca3af"]] * 3  # 默认: gray
save_colors({"c4": "#123456"}); assert colors() == [["#123456", "#9ca3af"]] * 3 and 'name=c4 value="#123456"' in settings_page({}) and "name=c2" not in settings_page({})
for bad in ({"c4": "red"}, {"c4": '#12345"'}, {"c9": "#123456"}, {}):
    try: save_colors(bad); raise AssertionError(bad)
    except ValueError: pass
print("ok")
