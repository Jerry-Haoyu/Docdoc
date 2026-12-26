"""Nurse side, on the nurse's phone, two tabs. 输液队列: the IV queue (tap a card = IV set up; a red one first = 皮试 done) and its 历史 (the last 15:
撤回 puts one back, a tap opens the patient's 处方 so far, patient.nurse_records). 查询病人: the same for any patient.
Every IV set up shows a notification on the doctor's Mac."""
import json, subprocess, sys
from urllib.parse import urlencode

from ..db import FLUIDS, LINE, MARKS, ROUTES, RX_LINE, db, fluid_color, one
from ..search import match
from ..ui import age, dose, esc, num, page


def iv_queue():  # visits sent to the nurse and not set up yet: (visit id, patient id, name, minutes waited, 皮试 to do?, then the rest of who(): sex, dob, weight, 重症?)
    return db.execute("""SELECT v.id, p.id, p.name, CAST((julianday('now', 'localtime') - julianday(v.iv_sent)) * 1440 AS INT), v.skin IS 1, p.sex, p.dob, p.weight, v.intensive
        FROM visit v JOIN patient p ON p.id = v.patient_id
        WHERE v.iv_sent IS NOT NULL AND v.iv_done IS NULL AND v.paid IS NULL AND NOT v.deleted AND NOT p.deleted ORDER BY v.iv_sent""").fetchall()


HEAVY = "<span class=mark>重</span>"


def who(pid, name, sex, dob, weight, intensive):
    """王芳 女 34岁 60kg, then circles: a red 重 if 重症, and what 设置 has for their 药物过敏 and 基础疾病 (2型糖尿病 contains 糖尿病 -> 糖).
    An allergy 设置 has nothing for is still shown, as 敏."""
    marks = db.execute("""SELECT m.mark, m.color, m.kind FROM choice m JOIN choice d ON d.kind = CASE m.kind WHEN 'nurse_mark' THEN 'disease' ELSE 'allergy' END
        AND instr(d.name, m.name) JOIN patient_disease pd ON pd.choice_id = d.id WHERE m.kind IN ('nurse_mark', 'allergy_mark') AND NOT m.deleted AND pd.patient_id = ?
        GROUP BY m.kind, m.mark, m.color ORDER BY m.kind, MIN(m.id)""", (pid,)).fetchall()
    if db.execute("""SELECT 1 FROM patient_disease pd JOIN choice d ON d.id = pd.choice_id WHERE pd.patient_id = ? AND d.kind = 'allergy'
            AND NOT EXISTS (SELECT 1 FROM choice m WHERE m.kind = 'allergy_mark' AND NOT m.deleted AND instr(d.name, m.name))""", (pid,)).fetchone():
        marks.insert(0, ("敏", None, "allergy_mark"))
    facts = [esc(sex or ""), f"{age(dob)}岁" if dob else "", f"{num(weight)}kg" if weight else ""]
    return f'<b>{esc(name)}</b> <small>{" ".join(filter(None, facts))}</small> ' + (HEAVY + " " if intensive else "") + \
        "".join(f'<span class=mark style="--c:{color or MARKS[kind]}">{esc(m)}</span> ' for m, color, kind in marks)


def bottles(vid):
    """The IV bottles of a visit, in order: [fluid, [[line number, name, amount], ...]], several drugs if they are 同瓶; as HTML.
    fluid is "" unless the doctor chose one (默认 = the nurse decides)."""
    out = {}
    for d, n, m, qt, _, u, per, fl, ml, b in db.execute(f"""SELECT {LINE}, d.name, d.maker, rx.qty, {RX_LINE}, rx.fluid, rx.fluid_ml,
            COALESCE(rx.bottle, {LINE}) FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id
            WHERE rx.visit_id=? AND d.route = 1 ORDER BY rx.bottle IS NOT NULL, rx.id""", (vid,)):  # each bottle's first drug first
        fluid = " ".join(filter(None, (FLUIDS[fl] if fl is not None else "", f"{ml}ml" if ml else "")))
        out.setdefault(b, [fluid, []])[1].append([d, esc(n) + (f"（{esc(m)}）" if m else ""), dose(qt, u, per)])
    return list(out.values())


def iv_lines(vid):  # one line per bottle, a bar in its fluid's colour on the left, the fluid first: 0.9%氯化钠 250ml + 头孢 2g + 地塞米松 5mg
    return "".join(f'<span class=iv style="--bar:{fluid_color(fluid.split(" ")[0])}">{" + ".join([fluid] * bool(fluid) + [f"{n} {amount}" for _, n, amount in drugs])}</span>'
                   for fluid, drugs in bottles(vid))


SHOWN = "strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime', '-10 minutes')"  # how long the nurse is told of a change


