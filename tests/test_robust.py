"""Check that missing, blank or nonsense fields never break the server:  python3 -m tests.test_robust   (in-memory database)
Every page and form is sent over HTTP as the browser would, then again with each field left out, empty or garbage: the answer
must be a page, a redirect to a page that works, or a 400 that changed nothing. Then every optional column is set to NULL.
A new page or form must be added to GETS / POSTS below (checked)."""
import base64, http.client, os, tempfile, threading, urllib.error, urllib.parse, urllib.request
from pathlib import Path

os.environ["EMR_DB"] = ":memory:"
from emr import __main__ as app
from emr.db import db
from emr.pages import nurse

nurse.notify = lambda vid, title: None  # no real Mac notifications in a test
app.Handler.log_message = lambda *a: None
app.LOGIN = Path(tempfile.mkdtemp()) / "login.txt"
app.LOGIN.write_text("doctor\npw\n")
AUTH = {"Authorization": "Basic " + base64.b64encode(b"doctor:pw").decode()}
srv = app.server(0)  # any free port
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"

with db:
    db.executescript("""
    INSERT INTO patient(id, name) VALUES(1, '王芳'), (2, '没有病史');
    INSERT INTO choice(id, kind, name) VALUES(10, 'surgery', '清创缝合'), (11, 'disease', '高血压'), (12, 'allergy', '青霉素');
    INSERT INTO patient_disease(patient_id, choice_id) VALUES(1, 11);
    INSERT INTO choice(id, kind, name) VALUES(90, 'disease_class', '心血管');
    INSERT INTO patient_history VALUES(1, '药物史', '青霉素');
    INSERT INTO drug(id, name, maker, unit, route, price, cost, note, dose, count) VALUES(1, '头孢', '厂', 'g', 1, 10, 5, '说明', 0.75, 3),
        (2, '布洛芬', NULL, '', 0, 1, NULL, NULL, NULL, NULL), (3, '地塞米松', NULL, 'mg', 1, 1, NULL, NULL, NULL, 5);
    INSERT INTO combo(id, name, group_id, price, fee) VALUES(1, '炎1', 1, NULL, 5), (2, '牙1', NULL, 200, 0), (3, '空的', NULL, NULL, 0);
    INSERT INTO combo_drug(combo_id, drug_id, line, qty, fluid, fluid_ml) VALUES(1, 1, 1, 2, 1, 250), (1, 2, 2, 6, NULL, NULL), (2, 2, 2, 6, NULL, NULL);
    INSERT INTO visit(id, patient_id, note, site, cause, temp, bp_sys, bp_dia) VALUES(1, 1, '主诉：咳嗽', '皮肤', '感染性', 37, 120, 80);
    INSERT INTO visit(id, patient_id, iv_sent) VALUES(2, 1, datetime('now', 'localtime'));
    INSERT INTO visit(id, patient_id, iv_sent, iv_done) VALUES(3, 1, datetime('now', 'localtime'), datetime('now', 'localtime'));
    INSERT INTO visit(id, patient_id, iv_sent, iv_done, paid, pay_method) VALUES(4, 1, datetime('now'), datetime('now'), datetime('now'), 1);
    INSERT INTO vital(visit_id, at, temp, bp_sys, bp_dia) VALUES(1, '2025-03-05 14:30', 37, 120, 80);
    INSERT INTO photo(id, visit_id, mime, data) VALUES(1, 1, 'image/jpeg', x'ff');
    INSERT INTO visit_combo VALUES(1, 2, '牙1', 200), (1, 99, '删了的', 10);
    INSERT INTO op(visit_id, choice_id, price) VALUES(1, 10, 80);""")
    for v in (1, 2, 3, 4):
        db.execute("INSERT INTO rx(visit_id, drug_id, qty, price, unit, dose, fluid, fluid_ml) VALUES(?, 1, 1.5, 10, 'g', 0.75, 0, 250)", (v,))
        db.execute("INSERT INTO rx(visit_id, drug_id, qty, price, unit, bottle) VALUES(?, 3, 5, 1, 'mg', 1)", (v,))
        db.execute("INSERT INTO rx(visit_id, drug_id, qty, price, covered) VALUES(?, 2, 6, 1, 2)", (v,))
