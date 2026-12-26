"""联合用药: named sets of drugs (e.g. 炎1), prescribed with one tick in the 病史 dialog.
Each is in a group (设置 → 药房 → 联合用药分类; 炎🔥 and 牙🦷 to start) and priced one of two ways, chosen in its form:
药价合计 + 操作费 (fee), or a 自定价 (price) that covers its drugs. /combos lists them by group; the 新增联合模式 dialog
adds one; /combo?id= edits or deletes it."""
from ..db import LINE_PRICE, change, combo_total, db, one
from ..ui import NO_ENTER, SAVED_LEAVING, esc, num, options, page
from .drug import STORE, new_drug_dialog
from .rx import drug_pickers, ticked_drugs


def combos():  # every combo: (id, name, its drugs, price, how it is priced, group id)
    rows = db.execute(f"""SELECT c.id, c.name, (SELECT group_concat(name, '、') FROM (SELECT x.name FROM combo_drug o JOIN drug x ON x.id = o.drug_id
        WHERE o.combo_id = c.id ORDER BY o.rowid)), SUM({LINE_PRICE.format("cd.qty")} * COALESCE(NULLIF(cd.qty, 0), 1)), c.price, c.fee, c.group_id FROM combo c
        JOIN combo_drug cd ON cd.combo_id = c.id JOIN drug d ON d.id = cd.drug_id GROUP BY c.id ORDER BY c.name""")
    return [(i, n, ds, combo_total(p, fee, drugs), "自定价" if p is not None else f"含操作费 ¥{fee:.2f}" if fee else "", g)
            for i, n, ds, drugs, p, fee, g in rows]


def origin(q):  # where the edit page was opened from, and goes back to: a 病史 (p = patient, v, edit = in its dialog), or the list
    if "p" not in q:
        return "/combos"
    pid, vid = int(q["p"]), int(q["v"]) if "v" in q else None
    if not db.execute("""SELECT 1 FROM patient p WHERE id = ?1 AND NOT deleted
            AND (?2 IS NULL OR EXISTS (SELECT 1 FROM visit WHERE id = ?2 AND patient_id = p.id AND NOT deleted))""", (pid, vid)).fetchone():
        return "/combos"  # deleted meanwhile
    return f"/p?id={pid}" + (f"&v={vid}" + ("&edit=1" if "edit" in q else "") if vid is not None else "")


def combo_form(cid=None, name="", chosen=None, group=None, price=None, fee=0, q={}):  # q: see origin(); sent along with the form
    came = "".join(f"<input type=hidden name={k} value={int(q[k])}>" for k in ("p", "v", "edit") if k in q)
    buttons = '''<button>保存</button> <button class=green name=new value=1 formaction=/combo onclick="return saveNew(this)">另存为新联合用药</button>
<button class=red formaction=/combo/delete formnovalidate onclick="return confirm('确定删除该联合用药？')">删除</button>'''
    groups = db.execute("SELECT id, name FROM choice WHERE kind = 'combo_group' AND (NOT deleted OR id = ?) ORDER BY id", (group,))
    custom = price is not None
    # typing in a price box picks its mode
    return f'''<form method=post action=/combo{f' autocomplete=off data-autosave=close data-back="{esc(origin(q))}"' if cid else ''}>
{f"<input type=hidden name=id value={cid}>{came}{NO_ENTER}{SAVED_LEAVING}" if cid else ""}<div class=pricing><input class=search name=name autofocus required placeholder="名称，如：炎1" value="{esc(name)}">
<select name=group><option value="">未分类</option>{options(groups, group)}</select></div>
<div class=pricing><b>价格：</b><label><input type=radio name=mode value=sum{"" if custom else " checked"}> 药价合计 + 操作费
  <input class=qty name=fee type=number step=any min=0 placeholder="元" value="{num(fee) if fee else ""}" oninput="this.form.mode.value = 'sum'"></label>
<label><input type=radio name=mode value=custom{" checked" if custom else ""}> 自定价
  <input class=qty name=price type=number step=any min=0 placeholder="元" value="{num(price) if custom else ""}" oninput="this.form.mode.value = 'custom'"></label></div>
<div class=pick>{drug_pickers(f"c{cid or 'new'}", chosen or {})}</div>
{buttons if cid else "<button class=big>添加</button>"}</form>'''


