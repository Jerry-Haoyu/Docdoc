"""Prescription pickers, shared by the 病史 dialog and the 联合用药 form: search boxes whose rows have a tick box
and an amount, and the code that reads the ticked rows back from the form.
Form fields per drug: t<id> ticked, q<id> 总量, n<id> 单位数 (q = n × 单位剂量), f<id> / m<id> IV fluid and ml (left out = 默认: the nurse decides). tick() / typed() / combo() are in app.js."""
import json

from ..db import FLUID_ML, FLUIDS, ROUTES, combo_total, db
from ..ui import dose, esc, num, options, search_box


def row(i, tick, chosen, *cells, attrs=""):  # rows not ticked stay hidden until the search box finds them
    return (f'<tr data-id={i}{attrs}{"" if chosen else " hidden"}><td><input type=checkbox class=tick name={tick} '
            f'onchange="tick(this); joinMaybe(this)"{" checked" if chosen else ""}>' + "".join(f"<td>{c}" for c in cells))


def amount(name, value, placeholder, chosen, positive=False):  # typing in it ticks the row; a ticked row needs it
    # min=0, not 0.001: the browser counts the arrow buttons' steps from min (0.001 -> 1.001 -> ...); positive: 0 refused by typed()
    return (f'<input class=qty name={name} type=number step=any min=0 placeholder="{esc(placeholder)}" '
            f'value="{num(value) if value is not None else ""}" oninput="typed(this, 1)"{" data-positive=1" if positive else ""}'
            f'{" required" if chosen else ""}>')


def picker(tbody, kind, rows, label, add=""):  # add: what to offer when nothing matches (see adder)
    return f'<div>{search_box(kind, tbody, label, drop=True)}<div class=scroll><table><tbody id={tbody}>{rows}</tbody></table></div>{add}</div>'


def adder(prefix, route, fluids):
    """Under a drug picker, shown by missing() in app.js when no drug matches what was typed: 这个药品不存在，点击添加.
    The click asks for its 种类 (this picker's first), and optionally its 单位 / 单位剂量 / 默认单位数; newDrug() then makes it and
    ticks it in its picker. The boxes have no name, so the 病史 form they sit in never sends them."""
    kinds = "".join(f'<button type=button class="big{" green" if k == route else ""}" value={k} onclick="newDrug(this)">{r}</button>'
                    for k, r in sorted(enumerate(ROUTES), key=lambda x: x[0] != route))
    return (f'<div class=adddrug hidden data-prefix={prefix} data-fluids={int(fluids)}>'
            f'<button type=button class=addnew onclick="this.nextElementSibling.showModal()">这个药品不存在，点击添加「<b></b>」</button>'
            f'<dialog><h3>新增药品「<b></b>」</h3><div class="grid2 optional"><input class=dunit placeholder="单位：g / mg / 粒 / 片 / 支">'
            f'<input class=ddose type=number step=any min=0 placeholder="单位剂量，如 0.75"><input class=dcount type=number step=any min=0 placeholder="默认单位数，如 3"></div>'
            f'<p>{AMOUNT_HINT}</p><p>这是什么种类的药？点击即添加 <small>厂商、单价等可以以后在药品页补充</small></p><div class=pay>{kinds}</div><button type=button class=gray onclick="this.closest(\'dialog\').close()">取消</button></dialog></div>')


AMOUNT_HINT = "<small>开处方时：单位数 × 单位剂量 = 总量，如 3 × 0.75g = 2.25g（勾选时单位数填入默认单位数）；也可以直接填总量</small>"


def drug_row(i, name, maker, unit, route, chosen, fluids, per=None, count=None):
    """One drug in a picker; chosen: (总量, fluid, ml, bottle, 单位剂量 it was counted in) if ticked (the end may be left out),
    else None. The amount: 总量 (q<id>) in its unit, typed in; or, for a drug with a 单位剂量 (per), 单位数 (n<id>) × 单位剂量 =
    总量, worked out by counted() in app.js. Ticking the row fills in its 默认单位数 (count; tick()). Double-clicking the name
    edits these (editDrug())."""
    qty, fl, ml, bottle, used = (*chosen, None, None, None, None)[:5] if chosen else (None,) * 5  # bottle: see below
    u = esc(unit or "")
    n = (f'<input class=count name=n{i} type=number step=any min=0 placeholder="单位数" data-per="{num(per)}" oninput="counted(this)" '
         f'value="{num(qty / per) if qty and used == per else ""}"> × {num(per)}{u} = ') if per else ""
    # IV, in the 病史 dialog: its fluid, and ＋添加药剂 (joinStart() in app.js), or dragging
    # their names onto it, to put other IV drugs in the same bottle. A drug in
    # another's bottle (bottle = that drug's id, form field b<id>) shows 同瓶 instead of its own fluid (see .member in the CSS).
    fluid = (f'<select name=f{i}><option value="">默认</option>{options(enumerate(FLUIDS), fl)}</select> '
             f'<select name=m{i}><option value="">默认</option>{options(((x, f"{x}ml") for x in FLUID_ML), ml)}</select>'
             f'<button type=button class=addmed onclick="joinStart(this)">＋添加药剂</button>'
             f'<span class=samebottle>同瓶 <button type=button class=link onclick="leave(this.closest(\'tr\'))">移出</button>'
             + (f"<input type=hidden name=b{i} value={bottle}>" if bottle else "") + "</span>") if route == 1 and fluids else ""
    drag = route == 1 and fluids  # onto a ticked IV drug: 同瓶 (dragstart in app.js)
    edit = (f'<span class=dname{" draggable=true" if drag else ""} ondblclick="editDrug(this)" title="{"拖到已勾选的药品上：同瓶；" if drag else ""}双击修改单位、单位剂量、默认单位数" data-name="{esc(name)}" '
            f'data-unit="{u}" data-per="{num(per) if per else ""}" data-count="{num(count) if count else ""}" data-fluids={int(fluids)}>{esc(name)}</span>')
    return row(i, f"t{i}", chosen is not None, edit, esc(maker or ""), n + amount(f"q{i}", qty, "总量", chosen is not None, positive=True) + u,
               fluid, attrs=(f" data-count={num(count)}" if count else "")
               + (f" data-bottle={bottle} class=member" if bottle and route == 1 and fluids else ""))