start = db.serialize()

GETS = {"/": [{"weeks": "8", "page": "2"}, {"page": "3"}], "/station": [{}], "/queue": [{}], "/patients": [{"q": "w"}], "/p": [{"id": "1", "v": "1", "edit": "1"}, {"id": "1", "v": "4", "edit": "1"},
        {"id": "1", "info": "1"}, {"id": "2"}, {"name": "张伟"}, {}], "/drug": [{"id": "1"}], "/drugs": [{}], "/drug/row": [{"id": "1"}, {"id": "2"}],
        "/settings": [{"add": "disease", "class": "90"}, {"tab": "misc"}], "/nurse": [{}], "/nurse/history": [{}], "/nurse/patient": [{"id": "1", "v": "3"}, {"id": "1", "q": "w"}], "/nurse/search": [{"q": "w"}], "/match": [{"kind": k, "q": "t"} for k in ("patients", "drugs", "surgeries", "disease", "allergy", "combos", "rx", "address", "origin")],
        "/combo": [{"id": "1"}, {"id": "3"}, {"id": "1", "p": "1", "v": "1", "edit": "1"}], "/combos": [{}], "/camera": [{"ok": "1"}], "/photos": [{"v": "1"}], "/img": [{"id": "1"}]}
VISIT = {"id": "1", "created": "2025-3-5 14:30", "rx": "1", "site": "皮肤", "note0": "咳嗽", "note1": "三天", "note2": "咽红", "note3": "上感", "vital1": "2025-03-05 14:30 bp_sys=120 bp_dia=80", "temp": "38", "pulse": "90", "spo2": "98", "glucose": "5", "bp_sys": "120",
         "bp_dia": "80", "t1": "on", "n1": "2", "d1": "0.5", "f1": "1", "m1": "250", "t3": "on", "n3": "5", "b3": "1", "t2": "on", "n2": "6",
         "c1": "on", "c2": "on", "o10": "on", "p10": "80"}
DRUG = {"name": "新药", "route": "静脉注射", "maker": "厂", "price": "2", "cost": "1", "unit": "g", "dose": "0.5", "count": "2", "note": "说明"}
COMBO = {"name": "新", "group": "1", "mode": "custom", "price": "10", "fee": "5", "t1": "on", "n1": "2", "d1": "0.5", "t3": "on", "n3": "5", "b3": "1", "f1": "1", "m1": "250"}
POSTS = {"/patient": [{"name": "新", "sex": "女", "dob": "2000-01-02", "phone": "1", "address": "a", "weight": "60", "height": "170", "origin": "b", "job": "c", "employer": "d"}, {"id": "1", "name": "改", "age": "30"}],
         "/patient/delete": [{"id": "1"}], "/patient/history": [{"id": "1", "kind": "家族史", "text": "无"}],
         "/visit": [VISIT, {**{k: v for k, v in VISIT.items() if k != "n1"}, "u1": "1"}, {**VISIT, "v": "1"}, {"id": "1", "v": "4", "note3": "结账后"}, {**VISIT, "v": "4"}], "/visit/delete": [{"v": "1"}], "/vitals": [{"v": "1", "temp": "37.5", "vital1": "2025-03-05 14:30 bp_sys=120 bp_dia=80"}],
         "/disease/care": [{"id": "1", "c": "11", "therapy": "氨氯地平 5mg"}], "/disease": [{"id": "1", "kind": "allergy", "c": "12"}, {"id": "1", "kind": "disease", "none": "1"}, {"id": "1", "kind": "disease", "del": "11"}],
         "/send_iv": [{"v": "1", "skin": "1"}], "/iv/order": [{"v": "1", "a": "1", "b": "1"}], "/pay": [{"v": "1", "method": "0"}, {"v": "4", "settle": "1"}], "/iv": [{"v": "2"}], "/iv/skin": [{"v": "2"}], "/iv/undo": [{"v": "3"}], "/iv/seen": [{"seen": "2 2026-01-01 10:00:00.000"}],
         "/drug": [DRUG, {**DRUG, "id": "1"}, {**DRUG, "row": "1"}], "/drug/delete": [{"id": "1"}],
         "/drug/defaults": [{"id": "1", "unit": "mg", "dose": "2", "count": "3"}],
         "/combo": [COMBO, {**COMBO, "id": "1", "mode": "sum"}, {**COMBO, "id": "1", "new": "1", "p": "1", "v": "1"}], "/combo/delete": [{"id": "1"}],
         "/settings": [{"kind": "disease", "name": "新"}, {"kind": "disease", "del": "11"}, {"kind": "disease", "id": "11", "class": "90"}, {"kind": "disease", "name": "新", "class": "90"}, {"kind": "nurse_mark", "name": "高血压", "mark": "高"}, {"kind": "allergy_mark", "name": "青霉素", "mark": "青", "color": "#112233"}], "/settings/flow": [{"flow": "2.5"}], "/settings/keys": [{"home": "Alt+KeyJ", "back": "F2", "older": "F3", "newer": "F4", "left": "F5", "right": "F6", "save": "Alt+KeyS"}, {"reset": "1"}], "/settings/colors": [{"c0": "#ff0000", "c4": "#00ff00"}], "/settings/clinic": [{"address": "某地", "lat": "39", "lon": "116"}],
         "/photo/delete": [{"id": "1"}]}
