"""Patient page: header (修改信息, 删除病人), 病史 timeline (✕ deletes one) + 基础疾病 + 药物过敏, the 新增病史 / 修改病史 dialog,
and the open 病史 with checkout."""
import json, re
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from . import photo

from ..db import FLUIDS, HISTORY, PAY_METHODS, LINE, LINE_PRICE, RX_LINE, SITES, STATES, VITALS, area, change, db, fluid_color, one, setting, state
from ..search import PLACES
from ..ui import NO_ENTER, SAVED, age, dose, esc, measured, num, options, page, search_box, tag
from .drug import new_drug_dialog
from .nurse import HEAVY, bottles, changed, iv_lines, other_lines, plain
from .rx import amount, drug_pickers, fluid_boxes, picker, row, split, ticked_drugs


INFO = ["name", "sex", "dob", "phone", "address", "origin", "weight", "height", "job", "employer"]  # patient's columns in patient_form()
ICONS = {  # beside the rows of patient_form, 48 x 48
    "body": '<g fill="#9ca3af"><circle cx="24" cy="6" r="5"/><path d="M18 13h12q4 0 4 4v13h-4V19h-1v27h-4V31h-2v15h-4V19h-1v11h-4V17q0-4 4-4z"/></g>',
    "map": '<path d="M3 6l13 5v33L3 39zM17.5 11l13-5v33l-13 5zM32 6l13 5v33l-13-5z"/><path d="M6 34l9 2 5-15 8 6 7 1 3-9M36 13l5 5m0-5l-5 5" fill="none" stroke="#fff" stroke-width="2" stroke-dasharray="3 2"/>',
    "work": '<path d="M16 12V6h16v6h9q4 0 4 4v22q0 4-4 4H7q-4 0-4-4V16q0-4 4-4zm4 0h8v-2h-8z" fill-rule="evenodd"/>',
    "phone": '<path d="M15 2h18q3 0 3 3v38q0 3-3 3H15q-3 0-3-3V5q0-3 3-3zm-1 7v29h20V9zm7-4v1.5h6V5z" fill-rule="evenodd"/>'}
ICONS = {k: f'<svg viewBox="0 0 48 48">{shapes}</svg>' for k, shapes in ICONS.items()}


def area_box(title, name, value):  # 住址 / 籍贯: free text, with the places all patients gave in the same box (search.PLACES) to choose from, see search() in app.js
    rows = "".join(f'<tr data-id="{esc(a)}"><td><button type=button tabindex=-1 onclick="setArea(this)">{esc(a)}</button>' for a, *_ in db.execute(PLACES[name]))
    return (f'''<div class="ask areas"><label>{title}：<input class=search name={name} data-kind={name} data-tbody={name}rows autocomplete=off placeholder="🔍 汉字 / 拼音"
        oninput="filter(this)" onfocus="filter(this)" value="{esc(value or "")}"></label>
        <div class=scroll tabindex=-1><table onmousedown="event.preventDefault()"><tbody id={name}rows>{rows}</tbody></table></div></div>''')


def patient_form(p=None, name=""):  # 新病人 (name: from the home page's search), or 修改信息 (p = id, *INFO)
    pid, name, sex, dob, phone, address, origin, weight, height, job, employer = p or (None, name, *[None] * 9)
    only_age = len(dob or "") == 4  # just a birth year: show it as an age
    auto = f' data-autosave=on data-back="/p?id={pid}"' if pid else ""
    line = lambda icon, boxes: f"<div class=line-of><i>{ICONS.get(icon, icon)}</i>{boxes}</div>"
    return page(f'<a class=back href="{f"/p?id={pid}" if pid else "/"}">← 返回</a><form class="card person" method=post action=/patient{auto} oninput="showBmi(this)">'
                f'{f"<input type=hidden name=id value={pid}>" if pid else ""}<h2>{"修改信息 " + SAVED if pid else "新病人"}</h2>'
                + line("🆔", f'<label>姓名：<input name=name required{"" if pid or name else " autofocus"} value="{esc(name)}"></label>'
                    f'<label>性别：<select name=sex>{options([("男", "男"), ("女", "女")], sex)}</select></label>'
                    f'<label>年龄：<input name=age{" autofocus" if name and not pid else ""} type=number min=0 max=149 value="{age(dob) if only_age else ""}"> 岁'
                    f'<small>或生日</small><input name=dob type=date value="{"" if only_age else esc(dob or "")}"></label>')
                + line("body", f'<label>身高：<input name=height type=number step=any min=30 max=250 value="{num(height) if height else ""}"> cm</label>'
                    f'<label>体重：<input name=weight type=number step=any min=0.5 max=300 value="{num(weight) if weight else ""}"> kg</label>'
                    '<div class=bmi><small>自动计算</small>BMI <output></output></div>')
                + line("map", area_box("住址", "address", address) + area_box("籍贯", "origin", origin))
                + line("work", f'<label>职业：<input name=job value="{esc(job or "")}"></label><label>工作单位：<input name=employer value="{esc(employer or "")}"></label>')
                + line("phone", f'<label>电话：<input name=phone type=tel value="{esc(phone or "")}"></label>')
                + f'{"" if pid else "<button class=big>创建</button>"}</form>')


def basics(pid):  # 性别, 年龄 ... in a line
    _, sex, dob, phone, address, origin, weight, height, job, employer = one(f"SELECT {', '.join(INFO)} FROM patient WHERE id=?", (pid,))
    bmi = f" · BMI：{weight / (height / 100) ** 2:.1f}" if weight and height else ""
    return f'''性别：{esc(sex or "")} · {age(dob)}岁 · 身高：{f"{num(height)}cm" if height else ""} · 体重：{f"{num(weight)}kg" if weight else ""}{bmi} · 住址：{esc(address or "")} · 籍贯：{esc(origin or "")} · 职业：{esc(job or "")} · 工作单位：{esc(employer or "")} · 电话：{esc(phone or "")}'''


def about(pid):  # the patient page's first box again, to read only: on top of a 病史's window, which covers it
    lists = ""
    for kind, title in (("disease", "基础疾病"), ("allergy", "药物过敏")):
        mine = db.execute("""SELECT c.name, pd.therapy FROM patient_disease pd JOIN choice c ON c.id = pd.choice_id
            WHERE pd.patient_id=? AND c.kind=? ORDER BY c.name""", (pid, kind)).fetchall()
        none, = one(f"SELECT {NONE[kind]} FROM patient WHERE id=?", (pid,))
        items = "".join(f"<li>{esc(n)}{f' <small class=dx-text>{esc(t)}</small>' if t else ''}" for n, t in mine) or ("<li class=none>无" if none else "<small>未填写</small>")
        lists += f"<div class={kind}><b>{'⚠️ ' if kind == 'allergy' and mine else ''}{title}：</b><ol>{items}</ol></div>"
    texts = dict(db.execute("SELECT kind, text FROM patient_history WHERE patient_id=?", (pid,)))
    # data-hist: newVisit() in app.js puts in what was typed on the page since
    past = "".join(f"<p data-hist={k}{'' if kind in texts else ' hidden'}>{kind}：<span class=dx-text>{esc(texts.get(kind, ''))}</span></p>" for k, kind in enumerate(HISTORY))
    return f"<div class=about>{basics(pid)}<div class=conds>{lists}<div><b>其他病史：</b>{past}<small>未填写</small></div></div></div>"


