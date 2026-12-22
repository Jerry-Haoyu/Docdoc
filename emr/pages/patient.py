"""Patient page: header (修改信息, 删除病人), 病史 timeline (✕ deletes one) + 基础疾病 + 药物过敏, the 新增病史 / 修改病史 dialog,
and the open 病史 with checkout."""
from datetime import date

from . import photo

from ..db import CAUSE_ICONS, CAUSES, FLUIDS, PAY_METHODS, RX_LINE, SITES, STATES, VITALS, db, setting, state
from ..ui import BODY, age, dose, esc, map_box, num, options, page, tag
from .drug import SPEC_UNITS
from .rx import amount, drug_pickers, picker, row, ticked_drugs


def patient_form(p=None, name=""):  # 新病人 (name: from the home page's search), or 修改信息 (p = id, name, sex, dob, phone, address)
    pid, name, sex, dob, phone, address = p or (None, name, None, "", "", "")
    near = f'{setting("clinic_lat")},{setting("clinic_lon")}' if setting("clinic_lat") else ""  # the address map looks near the clinic
    only_age = len(dob or "") == 4  # just a birth year: show it as an age
    return page(f'<a href="{f"/p?id={pid}" if pid else "/"}">← 返回</a><form class=card method=post action=/patient>'
                f'{f"<input type=hidden name=id value={pid}>" if pid else ""}<h2>{"修改信息" if pid else "新病人"}</h2>'
                f'<label>姓名 <input name=name required value="{esc(name)}"></label>'
                f'<label>性别 <select name=sex>{options([("男", "男"), ("女", "女")], sex)}</select></label>'
                f'<label>年龄 <input class=qty name=age type=number min=0 max=149 value="{age(dob) if only_age else ""}"> 岁　'
                f'或 出生日期 <input name=dob type=date value="{"" if only_age else esc(dob or "")}"></label>'
                f'<label>电话 <input name=phone type=tel value="{esc(phone or "")}"></label>'
                f'<label>住址 <input name=address size=40 onchange="locate(this)" data-near="{esc(near)}" value="{esc(address or "")}"></label>'
                f'{map_box()}<button>{"保存" if pid else "创建"}</button></form>')


def patient_page(q):  # ?id=patient [&v=visit to open] [&edit=1: also open it in the 修改病史 dialog] [&info=1: 修改信息]; no id: 新病人 [&name=]
    photo.open_visit = None  # until a 病史 is shown below: the phone must not upload into the last patient's record
    if "id" not in q:
        return patient_form(name=q.get("name", ""))
    pid = int(q["id"])
    row = db.execute("SELECT name, sex, dob, phone, address FROM patient WHERE id=? AND NOT deleted", (pid,)).fetchone()
    if not row:
        raise KeyError(pid)
    if "info" in q:
        return patient_form((pid, *row))
    name, sex, dob, phone, address = row
    visits = db.execute("""SELECT id, created, site, cause, note, iv_sent, iv_done, paid, pay_method,
        (SELECT group_concat(d.name, '、') FROM rx JOIN drug d ON d.id = rx.drug_id WHERE rx.visit_id = visit.id),
        (SELECT group_concat(c.name, '、') FROM op JOIN choice c ON c.id = op.choice_id WHERE op.visit_id = visit.id)
        FROM visit WHERE patient_id=? AND NOT deleted ORDER BY created""", (pid,)).fetchall()
    vid = int(q.get("v", visits[-1][0])) if visits else None
    now = tag(state(*visits[-1][5:8])) if visits else ""
    delete = f'''<form method=post action=/patient/delete><input type=hidden name=id value={pid}>
        <button class=red data-name="{esc(name)}" onclick="return confirm('确定删除病人 ' + this.dataset.name + '？病史会保留在数据库中，但不再显示。')">删除病人</button></form>'''
    head = f'''<a href="/">← 首页</a><div class=card><div class=head><h2>{esc(name)} {now} <a href="/p?id={pid}&info=1"><small>✎ 修改信息</small></a></h2>{delete}</div>
        性别：{esc(sex or "")} · {age(dob)}岁 · 住址：{esc(address or "")} · 电话：{esc(phone or "")}</div>'''
    # its own row, above the timeline: allergies are in view before anything is prescribed
    conditions = f'''<div class="card conds"><div>{choices(pid, "disease", "基础疾病")}</div><div class=allergy>{choices(pid, "allergy", "药物过敏")}</div>
        <div>{past_history(pid)}</div></div>'''
    history = conditions + f'''<div class="card hist"><div><h3>病史 <small>单击查看，双击修改</small></h3>{timeline(pid, visits, vid) if visits else "<small>还没有病史</small>"}</div></div>'''
    new = '<button class="big newbtn" onclick="document.getElementById(\'new\').showModal()">新增病史 <span>⊕</span></button>'
    lists = "".join(f'<datalist id={k}>{"".join(f"<option>{n}" for n, _ in items)}</datalist>' for k, items in (("sites", SITES), ("causes", CAUSES)))
    dialogs = lists + SPEC_UNITS + visit_dialog(pid, name)  # SPEC_UNITS: for the quick-add popup's 规格单位
    current = ""
    if visits:
        v = {v[0]: v for v in visits}[vid]  # KeyError if v isn't one of this patient's visits
        current = visit_card(*v[:9])
        photo.open_visit = vid  # the doctor's phone uploads photos to this record
        if "edit" in q:
            dialogs += visit_dialog(pid, name, v) + \
                "<script>const d = document.getElementById('edit'); d.showModal(); d.querySelectorAll('[name=site], [name=cause]').forEach(show)</script>"
    return page(head + history + new + current + dialogs)


