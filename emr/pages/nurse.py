"""Nurse side, on the nurse's phone: the IV queue (swipe a card right = IV set up; a red one first = 皮试 done; tap it = the patient's 病史,
patient.nurse_records), and 历史 (the last 15, 撤回 puts one back). Every swipe shows a notification on the doctor's Mac."""
import json, subprocess, sys

from ..db import FLUIDS, LINE, MARKS, RX_LINE, db, fluid_color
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


def nurse_page(q):
    # The button lies under the card, a swipe uncovers and presses it (app.js). A red card's has its own address: sent twice, it cannot also count as 配置完成
    cards = "".join(f'''<div class=swipe><button formaction=/iv/skin name=v value={vid}>✓ 皮试通过</button><a class="card wait skin" draggable=false href="/nurse/patient?v={vid}">{who(pid, name, *rest)}<small>已等{mins}分钟</small>
        <p>皮试｜{skin_drugs(vid)}</p><small>右滑 →：皮试通过（阴性），可以配置<br>点击：看病史</small></a></div>''' if skin else f'''<div class=swipe><button name=v value={vid}>✓ 配置完成</button><a class="card wait" draggable=false href="/nurse/patient?v={vid}">{who(pid, name, *rest)}<small>已等{mins}分钟</small>
        <p>{iv_lines(vid)}</p><small>右滑 →：配置完成，开始输液<br>点击：看病史</small></a></div>''' for vid, pid, name, mins, skin, *rest in iv_queue())
    return page(f'''<body class=nurse><div class=head><h2>护士站 💉</h2><a href=/nurse/history><button class=gray>历史</button></a></div>
        <form method=post action=/iv><div id=live>{cards or "<div class=card>暂无等待注射的病人</div>"}{changes()}</div></form>''', refresh=True, title="护士站")


def history_page(q):  # GET /nurse/history: the last 15 IVs set up, newest first
    rows = db.execute("""SELECT v.id, v.iv_done, v.paid, p.id, p.name, p.sex, p.dob, p.weight, v.intensive FROM visit v JOIN patient p ON p.id = v.patient_id
        WHERE v.iv_done IS NOT NULL AND NOT v.deleted ORDER BY v.iv_done DESC LIMIT 15""").fetchall()
    cards = "".join(f'''<div class=card><div class=head><span>{who(*patient)}<small>{done[5:16]} 开始输液</small></span>
        {"<small>已结账</small>" if paid else f"<button class=orange name=v value={vid}>撤回</button>"}</div><p>{iv_lines(vid)}</p></div>'''
                    for vid, done, paid, *patient in rows)
    return page(f'''<body class=nurse><div class=head><h2>历史</h2><a class=back href=/nurse><button class=gray>← 返回</button></a></div>
        <form method=post action=/iv/undo>{cards or "<div class=card>还没有记录</div>"}</form>''', title="护士站")


def notify(vid, title):  # a notification on the doctor's Mac: title + the patient's name
    if sys.platform != "darwin":  # ponytail: Mac only; on Windows the nurse panel on the home page still updates live
        return
    name, = db.execute("SELECT name FROM patient JOIN visit ON visit.patient_id = patient.id WHERE visit.id=?", (vid,)).fetchone()
    subprocess.run(["osascript", "-e", "on run a", "-e", "display notification (item 1 of a) with title (item 2 of a)",
                    "-e", "end run", name, title])


def skin_done(f):  # POST /iv/skin: swiped a red card: 皮试 passed, the card turns orange
    vid = int(f["v"])
    with db:
        cur = db.execute("UPDATE visit SET skin = 2 WHERE id=? AND skin = 1 AND iv_sent IS NOT NULL", (vid,))
    if cur.rowcount:
        notify(vid, "皮试通过，等待注射")
    return "/nurse"


def iv_done(f):  # POST /iv: swiped a card
    vid = int(f["v"])
    with db:
        cur = db.execute("""UPDATE visit SET iv_done = datetime('now', 'localtime')
            WHERE id=? AND iv_sent IS NOT NULL AND iv_done IS NULL AND skin IS NOT 1""", (vid,))
    if cur.rowcount:
        notify(vid, "输液已开始")
    return "/nurse"


def iv_undo(f):  # POST /iv/undo (撤回): back in the queue, e.g. swiped by mistake
    vid = int(f["v"])
    with db:
        cur = db.execute("UPDATE visit SET iv_done = NULL WHERE id=? AND iv_done IS NOT NULL AND paid IS NULL", (vid,))
    if cur.rowcount:
        notify(vid, "护士撤回：重新等待注射")
    return "/nurse"
