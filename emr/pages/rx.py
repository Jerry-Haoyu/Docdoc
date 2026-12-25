"""Prescription pickers, shared by the 病史 dialog and the 联合用药 form, and the code that reads the ticked rows back from the form.
Each picker is a row of the page: on the left a search box and what it finds, on the right what was added. Ticking a drug (tick() in
app.js) moves its row from left to right and leaves a new one behind, so the same drug can be added again (KCl in two bottles).
<id> below is a line number (db.LINE): the drug's id, or that + COPY for a second one.
Form fields per drug: t<id> ticked, n<id> 单位数 and d<id> 单位剂量 (总量 = d × n), or u<id> 默认量 (amount left open, kept as 总量 0), k<id> the 联合用药 it came with, f<id> / m<id> IV fluid and ml (left out = 默认: the nurse decides). tick() / typed() / combo() are in app.js."""
import json, re

from ..db import COPY, FLUID_ML, FLUIDS, LINE_PRICE, OLD_FLUIDS, ROUTES, UNIT_PRICE, combo_total, db
from ..ui import dose, esc, measured, num, options, search_box


def row(i, tick, chosen, *cells, attrs="", of=None):  # of: what the search finds it by, if not i. Rows not ticked stay hidden until it does
    return (f'<tr data-id={i}{attrs} data-drug={of or i}{"" if chosen else " hidden"}><td><input type=checkbox class=tick name={tick} '
            f'onchange="tick(this)"{" checked" if chosen else ""}>' + "".join(f"<td>{c}" for c in cells))


def amount(name, value, placeholder, chosen, positive=False):  # typing in it ticks the row; a ticked row needs it
    # min=0, not 0.001: the browser counts the arrow buttons' steps from min (0.001 -> 1.001 -> ...); positive: 0 refused by typed()
    return (f'<input class=qty name={name} type=number step=any min=0 placeholder="{esc(placeholder)}" '
            f'value="{num(value) if value is not None else ""}" oninput="typed(this)"{" data-positive=1" if positive else ""}'
            f'{" required" if chosen else ""}>')


def picker(tbody, kind, rows, added, label, add=""):  # rows: to search in; added: ticked; add: a button under the search box
    return (f'<div class=picker><div class=find>{search_box(kind, tbody + "find", label, drop=True)}{add}<div class=scroll><table><tbody id={tbody}find>{rows}</tbody></table></div></div>'
            f'<div class=added><b>{label}</b><table><tbody id={tbody}>{added}</tbody></table></div></div>')


def fluid_text(fl, ml):  # a 联合用药's saved fluid, after the drug; nothing if both are 默认
    return "".join(f" {x}" for x in ("" if fl is None else FLUIDS[fl], f"{ml}ml" if ml else "") if x)


def fluid_boxes(i, fl, ml):  # an IV line's 溶媒 and 溶媒量
    fluids = "".join(f'<option value="{k}"{" hidden" if k in OLD_FLUIDS else ""}{" selected" if k == fl else ""}>{x}</option>' for k, x in enumerate(FLUIDS))
    return (f'<select name=f{i} aria-label="溶媒"><option value="">默认</option>{fluids}</select> '
            f'<select name=m{i} aria-label="溶媒量"><option value="">默认</option>{options(((x, f"{x}ml") for x in FLUID_ML), ml)}</select>')


def split(qty, per):  # a 总量 -> (单位数, 单位剂量): counted in the drug's 单位剂量 if that comes out even, else in ones
    n = round(qty / (per or 1), 6)
    return (n, per) if per and n == round(n, 2) and round(n * per, 6) == round(qty, 6) else (qty, 1)