def visits_of(pid):  # a patient's 病史, oldest first, as timeline() and nurse_records() show them
    return db.execute("""SELECT id, created, site, note, iv_sent, iv_done, paid, pay_method,
        (SELECT group_concat(d.name, '、') FROM rx JOIN drug d ON d.id = rx.drug_id WHERE rx.visit_id = visit.id),
        (SELECT group_concat(c.name, '、') FROM op JOIN choice c ON c.id = op.choice_id WHERE op.visit_id = visit.id), COALESCE(edited, created)
        FROM visit WHERE patient_id=? AND NOT deleted ORDER BY created, id""", (pid,)).fetchall()


def patient_page(q):  # ?id=patient [&v=visit to open] [&edit=1: also open it in the 修改病史 dialog] [&info=1: 修改信息] [&add=disease / allergy: one was just added]; no id: 新病人 [&name=]
    photo.open_visit = None  # until a 病史 is shown below: the phone must not upload into the last patient's record
    if "id" not in q:
        return patient_form(name=q.get("name", ""))
    pid = int(q["id"])
    row = one(f"SELECT {', '.join(INFO)} FROM patient WHERE id=? AND NOT deleted", (pid,))
    if "info" in q:
        return patient_form((pid, *row))
    name = row[0]
    visits = visits_of(pid)
    vid = int(q.get("v", visits[-1][0])) if visits else None
    now = tag(state(*visits[-1][4:7], visits[-1][-1])) if visits else ""
    delete = f'''<form method=post action=/patient/delete><input type=hidden name=id value={pid}>
        <button class=red data-name="{esc(name)}" onclick="return confirm('确定删除病人 ' + this.dataset.name + '？病史会保留在数据库中，但不再显示。')">删除病人</button></form>'''
    head = f'''<a class=back href="/">← 首页</a><div class=card data-patient="{esc(name)}"><div class=head><h2>{esc(name)} {now} <a href="/p?id={pid}&info=1"><small>✎ 修改信息</small></a></h2>{delete}</div>
        {basics(pid)}'''
    past, past_dialog = past_history(pid)
    # in the same box, above the timeline: allergies are in view before anything is prescribed
    conditions = f'''<div class=conds><div>{choices(pid, "disease", "基础疾病", q.get("add") == "disease", int(q.get("care", 0)))}</div><div class=allergy>{choices(pid, "allergy", "药物过敏", q.get("add") == "allergy")}</div>
        <div>{past}</div></div></div>'''
    history = conditions + f'''<div class="card hist"><div><h3>病史 <small>单击打开，修改自动保存</small></h3>{timeline(pid, visits, vid) if visits else "<small>还没有病史</small>"}</div></div>'''
    new = '<button class="big newbtn" onclick="newVisit()">新增病史 <span>⊕</span></button>'
    lists = f'<datalist id=sites>{"".join(f"<option>{n}" for n, _ in SITES)}</datalist>'
    dialogs = lists + past_dialog + new_drug_dialog() + visit_dialog(pid, name)
    current = ""
    if visits:
        v = {v[0]: v for v in visits}[vid]  # KeyError if v isn't one of this patient's visits
        current = visit_card(vid)
        photo.open_visit = vid  # the doctor's phone uploads photos to this record
        if "edit" in q:
            dialogs += visit_dialog(pid, name, v) + \
                "<script>const d = document.getElementById('edit'); d.showModal(); show(d.querySelector('[name=site]'))</script>"
    return page(head + history + new + current + dialogs)


NOTE = ["主诉", "现病史", "体格检查", "诊断"]  # a 病史's text boxes, form fields note0.. ; kept as one text, visit.note: 主诉：…, blank line, 现病史：…


def note_parts(note):  # visit.note -> {heading: its text}; a text from before the headings (or before the first one) is the 诊断
    found, heading = {h: [] for h in NOTE}, "诊断"
    for line in (note or "").replace("\r\n", "\n").split("\n"):
        if head := re.match(f"({'|'.join(NOTE)})[：:]", line):
            heading, line = head[1], line[head.end():]
        found[heading].append(line)
    return {h: "\n".join(lines).strip() for h, lines in found.items()}


def note_text(f):  # the form's boxes -> visit.note, only the ones written in
    parts = {h: f.get(f"note{k}", "").replace("\r\n", "\n").strip() for k, h in enumerate(NOTE)}
    if "note" in f:  # a page opened before there were four boxes: its one text, not nothing
        parts = note_parts(f["note"])
    return "\n\n".join(f"{h}：{text}" for h, text in parts.items() if text)


def preview(note):  # what a timeline box shows of a note: its 诊断 if written, else the note from the start
    return " ".join((note_parts(note)["诊断"] or note).split())


def timeline(pid, visits, selected):  # boxes alternate above / below an arrow; dot colour = that visit's state; ✕ deletes one
    boxes = ""
    for i, (vid, created, site, note, sent, done, paid, _, drugs, ops, edited) in enumerate(visits):
        col = f"grid-column:{i + 1}"
        note = preview(note or "")
        delete = (f'<form method=post action=/visit/delete class=del><input type=hidden name=v value={vid}><button class=link title="删除此病史" '
                  f'onclick="return confirm(\'确定删除 {created[:10]} 的病史？\')">✕</button></form>')
        boxes += (f'<div class="box {"down" if i % 2 else "up"} {"sel" if vid == selected else ""}" style="{col}"><a href="/p?id={pid}&v={vid}&edit=1">'
                  f'<b>{created[:10]}</b> {esc(site or "")}<br>{esc(note[:24] + ("…" if len(note) > 24 else ""))}'
                  f'<br><small>{esc("、".join(filter(None, (drugs, ops))))}</small></a>{delete}</div>'
                  f'<div class="dot {STATES[state(sent, done, paid, edited)][1]}" style="{col}"></div>')
    return f'<div class=tl><div class=line style="grid-column:1/{len(visits) + 2}"></div>{boxes}</div>'


def nurse_records(q):  # GET /nurse/patient?id= [&v=: the 病史 tapped in 历史, marked] [&q=: what was searched, to go back to]: a patient's 处方 down a time axis, the newest first
    # No login on the nurse's phone, and any patient by number: so the 处方 and nothing else, no 病史 text, surgery, 基础疾病, phone, 结账 ...
    pid = int(q["id"])
    name, sex, dob = one("SELECT name, sex, dob FROM patient WHERE id=? AND NOT deleted", (pid,))
    boxes = "".join(f'''<div class="box{" sel" if str(i) == q.get("v") else ""}"><div class="dot blue"></div><b>{created[:10]}</b>{lines}</div>'''
                    for i, created, *_ in reversed(visits_of(pid)) if (lines := iv_lines(i) + other_lines(i)))
    back = "/nurse/search?" + urlencode({"q": q["q"]}) if "q" in q else "/nurse/history"
    return page(f'''<body class=nurse><div class=head><span>{plain(name, sex, dob)}</span><a class=back href="{esc(back)}"><button class=gray>← 返回</button></a></div>
        {f"<div class=axis>{boxes}</div>" if boxes else "<div class=card>还没有处方</div>"}''', title="护士站")


