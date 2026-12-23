"""Drugs: the 新增药品 dialog (opened from the portal, /drugs and the 病史 dialog), the list by 种类 (/drugs), the edit page, and delete."""
from ..db import ROUTES, change, db, one
from ..ui import SAVED, dose, esc, num, options, page
from .rx import drug_row


def unit_text(unit):  # the drug's unit in a label; follows what is typed in the form's 单位 box (showUnit() in app.js)
    return f"<span class=u>{esc(unit or '单位')}</span>"


def pack(unit, per, count):  # the amount a drug's price is for, e.g. 0.25g × 24; showUnit() in app.js writes the same while typing
    return f"{num(per or count or 1)}{esc(unit or '单位')}" + (f" × {num(count)}" if per and count else "")


def amount_hint(unit=""):
    u = unit_text(unit)
    return f"<small>开处方时：单位剂量 × 单位数 = 总量，如 0.75{u} × 3 = 2.25{u}；两个数都可以在处方里修改（没有填单位剂量的按 1 计）。单价和成本是一份默认总量（单位剂量 × 默认单位数，如一盒）的价钱；处方开多开少，按比例计价</small>"


def new_drug_dialog():
    """种类 and 名字 are required; the gray boxes are optional. Opened from a drug picker (openDrug() in app.js), createDrug() saves
    the drug without leaving the page and puts it, ticked, in that picker; otherwise it is an ordinary form."""
    kinds = " / ".join(ROUTES)
    return f'''<dialog id=newdrug><form method=post action=/drug onsubmit="createDrug(event)" onreset="setTimeout(() => showUnit(this.elements.unit))">
<div class=head><h2>新增药品</h2><button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>
<div class=grid2><input name=route list=routes required pattern="{"|".join(ROUTES)}" title="{kinds}" placeholder="🔍 种类：{kinds}" autocomplete=off>
  <input name=name required placeholder="名字"></div>
<div class="grid2 optional"><input name=maker placeholder="厂商"><input name=price type=number step=any min=0 placeholder="单价：一份默认总量多少元">
  <input name=cost type=number step=any min=0 placeholder="成本：一份默认总量多少元"><input name=unit oninput="showUnit(this)" placeholder="单位：g / mg / 粒 / 片 / 支">
  <input name=dose type=number step=any min=0 oninput="showUnit(this)" placeholder="单位剂量，如 0.75"><input name=count type=number step=any min=0 oninput="showUnit(this)" placeholder="默认单位数，如 3">
  <textarea name=note rows=2 placeholder="说明"></textarea></div>
<p>单价、成本：元 / <b class=pack>{pack('', None, None)}</b></p><p>{amount_hint()}</p>
<datalist id=routes>{"".join(f"<option>{r}" for r in ROUTES)}</datalist>
<button class=big>添加</button></form></dialog>'''


def drugs_page(q):  # GET /drugs: every drug, one card per 种类
    rows = [""] * len(ROUTES)
    for i, n, m, u, route, price, per, count in db.execute(
            "SELECT id, name, maker, unit, route, price, dose, count FROM drug WHERE NOT deleted ORDER BY name"):
        rows[route] += (f'<tr><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>¥{price:.2f} / {pack(u, per, count)}'
                        f'<td><small>{f"单位剂量 {num(per)}{esc(u)}" if per else ""}</small>'
                        f'<td><small>{"默认 " + dose(count * (per or 1), u, per) if count else ""}</small>')
    cards = "".join(f'<div class=card><h3>{r} <small>{rows[k].count("<tr>")} 种</small></h3>'
                    f'<table>{rows[k] or "<tr><td><small>暂无</small>"}</table></div>' for k, r in enumerate(ROUTES))
    return page(f'''<a href="/">← 首页</a><div class=head><h2>💊 药品</h2>
        <button onclick="document.getElementById('newdrug').showModal()">+ 新增药品</button></div>{cards}{new_drug_dialog()}''')