def drug_row(i, name, maker, unit, route, chosen, per=None, count=None, price=0, unit_then=None, cost=None, note="", came=None):
    """One drug in a picker (i: its line number; came: the 联合用药 it came with); chosen: (总量, fluid, ml, bottle, 单位剂量 it was counted in) if ticked, else None. The amount is two
    boxes, 单位剂量 (d<id>) × 单位数 (n<id>), and their 总量, worked out by update() in app.js. They start at the drug's 单位剂量
    (per; 1 if it has none) and 默认单位数 (count; filled in by tick()), and can be changed for this prescription.
    Double-clicking the name edits the drug's own (editDrug()); not in a paid 处方, where the amount is in the unit of then (unit_then)."""
    qty, fl, ml, bottle, used = chosen or (None,) * 5  # bottle: see below
    u = esc(unit or "") if unit_then is None else esc(unit_then)
    times, _, plain = measured(unit if unit_then is None else unit_then)  # 160万: 总量 in 万
    plain = esc(plain)
    label = u if u == plain else f"（{u.strip('（）()')}）"
    n, each = (None, per or 1) if qty is None else (qty / used, used) if used else split(qty, per)
    open_ = qty == 0  # 默认量
    if open_:
        n = None
    on = " required" if chosen else ""
    # IV: dragging another IV drug's name onto it (dragstart in app.js) puts that one in the same bottle. A drug in another's
    # bottle (bottle = that drug's id, form field b<id>) shares its fluid (同上; see .member in the CSS).
    iv = route == 1
    fluid = (f'<small class=lbl>溶媒</small>{fluid_boxes(i, fl, ml)}'
             + f'<span class=samebottle><small>同上</small> <button type=button class=link onclick="leave(this.closest(\'tr\'))">移出</button>'
             + (f"<input type=hidden name=b{i} value={bottle}>" if bottle else "") + "</span>") if iv else ""
    own = ' ondblclick="editDrug(this)"' if unit_then is None else ""
    edit = (f'<span class=dname{" draggable=true" if iv else ""}{own} title="{"拖到已勾选的药品上：同瓶；" if iv else ""}{"双击修改单位、单位剂量、默认单位数、单价" if unit_then is None else ""}" data-name="{esc(name)}" '
            f'data-unit="{u}" data-per="{num(per) if per else ""}" data-count="{num(count) if count else ""}" data-price="{num(price)}" data-maker="{esc(maker or "")}" data-cost="{num(cost) if cost is not None else ""}" data-note="{esc(note or "")}">{esc(name)}</span>'
            '<span class=move><button type=button class=link title="上移" onclick="move(this, -1)">▲</button><button type=button class=link title="下移" onclick="move(this, 1)">▼</button></span>')
    if came:
        edit += f"<input type=hidden name=k{i} value={came}>"
    return row(i, f"t{i}", chosen is not None, edit + (f"<br><small>{esc(maker)}</small>" if maker else ""),
               ("<small class=lbl>剂量</small>" if iv else "") + f'<span class=dose><input class=per name=d{i} type=number step=any min=0 placeholder="单位剂量" value="{num(each)}" oninput="typed(this)" data-positive=1{on}>{label}'
               f' × {amount(f"n{i}", n, "单位数", chosen is not None and not open_, positive=True)} = <output data-times={num(times)}>{num(qty * times) if qty else "—"}</output>{plain}</span> '
               f'<label class=open title="用量不定：按默认量，收一份单价"><input type=checkbox name=u{i} value=1 onchange="leaveOpen(this)"{" checked" if open_ else ""}>默认</label>',
               fluid, attrs=(f" data-count={num(count)}" if count else "")
               + (f" data-bottle={bottle} class=member" if bottle and iv else ""), of=i % COPY)


def drug_pickers(prefix, chosen, combos=False, chosen_combos={}, units={}, came={}):  # never changed in here, so the shared {} is safe
    """The 静脉注射 / 口服 / 外用 pickers. chosen: {line number: (总量, fluid, ml, bottle, 单位剂量)} already ticked (shown even if the drug was deleted since).
    combos=True: 联合用药 are listed too, as a block above the drugs; ticking one (form field c<id>) ticks all its drugs (in whichever
    picker they are). chosen_combos: {id: (name, price)} of those already in the visit, shown ticked at the price they were
    prescribed at, even if the combo was emptied or deleted since (so saving again keeps them; untick to remove).
    came: {line number: 联合用药 it came with}. units: {line number: its unit when it was paid}, for a paid 处方."""
    rows, added = ["", "", ""], ["", "", ""]  # by drug route: 口服, 静脉注射, 外用
    drugs = {i: x for i, *x in db.execute("SELECT id, name, maker, unit, route, deleted, dose, count, price, cost, note FROM drug ORDER BY name")}
    for k, line in chosen.items():  # in the doctor's order
        n, m, u, route, _, per, count, price, cost, note = drugs[k % COPY]
        added[route] += drug_row(k, n, m, u, route, line, per, count, price, units.get(k), cost, note, came.get(k))
    for i, (n, m, u, route, deleted, per, count, price, cost, note) in drugs.items():
        if not deleted:
            while i in chosen:  # the next one of this drug
                i += COPY
            rows[route] += drug_row(i, n, m, u, route, None, per, count, price, None, cost, note)
    # (a shared bottle's other drugs are put back under its first by seat() in app.js when the page opens)
    if combos:
        current = db.execute("SELECT id, name, price, fee FROM combo ORDER BY name DESC").fetchall()
        for cid, (name, price) in chosen_combos.items():  # deleted since it was prescribed: no drugs to fill in, but still on the bill
            if cid not in {c for c, *_ in current}:
                added[1] = (f'<tr data-id=c{cid} data-drug=c{cid} class=combo><td><input type=checkbox class=tick name=c{cid} onchange="combo(this)" data-fill="[]" '
                           f'checked><td colspan=3><b>{esc(name)}</b> <small>联合用药 ¥{price:.2f}（已删除，点 ✕ 即从处方移除）</small>') + added[1]
        for cid, name, price, fee in current:
            lines = db.execute(f"""SELECT c.line, d.name, d.unit, d.route, d.dose, c.bottle, c.fluid, c.fluid_ml, {LINE_PRICE.format("c.qty")}, c.qty FROM combo_drug c
                JOIN drug d ON d.id = c.drug_id WHERE c.combo_id=? AND NOT d.deleted ORDER BY d.route = 1 DESC,
                COALESCE((SELECT h.rowid FROM combo_drug h WHERE h.combo_id = c.combo_id AND h.line = c.bottle), c.rowid), c.bottle IS NOT NULL, c.rowid""", (cid,)).fetchall()
            if not lines and cid not in chosen_combos:
                continue
            routes = {r for _, _, _, r, *_ in lines}
            where = 1 if 1 in routes else 0 if 0 in routes else 2  # a combo with any IV drug is listed with the IV drugs
            first = {}  # bottle -> its first drug still there (the one it was named after may have been deleted since)
            for i, _, _, r, _, b, *_ in lines:
                if r == 1:
                    first.setdefault(b or i, i)
            bottle = {i: first[b or i] for i, _, _, r, _, b, *_ in lines if r == 1 and first[b or i] != i}
            fill = esc(json.dumps([[i, *split(q, per), bottle.get(i), fl, ml] for i, _, _, _, per, _, fl, ml, _, q in lines]))
            text = "<br>".join(f"{'↳ ' if i in bottle else ''}{esc(n)} {dose(q, u)}{fluid_text(fl, ml) if i not in bottle else ''}" for i, n, u, _, _, _, fl, ml, _, q in lines)
            on = cid in chosen_combos
            total = chosen_combos[cid][1] if on else combo_total(price, fee, sum(p * (q or 1) for *_, p, q in lines))  # on: as prescribed
            to = added if on else rows
            to[where] = (f'<tr data-id=c{cid} data-drug=c{cid} class=combo{"" if on else " hidden"}><td><input type=checkbox class=tick name=c{cid} '
                           f'onchange="combo(this)" data-fill="{fill}"{" checked" if on else ""}><td colspan=3><b>{esc(name)}</b> '
                           f'<small>联合用药 ¥{total:.2f}{"（自定价）" if price is not None else ""}</small> <a href="/combo?id={cid}" onclick="editCombo(event)">编辑</a><div class=lines>{text}</div>') + to[where]
    kind = "rx" if combos else "drugs"
    # ➕ next to each search box, always (the same drug may come from another 厂商): opens the 新增药品 board (drug.new_drug_dialog,
    # which the page must have) for this 种类; the new drug comes back ticked in the picker
    return "".join(picker(prefix + key, kind, rows[route], added[route], label, f'''<button type=button class=adddrug
        onclick="openDrug(this, '{prefix}', '{ROUTES[route]}')">➕未找到需要的药物？添加</button>''')
                   for route, key, label in ((1, "iv", "静脉注射用药"), (0, "oral", "口服用药"), (2, "ext", "外用药")))