assert set(GETS) == set(app.GET) and set(POSTS) | {"/photo"} == set(app.POST), "add the new page or form to this test"
GARBAGE = ["", "   ", "abc", "-1", "0", "999", "1.5", "nan", "inf", "1e999", "9" * 30, "<script>'\"&", "💊", "\x00"]
PAGES = ["/", "/station", "/queue", "/drugs", "/combos", *(f"/settings?tab={t}" for t in ("drugs", "conditions", "nurse", "misc")), "/nurse", "/nurse/history", "/nurse/search?q=w", "/camera", "/match?kind=rx&q=t"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


opener = urllib.request.build_opener(NoRedirect)


def ask(path, data=None, ctype="application/x-www-form-urlencoded"):  # -> (status, where to go next, body)
    try:
        with opener.open(urllib.request.Request(BASE + path, data, {**AUTH, **({"Content-Type": ctype} if data is not None else {})}), timeout=10) as r:
            return r.status, None, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read()
    except (OSError, http.client.HTTPException) as e:  # the handler crashed: no answer at all
        return type(e).__name__, None, b""


def dump():
    return list(db.iterdump())


def variants(form):  # as it is, then each field left out / empty / garbage, then with a field nobody knows
    yield "complete", form
    for k in form:
        yield f"no {k}", {a: b for a, b in form.items() if a != k}
        for bad in GARBAGE:
            yield f"{k}={bad[:12]!r}", {**form, k: bad}
    yield "unknown field", {**form, "undefined": "undefined", "t999": "on", "t": "on"}
    yield "nothing", {}


problems = []


def works(paths, why):
    for p in paths:
        status, _, body = ask(p)
        if status != 200 or b"Traceback" in body:
            problems.append(f"{why}: then GET {p} -> {status}")


def patient_pages():
    return [f"{page}?id={p}{more}" for p, in db.execute("SELECT id FROM patient WHERE NOT deleted") for page, more in (("/p", ""), ("/p", "&info=1"), ("/nurse/patient", ""))] + \
        [f"/p?id={p}&v={v}&edit=1" for p, v in db.execute("SELECT patient_id, v.id FROM visit v JOIN patient p ON p.id = patient_id WHERE NOT v.deleted AND NOT p.deleted")] + \
        [f"/drug?id={d}" for d, in db.execute("SELECT id FROM drug")] + [f"/combo?id={c}" for c, in db.execute("SELECT id FROM combo")]


works(PAGES + patient_pages(), "at the start")
for path, forms in GETS.items():
    for form in forms:
        for what, f in variants(form):
            status, *_ = ask(path + "?" + urllib.parse.urlencode(f))
            if status not in ((200,) if what == "complete" else (200, 400)):
                problems.append(f"GET {path} {what} -> {status}")
for path, forms in POSTS.items():
    for form in forms:
        for what, f in variants(form):
            db.deserialize(start)
            before = dump()
            status, to, _ = ask(path, urllib.parse.urlencode(f).encode())
            if status not in ((303,) if what == "complete" else (303, 400)):
                problems.append(f"POST {path} {what} -> {status}")
            if status != 303:
                if dump() != before:
                    problems.append(f"POST {path} {what} -> {status}, but something was saved")
            else:
                works([to] + (PAGES + patient_pages() if dump() != before else []), f"POST {path} {what}")
# not forms at all, and forms in the wrong encoding
part = '--x\r\nContent-Disposition: form-data; name="{}"{}\r\n{}\r\n{}\r\n'
photo = lambda v, mime="image/jpeg": (part.format("v", "", "", v) + part.format("photo", '; filename="a"', f"Content-Type: {mime}\r\n", "xx") + "--x--\r\n").encode()
multi = "multipart/form-data; boundary=x"
db.deserialize(start)
assert ask("/photo", photo("1"), multi)[:2] == (303, "/camera?ok=1") and db.execute("SELECT COUNT(*) FROM photo").fetchone() == (2,)
before = dump()
for what, path, data, ctype in [("no such 病史", "/photo", photo("999"), multi), ("not a picture", "/photo", photo("1", "text/html"), multi),
        ("no fields", "/photo", b"--x--\r\n", multi), ("no boundary", "/photo", photo("1"), "multipart/form-data"), ("no 病史", "/photo", photo(""), multi),
        ("not multipart", "/photo", b"v=1&photo=1", "application/x-www-form-urlencoded"), ("multipart", "/patient/history", photo("1"), multi),
        ("not utf-8", "/patient", b"name=\xff\xfe", "application/x-www-form-urlencoded"), ("not utf-8", "/patient", b"\xff\xfe", "application/x-www-form-urlencoded")]:
    status, to, _ = ask(path, data, ctype)
    if status not in (303, 400) or status == 400 and dump() != before:
        problems.append(f"POST {path} {what} -> {status}")
    elif status == 303:
        works([to] + PAGES, f"POST {path} {what}")
assert ask("/nothing")[0] == 404 and ask("/nothing", b"")[0] == 404
# every optional column NULL, one at a time and then all of them
db.deserialize(start)
optional = [(t, c) for t, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            for _, c, _, notnull, _, pk in db.execute(f"PRAGMA table_info({t})").fetchall() if not notnull and not pk]
for t, c in optional:
    db.deserialize(start)
    with db:
        db.execute(f"UPDATE {t} SET {c} = NULL")
    works(PAGES + patient_pages(), f"{t}.{c} NULL")
with db:
    for t, c in optional:
        db.execute(f"UPDATE {t} SET {c} = NULL")
works(PAGES + patient_pages(), "all NULL")
# wrong, not just missing: refused, never quietly ignored
db.deserialize(start)
for path, f in [("/drug", {**DRUG, "id": "999"}), ("/drug", {**DRUG, "price": "inf"}), ("/drug", {**DRUG, "cost": "nan"}), ("/disease", {"id": "999", "c": "11"})]:
    if ask(path, urllib.parse.urlencode(f).encode())[0] != 400:
        problems.append(f"POST {path} {f} accepted")
# a bug in a page still gets an answer (not a dead connection), and the next request works
import contextlib, io
page, app.GET["/nurse"] = app.GET["/nurse"], lambda q: None + 1
with contextlib.redirect_stderr(io.StringIO()) as log:
    assert ask("/nurse")[0] == 500 and "TypeError" in log.getvalue()
app.GET["/nurse"] = page
assert ask("/nurse")[0] == 200
srv.shutdown()
assert not problems, f"{len(problems)} problems:\n" + "\n".join(problems)
print("ok")