def timeline(pid, visits, selected):  # boxes alternate above / below an arrow; dot colour = that visit's state; ✕ deletes one
    boxes = ""
    for i, (vid, created, site, cause, note, sent, done, paid, _, drugs, ops) in enumerate(visits):
        col = f"grid-column:{i + 1}"
        note = note or ""
        delete = (f'<form method=post action=/visit/delete class=del><input type=hidden name=v value={vid}><button class=link title="删除此病史" '
                  f'onclick="return confirm(\'确定删除 {created[:10]} 的病史？\')">✕</button></form>')
        boxes += (f'<div class="box {"down" if i % 2 else "up"} {"sel" if vid == selected else ""}" style="{col}"><a href="/p?id={pid}&v={vid}" onclick="node(this, event)">'
                  f'<b>{created[:10]}</b> {esc(" · ".join(filter(None, (site, cause))))}<br>{esc(note[:24] + ("…" if len(note) > 24 else ""))}'
                  f'<br><small>{esc("、".join(filter(None, (drugs, ops))))}</small></a>{delete}</div>'
                  f'<div class="dot {STATES[state(sent, done, paid)][1]}" style="{col}"></div>')
    return f'<div class=tl><div class=line style="grid-column:1/{len(visits) + 2}"></div>{boxes}</div>'


# Text boxes start with these headings to fill in; saved with nothing written under them, they count as empty (see written)
NOTE_TEMPLATE = "主诉：\n诊断：\n体格检查：\n"  # a 病史's main text
HISTORY_TEMPLATE = "家族史：\n手术或者外伤史：\n"  # the patient's 其他病史


def written(text, template):  # what was typed into a templated box, "" if only the template (whatever the spacing / line ends)
    text = text.replace("\r\n", "\n").strip()  # browsers send a textarea's line ends as \r\n
    return "" if "".join(text.split()) == "".join(template.split()) else text


def past_history(pid):  # 家族史 / 手术或者外伤史: free text; the 保存 button turns orange once something is changed
    text, = db.execute("SELECT history FROM patient WHERE id=?", (pid,)).fetchone()
    return f'''<form method=post action=/patient/history><input type=hidden name=id value={pid}><b>其他病史：</b>
        <textarea name=history rows=4 oninput="this.form.querySelector('button').className = 'orange'">{esc(text or HISTORY_TEMPLATE)}</textarea>
        <button class=gray>保存</button></form>'''


