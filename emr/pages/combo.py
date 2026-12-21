"""联合用药: named sets of drugs (e.g. 炎1), prescribed with one tick in the 病史 dialog.
The portal's 新增联合模式 dialog adds one; clicking one in the portal's search opens /combo?id= to edit or delete it."""
from ..db import db
from ..ui import esc, page
from .rx import drug_pickers, ticked_drugs


def combo_form(cid=None, name="", chosen=None):
    delete = '''<button class=red formaction=/combo/delete formnovalidate onclick="return confirm('确定删除该联合用药？')">删除</button>'''
    return f'''<form method=post action=/combo onkeydown="return event.key != 'Enter' || event.isComposing">
{f"<input type=hidden name=id value={cid}>" if cid else ""}<input class=search name=name required placeholder="名称，如：炎1" value="{esc(name)}">
<div class=pick>{drug_pickers(f"c{cid or 'new'}", chosen or {}, fluids=False)}</div>
<button class=big>{"保存" if cid else "添加"}</button> {delete if cid else ""}</form>'''


def new_combo_dialog():
    return f'''<dialog id=newcombo><div class=head><h2>新增联合模式</h2>
<button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>{combo_form()}</dialog>'''


def combo_page(q):  # GET /combo?id=
    cid = int(q["id"])
    row = db.execute("SELECT name FROM combo WHERE id=?", (cid,)).fetchone()
    if not row:
        raise KeyError(cid)
    chosen = {d: (qt, None, None) for d, qt in db.execute("SELECT drug_id, qty FROM combo_drug WHERE combo_id=?", (cid,))}
    return page(f'<a href="/">← 首页</a><div class=card><h2>编辑联合用药</h2>{combo_form(cid, row[0], chosen)}</div>')


def save_combo(f):  # POST /combo: new (no id) or changed
    lines = [(did, qty) for did, _, qty, _, _ in ticked_drugs(f)]
    if not lines:
        raise ValueError("联合用药至少要有一种药")
    with db:
        if "id" in f:
            cid = int(f["id"])
            if not db.execute("UPDATE combo SET name=? WHERE id=?", (f["name"], cid)).rowcount:
                raise KeyError(cid)
            db.execute("DELETE FROM combo_drug WHERE combo_id=?", (cid,))
        else:
            cid = db.execute("INSERT INTO combo(name) VALUES(?)", (f["name"],)).lastrowid
        db.executemany("INSERT INTO combo_drug VALUES(?,?,?)", [(cid, *x) for x in lines])
    return "/"


def delete_combo(f):  # POST /combo/delete: prescriptions made with it are copies, so nothing else changes
    with db:
        db.execute("DELETE FROM combo WHERE id=?", (int(f["id"]),))
    return "/"
