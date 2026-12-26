"""Settings page (⚙ 设置), a panel per subject (PANELS): 药房 (drugs, 联合用药 and its groups, surgeries, the IV fluids' colours, how fast an IV runs),
疾病与过敏 (基础疾病 and its classes, 药物过敏), 护士站 (what it shows for these), 其他 (the clinic's address, the shortcuts)."""
import re

from ..db import FLUIDS, MARKS, OLD_FLUIDS, change, db, fluid_color, one, setting
from ..ui import KEYS, SAVED, esc, map_box, num, options, page, search_box
from .combo import combos, new_combo_dialog
from .drug import new_drug_dialog
from .portal import FLOW

KINDS = {"disease_class": "基础疾病分类", "disease": "基础疾病", "allergy": "药物过敏", "surgery": "简单普通外科手术", "combo_group": "联合用药分类", "nurse_mark": "护士站提示", "allergy_mark": "护士站过敏提示"}
PANELS = {"drugs": ("💊 药房", ["surgery", "combo_group"]), "conditions": ("🩺 疾病与过敏", ["disease_class", "disease", "allergy"]),  # ?tab=: its title, its lists (KINDS)
          "nurse": ("💉 护士站", ["nurse_mark", "allergy_mark"]), "misc": ("🗂️ 其他", [])}
TAB = {kind: f"/settings?tab={tab}" for tab, (_, kinds) in PANELS.items() for kind in kinds}  # where each list is

COLOR = re.compile("#[0-9a-fA-F]{6}")
MARK = '<input name=mark required maxlength=2 size=4 placeholder="显示"> <input type=color name=color title="圆圈颜色" value="{}">'
MARK_HELP = {"nurse_mark": "病人的基础疾病名称里有这些字时，护士站在姓名旁用圆圈显示：如 糖尿病 → 糖（2型糖尿病也算）。点颜色可修改",
             "allergy_mark": "病人的药物过敏名称里有这些字时，同样用圆圈显示：如 青霉素 → 青。这里没有的过敏显示为 敏。点颜色可修改"}


def settings_page(q):  # GET /settings [?tab=one of PANELS] [?add=kind &class=: after a change, ready for the next one there]
    add, cards = q.get("add"), ""
    tab = q.get("tab") or next((t for t, (_, kinds) in PANELS.items() if add in kinds), "drugs")

    def new(kind, cls="", focus=False):  # the box that adds one
        return f'''<form method=post action=/settings><input type=hidden name=kind value={kind}>{f"<input type=hidden name=class value={cls}>" if cls else ""}
            <input name=name required{" autofocus" if focus else ""} placeholder="新增{KINDS[kind]}，回车添加" size=30>{MARK.format(MARKS[kind]) if kind in MARKS else ''}</form>'''

    def items(kind, rows, box=lambda i: ""):
        return "<ul>" + "".join(f'''<li><form class=inline method=post action=/settings><input type=hidden name=kind value={kind}><input type=hidden name=id value={i}>
            {esc(n)} {box(i)} <button class=link name=del value={i} title="删除">✕</button></form>''' for i, n in rows) + "</ul>"

    colored = {i: x or MARKS[k] for i, x, k in db.execute("SELECT id, color, kind FROM choice WHERE kind IN ('nurse_mark', 'allergy_mark')")}
    color = lambda i: f'<input type=color name=color title="圆圈颜色" value="{colored[i]}" onchange="this.form.submit()">'
    for kind in PANELS[tab][1]:  # KeyError: no such panel
        title = KINDS[kind]
        if kind == "disease_class":
            cards += f"<div class=card><h3>基础疾病</h3>{disease_tree(q, new, items)}{new(kind)}</div>"
        elif kind != "disease":
            rows = db.execute("SELECT id, name || COALESCE(' → ' || mark, '') FROM choice WHERE kind=? AND NOT deleted ORDER BY name", (kind,))
            cards += f"<div class=card><h3>{title}</h3>{f'<p><small>{MARK_HELP[kind]}</small></p>' if kind in MARKS else ''}{new(kind, focus=add == kind)}{items(kind, rows, *[color] * (kind in MARKS))}</div>"
    cards = {"drugs": lambda: store() + cards + fluids(), "misc": lambda: clinic() + shortcuts()}.get(tab, lambda: cards)()
    tabs = "".join(f'<a{" class=now" if t == tab else ""} href="/settings?tab={t}">{title}</a>' for t, (title, _) in PANELS.items())
    return page(f'<a class=back href="/">← 首页</a><h2>⚙ 设置</h2><nav class=panels>{tabs}</nav><div class=panel>{cards}</div>'
                + (new_drug_dialog() + new_combo_dialog() if tab == "drugs" else ""))