NONE = {"disease": "no_disease", "allergy": "no_allergy"}  # the patient column that says 无 for each list


def choices(pid, kind, title):
    """基础疾病 / 药物过敏: this patient's list (✕ removes) + pick one from the settings list to add.
    An empty list is 未填写 (not asked yet) until 无 is pressed (asked: none); adding an entry ends 无."""
    mine = db.execute("""SELECT c.id, c.name FROM patient_disease pd JOIN choice c ON c.id = pd.choice_id
        WHERE pd.patient_id=? AND c.kind=? ORDER BY c.name""", (pid, kind)).fetchall()
    none, = db.execute(f"SELECT {NONE[kind]} FROM patient WHERE id=?", (pid,)).fetchone()
    items = "".join(f"<li>{esc(n)} <button class=link name=del value={i}>✕</button>" for i, n in mine) or \
        ("<li class=none>无 <button class=link name=none value=0>✕</button>" if none else
         "<small>未填写</small> <button class=gray name=none value=1>无</button>")
    pick = options(db.execute("""SELECT id, name FROM choice WHERE kind=? AND NOT deleted
        AND id NOT IN (SELECT choice_id FROM patient_disease WHERE patient_id=?) ORDER BY name""", (kind, pid)))
    return f'''<form method=post action=/disease><input type=hidden name=id value={pid}><input type=hidden name=kind value={kind}><b>{title}：</b><ol>{items}</ol>
        <select name=c>{pick}</select><br><button class=gray>⊕ 新增{title}</button></form>'''


def vitals_of(vid):  # {column: value, None = 未测量} for a visit; all None for a new one
    row = db.execute(f"SELECT {', '.join(c for c, *_ in VITALS)} FROM visit WHERE id=?", (vid,)).fetchone()
    return dict(zip((c for c, *_ in VITALS), row or [None] * len(VITALS)))


SINGLE = [v for v in VITALS if not v[0].startswith("bp_")]  # each one number; 血压 (bp_sys / bp_dia) is shown as one pair


def vitals_text(vid):  # 体温 36.8°C · 脉搏 未测量 · 血氧饱和度 98% · 血糖 5.6mmol/L · 血压 120/80mmHg
    v = vitals_of(vid)
    shown = lambda text, x: f"<b>{text}</b>" if x is not None else "<small>未测量</small>"
    parts = [f"{label} {shown(num(v[c]) + unit if v[c] is not None else '', v[c])}" for c, label, unit, *_ in SINGLE]
    bp = f'{num(v["bp_sys"])}/{num(v["bp_dia"])}mmHg' if v["bp_sys"] is not None else ""
    return " · ".join(parts + [f"血压 {shown(bp, v['bp_sys'])}"])


def vitals_inputs(vid):  # the dialog's boxes; empty = 未测量. 血压 is two numbers: typing in one makes the other required too
    v = vitals_of(vid)
    both = 'oninput="this.form.bp_sys.required = this.form.bp_dia.required = !!(this.form.bp_sys.value || this.form.bp_dia.value)"'
    box = {c: (f'<input class=qty name={c} type=number step={step} min={lo} max={hi} placeholder="{"未测量" if c[:2] != "bp" else label}" '
               f'value="{num(v[c]) if v[c] is not None else ""}"{" " + both if c[:2] == "bp" else ""}>') for c, label, _, step, lo, hi in VITALS}
    return "".join(f"<label>{label} {box[c]} {unit}</label>" for c, label, unit, *_ in SINGLE) + \
        f'<label>血压 {box["bp_sys"]} / {box["bp_dia"]} mmHg</label>'