def past_history(pid):
    """其他病史, one text per type (HISTORY): (＋ and a box with the whole text of each type written so far, the dialog of ＋). The boxes
    are edited in place and save themselves; ＋ asks for a type and shows its box (addHistory() in app.js)."""
    texts = dict(db.execute("SELECT kind, text FROM patient_history WHERE patient_id=?", (pid,)))
    boxes = "".join(f'''<form id=hist{k} method=post action=/patient/history data-autosave=on{"" if kind in texts else " hidden"}>
        <input type=hidden name=id value={pid}><input type=hidden name=kind value={kind}>
        <label>{kind} <small class=saved></small><textarea class=grow name=text rows=1>{esc(texts.get(kind, ""))}</textarea></label></form>''' for k, kind in enumerate(HISTORY))
    pick = "".join(f"<button type=button class='big gray' onclick='addHistory({k})'{' autofocus' if k == 0 else ''}>{kind}</button>" for k, kind in enumerate(HISTORY))
    return f'''<b>其他病史：</b> <button type=button title="新增病史" onclick="document.getElementById('histnew').showModal()">＋</button>
        <div class=notes>{boxes}<small>未填写</small></div>''', f'''<dialog id=histnew class=small><div class=head><h2>选择病史类型</h2>
        <button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div><div data-arrows>{pick}</div></dialog>'''


NONE = {"disease": "no_disease", "allergy": "no_allergy"}  # the patient column that says 无 for each list


def care(pid, cid, name, therapy, new):  # a 基础疾病: (its 目前治疗 in the list, the window to write it in). new: just added
    line = f'<button type=button class=care title="修改目前治疗" onclick="document.getElementById(\'care{cid}\').showModal()">{esc(therapy or "＋ 目前治疗")}</button>'
    return line, f'''<dialog id=care{cid} class=small{" data-new=1" if new else ""}><form method=post action=/disease/care data-autosave=close data-back="/p?id={pid}{"&add=disease" if new else ""}">
        <input type=hidden name=id value={pid}><input type=hidden name=c value={cid}>
        <div class=head><h2>{esc(name)}</h2><small class=saved>关闭时自动保存</small><button type=button class=x onclick="done(this.form)">⊗</button></div>
        <label>目前治疗（来诊所之前） <textarea class=grow name=therapy rows=3 autofocus placeholder="药名、用量、用了多久、控制得怎么样">{esc(therapy or "")}</textarea></label></form></dialog>'''


def choices(pid, kind, title, more=False, just=None):
    """基础疾病 / 药物过敏: this patient's list (✕ removes) + a search box that opens the rest of the settings list, 基础疾病 by class.
    An empty list is 未填写 (not asked yet) until 无 is pressed (asked: none); adding an entry ends 无. more: one was just added,
    the cursor goes back into the box; just: the id of that 基础疾病, whose window (care) opens first."""
    mine = db.execute("""SELECT c.id, c.name, pd.therapy FROM patient_disease pd JOIN choice c ON c.id = pd.choice_id
        WHERE pd.patient_id=? AND c.kind=? ORDER BY c.name""", (pid, kind)).fetchall()
    none, = db.execute(f"SELECT {NONE[kind]} FROM patient WHERE id=?", (pid,)).fetchone()
    cares = {i: care(pid, i, n, t, i == just) for i, n, t in mine} if kind == "disease" else {}
    items = "".join(f"<li>{esc(n)} <button class=link name=del value={i}>✕</button>{cares[i][0] if i in cares else ''}" for i, n, *_ in mine) or \
        ("<li class=none>无 <button class=link name=none value=0>✕</button>" if none else
         "<small>未填写</small> <button class=gray name=none value=1>无</button>")
    groups = {}  # class id (0 = 未分类, last) -> (its name, rows)
    for i, n, k, cls in db.execute("""SELECT c.id, c.name, k.id, k.name FROM choice c LEFT JOIN choice k ON k.id = c.class_id AND NOT k.deleted
            WHERE c.kind=? AND NOT c.deleted AND c.id NOT IN (SELECT choice_id FROM patient_disease WHERE patient_id=?)
            ORDER BY k.id IS NULL, k.id, c.name""", (kind, pid)):
        groups.setdefault(k or 0, (cls or "未分类", []))[1].append(f"<tr data-id={i} data-class={k or 0}><td><button name=c value={i}>{esc(n)}</button>")
    heads = any(groups)  # no classes: no headings
    rows = "".join((f"<tr class=class data-class={k}><td>{esc(cls)}" if heads else "") + "".join(found) for k, (cls, found) in groups.items())
    box = search_box(kind, f"{kind}rows", f"新增{title}（名字 / 拼音{' / 分类' if heads else ''}）")
    # tabindex: clicking in the list keeps it open (it shows while the cursor is anywhere in .ask)
    return f'''<form method=post action=/disease>{NO_ENTER}<input type=hidden name=id value={pid}><input type=hidden name=kind value={kind}><b>{"⚠️ " if kind == "allergy" and mine else ""}{title}：</b><ol>{items}</ol>
        <div class=ask>{box.replace("<input", "<input autofocus", 1) if more else box}<div class=scroll tabindex=-1><table><tbody id={kind}rows>{rows}</tbody></table>
        <small><a href="/settings?tab=conditions">⚙ 在设置里修改</a></small></div></div></form>{"".join(window for _, window in cares.values())}'''


# The vital signs, in a 病史 and in its dialog: a column per measuring device: (its name, drawing (120 x 80), what it measures, top to bottom)
DEVICES = [
    ("体温计", """<g transform="rotate(-35 60 40)"><rect x="8" y="35" width="16" height="10" rx="5" fill="#ef4444"/><path d="M22 34h16l8-6h54a12 12 0 0 1 0 24H46l-8-6H22z" fill="#fff"/>
        <rect x="54" y="33" width="28" height="14" rx="2" fill="#d1fae5"/><circle cx="96" cy="40" r="5" fill="#2563eb"/></g>""", ["temp"]),
    ("指夹式血氧仪", """<path d="M2 36h50a8 8 0 0 1 0 16H2z" fill="#fcd9bd"/><path d="M40 38V24a12 12 0 0 1 12-12h48a14 14 0 0 1 14 14v12z" fill="#dbeafe"/><path d="M40 50h74v6a12 12 0 0 1-12 12H52a12 12 0 0 1-12-12z" fill="#dbeafe"/>
        <rect x="56" y="17" width="46" height="16" rx="2" fill="#111827"/><path d="M59 26h10l4-6 5 10 4-7 3 3h14" stroke="#f87171"/><circle cx="106" cy="44" r="4" fill="#9ca3af"/>""", ["spo2", "pulse"]),
    ("血糖仪", """<rect x="38" y="4" width="44" height="58" rx="10" fill="#fff"/><rect x="45" y="11" width="30" height="22" rx="2" fill="#d1fae5"/><circle cx="60" cy="46" r="6" fill="#2563eb"/>
        <rect x="54" y="62" width="12" height="15" fill="#fef3c7"/><path d="M88 58c5 7 7 9 7 13a7 7 0 0 1-14 0c0-4 2-6 7-13z" fill="#ef4444"/>""", ["glucose"]),
    ("血压计", """<rect x="4" y="16" width="38" height="48" rx="8" fill="#93c5fd"/><path d="M14 16v48M32 16v48" stroke-width="1.5"/><path d="M42 54c10 14 14 6 18 2" fill="none"/>
        <rect x="58" y="8" width="58" height="60" rx="8" fill="#fff"/><rect x="65" y="15" width="44" height="32" rx="2" fill="#d1fae5"/><path d="M73 24h28M79 32h22M85 40h16"/><circle cx="87" cy="57" r="5" fill="#2563eb"/>""", ["bp_sys", "bp_dia"])]


