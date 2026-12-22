"""Drugs: the 新增药品 dialog (opened from the portal, /drugs and the 病史 dialog), the list by 种类 (/drugs), the edit page, and delete."""
from ..db import ROUTES, db
from ..ui import dose, esc, num, options, page
from .rx import AMOUNT_HINT, drug_row


def new_drug_dialog(rx=False):
    """种类 and 名字 are required; the gray boxes are optional. rx=True: opened from a 病史 dialog (openDrug() in app.js), which stays
    open: createDrug() saves the drug and puts it, ticked, in that dialog's picker for its 种类."""
    kinds = " / ".join(ROUTES)
    return f'''<dialog id=newdrug><form method=post action=/drug{' onsubmit="createDrug(event)"' if rx else ""}>
<div class=head><h2>新增药品</h2><button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>
<div class=grid2><input name=route list=routes required pattern="{"|".join(ROUTES)}" title="{kinds}" placeholder="🔍 种类：{kinds}" autocomplete=off>
  <input name=name required placeholder="名字"></div>
<div class="grid2 optional"><input name=maker placeholder="厂商"><input name=price type=number step=any min=0 placeholder="单价（元/单位）">
  <input name=cost type=number step=any min=0 placeholder="成本（元/单位）"><input name=unit placeholder="单位：g / mg / 粒 / 片 / 支">
  <input name=dose type=number step=any min=0 placeholder="单位剂量，如 0.75"><input name=count type=number step=any min=0 placeholder="默认单位数，如 3">
  <textarea name=note rows=2 placeholder="说明"></textarea></div>
<p>{AMOUNT_HINT}</p>
<datalist id=routes>{"".join(f"<option>{r}" for r in ROUTES)}</datalist>
<button class=big>添加</button></form></dialog>'''




def drugs_page(q):  # GET /drugs: every drug, one card per 种类
    rows = [""] * len(ROUTES)
    for i, n, m, u, route, price, per, count in db.execute(
            "SELECT id, name, maker, unit, route, price, dose, count FROM drug WHERE NOT deleted ORDER BY name"):
        rows[route] += (f'<tr><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>¥{price:.2f}{"/" + esc(u) if u else ""}'
                        f'<td><small>{f"单位剂量 {num(per)}{esc(u)}" if per else ""}</small>'
                        f'<td><small>{"默认 " + dose(count * (per or 1), u, per) if count else ""}</small>')
    cards = "".join(f'<div class=card><h3>{r} <small>{rows[k].count("<tr>")} 种</small></h3>'
                    f'<table>{rows[k] or "<tr><td><small>暂无</small>"}</table></div>' for k, r in enumerate(ROUTES))
    return page(f'''<a href="/">← 首页</a><div class=head><h2>💊 药品</h2>
        <button onclick="document.getElementById('newdrug').showModal()">+ 新增药品</button></div>{cards}{new_drug_dialog()}''')


def drug_page(q):  # edit one drug
    d = db.execute("SELECT id, name, maker, unit, route, price, cost, note, dose, count FROM drug WHERE id=?", (int(q["id"]),)).fetchone()
    if not d:
        raise KeyError(q["id"])
    did, name, maker, unit, route, price, cost, note, per_unit, count = d
    per = esc(unit or "单位")
    return page(f'''<a href="/">← 首页</a><form class=card method=post action=/drug><h2>编辑药品</h2>
        <input type=hidden name=id value={did}>
        <label>名字 <input name=name required value="{esc(name)}"></label>
        <label>种类 <select name=route>{options(((r, r) for r in ROUTES), ROUTES[route])}</select></label>
        <label>厂商 <input name=maker value="{esc(maker or "")}"></label>
        <label>单位 <input name=unit value="{esc(unit)}" placeholder="g / mg / 粒 / 片 / 支"> <small>总量和单价都按这个单位</small></label>
        <label>单位剂量 <input class=qty name=dose type=number step=any min=0 value="{num(per_unit) if per_unit else ""}" placeholder="如 0.75"> {per}
          <small>可不填</small></label>
        <label>默认单位数 <input class=qty name=count type=number step=any min=0 value="{num(count) if count else ""}" placeholder="如 3">
          <small>可不填</small></label>
        <p>{AMOUNT_HINT}</p>
        <label>单价（元/{per}） <input name=price type=number step=any min=0 value="{num(price)}"></label>
        <label>成本（元/单位） <input name=cost type=number step=any min=0 value="{num(cost) if cost is not None else ""}"></label>
        <label>说明<br><textarea name=note rows=4 cols=50>{esc(note or "")}</textarea></label>
        <button>保存</button> <button class=red formaction=/drug/delete formnovalidate
        onclick="return confirm('确定删除该药品？')">删除药品</button></form>''')


def drug_row_page(q):  # GET /drug/row?id=&fluids=: a drug just added from a picker, as a ticked row for it (newDrug in app.js)
    d = db.execute("SELECT id, name, maker, unit, route, dose, count FROM drug WHERE id=?", (int(q["id"]),)).fetchone()
    if not d:
        raise KeyError(q["id"])
    i, name, maker, unit, route, per, count = d
    ticked = (count * (per or 1), None, None, None, per) if count else (None,)  # at the 默认单位数, if it has one
    return drug_row(i, name, maker, unit, route, ticked, q.get("fluids") == "1", per, count)


def defaults(f):  # a form's 单位 / 单位剂量 / 默认单位数 -> (unit, dose, count), checked; a number left empty = None
    per, count = (float(f[k]) if k in f else None for k in ("dose", "count"))
    if not all(x is None or 0 < x < 1e6 for x in (per, count)):  # also refuses nan / inf
        raise ValueError("单位剂量、默认单位数：大于 0 的数")
    return f.get("unit", "").strip(), per, count


def save_defaults(f):  # POST /drug/defaults: double-click on a drug in a 病史 / 联合用药 picker; answers with its new row
    did = int(f["id"])
    with db:
        if not db.execute("UPDATE drug SET unit=?, dose=?, count=? WHERE id=?", (*defaults(f), did)).rowcount:
            raise KeyError(did)
    return f"/drug/row?id={did}&fluids={int(f.get('fluids') == '1')}"


def save_drug(f):  # POST /drug: from the dialog (new drug), the edit page (with id), or a picker (with fluids: answers with the row)
    route = ROUTES.index(f["route"])  # ValueError unless it is one of ROUTES
    price, cost = float(f.get("price", 0)), float(f["cost"]) if "cost" in f else None
    if not (price >= 0 and (cost is None or cost >= 0)):
        raise ValueError("bad price or cost")
    vals = (f["name"], f.get("maker"), route, price, cost, f.get("note"), *defaults(f))
    with db:
        if "id" in f:
            db.execute("UPDATE drug SET name=?, maker=?, route=?, price=?, cost=?, note=?, unit=?, dose=?, count=? WHERE id=?",
                       (*vals, int(f["id"])))
        else:
            did = db.execute("INSERT INTO drug(name, maker, route, price, cost, note, unit, dose, count) VALUES(?,?,?,?,?,?,?,?,?)",
                             vals).lastrowid
            if "fluids" in f:
                return f"/drug/row?id={did}&fluids={int(f['fluids'] == '1')}"
    return "/"


def delete_drug(f):  # POST /drug/delete: hidden, not removed, so old prescriptions and the ML matrix keep it
    with db:
        db.execute("UPDATE drug SET deleted=1 WHERE id=?", (int(f["id"]),))
    return "/"