def visit_card(vid, created, site, cause, note, sent, done, paid, method):
    s = state(sent, done, paid)
    rxs = [(n, qt, u, sp, su, fl, ml, 0 if covered else qt * price, iv, covered, b) for n, qt, price, u, sp, su, fl, ml, iv, covered, b in db.execute(
        f"""SELECT d.name, rx.qty, {RX_LINE}, rx.fluid, rx.fluid_ml, d.route = 1, rx.covered, rx.bottle
        FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id WHERE rx.visit_id=?
        ORDER BY COALESCE(rx.bottle, rx.drug_id), rx.bottle IS NOT NULL, rx.id""", (vid,))]  # a shared bottle's drugs together
    combos = db.execute("SELECT name, price FROM visit_combo WHERE visit_id=? ORDER BY name", (vid,)).fetchall()
    ops = db.execute("SELECT c.name, op.price FROM op JOIN choice c ON c.id = op.choice_id WHERE op.visit_id=? ORDER BY op.id", (vid,)).fetchall()
    nurse = "<small>默认</small>"  # IV fluid left to the nurse
    same = "<td colspan=2><small>↑ 同瓶</small>"  # in the bottle of the line above
    rows = "".join(f'<tr><td>{"↳ " if b else ""}{esc(n)}<td>{dose(qt, u, sp, su)}'
                   + (same if b else f'<td>{FLUIDS[fl] if fl is not None else nurse if iv else ""}<td>{f"{ml}ml" if ml else nurse if iv else ""}')
                   + f'<td>{"<small>含于联合用药</small>" if covered else f"¥{cost:.2f}"}'
                   for n, qt, u, sp, su, fl, ml, cost, iv, covered, b in rxs)
    rows += "".join(f"<tr><td>💊💊 {esc(n)}<td><td><td><td>¥{p:.2f}" for n, p in combos)  # 操作费 or 自定价
    rows += "".join(f"<tr><td>🩺 {esc(n)}<td><td><td><td>¥{p:.2f}" for n, p in ops)
    total = sum(r[7] for r in rxs) + sum(p for _, p in combos) + sum(p for _, p in ops)
    hidden = f"<input type=hidden name=v value={vid}>"
    send = f'<form method=post action=/send_iv>{hidden}<button class="big orange">准备静脉注射</button></form>' \
        if s == 0 and any(r[8] for r in rxs) else ""
    pay = f'''<form method=post action=/pay class=pay>{hidden}
        <button class="big green" name=method value=0>现金结账 ¥{total:.2f}</button>
        <button class="big blue" name=method value=1>电子结账 ¥{total:.2f}</button></form>''' if s < 3 \
        else f"<p>已结账（{PAY_METHODS[method]}）¥{total:.2f}</p>"
    return f'''<div class=card><div class=head><h3>病史 {created[:16]}</h3>{tag(s)}</div>
        <p>{vitals_text(vid)}</p>
        <p>疾病定位：<b>{esc(site or "")}</b> · 疾病成因：<b>{esc(cause or "")}</b></p><p class=dx-text>{esc(note or "")}</p>
        <table><tr><th>项目<th>剂量<th>溶媒<th>溶媒量<th>金额{rows}</table><br>{send}{pay}
        <h3>图片</h3><iframe class=photos src="/photos?v={vid}"></iframe></div>'''