def vitals_cards(vid):
    """In the dialog's form, and in one of its own in the 病史 (visit_card): what each device measured, a table: hour:minute, value, ✕; over it
    boxes for the next measurement (Enter makes it a line, see measure() in app.js). A line is a form field, vital<n> = "2026-12-25 14:30 bp_sys=120 bp_dia=80"."""
    row = db.execute("SELECT date(created) FROM visit WHERE id=?", (vid,)).fetchone()
    day, info = row and row[0], {c: x for c, *x in VITALS}
    found = db.execute(f"SELECT at, {', '.join(info)} FROM vital WHERE visit_id=? ORDER BY at, id", (vid,)).fetchall()
    # 血压 is two numbers: typing in one makes the other required too
    both = 'oninput="this.form.bp_sys.required = this.form.bp_dia.required = !!(this.form.bp_sys.value || this.form.bp_dia.value)"'
    out, n = "", 0
    for name, drawing, cs in DEVICES:
        lines = ""
        for at, *xs in found:
            mine = {c: x for c, x in zip(info, xs) if c in cs and x is not None}
            if mine:
                lines += f"<tr><td>{esc(at[11:16] if at[:10] == day else at[5:16])}" + "".join(f"<td>{f'<b>{num(mine[c])}</b>{info[c][1]}' if c in mine else ''}" for c in cs)
                n += 1
                lines += f'''<td><button type=button class=link title="删除这次测量" onclick="unmeasure(this)">✕</button><input type=hidden name=vital{n} value="{esc(at[:16])} {" ".join(f"{c}={num(x)}" for c, x in mine.items())}">'''
        boxes = "".join(f'<label>{label}<span><input class=qty name={c} type=number step={step} min={lo} max={hi} placeholder="回车保存" data-unit="{unit}"'
                        f'{" " + both if c[:2] == "bp" else ""}> {unit}</span></label>' for c, (label, unit, step, lo, hi) in info.items() if c in cs)
        table = f"<table class=readings><thead><tr><th>时间{''.join(f'<th>{info[c][0]}' for c in cs)}</thead><tbody>{lines}</tbody></table>"
        out += f'<div><svg viewBox="0 0 120 80" role=img aria-label="{name}">{drawing}</svg><small>{name}</small>{boxes}{table}</div>'
    return f"<div class=vitals>{out}</div>"


def bottle(fluid, ml):  # one drawn: all equally wide, the liquid as high as its volume, so 500ml is twice 250ml; 默认: like 250ml, dashed.
    # The label has a bar on its left in the fluid's colour (设置)
    known = ml.endswith("ml")
    liquid = int(ml[:-2] if known else 250) * .34
    h = max(liquid, 34)  # room for the two lines of text: 50ml comes in the bottle of 100ml, half full
    mid = 32 + h / 2
    return f'''<svg viewBox="0 0 120 {h + 54:g}" role=img aria-label="{fluid} {ml}"><path d="M50 12a10 8 0 0 1 20 0" fill="none"/><rect x="44" y="12" width="32" height="8" rx="3" fill="#94a3b8"/>
        <rect x="6" y="20" width="108" height="{h + 14:g}" rx="8" fill="#fff"{"" if known else ' stroke-dasharray="5 4"'}/><rect class=liquid x="8" y="{32 + h - liquid:g}" width="104" height="{liquid:g}" rx="5" fill="#dbeafe" stroke="none"/>
        <rect x="46" y="{h + 34:g}" width="28" height="9" rx="2" fill="#94a3b8"/><path d="M60 {h + 43:g}v11"/><rect x="8" y="{mid - 17:g}" width="104" height="34" fill="#fff" fill-opacity=".65" stroke="none"/>
        <rect class=fluidbar x="7" y="{mid - 17:g}" width="6" height="34" fill="{fluid_color(fluid)}" stroke="none"/><text x="63" y="{mid - 4 if ml else mid + 5:g}">{fluid}</text><text x="63" y="{mid + 12:g}">{ml}</text></svg>'''


def bottle_cards(vid, rxs):  # the IV as pictures, a card per bottle: its fluid written on it, its drugs underneath; dragged to swap (app.js)
    bottles = []  # rxs: visit_card's lines, each bottle's first drug first
    # Everything in a card can be changed on the spot: boxes named as in the 修改病史 window, which is what editBottle() in app.js fills in and sends
    for n, qt, u, per, fl, ml, _, iv, _, b, k in rxs:
        if iv:
            if not b:
                bottles.append((k, "默认" if fl is None else FLUIDS[fl], f"{ml}ml" if ml else "" if fl is None else "默认量", [], fluid_boxes(k, fl, ml)))
            times, _, plain = measured(u)
            label = esc(u or "") if u == plain else f"（{esc(u.strip('（）()'))}）"
            box = lambda name, x, what: f'<input name={name}{k} type=number step=any min=0 aria-label="{what}" placeholder="{what}" value="{num(x) if x else ""}">'
            bottles[-1][3].append(f'''<li>{n} <button type=button class=link title="从处方中去掉" onclick="takeOut(this, {k})">✕</button><br>
                <span class=dose>{box("d", per or 1, "单位剂量")}{label} × {box("n", qt / (per or 1), "单位数")} {f"= {num(qt * times)}{esc(plain)}" if qt else "默认量"}</span>''')
    drag = f' draggable=true title="拖到另一瓶上：交换顺序"' if len(bottles) > 1 else ""
    cards = "".join(f'''<div class=ivcard data-id={did} data-v={vid}{drag}><b>第 {k} 瓶</b>
        {bottle(fluid, ml)}
        <div class=pour>{boxes}</div><ul>{"".join(drugs)}</ul><button type=button class=gray onclick="addTo(this)">＋ 加药</button></div>''' for k, (did, fluid, ml, drugs, boxes) in enumerate(bottles, 1))
    if not bottles:
        return ""
    drugs = "".join(f'''<tr data-id={i}><td><button type=button onclick="pour(this, {i})" data-name="{esc(n)}" data-count="{num(count) if count else ""}" data-dose="{esc(dose(per or 1, u))}">{esc(n)} <small>{esc(m or "")}</small></button>'''
                    for i, n, m, u, per, count in db.execute("SELECT id, name, maker, unit, dose, count FROM drug WHERE route = 1 AND NOT deleted ORDER BY name"))
    return f'''<h3>静脉注射 <small>溶媒和药品可直接在瓶上修改{"；拖动卡片可交换顺序" if drag else ""}</small></h3><div class=ivcards>{cards}</div>
        <dialog id=addto class=small><div class=head><h2>加入第 <span></span> 瓶</h2><button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>
        {search_box("drugs", "addtorows", "静脉注射用药")}<div class=scroll><table><tbody id=addtorows>{drugs}</tbody></table></div></dialog>'''


