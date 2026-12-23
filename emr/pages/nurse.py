"""Nurse side, on the nurse's phone: the IV queue (tap a card = IV set up; a red one first = 皮试 done), and 历史 (the last 15, 撤回 puts one back).
Every tap shows a notification on the doctor's Mac."""
import subprocess, sys

from ..db import FLUIDS, RX_LINE, db
from ..ui import dose, esc, page


def iv_queue():  # visits sent to the nurse and not set up yet: (visit id, patient id, name, minutes waited, 皮试 to do?)
    return db.execute("""SELECT v.id, p.id, p.name, CAST((julianday('now', 'localtime') - julianday(v.iv_sent)) * 1440 AS INT), v.skin IS 1
        FROM visit v JOIN patient p ON p.id = v.patient_id
        WHERE v.iv_sent IS NOT NULL AND v.iv_done IS NULL AND v.paid IS NULL AND NOT v.deleted AND NOT p.deleted ORDER BY v.iv_sent""").fetchall()


def iv_lines(vid):
    """The IV bottles of a visit, one per line: its drugs (several if they are 同瓶) + the fluid, which is shown
    only if the doctor chose one (默认 = the nurse decides). E.g. 头孢 2g + 地塞米松 5mg + 0.9%氯化钠 250ml"""
    bottles = {}
    for n, m, qt, _, u, per, fl, ml, b in db.execute(f"""SELECT d.name, d.maker, rx.qty, {RX_LINE}, rx.fluid, rx.fluid_ml,
            COALESCE(rx.bottle, rx.drug_id) FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id
            WHERE rx.visit_id=? AND d.route = 1 ORDER BY rx.bottle IS NOT NULL, rx.id""", (vid,)):  # each bottle's first drug first
        drugs, fluid = bottles.setdefault(b, ([], (f" + {FLUIDS[fl]}" if fl is not None else "") + (f" {ml}ml" if ml else "")))
        drugs.append(f"{esc(n)}{f'（{esc(m)}）' if m else ''} {dose(qt, u, per)}")
    return "<br>".join(" + ".join(drugs) + fluid for drugs, fluid in bottles.values())


def skin_drugs(vid):  # the IV drugs to test, names only: the amounts come with the orange card
    return "、".join(esc(n) + (f"（{esc(m)}）" if m else "") for n, m in db.execute(
        "SELECT d.name, d.maker FROM rx JOIN drug d ON d.id = rx.drug_id WHERE rx.visit_id=? AND d.route = 1 ORDER BY rx.id", (vid,)))


def nurse_page(q):
    # a red card has its own address: a double tap on it cannot also count as 配置完成
    cards = "".join(f'''<button class="card wait skin" formaction=/iv/skin name=v value={vid}><b>{esc(name)}</b> <small>已等{mins}分钟</small>
        <p>皮试｜{skin_drugs(vid)}</p><small>点击：皮试通过（阴性），可以配置</small></button>''' if skin else f'''<button class="card wait" name=v value={vid}><b>{esc(name)}</b> <small>已等{mins}分钟</small>
        <p>{iv_lines(vid)}</p><small>点击：配置完成，开始输液</small></button>''' for vid, _, name, mins, skin in iv_queue())
    return page(f'''<body class=nurse><div class=head><h2>护士站 💉</h2><a href=/nurse/history><button class=gray>历史</button></a></div>
        <form method=post action=/iv><div id=live>{cards or "<div class=card>暂无等待注射的病人</div>"}</div></form>''', refresh=True, title="护士站")


def history_page(q):  # GET /nurse/history: the last 15 IVs set up, newest first
    rows = db.execute("""SELECT v.id, p.name, v.iv_done, v.paid FROM visit v JOIN patient p ON p.id = v.patient_id
        WHERE v.iv_done IS NOT NULL AND NOT v.deleted ORDER BY v.iv_done DESC LIMIT 15""")
    cards = "".join(f'''<div class=card><div class=head><span><b>{esc(name)}</b> <small>{done[5:16]} 开始输液</small></span>
        {"<small>已结账</small>" if paid else f"<button class=orange name=v value={vid}>撤回</button>"}</div><p>{iv_lines(vid)}</p></div>'''
                    for vid, name, done, paid in rows)
    return page(f'''<body class=nurse><div class=head><h2>历史</h2><a class=back href=/nurse><button class=gray>← 返回</button></a></div>
        <form method=post action=/iv/undo>{cards or "<div class=card>还没有记录</div>"}</form>''', title="护士站")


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