def visit_dialog(pid, name, v=None):
    """新增病史 (v None) or 修改病史 (v = a row of patient_page's visits query).
    Ticked drugs and surgeries are the 处方 (see rx.py); the rest stay hidden until searched for."""
    vid, created, site, cause, note, _, _, paid = v[:8] if v else (None, "", "", "", "", None, None, None)
    key = "edit" if v else "new"  # dialog id, and prefix of its table ids (both dialogs can be on the page)
    chosen = {d: (q, fl, ml, b) for d, q, fl, ml, b in db.execute("SELECT drug_id, qty, fluid, fluid_ml, bottle FROM rx WHERE visit_id=?", (vid,))}
    combos = {c: (n, p) for c, n, p in db.execute("SELECT combo_id, name, price FROM visit_combo WHERE visit_id=?", (vid,))}
    ops = "".join(row(i, f"o{i}", p is not None, esc(n), amount(f"p{i}", p, "价格（元）", p is not None))
                  for i, n, p in db.execute("""SELECT c.id, c.name, op.price FROM choice c LEFT JOIN op ON op.choice_id = c.id AND op.visit_id = ?
                      WHERE c.kind = 'surgery' AND (NOT c.deleted OR op.id IS NOT NULL) ORDER BY c.name""", (vid,)))
    rx = "<p>已结账，处方不可修改</p>" if paid else \
        f'<div class=pick>{drug_pickers(key, chosen, combos=True, chosen_combos=combos)}{picker(key + "op", "surgeries", ops, "简单普通外科手术")}</div>'
    causes = "".join(f'<button type=button class=cbox data-cause="{c}"><span>{icon}</span>{c}</button>' for c, icon in CAUSE_ICONS.items())
    # Enter would submit half-filled; only the textarea (new line) and Chinese input (picks a character) may use it
    return f'''<dialog id={key}><form method=post action=/visit onkeydown="return event.key != 'Enter' || event.isComposing || event.target.tagName == 'TEXTAREA'">
<input type=hidden name=id value={pid}>{f"<input type=hidden name=v value={vid}>" if v else ""}
<div class=head><h2>{esc(name)}：{"修改病史 " + created[:10] if v else "新增病史"}</h2><button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>
<div class=dx>{BODY}<div><div class=causes onclick="pick(event)">{causes}</div>
  <input name=site list=sites placeholder="疾病定位：人体系统" value="{esc(site or "")}" oninput="show(this)">
  <input name=cause list=causes placeholder="疾病成因" value="{esc(cause or "")}" oninput="show(this)"></div>
  <textarea name=note autofocus>{esc(note or NOTE_TEMPLATE)}</textarea></div>
<div class=vitals>{vitals_inputs(vid)}</div>
{rx}<button class=big>{"保存修改" if v else "创建病史"}</button></form></dialog>'''


# ---------- POST actions: take form dict, return where to redirect ----------

def back(vid):  # the patient page with this visit open
    row = db.execute("SELECT patient_id FROM visit WHERE id=?", (vid,)).fetchone()
    if not row:
        raise KeyError(vid)
    return f"/p?id={row[0]}&v={vid}"


def add_patient(f):  # POST /patient: new, or (with id) 修改信息; a birthday, or else just an age (kept as the birth year)
    if f.get("sex") not in (None, "男", "女"):
        raise ValueError(f["sex"])
    dob = f.get("dob")
    if dob:
        date.fromisoformat(dob)  # ValueError if not a date
    elif "age" in f:
        if not 0 <= int(f["age"]) < 150:
            raise ValueError("bad age")
        dob = str(date.today().year - int(f["age"]))
    vals = (f["name"], f.get("sex"), dob, f.get("phone"), f.get("address"))
    with db:
        if "id" in f:
            pid = int(f["id"])
            if not db.execute("UPDATE patient SET name=?, sex=?, dob=?, phone=?, address=? WHERE id=? AND NOT deleted", (*vals, pid)).rowcount:
                raise KeyError(pid)
        else:
            pid = db.execute("INSERT INTO patient(name, sex, dob, phone, address) VALUES(?,?,?,?,?)", vals).lastrowid
    return f"/p?id={pid}"