def visit_card(vid):
    pid, created, site, note, sent, done, paid, method, skin, edited, paid_total, intensive = one(
        "SELECT patient_id, created, site, note, iv_sent, iv_done, paid, pay_method, skin, COALESCE(edited, created), paid_total, intensive FROM visit WHERE id=?", (vid,))
    s = state(sent, done, paid, edited)
    rxs = [(esc(n) + (f" <small>{esc(m)}</small>" if m else ""), qt, u, per, fl, ml, 0 if covered else (qt or 1) * price, iv, covered, b, i) for n, m, qt, price, u, per, fl, ml, iv, covered, b, i in db.execute(
        f"""SELECT d.name, d.maker, rx.qty, {RX_LINE}, rx.fluid, rx.fluid_ml, d.route = 1, rx.covered, rx.bottle, {LINE}
        FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id WHERE rx.visit_id=?
        ORDER BY COALESCE((SELECT h.id FROM rx h WHERE h.visit_id = rx.visit_id AND COALESCE(h.line, h.drug_id) = rx.bottle), rx.id), rx.bottle IS NOT NULL, rx.id""", (vid,))]  # the doctor's order, a shared bottle's drugs together
    combos = db.execute("SELECT name, price, (SELECT id FROM combo WHERE id = combo_id) FROM visit_combo WHERE visit_id=? ORDER BY name", (vid,)).fetchall()
    ops = db.execute("SELECT c.name, op.price FROM op JOIN choice c ON c.id = op.choice_id WHERE op.visit_id=? ORDER BY op.id", (vid,)).fetchall()
    nurse = "<small>默认</small>"  # IV fluid left to the nurse
    same = "<td colspan=2><small>↑ 同瓶</small>"  # in the bottle of the line above
    rows = "".join(f'<tr><td>{"↳ " if b else ""}{n}<td>{dose(qt, u, per)}'
                   + (same if b else f'<td>{FLUIDS[fl] if fl is not None else nurse if iv else ""}<td>{f"{ml}ml" if ml else nurse if iv else ""}')
                   + f'<td>{"<small>含于联合用药</small>" if covered else f"¥{cost:.2f}"}'
                   for n, qt, u, per, fl, ml, cost, iv, covered, b, _ in rxs)
    link = lambda c, n: f'<a href="/combo?id={c}&p={pid}&v={vid}" title="编辑联合用药">{esc(n)}</a>' if c else esc(n)  # c None: deleted since
    rows += "".join(f"<tr><td>💊💊 {link(c, n)}<td><td><td><td>¥{p:.2f}" for n, p, c in combos)  # 操作费 or 自定价
    rows += "".join(f"<tr><td>🩺 {esc(n)}<td><td><td><td>¥{p:.2f}" for n, p in ops)
    total = sum(r[6] for r in rxs) + sum(p for _, p, _ in combos) + sum(p for _, p in ops)
    hidden = f"<input type=hidden name=v value={vid}>"
    send = f'<form method=post action=/send_iv class=pay>{hidden}<button class="big orange">准备静脉注射</button><button class="big red" name=skin value=1>先皮试，再静脉注射</button></form>' \
        if not (sent or paid) and any(r[7] for r in rxs) else ""
    test = {1: '<span class="tag red">等待皮试</span> ', 2: '<span class="tag green">皮试通过</span> '}.get(skin, "")
    how = f"（{PAY_METHODS[method]}）" if method is not None else ""
    pay = f'''<form method=post action=/pay class=pay>{hidden}
        <button class="big green" name=method value=0>现金结账 ¥{total:.2f}</button>
        <button class="big blue" name=method value=1>电子结账 ¥{total:.2f}</button></form>''' if not paid \
        else f"<p>已结账{how}¥{total if paid_total is None else paid_total:.2f}</p>"
    if paid_total is not None:  # its 处方 was changed after paying
        more = total - paid_total
        pay += f'''<form method=post action=/pay class=due>{hidden}<b>修改后合计 ¥{total:.2f}，{"需补收" if more > 0 else "需退"} ¥{abs(more):.2f}</b>
            <button class=orange name=settle value=1>{"已补收" if more > 0 else "已退款"}</button></form>'''
    return f'''<div class="card visit"><div class=head><h3>病史 {created[:16]}{' ' + HEAVY if intensive else ''}</h3><span>{test}{tag(s)}</span></div>
        <form method=post action=/vitals data-autosave=on>{hidden}{SAVED}{vitals_cards(vid)}</form>
        <p>疾病定位：<b>{esc(site or "")}</b></p><p class=dx-text>{esc(note or "")}</p>
        <table><tr><th>项目<th>剂量<th>溶媒<th>溶媒量<th>金额{rows}</table>{bottle_cards(vid, rxs)}<br>{send}{pay}
        <h3>图片</h3><iframe class=photos src="/photos?v={vid}"></iframe></div>'''


def refill(vid, paid):
    """The 处方 of a 病史, to use again: ([drugs, 联合用药] for sameRx() in app.js, their names, a warning or "")."""
    drugs, names, gone, changed, first = [], [], [], [], {}  # first: bottle -> its first drug still there, as in drug_pickers
    for i, n, deleted, unit, was, per, qty, used, fl, ml, b, combo in db.execute(f"""SELECT {LINE}, d.name, d.deleted, d.unit, COALESCE(rx.unit, d.unit), d.dose,
            rx.qty, rx.dose, rx.fluid, rx.fluid_ml, rx.bottle, rx.combo FROM rx JOIN drug d ON d.id = rx.drug_id WHERE visit_id=? ORDER BY rx.bottle IS NOT NULL, rx.id""", (vid,)):
        if deleted:
            gone.append(n)
            continue
        names.append(n)
        count, each = (round(qty / used, 6), used) if used else split(qty, per)
        if paid and qty and was != unit:  # 3 (g) then is not 3 (mg) now: the drug's own amount instead
            changed.append(n)
            count, each = "", per or 1
        head = first.setdefault(b or i, i)
        drugs.append([i, count, each, head if head != i else None, fl, ml] + [combo] * bool(combo))
    combos = []
    for c, n, there in db.execute("""SELECT combo_id, name, EXISTS (SELECT 1 FROM combo_drug cd JOIN drug d ON d.id = cd.drug_id
            WHERE cd.combo_id = vc.combo_id AND NOT d.deleted) FROM visit_combo vc WHERE visit_id=? ORDER BY name""", (vid,)):
        (names if there else gone).append(n)
        if there:
            combos.append(c)
    warn = (f"已删除，不会填入：{'、'.join(gone)}。" if gone else "") + (f"单位已改，请核对用量：{'、'.join(changed)}。" if changed else "")
    return [drugs, combos], names, warn


