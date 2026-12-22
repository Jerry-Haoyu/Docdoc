"""Drugs: the 新增药品 dialog (opened from the portal), the list by 种类 (/drugs), the edit page, and delete."""
from ..db import ROUTES, db
from ..ui import esc, num, options, page
from .rx import drug_row, presets


def new_drug_dialog():  # 种类 and 名字 are required; the gray boxes are optional
    kinds = " / ".join(ROUTES)
    return f'''<dialog id=newdrug><form method=post action=/drug>
<div class=head><h2>新增药品</h2><button type=button class=x onclick="this.closest('dialog').close()">⊗</button></div>
<div class=grid2><input name=route list=routes required pattern="{"|".join(ROUTES)}" title="{kinds}" placeholder="🔍 种类：{kinds}" autocomplete=off>
  <input name=name required placeholder="名字"></div>
<div class="grid2 optional"><input name=maker placeholder="厂商"><input name=price type=number step=any min=0 placeholder="单价（元/单位）">
  <input name=cost type=number step=any min=0 placeholder="成本（元/单位）"><input name=unit placeholder="单位：g / mg / 粒 / 片 / 支">
  <input name=spec type=number step=any min=0 placeholder="规格：每单位含量，如 0.75"><input name=spec_unit list=specunits placeholder="规格单位：g / mg / ml">
  <input name=presets placeholder="常用剂量（几个单位），如：1 2 5"></div>{SPEC_UNITS}
<datalist id=routes>{"".join(f"<option>{r}" for r in ROUTES)}</datalist>
<button class=big>添加</button></form></dialog>'''


SPEC_UNITS = "<datalist id=specunits>" + "".join(f"<option>{u}" for u in ("g", "mg", "μg", "ml", "IU", "万U")) + "</datalist>"


def spec_text(spec, spec_unit, unit):  # 规格 0.75g/支
    return f"规格 {num(spec)}{esc(spec_unit or '')}/{esc(unit or '单位')}" if spec else ""


def drugs_page(q):  # GET /drugs: every drug, one card per 种类
    rows = [""] * len(ROUTES)
    for i, n, m, u, route, price, common, spec, su in db.execute(
            "SELECT id, name, maker, unit, route, price, presets, spec, spec_unit FROM drug WHERE NOT deleted ORDER BY name"):
        rows[route] += (f'<tr><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>¥{price:.2f}{"/" + esc(u) if u else ""}'
                        f'<td><small>{spec_text(spec, su, u)}</small>'
                        f'<td><small>{"常用 " + " / ".join(num(q) + esc(u) for q in presets(common)) if common else ""}</small>')
    cards = "".join(f'<div class=card><h3>{r} <small>{rows[k].count("<tr>")} 种</small></h3>'
                    f'<table>{rows[k] or "<tr><td><small>暂无</small>"}</table></div>' for k, r in enumerate(ROUTES))
    return page(f'''<a href="/">← 首页</a><div class=head><h2>💊 药品</h2>
        <button onclick="document.getElementById('newdrug').showModal()">+ 新增药品</button></div>{cards}{new_drug_dialog()}''')


def drug_page(q):  # edit one drug
    d = db.execute("SELECT id, name, maker, unit, route, price, cost, note, presets, spec, spec_unit FROM drug WHERE id=?", (int(q["id"]),)).fetchone()
    if not d:
        raise KeyError(q["id"])
    did, name, maker, unit, route, price, cost, note, common, spec, spec_unit = d
    per = esc(unit or "单位")
    return page(f'''<a href="/">← 首页</a><form class=card method=post action=/drug><h2>编辑药品</h2>
        <input type=hidden name=id value={did}>
        <label>名字 <input name=name required value="{esc(name)}"></label>
        <label>种类 <select name=route>{options(((r, r) for r in ROUTES), ROUTES[route])}</select></label>
        <label>厂商 <input name=maker value="{esc(maker or "")}"></label>
        <label>单位 <input name=unit value="{esc(unit)}" placeholder="支 / 粒 / 片 / 瓶 / g"> <small>开处方时数量按这个单位计，单价也按它</small></label>
        <label>规格 <input class=qty name=spec type=number step=any min=0 value="{num(spec) if spec else ""}" placeholder="如 0.75">
          <input class=qty name=spec_unit list=specunits value="{esc(spec_unit or "")}" placeholder="g / mg / ml"> / 每{per}
          <small>可不填；填了，病史显示为：数量 × 规格，如 3{per} × 0.75g = 2.25g</small></label>{SPEC_UNITS}
        <label>常用剂量 <input name=presets value="{esc(common or "")}" placeholder="如：1 2 5"> {per} <small>开处方时可一键选择；第一个为默认（勾选药品时自动填入）</small></label>
        <label>单价（元/{per}） <input name=price type=number step=any min=0 value="{num(price)}"></label>
        <label>成本（元/单位） <input name=cost type=number step=any min=0 value="{num(cost) if cost is not None else ""}"></label>
        <label>说明<br><textarea name=note rows=4 cols=50>{esc(note or "")}</textarea></label>
        <button>保存</button> <button class=red formaction=/drug/delete formnovalidate
        onclick="return confirm('确定删除该药品？')">删除药品</button></form>''')