def prescription(f, vid):
    """The dialog's form -> (rx lines, 联合用药, surgeries). A combo already in this visit keeps the price it was prescribed at;
    drugs follow the drug's price, unit and 规格 until the visit is paid (db.RX_LINE; pay() freezes them in rx).
    A ticked combo adds its 操作费, or its 自定价, which covers its drugs.
    ponytail: a covered drug is covered at whatever quantity; give extra as a separate visit line if that ever matters."""
    old_combo = {c: (n, p) for c, n, p in db.execute("SELECT combo_id, name, price FROM visit_combo WHERE visit_id=?", (vid,))}
    old_cover = dict(db.execute("SELECT drug_id, covered FROM rx WHERE visit_id=? AND covered", (vid,)))  # drug -> combo paying for it
    current = {c: (n, p, fee) for c, n, p, fee in db.execute("SELECT id, name, price, fee FROM combo")}
    combos, covered = [], {}  # covered: drug id -> the 自定价 combo that pays for it
    for cid in sorted(current.keys() | old_combo.keys()):
        if f"c{cid}" not in f:
            continue
        if cid in old_combo:  # already in this visit: exactly as prescribed, whatever happened to the combo since (edited, deleted)
            combos.append((cid, *old_combo[cid]))
            covered.update((d, c) for d, c in old_cover.items() if c == cid)
        else:
            name, price, fee = current[cid]
            combos.append((cid, name, fee if price is None else price))
            if price is not None:
                covered.update((d, cid) for d, in db.execute("SELECT drug_id FROM combo_drug WHERE combo_id=?", (cid,)))
    now = {d: tuple(rest) for d, *rest in db.execute("SELECT id, unit, spec, spec_unit FROM drug")}
    iv = {d for d, in db.execute("SELECT id FROM drug WHERE route = 1")}
    ticked = {did: (fluid, ml) for did, _, _, fluid, ml in ticked_drugs(f)}

    def bottle(did):  # the IV drug whose bottle this one goes in (b<id>, from 添加药剂), followed to the first; itself if none
        path = [did]
        while f"b{did}" in f and int(f[f"b{did}"]) in ticked.keys() & iv:  # only into a ticked IV drug
            did = int(f[f"b{did}"])
            if did in path:  # round in a circle: the same first drug for all of them, the lowest id
                return min(path[path.index(did):])
            path.append(did)
        return did
    lines = []
    for did, price, qty, fluid, ml in ticked_drugs(f):
        b = bottle(did) if did in iv else did
        lines.append((did, qty, price, *now[did], *ticked[b], covered.get(did, 0), b if b != did else None))  # shares b's fluid
    ops = []
    for sid, in db.execute("SELECT id FROM choice WHERE kind = 'surgery'").fetchall():
        if f"o{sid}" in f:  # ticked; the doctor sets the price
            price = float(f[f"p{sid}"])
            if not 0 <= price < 1e6:
                raise ValueError("bad price")
            ops.append((sid, price))
    return lines, combos, ops


def vitals(f):  # the dialog's vital signs -> [value, or None = 未测量] in VITALS order
    out = []
    for c, label, _, _, lo, hi in VITALS:
        x = float(f[c]) if c in f else None  # an empty box isn't in the form at all
        if x is not None and not lo <= x <= hi:
            raise ValueError(f"{label} {x} 不在 {lo}–{hi} 之间")
        out.append(x)
    v = dict(zip((c for c, *_ in VITALS), out))
    if (v["bp_sys"] is None) != (v["bp_dia"] is None):
        raise ValueError("血压要填收缩压和舒张压两个数")
    return out


def save_visit(f):  # POST /visit, from the dialog: new 病史, or (with v) changes to one; a paid one keeps its 处方
    pid, vid = int(f["id"]), int(f["v"]) if "v" in f else None
    texts = [f.get("site", "").strip(), f.get("cause", "").strip(), written(f.get("note", ""), NOTE_TEMPLATE)] + vitals(f)
    cols = ["site", "cause", "note"] + [c for c, *_ in VITALS]
    with db:
        if vid is None:
            vid = db.execute(f"INSERT INTO visit(patient_id, {', '.join(cols)}) VALUES(?{', ?' * len(cols)})", (pid, *texts)).lastrowid
            paid = None
        else:
            row = db.execute("SELECT paid FROM visit WHERE id=? AND patient_id=? AND NOT deleted", (vid, pid)).fetchone()
            if not row:
                raise KeyError(vid)
            paid = row[0]
            db.execute(f"UPDATE visit SET {', '.join(c + '=?' for c in cols)} WHERE id=?", (*texts, vid))
        if not paid:
            lines, combos, ops = prescription(f, vid)
            for table in ("rx", "visit_combo", "op"):
                db.execute(f"DELETE FROM {table} WHERE visit_id=?", (vid,))
            db.executemany("""INSERT INTO rx(visit_id, drug_id, qty, price, unit, spec, spec_unit, fluid, fluid_ml, covered, bottle)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""", [(vid, *x) for x in lines])
            db.executemany("INSERT INTO visit_combo VALUES(?,?,?,?)", [(vid, *x) for x in combos])
            db.executemany("INSERT INTO op(visit_id, choice_id, price) VALUES(?,?,?)", [(vid, *x) for x in ops])
    return back(vid)