def past_rx(pid):
    """使用上次相同处方, at the top of 新增病史: opens a time axis of the patient's 病史 that have drugs or 联合用药; a click on one fills
    them in, to be changed or saved like anything ticked by hand; the button takes them out again; prices are today's. Surgeries are not repeated. "" if there is none."""
    boxes = ""
    visits = db.execute("""SELECT id, created, paid, note FROM visit WHERE patient_id=? AND NOT deleted AND (EXISTS (SELECT 1 FROM rx WHERE visit_id = visit.id)
        OR EXISTS (SELECT 1 FROM visit_combo WHERE visit_id = visit.id)) ORDER BY created, id""", (pid,)).fetchall()
    for i, (vid, created, paid, note) in enumerate(visits):
        data, names, warn = refill(vid, paid)
        col = f"grid-column:{i + 1}"
        boxes += (f'''<button type=button class="box {"down" if i % 2 else "up"}" style="{col}" data-day={created[:10]} data-fill="{esc(json.dumps(data))}" onclick="sameRx(this)">'''
                  f'''<b>{created[:10]}</b> {esc(preview(note or "")[:24])}<br><small>{esc("、".join(names))}</small>{f"<br><small class=warn>{esc(warn)}</small>" if warn else ""}</button>'''
                  f'<div class="dot blue" style="{col}"></div>')
    return f'''<div class=reuse><button type=button onclick="rxDays(this)">使用上次相同处方</button> <small>选择哪一天的处方</small>
        <div class=tl data-arrows hidden><div class=line style="grid-column:1/{len(visits) + 2}"></div>{boxes}</div></div>''' if visits else ""


def visit_dialog(pid, name, v=None):
    """新增病史 (v None) or 修改病史 (v = a row of patient_page's visits query).
    Ticked drugs and surgeries are the 处方 (see rx.py); the rest stay hidden until searched for."""
    vid, created, site, note, sent, _, paid = v[:7] if v else (None, "", "", "", None, None, None)
    key = "edit" if v else "new"  # dialog id, and prefix of its table ids (both dialogs can be on the page)
    chosen = {k: rest for k, *rest in db.execute(f"SELECT {LINE}, qty, fluid, fluid_ml, bottle, dose FROM rx WHERE visit_id=? ORDER BY id", (vid,))}
    came = dict(db.execute(f"SELECT {LINE}, combo FROM rx WHERE visit_id=? AND combo", (vid,)))
    units = dict(db.execute(f"SELECT {LINE}, unit FROM rx WHERE visit_id=? AND unit IS NOT NULL", (vid,))) if paid else {}  # frozen, see save_visit
    combos = {c: (n, p) for c, n, p in db.execute("SELECT combo_id, name, price FROM visit_combo WHERE visit_id=?", (vid,))}
    intensive = v and one("SELECT intensive FROM visit WHERE id=?", (vid,))[0]
    ops = [(p is not None, row(i, f"o{i}", p is not None, esc(n), amount(f"p{i}", p, "价格（元）", p is not None)))
                  for i, n, p in db.execute("""SELECT c.id, c.name, op.price FROM choice c LEFT JOIN op ON op.choice_id = c.id AND op.visit_id = ?
                      WHERE c.kind = 'surgery' AND (NOT c.deleted OR op.id IS NOT NULL) ORDER BY c.name""", (vid,))]
    # name=rx: this form has the 处方; without it a paid one is left alone (save_visit)
    rx = f'<input type=hidden name=rx value=1><div class=pick>{drug_pickers(key, chosen, combos=True, chosen_combos=combos, units=units, came=came)}{picker(key + "op", "surgeries", *("".join(r for on, r in ops if on == x) for x in (False, True)), "简单普通外科手术")}</div>'
    notes = "".join(f"<label>{h}<textarea class=grow name=note{k} rows=1{' autofocus' if k == 0 else ''}>{esc(text)}</textarea></label>"
                    for k, (h, text) in enumerate(note_parts(note).items()))
    # autosave (app.js): a 处方 the nurse can already see, or that is paid, is saved only when the dialog is closed, never half typed
    mode = "new" if not v else "close" if sent or paid else "on"
    note_saved = "<small class=saved>{}：关闭时才保存</small>".format("已结账" if paid else "护士已收到") if mode == "close" else SAVED
    # the human model is archived for now: {BODY} right after <div class=dx> (and ui.BODY) brings it back
    return f'''<dialog id={key}><form method=post action=/visit data-autosave={mode} data-back="/p?id={pid}{f"&v={vid}" if v else ""}">
<input type=hidden name=id value={pid}>{f"<input type=hidden name=v value={vid}>" if v else ""}
<div class=head><h2>{esc(name)}：{"修改病史 " + created[:10] if v else "新增病史"} <small>Enter 下一格，连按两次 Enter 保存并关闭，Shift+Enter 换行</small></h2>{note_saved}<button type=button class=x onclick="done(this.form)">⊗</button></div>
{about(pid)}
<p><label>日期 <input name=created class=when value="{(created or str(datetime.now()))[:16]}" pattern="{WHEN}" title="如 2025-3-5 14:30，或只写日期 2025-3-5" autocomplete=off></label>
  <button type=button title="选择日期" aria-label="选择日期" onclick="pickDay(this)">📅</button><input type=date class=day tabindex=-1 aria-hidden=true min=1900-01-01 max={date.today()} oninput="setDay(this)">
  <small>点 📅 选日期，或直接输入即可改成任何时间，如 2025-3-5 14:30，或只写日期</small></p>{"" if v else past_rx(pid)}
<div class=dx><input name=site list=sites placeholder="疾病定位：人体系统" value="{esc(site or "")}" oninput="show(this)">
  <div class=notes>{notes}<label class=heavy><input type=checkbox name=intensive value=1{' checked' if intensive else ''}> {HEAVY} 重症，需重点护理（护士站显示）</label></div></div>
{vitals_cards(vid)}
{rx}</form></dialog>'''


# ---------- POST actions: take form dict, return where to redirect ----------

def back(vid):  # the patient page with this visit open
    return f"/p?id={one('SELECT patient_id FROM visit WHERE id=?', (vid,))[0]}&v={vid}"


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
    weight = float(f["weight"]) if "weight" in f else None
    if weight is not None and not 0.5 <= weight <= 300:  # also refuses nan
        raise ValueError("体重：0.5–300 kg")
    height = float(f["height"]) if "height" in f else None
    if height is not None and not 30 <= height <= 250:
        raise ValueError("身高：30–250 cm")
    vals = {**{k: f.get(k) for k in INFO}, "name": f["name"], "dob": dob, "weight": weight, "height": height,
            "area": area(f.get("address")), "origin_area": area(f.get("origin"))}
    with db:
        if "id" in f:
            pid = int(f["id"])
            change(f"UPDATE patient SET {', '.join(k + '=?' for k in vals)} WHERE id=? AND NOT deleted", (*vals.values(), pid))
        else:
            pid = db.execute(f"INSERT INTO patient({', '.join(vals)}) VALUES({', '.join('?' * len(vals))})", tuple(vals.values())).lastrowid
    return f"/p?id={pid}"