def drug_pickers(prefix, chosen, combos=False, fluids=True, chosen_combos={}):  # never changed in here, so the shared {} is safe
    """The 静脉注射 / 口服 / 外用 pickers. chosen: {drug id: (总量, fluid, ml[, bottle, 单位剂量])} already ticked (shown even if the drug was deleted since).
    combos=True: 联合用药 are listed too, as a block above the drugs; ticking one (form field c<id>) ticks all its drugs (in whichever
    picker they are). chosen_combos: {id: (name, price)} of those already in the visit, shown ticked at the price they were
    prescribed at, even if the combo was emptied or deleted since (so saving again keeps them; untick to remove).
    fluids=False: no IV fluid choice (联合用药 leave it to prescribing time)."""
    rows = ["", "", ""]  # by drug route: 口服, 静脉注射, 外用
    for i, n, m, u, route, deleted, per, count in db.execute(
            "SELECT id, name, maker, unit, route, deleted, dose, count FROM drug ORDER BY name"):
        if deleted and i not in chosen:
            continue
        rows[route] += drug_row(i, n, m, u, route, chosen.get(i), fluids, per, count)
    # (a shared bottle's other drugs are put back under its first by seat() in app.js when the page opens)
    if combos:
        current = db.execute("SELECT id, name, price, fee FROM combo ORDER BY name DESC").fetchall()
        for cid, (name, price) in chosen_combos.items():  # deleted since it was prescribed: no drugs to fill in, but still on the bill
            if cid not in {c for c, *_ in current}:
                rows[1] = (f'<tr data-id=c{cid} class=combo><td><input type=checkbox class=tick name=c{cid} onchange="combo(this)" data-fill="[]" '
                           f'checked><td colspan=4><b>{esc(name)}</b> <small>联合用药 ¥{price:.2f}（已删除，取消勾选即从处方移除）</small>') + rows[1]
        for cid, name, price, fee in current:
            lines = db.execute("""SELECT d.id, d.name, d.unit, d.route, d.price, c.qty FROM combo_drug c
                JOIN drug d ON d.id = c.drug_id WHERE c.combo_id=? AND NOT d.deleted ORDER BY d.route = 1 DESC, d.name""", (cid,)).fetchall()
            if not lines and cid not in chosen_combos:
                continue
            routes = {r for _, _, _, r, *_ in lines}
            where = 1 if 1 in routes else 0 if 0 in routes else 2  # a combo with any IV drug is listed with the IV drugs
            fill = esc(json.dumps([[i, q] for i, *_, q in lines]))
            text = "<br>".join(f"{esc(n)} {dose(q, u)}" for _, n, u, _, _, q in lines)
            on = cid in chosen_combos
            total = chosen_combos[cid][1] if on else combo_total(price, fee, sum(p * q for *_, p, q in lines))  # on: as prescribed
            rows[where] = (f'<tr data-id=c{cid} class=combo{"" if on else " hidden"}><td><input type=checkbox class=tick name=c{cid} '
                           f'onchange="combo(this)" data-fill="{fill}"{" checked" if on else ""}><td colspan=4><b>{esc(name)}</b> '
                           f'<small>联合用药 ¥{total:.2f}{"（自定价）" if price is not None else ""}</small><div class=lines>{text}</div>') + rows[where]
    kind = "rx" if combos else "drugs"
    return picker(prefix + "iv", kind, rows[1], "静脉注射用药", adder(prefix, 1, fluids)) + \
        picker(prefix + "oral", kind, rows[0], "口服用药", adder(prefix, 0, fluids)) + picker(prefix + "ext", kind, rows[2], "外用药", adder(prefix, 2, fluids))


def ticked_drugs(f):  # the form -> [(drug id, current price, 总量, fluid, ml, 单位剂量 it was counted in or None)], ticked drugs
    out = []
    for did, route, price, per in db.execute("SELECT id, route, price, dose FROM drug").fetchall():
        if f"t{did}" not in f:
            continue
        if per and f"n{did}" in f:  # 单位数 × 单位剂量
            qty = round(float(f[f"n{did}"]) * per, 6)
        else:  # the 总量, typed in
            qty, per = float(f[f"q{did}"]), None  # KeyError (-> 400) if ticked without a quantity
        if not 0 < qty < 10000:
            raise ValueError("bad quantity")
        fluid, ml = (int(f[k]) if route == 1 and k in f else None for k in (f"f{did}", f"m{did}"))  # None = 默认
        if not (fluid is None or 0 <= fluid < len(FLUIDS)) or not (ml is None or ml in FLUID_ML):
            raise ValueError("bad fluid")
        out.append((did, price, qty, fluid, ml, per))
    return out