def store():  # 药房: search a drug or 联合用药 to edit it, add one, or on to the full lists
    drugs = db.execute("""SELECT d.id, d.name, d.maker, d.unit, (SELECT SUM(qty) FROM rx JOIN visit ON visit.id = visit_id
        WHERE drug_id = d.id AND NOT visit.deleted AND date(created) = date('now', 'localtime')) FROM drug d WHERE NOT d.deleted ORDER BY d.name""")
    drows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>今日 {num(used or 0)}{esc(u)}'
                    for i, n, m, u, used in drugs)
    crows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/combo?id={i}">{esc(n)}</a><td><small>{esc(ds)}</small><td>¥{p:.2f}'
                    for i, n, ds, p, *_ in combos())
    card = lambda title, url, add, dialog, box, tbody, rows: f'''<div class=card><div class=head><h3><a href="{url}">{title} · 全部 ›</a></h3>
        <button onclick="document.getElementById('{dialog}').showModal()">+ {add}</button></div>
        <div class=drop>{box}<div class=scroll><table><tbody id={tbody}>{rows}</tbody></table></div></div></div>'''
    return card("💊 药品", "/drugs", "新增药品", "newdrug", search_box("drugs", "drows", "查询药品：名字 / 厂商 / 拼音", drop=True), "drows", drows) + \
        card("💊💊 联合用药", "/combos", "新增联合模式", "newcombo", search_box("combos", "crows", "查询联合用药：名称 / 药品", drop=True), "crows", crows)


def fluids():  # 药房: the IV fluids' colours, and how fast an IV runs
    colors = f'''<form class=card method=post action=/settings/colors data-autosave=on><h3>输液溶媒颜色 {SAVED}</h3>{"".join(
        f'<label><input type=color name=c{i} value="{fluid_color(x)}"> {x}</label>' for i, x in enumerate(FLUIDS) if i not in OLD_FLUIDS)}
        <small>病史里的输液瓶、首页的护士站和护士手机上，溶媒左边的竖条用这个颜色</small></form>'''
    return colors + f'''<form class=card method=post action=/settings/flow data-autosave=on><h3>输液速度 {SAVED}</h3>
        <label>平均 <input class=qty name=flow type=number step=any min=0.1 max=50 required value="{esc(setting("iv_flow") or str(FLOW))}"> ml/分钟</label>
        <small>用来估计病人什么时候输完液、回来结账，首页的未结账和上方的病人标签按此排序。1 ml 约 20 滴：每分钟 60 滴 = 3 ml/分钟</small></form>'''


def clinic():
    return f'''<form class=card method=post action=/settings/clinic data-autosave=on data-back="/"><h3>医院地址 {SAVED}</h3>
        <input name=address size=40 value="{esc(setting("clinic_address"))}" onchange="locate(this)" placeholder="如：北京市朝阳区建国路">
        <input type=hidden name=lat value="{esc(setting("clinic_lat"))}"><input type=hidden name=lon value="{esc(setting("clinic_lon"))}">
        {map_box(setting("clinic_address"), setting("clinic_lat"), setting("clinic_lon"))}
        </form>'''


def shortcuts():
    boxes = "".join(f'<label>{what} <input class=keybox data-key={k} readonly><input type=hidden name={k}></label>' for k, (what, _) in KEYS.items())
    return f'''<form class=card method=post action=/settings/keys><h3>⌨ 快捷键</h3>{boxes}<small class=said>点一下框，再按新的快捷键，即保存。要带 ⌘、⌃ 或 ⌥（或用 F1–F12）；创建病人也可以用连按两次 Enter。
        ⌘空格、⌘Tab、⌘Q、⌘W、⌘T、⌘N 被系统或浏览器占用，不能用</small><p><button class=gray name=reset value=1>恢复默认</button></p></form>'''


def disease_tree(q, new, items):  # each class opens to its diseases, a box to add one there, and a list to move one elsewhere; 未分类 last
    classes = db.execute("SELECT id, name FROM choice WHERE kind = 'disease_class' AND NOT deleted ORDER BY id").fetchall()
    inside = {i: [] for i, _ in classes} | {"": []}
    for i, n, c in db.execute("SELECT id, name, class_id FROM choice WHERE kind = 'disease' AND NOT deleted ORDER BY name"):
        inside[c if c in inside else ""].append((i, n))  # its class was deleted: 未分类
    at = next((i for i, _ in classes if str(i) == q.get("class")), "") if q.get("add") == "disease" else None  # the one to show open
    out = ""
    for c, name in [*classes, ("", "未分类")]:
        box = lambda i: f'''<select name=class title="移到其他分类" onchange="this.form.submit()"><option value="">未分类</option>{options(classes, c)}</select>'''
        gone = f'''<form method=post action=/settings><input type=hidden name=kind value=disease_class>
            <button class=link name=del value={c}>✕ 删除分类</button> <small>其中的疾病会移到未分类</small></form>''' if c else ""
        out += f'''<details class=tree{" open" if c == at or not classes else ""}><summary>{esc(name)} <small>{len(inside[c])}</small></summary>
            {new("disease", c, c == at)}{items("disease", inside[c], box)}{gone}</details>'''
    return out