def prescription(f, vid):
    """The dialog's form -> (rx lines, 联合用药, surgeries). A combo already in this visit keeps the price it was prescribed at;
    drugs follow the drug's price, unit and 规格 until the visit is paid (db.RX_LINE; pay() freezes them in rx).
    A ticked combo adds its 操作费, or its 自定价, which covers its drugs.
    The lines its tick put in say so (k<line>); of a drug with none that do, the first line is taken for it.
    ponytail: a covered line is covered at whatever quantity; the same drug added once more is a line of its own, and charged."""
    old_combo = {c: (n, p) for c, n, p in db.execute("SELECT combo_id, name, price FROM visit_combo WHERE visit_id=?", (vid,))}
    old_cover = db.execute("SELECT DISTINCT covered, drug_id FROM rx WHERE visit_id=? AND covered", (vid,)).fetchall()  # combo, drug it pays for
    current = {c: (n, p, fee) for c, n, p, fee in db.execute("SELECT id, name, price, fee FROM combo")}
    combos, pays = [], []  # pays: (自定价 combo, drug it pays for)
    for cid in sorted(current.keys() | old_combo.keys()):
        if f"c{cid}" not in f:
            continue
        if cid in old_combo:  # already in this visit: exactly as prescribed, whatever happened to the combo since (edited, deleted)
            combos.append((cid, *old_combo[cid]))
            pays += [x for x in old_cover if x[0] == cid]
        else:
            name, price, fee = current[cid]
            combos.append((cid, name, fee if price is None else price))
            if price is not None:
                pays += ((cid, d) for d, in db.execute("SELECT DISTINCT drug_id FROM combo_drug WHERE combo_id=?", (cid,)))
    drugs = {d["line"]: d for d in ticked_drugs(f)}
    came = {k: int(f[f"k{k}"]) for k in drugs if f"c{f.get(f'k{k}')}" in f}  # line -> the ticked combo that put it in
    lines, covered = [], {}  # covered: line -> the combo that pays for it
    for cid, did in pays:
        its = sorted(k for k, d in drugs.items() if d["id"] == did)
        for k in [k for k in its if came.get(k) == cid] or [k for k in its if k not in came and k not in covered][:1]:
            covered[k] = cid
    for k, d in drugs.items():
        head = drugs[d["bottle"] or k]  # its bottle's first drug has the fluid
        lines.append((k, d["id"], d["qty"], d["price"], d["unit"], d["per"], head["fluid"], head["ml"], covered.get(k, 0), d["bottle"], came.get(k)))
    ops = []
    for sid, in db.execute("SELECT id FROM choice WHERE kind = 'surgery'").fetchall():
        if f"o{sid}" in f:  # ticked; the doctor sets the price
            price = float(f[f"p{sid}"])
            if not 0 <= price < 1e6:
                raise ValueError("bad price")
            ops.append((sid, price))
    return lines, combos, ops


def vitals(f):
    """The dialog's measurements -> [(at, *values in VITALS order)]: its lines (vital<n>), and what is still in the boxes, no Enter yet: one now
    per device. Every save sends them all, so the boxes' are not saved twice."""
    now, info, out = str(datetime.now())[:16], {c: x for c, *x in VITALS}, []
    given = [(now, {c: f[c] for c in cs if c in f}) for *_, cs in DEVICES]
    for k in f:
        if re.fullmatch("vital[0-9]+", k):
            if not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}( [a-z0-9_]+=[0-9.]+)+", f[k]):
                raise ValueError(f[k])
            datetime.strptime(f[k][:16], "%Y-%m-%d %H:%M")  # ValueError: no such day or time
            given.append((f[k][:16], dict(x.split("=") for x in f[k][17:].split())))
    for at, xs in given:
        xs = {c: float(x) for c, x in xs.items()}
        for c, x in xs.items():
            label, *_, lo, hi = info[c]  # KeyError (-> 400): no such thing
            if not lo <= x <= hi:  # also refuses nan
                raise ValueError(f"{label} {x} 不在 {lo}–{hi} 之间")
        if ("bp_sys" in xs) != ("bp_dia" in xs):
            raise ValueError("血压要填收缩压和舒张压两个数")
        if xs:
            out.append((at, *map(xs.get, info)))
    return out


def put_vitals(vid, readings):  # these instead of what was there
    db.execute("DELETE FROM vital WHERE visit_id=?", (vid,))
    db.executemany(f"INSERT INTO vital(visit_id, at, {', '.join(c for c, *_ in VITALS)}) VALUES(?,?{',?' * len(VITALS)})", [(vid, *x) for x in readings])


def save_vitals(f):  # POST /vitals: the measurements alone, changed in the 病史 on the patient's page
    vid, readings = int(f["v"]), vitals(f)
    with db:
        change("UPDATE visit SET edited = datetime('now', 'localtime') WHERE id=? AND NOT deleted", (vid,))
        put_vitals(vid, readings)
    return back(vid)


# What the 日期 box takes, for the browser and for when(): year, month, day, maybe hour and minute, with anything between them
WHEN = r"\s*\d{4}[^\d]+\d{1,2}[^\d]+\d{1,2}([^\d]+\d{1,2}[^\d]+\d{1,2}([^\d]+\d{1,2})?)?[^\d]*"


def when(text, now):  # the 日期 box -> visit.created; now: what it says if the box was not changed (it shows no seconds)
    if text.strip() == now[:16]:
        return now
    if not re.fullmatch(WHEN, text):
        raise ValueError(text)
    d = datetime(*map(int, re.findall(r"\d+", text)[:5]))  # ValueError: no such day or time
    if not datetime(1900, 1, 1) <= d < datetime.now() + timedelta(days=1):  # a day's room: another computer's clock may be ahead
        raise ValueError(text)
    return str(d)


def bill(vid):  # a paid 病史's total, at its frozen prices
    return db.execute("""SELECT (SELECT TOTAL(COALESCE(NULLIF(qty, 0), 1) * price) FROM rx WHERE visit_id = v.id AND NOT covered) + (SELECT TOTAL(price) FROM visit_combo
        WHERE visit_id = v.id) + (SELECT TOTAL(price) FROM op WHERE visit_id = v.id) FROM visit v WHERE id=?""", (vid,)).fetchone()[0]