def ticked_drugs(f):
    """The form -> its ticked drugs, in the order they are in there. line: its line number, id: the drug's. price (per unit; of one 默认总量 if qty is 0 = 默认量), unit: the drug's now; per: the 单位剂量 it was counted in, or None; bottle: the line number of the
    IV drug whose bottle it is in, None = its own."""
    out = []
    drugs = {i: x for i, *x in db.execute(f"SELECT id, route, {UNIT_PRICE}, unit, dose, price FROM drug d")}
    for did in [int(k[1:]) for k in f if re.fullmatch("t[0-9]{1,9}", k)]:
        if did % COPY not in drugs:
            continue
        route, price, unit, per, pack = drugs[did % COPY]
        each = float(f.get(f"d{did}", per or 1))  # this prescription's 单位剂量, else the drug's
        if not 0 < each < 1e6:  # also refuses nan
            raise ValueError("bad 单位剂量")
        left_open = f"u{did}" in f and f"n{did}" not in f  # 默认量
        qty = 0 if left_open else round(float(f[f"n{did}"]) * each, 6)  # KeyError (-> 400) if ticked without a quantity
        per = each if per or each != 1 else None  # a drug without one, left at 1: just the 总量, not 1粒 × 12
        if not left_open and not 0 < qty < 10000:
            raise ValueError("bad quantity")
        fluid, ml = (int(f[k]) if route == 1 and k in f else None for k in (f"f{did}", f"m{did}"))  # None = 默认
        if not (fluid is None or 0 <= fluid < len(FLUIDS)) or not (ml is None or ml in FLUID_ML):
            raise ValueError("bad fluid")
        out.append({"line": did, "id": did % COPY, "iv": route == 1, "price": pack if left_open else price, "unit": unit, "qty": qty, "per": per, "fluid": fluid, "ml": ml})
    ivs = {d["line"] for d in out if d["iv"]}

    def first(did):  # b<id> (同瓶) followed to the bottle's first drug; itself if it is in no other's
        path = [did]
        while f"b{did}" in f and int(f[f"b{did}"]) in ivs:  # only into a ticked IV drug
            did = int(f[f"b{did}"])
            if did in path:  # round in a circle: the same first drug for all of them, the lowest id
                return min(path[path.index(did):])
            path.append(did)
        return did
    for d in out:
        b = first(d["line"]) if d["iv"] else d["line"]
        d["bottle"] = b if b != d["line"] else None
    return out