def changed(vid, was):  # after saving a 处方, was = its bottles before: if the nurse has it, tell them, see changes()
    if bottles(vid) != was:  # several changes before the nurse has seen one: told together
        db.execute(f"""UPDATE visit SET iv_was = CASE WHEN iv_changed > {SHOWN} THEN iv_was ELSE ? END,
            iv_changed = strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime') WHERE id=? AND iv_sent IS NOT NULL AND paid IS NULL""", (json.dumps(was), vid))


def difference(was, now):  # two results of bottles() -> what changed, a line each: 药品, 溶媒, 同瓶, 顺序
    flat = lambda bs: {d: (n, amount, fluid, {x for x, *_ in drugs}) for fluid, drugs in bs for d, n, amount in drugs}
    old, new = flat(was), flat(now)
    kept = [d for d in old if d in new]
    drugs = [f"加 {n} {a}" for d, (n, a, *_) in new.items() if d not in old] + [f"去掉 {n}" for d, (n, *_) in old.items() if d not in new] + \
        [f"{new[d][0]} {old[d][1]} → {new[d][1]}" for d in kept if old[d][1] != new[d][1]]
    fluids = []
    for fluid, inside in now:
        if other := next((d for d, *_ in inside if d in old and old[d][2] != fluid), None):  # once per bottle
            fluids.append(f"{new[other][0]} {old[other][2] or '默认'} → {fluid or '默认'}")
    return [f"{what}：{'；'.join(x)}" for what, x in (
        ("改了药品", drugs), ("改了溶媒", fluids),
        ("改了同瓶", ["请看新的配法"] * any(old[d][3] & {*kept} != new[d][3] & {*kept} for d in kept)),
        ("改了顺序", ["请看新的顺序"] * (kept != [d for d in new if d in old]))) if x]


def changes():  # at the bottom of the nurse's page: 处方 changed after they were sent; until tapped, or for 10 minutes
    out = ""
    for vid, name, at, was, sent in db.execute(f"""SELECT v.id, p.name, v.iv_changed, v.iv_was, v.iv_sent FROM visit v JOIN patient p ON p.id = v.patient_id
            WHERE v.iv_changed > {SHOWN} AND v.paid IS NULL AND NOT v.deleted AND NOT p.deleted ORDER BY v.iv_changed""").fetchall():
        now = bottles(vid)
        what = difference(json.loads(was), now) if sent and now else ["已取消静脉注射"]
        if what:  # not if it was changed back
            out += f"""<button class=toast formaction=/iv/seen name=seen value="{vid} {at}"><b>医生修改了 {esc(name)} 的处方（{at[11:16]}）</b>
                <br>{"<br>".join(what)}<br><small>点击关闭</small></button>"""
    return f"<div class=toasts>{out}</div>" if out else ""


def seen(f):  # POST /iv/seen: a message tapped; not if the 处方 was changed again meanwhile
    vid, at = f["seen"].split(" ", 1)
    with db:
        db.execute("UPDATE visit SET iv_changed = NULL, iv_was = NULL WHERE id=? AND iv_changed=?", (int(vid), at))
    return "/nurse"


def skin_drugs(vid):  # the IV drugs to test, names only: the amounts come with the orange card
    return "、".join(esc(n) + (f"（{esc(m)}）" if m else "") for n, m in db.execute(
        "SELECT d.name, d.maker FROM rx JOIN drug d ON d.id = rx.drug_id WHERE rx.visit_id=? AND d.route = 1 ORDER BY rx.id", (vid,)))


def other_lines(vid):  # the drugs that are no IV, one a line: 口服｜布洛芬 6粒
    return "".join(f'<span class=iv style="--bar:#9ca3af">{ROUTES[route]}｜{esc(n)}{f"（{esc(m)}）" if m else ""} {dose(qt, u, per)}</span>' for n, m, qt, route, _, u, per in db.execute(
        f"""SELECT d.name, d.maker, rx.qty, d.route, {RX_LINE} FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id
        WHERE rx.visit_id=? AND d.route != 1 ORDER BY rx.id""", (vid,)))


def tabs(at):
    return "<nav class=panels>" + "".join(f'<a{" class=now" if url == at else ""} href="{url}">{title}</a>' for url, title in (("/nurse", "💉 输液队列"), ("/nurse/search", "🔍 查询病人"))) + "</nav>"