def save_visit(f):
    """POST /visit, from the dialog: new 病史, or (with v) changes to one. In a paid one the drugs already there keep the price and
    unit they were paid at, new ones cost today's price, and if the total changes, what was paid is kept beside it (paid_total)."""
    pid, vid = int(f["id"]), int(f["v"]) if "v" in f else None
    texts = [f.get("site", "").strip(), note_text(f), int("intensive" in f)]
    readings = vitals(f)
    cols = ["site", "note", "intensive"]
    with db:
        if vid is None:
            vid = db.execute(f"INSERT INTO visit(patient_id, {', '.join(cols)}) VALUES(?{', ?' * len(cols)})", (pid, *texts)).lastrowid
            paid = paid_total = None
            created = str(datetime.now())[:19]
        else:
            paid, paid_total, created = one("SELECT paid, paid_total, created FROM visit WHERE patient_id=? AND id=? AND NOT deleted", (pid, vid))
            db.execute(f"UPDATE visit SET {', '.join(c + '=?' for c in cols)} WHERE id=?", (*texts, vid))
        put_vitals(vid, readings)
        db.execute("UPDATE visit SET created=?, edited = datetime('now', 'localtime') WHERE id=?", (when(f.get("created", created), created), vid))
        if not paid or "rx" in f:
            before, lines, combos, ops = bill(vid), *prescription(f, vid)
            if paid:
                old = {k: x for k, *x in db.execute(f"SELECT {LINE}, price, unit, qty FROM rx WHERE visit_id=?", (vid,))}
                for i, (k, d, qty, price, unit, *rest) in enumerate(lines):
                    was, its, amount = old.get(k, (price, unit, qty))
                    if (amount == 0) == (qty == 0):
                        price = was
                    elif qty and its != unit:  # 默认量 then, an amount now, typed in a unit there is no price for any more
                        raise ValueError("单位已改")
                    lines[i] = (k, d, qty, price, its, *rest)
            ivs = lambda: {d for d, in db.execute("SELECT d.id FROM rx JOIN drug d ON d.id = rx.drug_id WHERE visit_id=? AND d.route = 1", (vid,))}
            tested, was = ivs(), bottles(vid)
            for table in ("rx", "visit_combo", "op"):
                db.execute(f"DELETE FROM {table} WHERE visit_id=?", (vid,))
            db.executemany("""INSERT INTO rx(visit_id, line, drug_id, qty, price, unit, dose, fluid, fluid_ml, covered, bottle, combo)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", [(vid, *x) for x in lines])
            db.executemany("INSERT INTO visit_combo VALUES(?,?,?,?)", [(vid, *x) for x in combos])
            db.executemany("INSERT INTO op(visit_id, choice_id, price) VALUES(?,?,?)", [(vid, *x) for x in ops])
            changed(vid, was)
            if paid:
                due = before if paid_total is None else paid_total
                db.execute("UPDATE visit SET paid_total=? WHERE id=?", (due if abs(bill(vid) - due) >= 0.005 else None, vid))
            elif not ivs():  # nothing left for the nurse to set up
                db.execute("UPDATE visit SET iv_sent = NULL, skin = NULL WHERE id=? AND iv_done IS NULL", (vid,))
            elif ivs() - tested:  # 皮试 passed, but not with this drug: once more
                db.execute("UPDATE visit SET skin = 1 WHERE id=? AND skin = 2 AND iv_done IS NULL", (vid,))
    return back(vid)


def save_history(f):  # POST /patient/history: one type of 其他病史; emptied = removed
    pid, kind, text = int(f["id"]), f["kind"], f.get("text", "").replace("\r\n", "\n").strip()
    if kind not in HISTORY:
        raise ValueError(kind)
    one("SELECT 1 FROM patient WHERE id=? AND NOT deleted", (pid,))
    with db:
        if text:
            db.execute("INSERT OR REPLACE INTO patient_history VALUES(?,?,?)", (pid, kind, text))
        else:
            db.execute("DELETE FROM patient_history WHERE patient_id=? AND kind=?", (pid, kind))
    return f"/p?id={pid}"


def delete_patient(f):  # POST /patient/delete: hidden everywhere, not removed: medical records are kept (deleted=1 in the database)
    with db:
        change("UPDATE patient SET deleted=1 WHERE id=?", (int(f["id"]),))
    return "/"


def delete_visit(f):  # POST /visit/delete (✕ on the timeline): hidden everywhere, not removed, like a deleted patient
    vid = int(f["v"])
    with db:
        db.execute("UPDATE visit SET deleted=1 WHERE id=?", (vid,))
    return back(vid).split("&")[0]  # the patient page, showing their latest remaining 病史


def edit_diseases(f):  # POST /disease (基础疾病 / 药物过敏): ✕ removes one, 无 sets / clears none, ⊕ adds the selected one
    pid, more = int(f["id"]), ""
    one("SELECT 1 FROM patient WHERE id=? AND NOT deleted", (pid,))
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
                db.execute("INSERT OR IGNORE INTO patient_disease(patient_id, choice_id) VALUES(?,?)", (pid, int(f["c"])))
                db.execute(f"UPDATE patient SET {NONE[row[0]]}=0 WHERE id=?", (pid,))
                more = f"&add={row[0]}" + (f"&care={int(f['c'])}" if row[0] == "disease" else "")  # its window, then ready for the next one
    return f"/p?id={pid}{more}"


def save_care(f):  # POST /disease/care: a 基础疾病's 目前治疗; emptied = removed
    with db:
        change("UPDATE patient_disease SET therapy=? WHERE patient_id=? AND choice_id=?",
               (f.get("therapy", "").replace("\r\n", "\n").strip() or None, int(f["id"]), int(f["c"])))
    return f"/p?id={int(f['id'])}"


def send_iv(f):  # POST /send_iv (准备静脉注射): puts the visit in the nurse queue; skin=1 (先皮试): for a 皮试 first
    with db:
        db.execute("""UPDATE visit SET iv_sent = datetime('now', 'localtime'), iv_changed = NULL, iv_was = NULL, skin = ? WHERE id=? AND iv_sent IS NULL AND paid IS NULL
            AND EXISTS (SELECT 1 FROM rx JOIN drug d ON d.id = drug_id WHERE visit_id = visit.id AND d.route = 1)""", (1 if f.get("skin") == "1" else None, int(f["v"])))
    return back(int(f["v"]))


def swap_bottles(f):  # POST /iv/order: bottles a and b (each by its first drug's line number, see db.LINE) trade places. The order of a 处方 is that of its rx ids
    vid, a, b = int(f["v"]), int(f["a"]), int(f["b"])
    lines = db.execute(f"""SELECT rx.id, COALESCE(rx.bottle, {LINE}) FROM rx JOIN drug d ON d.id = rx.drug_id JOIN visit ON visit.id = rx.visit_id
        WHERE rx.visit_id=? AND d.route = 1 AND NOT visit.deleted ORDER BY rx.bottle IS NOT NULL, rx.id""", (vid,)).fetchall()
    ids = {}
    for i, head in lines:
        ids.setdefault(head, []).append(i)
    order = list(ids)
    x, y = order.index(a), order.index(b)  # ValueError: changed meanwhile, no longer a bottle of its own
    order[x], order[y] = b, a
    new = list(zip(sorted(i for i, _ in lines), (i for head in order for i in ids[head])))
    with db:
        was = bottles(vid)
        db.executemany("UPDATE rx SET id = -? WHERE id=?", new)  # by way of negative ids: two lines never share one
        db.execute("UPDATE rx SET id = -id WHERE id < 0")
        changed(vid, was)
        db.execute("UPDATE visit SET edited = datetime('now', 'localtime') WHERE id=?", (vid,))
    return back(vid)


def pay(f):  # POST /pay: 现金结账 (method 0) or 电子结账 (method 1); settle: the difference after changing a paid one is settled
    if "settle" in f:
        with db:
            db.execute("UPDATE visit SET paid_total = NULL WHERE id=?", (int(f["v"]),))
        return back(int(f["v"]))
    method = int(f["method"])
    if method not in (0, 1):
        raise ValueError(method)
    with db:
        if db.execute("UPDATE visit SET paid = datetime('now', 'localtime'), pay_method=? WHERE id=? AND paid IS NULL",
                      (method, int(f["v"]))).rowcount:  # freeze what was charged and written: kept whatever changes later
            db.execute(f"""UPDATE rx SET (price, unit) = (SELECT {LINE_PRICE.format("rx.qty")}, d.unit FROM drug d WHERE d.id = rx.drug_id)
                WHERE visit_id=?""", (int(f["v"]),))
    return back(int(f["v"]))