def save_history(f):  # POST /patient/history: the 其他病史 box
    pid, text = int(f["id"]), written(f.get("history", ""), HISTORY_TEMPLATE)
    with db:
        if not db.execute("UPDATE patient SET history=? WHERE id=? AND NOT deleted", (text or None, pid)).rowcount:
            raise KeyError(pid)
    return f"/p?id={pid}"


def delete_patient(f):  # POST /patient/delete: hidden everywhere, not removed: medical records are kept (deleted=1 in the database)
    with db:
        if not db.execute("UPDATE patient SET deleted=1 WHERE id=?", (int(f["id"]),)).rowcount:
            raise KeyError(f["id"])
    return "/"


def delete_visit(f):  # POST /visit/delete (✕ on the timeline): hidden everywhere, not removed, like a deleted patient
    vid = int(f["v"])
    with db:
        db.execute("UPDATE visit SET deleted=1 WHERE id=?", (vid,))
    return back(vid).split("&")[0]  # the patient page, showing their latest remaining 病史


def edit_diseases(f):  # POST /disease (基础疾病 / 药物过敏): ✕ removes one, 无 sets / clears none, ⊕ adds the selected one
    pid = int(f["id"])
    with db:
        if "del" in f:
            db.execute("DELETE FROM patient_disease WHERE patient_id=? AND choice_id=?", (pid, int(f["del"])))
        elif "none" in f:
            if f["none"] not in ("0", "1"):
                raise ValueError(f["none"])
            db.execute(f"UPDATE patient SET {NONE[f['kind']]}=? WHERE id=?", (int(f["none"]), pid))  # column from NONE, not the form
        else:
            row = db.execute("SELECT kind FROM choice WHERE id=? AND kind IN ('disease', 'allergy')", (int(f["c"]),)).fetchone()
            if row:  # anything else (e.g. a surgery's id) is ignored
                db.execute("INSERT OR IGNORE INTO patient_disease VALUES(?,?)", (pid, int(f["c"])))
                db.execute(f"UPDATE patient SET {NONE[row[0]]}=0 WHERE id=?", (pid,))
    return f"/p?id={pid}"


def send_iv(f):  # POST /send_iv (准备静脉注射): puts the visit in the nurse queue
    with db:
        db.execute("""UPDATE visit SET iv_sent = datetime('now', 'localtime') WHERE id=? AND iv_sent IS NULL AND paid IS NULL
            AND EXISTS (SELECT 1 FROM rx JOIN drug d ON d.id = drug_id WHERE visit_id = visit.id AND d.route = 1)""", (int(f["v"]),))
    return back(int(f["v"]))


def pay(f):  # POST /pay: 现金结账 (method 0) or 电子结账 (method 1)
    method = int(f["method"])
    if method not in (0, 1):
        raise ValueError(method)
    with db:
        if db.execute("UPDATE visit SET paid = datetime('now', 'localtime'), pay_method=? WHERE id=? AND paid IS NULL",
                      (method, int(f["v"]))).rowcount:  # freeze what was charged and written: kept whatever changes later
            db.execute("""UPDATE rx SET (price, unit, spec, spec_unit) = (SELECT price, unit, spec, spec_unit FROM drug WHERE drug.id = rx.drug_id)
                WHERE visit_id=?""", (int(f["v"]),))
    return back(int(f["v"]))