def nurse_page(q):
    # A red card's tap has its own address: sent twice, it cannot also count as 配置完成. It asks first: 历史 can take back an IV, not a 皮试
    cards = "".join(f'''<button class="card wait skin" formaction=/iv/skin name=v value={vid} data-name="{esc(name)}" onclick="return confirm(this.dataset.name + '：皮试通过（阴性）？')">{who(pid, name, *rest)}<small>已等{mins}分钟</small>
        <p>皮试｜{skin_drugs(vid)}</p><small>点击：皮试通过（阴性），可以配置</small></button>''' if skin else f'''<button class="card wait" name=v value={vid}>{who(pid, name, *rest)}<small>已等{mins}分钟</small>
        <p>{iv_lines(vid)}</p><small>点击：配置完成，开始输液</small></button>''' for vid, pid, name, mins, skin, *rest in iv_queue())
    return page(f'''<body class=nurse>{tabs("/nurse")}<div class=head><h2>等待输液</h2><a href=/nurse/history><button class=gray>历史</button></a></div>
        <form method=post action=/iv><div id=live>{cards or "<div class=card>暂无等待注射的病人</div>"}{changes()}</div></form>''', refresh=True, title="护士站")


def history_page(q):  # GET /nurse/history: the last 15 IVs set up, newest first
    rows = db.execute("""SELECT v.id, v.iv_done, v.paid, p.id, p.name, p.sex, p.dob, p.weight, v.intensive FROM visit v JOIN patient p ON p.id = v.patient_id
        WHERE v.iv_done IS NOT NULL AND NOT v.deleted AND NOT p.deleted ORDER BY v.iv_done DESC LIMIT 15""").fetchall()
    cards = "".join(f'''<div class="card tap"><div class=head><a class=row href="/nurse/patient?id={patient[0]}&v={vid}">{who(*patient)}<small>{done[5:16]} 开始输液</small></a>
        {"<small>已结账</small>" if paid else f"<button class=orange name=v value={vid}>撤回</button>"}</div><p>{iv_lines(vid)}</p><small>点击：看以前的处方</small></div>'''
                    for vid, done, paid, *patient in rows)
    return page(f'''<body class=nurse>{tabs("/nurse")}<div class=head><h2>历史</h2><a class=back href=/nurse><button class=gray>← 返回</button></a></div>
        <form method=post action=/iv/undo>{cards or "<div class=card>还没有记录</div>"}</form>''', title="护士站")


def plain(name, sex, dob):  # who() without the medical part: only what tells two patients of the same name apart
    return f'<b>{esc(name)}</b> <small>{esc(sex or "")} {f"{age(dob)}岁" if dob else ""}</small>'


def search_page(q):  # GET /nurse/search?q=: any patient, waiting or not; the best 20. findRecords() in app.js asks again while typing
    # No login here: found by name only, not by phone, or the numbers could be tried out
    text = q.get("q", "").strip()
    ids = json.loads(match({"kind": "names", "q": text})[0])[:20] if text else []
    found = "".join(f'''<div class="card tap"><a class=row href="/nurse/patient?id={i}&{esc(urlencode({"q": text}))}">{plain(*one("SELECT name, sex, dob FROM patient WHERE id=?", (i,)))}</a></div>''' for i in ids)
    return page(f'''<body class=nurse>{tabs("/nurse/search")}<form action=/nurse/search><input class=search type=search name=q value="{esc(text)}" placeholder="🔍 姓名 / 拼音 / 首字母"
        autocomplete=off oninput="findRecords(this)"></form><div id=found>{found or ("<div class=card>没有找到</div>" if text else "")}</div>''', title="护士站")


def notify(vid, title):  # a notification on the doctor's Mac: title + the patient's name
    if sys.platform != "darwin":  # ponytail: Mac only; on Windows the nurse panel on the home page still updates live
        return
    name, = db.execute("SELECT name FROM patient JOIN visit ON visit.patient_id = patient.id WHERE visit.id=?", (vid,)).fetchone()
    subprocess.run(["osascript", "-e", "on run a", "-e", "display notification (item 1 of a) with title (item 2 of a)",
                    "-e", "end run", name, title])


def skin_done(f):  # POST /iv/skin: tapped a red card: 皮试 passed, the card turns orange
    vid = int(f["v"])
    with db:
        cur = db.execute("UPDATE visit SET skin = 2 WHERE id=? AND skin = 1 AND iv_sent IS NOT NULL", (vid,))
    if cur.rowcount:
        notify(vid, "皮试通过，等待注射")
    return "/nurse"


def iv_done(f):  # POST /iv: tapped a card
    vid = int(f["v"])
    with db:
        cur = db.execute("""UPDATE visit SET iv_done = datetime('now', 'localtime')
            WHERE id=? AND iv_sent IS NOT NULL AND iv_done IS NULL AND skin IS NOT 1""", (vid,))
    if cur.rowcount:
        notify(vid, "输液已开始")
    return "/nurse"


def iv_undo(f):  # POST /iv/undo (撤回): back in the queue, e.g. tapped by mistake
    vid = int(f["v"])
    with db:
        cur = db.execute("UPDATE visit SET iv_done = NULL WHERE id=? AND iv_done IS NOT NULL AND paid IS NULL", (vid,))
    if cur.rowcount:
        notify(vid, "护士撤回：重新等待注射")
    return "/nurse"