def save_clinic(f):  # POST /settings/clinic: the address, and where the map found it (lat / lon, from the page)
    lat, lon = f.get("lat", ""), f.get("lon", "")
    if lat or lon:  # both or neither, stored as plain numbers: they go back into pages
        lat, lon = float(lat), float(lon)  # ValueError if one is missing or not a number
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):  # also refuses nan / inf
            raise ValueError("bad position")
        lat, lon = str(lat), str(lon)
    with db:
        db.executemany("INSERT OR REPLACE INTO setting VALUES(?,?)",
                       [("clinic_address", f.get("address", "")), ("clinic_lat", lat), ("clinic_lon", lon)])
    return "/settings?tab=misc"


def save_colors(f):  # POST /settings/colors: c<index in FLUIDS> = #rrggbb
    colors = {int(k[1:]): x for k, x in f.items() if re.fullmatch(r"c[0-9]", k)}
    if not colors or max(colors) >= len(FLUIDS) or not all(COLOR.fullmatch(x) for x in colors.values()):
        raise ValueError("颜色：#rrggbb")
    with db:
        db.executemany("INSERT OR REPLACE INTO setting VALUES(?,?)", [(f"fluid_color_{i}", x) for i, x in colors.items()])
    return "/settings?tab=drugs"


def save_flow(f):  # POST /settings/flow: ml a minute, see portal.comeback
    flow = float(f["flow"])
    if not 0.1 <= flow <= 50:  # also refuses nan
        raise ValueError("输液速度：0.1–50 ml/分钟")
    with db:
        db.execute("INSERT OR REPLACE INTO setting VALUES('iv_flow', ?)", (num(flow),))
    return "/settings?tab=drugs"


def save_keys(f):  # POST /settings/keys: one for each of KEYS, e.g. Meta+ArrowLeft; or reset
    keys = {} if "reset" in f else {k: f[k] for k in KEYS}
    for k, x in keys.items():
        if (k, x) != ("save", "Double+Enter") and not re.fullmatch(r"(?=(Meta|Control|Alt)\+|(Shift\+)?F\d)(Meta\+)?(Control\+)?(Alt\+)?(Shift\+)?[A-Z][A-Za-z0-9]{1,20}", x):
            raise ValueError("快捷键要带 ⌘、⌃ 或 ⌥")
    if len(set(keys.values())) < len(keys):
        raise ValueError("快捷键不能相同")
    with db:
        db.executemany("DELETE FROM setting WHERE key=?", [("key_" + k,) for k in KEYS])
        db.executemany("INSERT INTO setting VALUES(?,?)", [("key_" + k, x) for k, x in keys.items()])
    return "/settings?tab=misc"


def save_settings(f):  # POST /settings: ✕ hides an entry (patients who have it keep it), ⊕ adds one; with id: a 基础疾病 was moved to another class,
    # or a circle of the 护士站 got another colour.
    # 基础疾病 and classes: back to the class concerned, open
    if f["kind"] not in KINDS:
        raise ValueError(f["kind"])
    cls = int(f["class"]) if f["kind"] == "disease" and "class" in f else None
    if cls is not None:
        one("SELECT 1 FROM choice WHERE kind = 'disease_class' AND id=?", (cls,))
    color = f.get("color") if f["kind"] in MARKS else None
    if color and not COLOR.fullmatch(color):
        raise ValueError("颜色：#rrggbb")
    tree = lambda c: "/settings?add=disease" + (f"&class={c}" if c else "")
    with db:
        if "del" in f:
            i = int(f["del"])
            row = db.execute("SELECT class_id FROM choice WHERE id=?", (i,)).fetchone()
            db.execute("UPDATE choice SET deleted=1 WHERE id=?", (i,))
            return tree(row and row[0]) if f["kind"] in ("disease", "disease_class") else TAB[f["kind"]]
        if "id" in f and f["kind"] in MARKS:
            change("UPDATE choice SET color=? WHERE kind=? AND id=?", (color, f["kind"], int(f["id"])))
            return TAB[f["kind"]]
        if "id" in f:
            change("UPDATE choice SET class_id=? WHERE kind = 'disease' AND id=?", (cls, int(f["id"])))
            return tree(cls)
        kind, name = f["kind"], f["name"].strip()
        if not name:
            raise ValueError("名字是空的")
        mark = f["mark"].strip() if kind in MARKS else None
        if mark is not None and not 1 <= len(mark) <= 2:
            raise ValueError("显示：一两个字")
        db.execute("""INSERT INTO choice(kind, name, class_id) SELECT ?1, ?2, ?3
            WHERE NOT EXISTS (SELECT 1 FROM choice WHERE kind = ?1 AND name = ?2 AND NOT deleted)""", (kind, name, cls))
        if mark:
            db.execute("UPDATE choice SET mark=?, color=? WHERE kind=? AND name=? AND NOT deleted", (mark, color, kind, name))
        i, now = one("SELECT id, class_id FROM choice WHERE kind=? AND name=? AND NOT deleted", (kind, name))
        if kind == "disease_class":
            return tree(i)
        if kind != "disease":
            return f"/settings?add={kind}"
        if cls and now != cls and not db.execute("SELECT 1 FROM choice WHERE id=? AND NOT deleted", (now,)).fetchone():
            db.execute("UPDATE choice SET class_id=? WHERE id=?", (cls, i))  # it was there, 未分类: now in this class
            now = cls
        return tree(now)  # already in another class: shows it there