def drug_row_page(q):  # GET /drug/row?id=&fluids=: a drug just added from a picker, as a ticked row for it (newDrug in app.js)
    d = db.execute("SELECT id, name, maker, unit, route, presets, spec, spec_unit FROM drug WHERE id=?", (int(q["id"]),)).fetchone()
    if not d:
        raise KeyError(q["id"])
    i, name, maker, unit, route, common, spec, su = d
    return drug_row(i, name, maker, unit, route, ((presets(common) or [None])[0], None, None), q.get("fluids") == "1",  # ticked, at the default
                    common, spec, su)


def defaults(f):  # a form's 单位 / 常用剂量 / 规格 -> (unit, presets, spec, spec_unit), checked and tidied
    common = " ".join(num(q) for q in presets(f.get("presets"))) or None  # stored tidy: "1 2 5"
    spec, spec_unit = (float(f["spec"]), f.get("spec_unit", "").strip()) if "spec" in f else (None, None)
    if spec is not None and not (0 < spec < 1e6 and spec_unit):  # also refuses nan / inf
        raise ValueError("规格：大于 0 的数，并写上单位（如 0.75 g）")
    return f.get("unit", "").strip(), common, spec, spec_unit


def save_defaults(f):  # POST /drug/defaults: double-click on a drug in a 病史 / 联合用药 picker; answers with its new row
    did = int(f["id"])
    with db:
        if not db.execute("UPDATE drug SET unit=?, presets=?, spec=?, spec_unit=? WHERE id=?", (*defaults(f), did)).rowcount:
            raise KeyError(did)
    return f"/drug/row?id={did}&fluids={int(f.get('fluids') == '1')}"


def save_drug(f):  # POST /drug: from the dialog (new drug), the edit page (with id), or a picker (with fluids: answers with the row)
    route = ROUTES.index(f["route"])  # ValueError unless it is one of ROUTES
    price, cost = float(f.get("price", 0)), float(f["cost"]) if "cost" in f else None
    if not (price >= 0 and (cost is None or cost >= 0)):
        raise ValueError("bad price or cost")
    unit, common, spec, spec_unit = defaults(f)
    vals = (f["name"], f.get("maker"), unit, route, price, cost, f.get("note"), common, spec, spec_unit)
    with db:
        if "id" in f:
            db.execute("""UPDATE drug SET name=?, maker=?, unit=?, route=?, price=?, cost=?, note=?, presets=?, spec=?, spec_unit=?
                WHERE id=?""", (*vals, int(f["id"])))
        else:
            did = db.execute("""INSERT INTO drug(name, maker, unit, route, price, cost, note, presets, spec, spec_unit)
                VALUES(?,?,?,?,?,?,?,?,?,?)""", vals).lastrowid
            if "fluids" in f:
                return f"/drug/row?id={did}&fluids={int(f['fluids'] == '1')}"
    return "/"


def delete_drug(f):  # POST /drug/delete: hidden, not removed, so old prescriptions and the ML matrix keep it
    with db:
        db.execute("UPDATE drug SET deleted=1 WHERE id=?", (int(f["id"]),))
    return "/"