def drug_page(q):  # edit one drug
    did, name, maker, unit, route, price, cost, note, per_unit, count = one(
        "SELECT id, name, maker, unit, route, price, cost, note, dose, count FROM drug WHERE id=?", (int(q["id"]),))
    per = unit_text(unit)
    return page(f'''<a class=back href="/">← 首页</a><form class=card method=post action=/drug data-autosave=on data-back="/"><h2>编辑药品 {SAVED}</h2>
        <input type=hidden name=id value={did}>
        <label>名字 <input name=name required value="{esc(name)}"></label>
        <label>种类 <select name=route>{options(((r, r) for r in ROUTES), ROUTES[route])}</select></label>
        <label>厂商 <input name=maker value="{esc(maker or "")}"></label>
        <label>单位 <input name=unit oninput="showUnit(this)" value="{esc(unit)}" placeholder="g / mg / 粒 / 片 / 支"> <small>总量按这个单位</small></label>
        <label>单位剂量 <input class=qty name=dose oninput="showUnit(this)" type=number step=any min=0 value="{num(per_unit) if per_unit else ""}" placeholder="如 0.75"> {per}
          <small>可不填</small></label>
        <label>默认单位数 <input class=qty name=count oninput="showUnit(this)" type=number step=any min=0 value="{num(count) if count else ""}" placeholder="如 3">
          <small>可不填</small></label>
        <p>{amount_hint(unit)}</p>
        <label>单价（元 / <span class=pack>{pack(unit, per_unit, count)}</span>） <input name=price type=number step=any min=0 value="{num(price)}"></label>
        <label>成本（元 / <span class=pack>{pack(unit, per_unit, count)}</span>） <input name=cost type=number step=any min=0 value="{num(cost) if cost is not None else ""}"></label>
        <label>说明<br><textarea name=note rows=4 cols=50>{esc(note or "")}</textarea></label>
        <button>完成</button> <button class=red formaction=/drug/delete formnovalidate
        onclick="return confirm('确定删除该药品？')">删除药品</button></form>''')


def drug_row_page(q):  # GET /drug/row?id=&fluids=: a drug just added from a picker, as a ticked row for it (createDrug in app.js)
    i, name, maker, unit, route, per, count, price = one("SELECT id, name, maker, unit, route, dose, count, price FROM drug WHERE id=?", (int(q["id"]),))
    ticked = (count * (per or 1) if count else None, None, None, None, per if count else None)  # at the 默认单位数, if it has one
    return drug_row(i, name, maker, unit, route, ticked, q.get("fluids") == "1", per, count, price)


def defaults(f):  # a form's 单位 / 单位剂量 / 默认单位数 -> (unit, dose, count), checked; a number left empty = None
    per, count = (float(f[k]) if k in f else None for k in ("dose", "count"))
    if not all(x is None or 0 < x < 1e6 for x in (per, count)):  # also refuses nan / inf
        raise ValueError("单位剂量、默认单位数：大于 0 的数")
    return f.get("unit", "").strip(), per, count


def money(f, key):  # a price in the form, checked; None if left empty
    x = float(f[key]) if key in f else None
    if x is not None and not 0 <= x < 1e6:  # also refuses nan / inf
        raise ValueError(f"bad {key}")
    return x


def save_defaults(f):  # POST /drug/defaults: double-click on a drug in a 病史 / 联合用药 picker; answers with its new row
    did, price = int(f["id"]), money(f, "price")
    with db:
        change("UPDATE drug SET unit=?, dose=?, count=?, price=COALESCE(?, price) WHERE id=?", (*defaults(f), price, did))
    return f"/drug/row?id={did}&fluids={int(f.get('fluids') == '1')}"


def save_drug(f):  # POST /drug: from the dialog (new drug), the edit page (with id), or a picker (with fluids: answers with the row)
    route = ROUTES.index(f["route"])  # ValueError unless it is one of ROUTES
    price, cost = money(f, "price") or 0, money(f, "cost")
    vals = (f["name"], f.get("maker"), route, price, cost, f.get("note"), *defaults(f))
    with db:
        if "id" in f:
            change("UPDATE drug SET name=?, maker=?, route=?, price=?, cost=?, note=?, unit=?, dose=?, count=? WHERE id=?", (*vals, int(f["id"])))
        else:
            # identical in every field: that drug, not a second one (添加 pressed again because the first answer was lost)
            same = db.execute("""SELECT id FROM drug WHERE NOT deleted AND name IS ? AND maker IS ? AND route IS ? AND price IS ?
                AND cost IS ? AND note IS ? AND unit IS ? AND dose IS ? AND count IS ?""", vals).fetchone()
            did = same[0] if same else db.execute(
                "INSERT INTO drug(name, maker, route, price, cost, note, unit, dose, count) VALUES(?,?,?,?,?,?,?,?,?)", vals).lastrowid
            if "fluids" in f:
                return f"/drug/row?id={did}&fluids={int(f['fluids'] == '1')}"
    return "/"


def delete_drug(f):  # POST /drug/delete: hidden, not removed, so old prescriptions and the ML matrix keep it
    with db:
        db.execute("UPDATE drug SET deleted=1 WHERE id=?", (int(f["id"]),))
    return "/"