def new_combo_dialog():
    return f'''<dialog id=newcombo><div class=head><h2>新增联合模式</h2>
<button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>{combo_form()}</dialog>'''


def combos_page(q):  # GET /combos: one card per group; combos in no group (or a deleted one) under 未分类
    groups = db.execute("SELECT id, name FROM choice WHERE kind = 'combo_group' AND NOT deleted ORDER BY id").fetchall()
    rows, shown = {}, {g for g, _ in groups}
    for i, n, ds, total, how, g in combos():
        g = g if g in shown else None
        rows[g] = rows.get(g, "") + f'<tr><td><a class=row href="/combo?id={i}">{esc(n)}</a><td><small>{esc(ds)}</small><td>¥{total:.2f} <small>{how}</small>'
    cards = "".join(f'<div class=card><h3>{esc(title)}</h3><table>{rows.get(g) or "<tr><td><small>暂无</small>"}</table></div>'
                    for g, title in groups + [(None, "未分类")] if g is not None or None in rows)
    return page(f'''<a class=back href="{STORE}">← 药房</a><div class=head><h2>💊💊 联合用药</h2>
        <button onclick="document.getElementById('newcombo').showModal()">+ 新增联合模式</button></div>{cards}{new_combo_dialog()}{new_drug_dialog()}''')


def combo_page(q):  # GET /combo?id= [&p=&v=&edit=1: from a 病史]
    cid = int(q["id"])
    row = one("SELECT name, group_id, price, fee FROM combo WHERE id=?", (cid,))
    chosen = {k: (qt, fl, ml, b, None) for k, qt, fl, ml, b in db.execute("SELECT line, qty, fluid, fluid_ml, bottle FROM combo_drug WHERE combo_id=? ORDER BY rowid", (cid,))}
    return page(f'<a class=back href="{esc(origin(q))}">← {"病史" if "p" in q else "联合用药"}</a><div class=card><h2>编辑联合用药</h2>{combo_form(cid, row[0], chosen, *row[1:], q)}</div>{new_drug_dialog()}')


def save_combo(f):  # POST /combo: new (no id, or 另存为新联合用药: new; the one with this id stays as it was) or changed
    drugs = {d["line"]: d for d in ticked_drugs(f)}
    heads = {i: drugs[d["bottle"] or i] for i, d in drugs.items()}  # its bottle's first drug has the fluid
    lines = [(i, d["id"], d["qty"], d["bottle"], heads[i]["fluid"], heads[i]["ml"]) for i, d in drugs.items()]
    if not lines:
        raise ValueError("联合用药至少要有一种药")
    group = int(f["group"]) if f.get("group") else None
    if group is not None and not db.execute("SELECT 1 FROM choice WHERE id=? AND kind = 'combo_group'", (group,)).fetchone():
        raise ValueError("no such group")
    price, fee = (float(f["price"]), 0) if f.get("mode") == "custom" else (None, float(f.get("fee", 0)))  # KeyError: 自定价 left empty
    if not all(0 <= x < 1e6 for x in (price or 0, fee)):
        raise ValueError("bad price")
    vals, back = (f["name"], group, price, fee), origin(f)  # everything checked before anything is saved
    with db:
        if "id" in f and "new" not in f:
            cid = int(f["id"])
            change("UPDATE combo SET name=?, group_id=?, price=?, fee=? WHERE id=?", (*vals, cid))
            db.execute("DELETE FROM combo_drug WHERE combo_id=?", (cid,))
        else:
            # never the id of a deleted one that a 病史 still has: that would make it this one
            cid, = db.execute("SELECT 1 + MAX(COALESCE((SELECT MAX(id) FROM combo), 0), COALESCE((SELECT MAX(combo_id) FROM visit_combo), 0))").fetchone()
            db.execute("INSERT INTO combo(id, name, group_id, price, fee) VALUES(?,?,?,?,?)", (cid, *vals))
        db.executemany("INSERT INTO combo_drug(combo_id, line, drug_id, qty, bottle, fluid, fluid_ml) VALUES(?,?,?,?,?,?,?)", [(cid, *x) for x in lines])
    return back


def delete_combo(f):  # POST /combo/delete: prescriptions made with it are copies, so nothing else changes
    back = origin(f)
    with db:
        db.execute("DELETE FROM combo WHERE id=?", (int(f["id"]),))
    return back
