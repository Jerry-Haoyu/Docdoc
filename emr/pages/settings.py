"""Settings page: the clinic's address (new patients' addresses are looked up near it), and the fixed lists the doctor
picks from (基础疾病 and its classes, 药物过敏, 简单普通外科手术, 联合用药分类, what the 护士站 shows for 基础疾病 and 药物过敏), the IV fluids' colours, how fast an IV runs, and the shortcuts."""
import re

from ..db import FLUIDS, MARKS, OLD_FLUIDS, change, db, fluid_color, one, setting
from ..ui import KEYS, SAVED, esc, map_box, num, options, page
from .portal import FLOW

KINDS = {"disease_class": "基础疾病分类", "disease": "基础疾病", "allergy": "药物过敏", "surgery": "简单普通外科手术", "combo_group": "联合用药分类", "nurse_mark": "护士站提示", "allergy_mark": "护士站过敏提示"}

COLOR = re.compile("#[0-9a-fA-F]{6}")
MARK = '<input name=mark required maxlength=2 size=4 placeholder="显示"> <input type=color name=color title="圆圈颜色" value="{}">'
MARK_HELP = {"nurse_mark": "病人的基础疾病名称里有这些字时，护士站在姓名旁用圆圈显示：如 糖尿病 → 糖（2型糖尿病也算）。点颜色可修改",
             "allergy_mark": "病人的药物过敏名称里有这些字时，同样用圆圈显示：如 青霉素 → 青。这里没有的过敏显示为 敏。点颜色可修改"}


def settings_page(q):  # GET /settings [?add=kind &class=: after a change, ready for the next one there]
    add, cards = q.get("add"), ""

    def new(kind, cls="", focus=False):  # the box that adds one
        return f'''<form method=post action=/settings><input type=hidden name=kind value={kind}>{f"<input type=hidden name=class value={cls}>" if cls else ""}
            <input name=name required{" autofocus" if focus else ""} placeholder="新增{KINDS[kind]}，回车添加" size=30>{MARK.format(MARKS[kind]) if kind in MARKS else ''}</form>'''

    def items(kind, rows, box=lambda i: ""):
        return "<ul>" + "".join(f'''<li><form class=inline method=post action=/settings><input type=hidden name=kind value={kind}><input type=hidden name=id value={i}>
            {esc(n)} {box(i)} <button class=link name=del value={i} title="删除">✕</button></form>''' for i, n in rows) + "</ul>"

    colored = {i: x or MARKS[k] for i, x, k in db.execute("SELECT id, color, kind FROM choice WHERE kind IN ('nurse_mark', 'allergy_mark')")}
    color = lambda i: f'<input type=color name=color title="圆圈颜色" value="{colored[i]}" onchange="this.form.submit()">'
    for kind, title in KINDS.items():
        if kind == "disease_class":
            cards += f"<div class=card><h3>基础疾病</h3>{disease_tree(q, new, items)}{new(kind)}</div>"
        elif kind != "disease":
            rows = db.execute("SELECT id, name || COALESCE(' → ' || mark, '') FROM choice WHERE kind=? AND NOT deleted ORDER BY name", (kind,))
            cards += f"<div class=card><h3>{title}</h3>{f'<p><small>{MARK_HELP[kind]}</small></p>' if kind in MARKS else ''}{new(kind, focus=add == kind)}{items(kind, rows, *[color] * (kind in MARKS))}</div>"
    clinic = f'''<form class=card method=post action=/settings/clinic data-autosave=on data-back="/"><h3>医院地址 {SAVED}</h3>
        <input name=address size=40 value="{esc(setting("clinic_address"))}" onchange="locate(this)" placeholder="如：北京市朝阳区建国路">
        <input type=hidden name=lat value="{esc(setting("clinic_lat"))}"><input type=hidden name=lon value="{esc(setting("clinic_lon"))}">
        {map_box(setting("clinic_address"), setting("clinic_lat"), setting("clinic_lon"))}
        <small>新病人的住址会在医院附近（约 30 公里内）的地图上查找</small></form>'''
    colors = f'''<form class=card method=post action=/settings/colors data-autosave=on><h3>输液溶媒颜色 {SAVED}</h3>{"".join(
        f'<label><input type=color name=c{i} value="{fluid_color(x)}"> {x}</label>' for i, x in enumerate(FLUIDS) if i not in OLD_FLUIDS)}
        <small>病史里的输液瓶、首页的护士站和护士手机上，溶媒左边的竖条用这个颜色</small></form>'''
    flow = f'''<form class=card method=post action=/settings/flow data-autosave=on><h3>输液速度 {SAVED}</h3>
        <label>平均 <input class=qty name=flow type=number step=any min=0.1 max=50 required value="{esc(setting("iv_flow") or str(FLOW))}"> ml/分钟</label>
        <small>用来估计病人什么时候输完液、回来结账，首页的今日未结账和上方的病人标签按此排序。1 ml 约 20 滴：每分钟 60 滴 = 3 ml/分钟</small></form>'''
    boxes = "".join(f'<label>{what} <input class=keybox data-key={k} readonly><input type=hidden name={k}></label>' for k, (what, _) in KEYS.items())
    keys = f'''<form class=card method=post action=/settings/keys><h3>⌨ 快捷键</h3>{boxes}<small class=said>点一下框，再按新的快捷键，即保存。要带 ⌘、⌃ 或 ⌥（或用 F1–F12）。
        ⌘空格、⌘Tab、⌘Q、⌘W、⌘T、⌘N 被系统或浏览器占用，不能用</small><p><button class=gray name=reset value=1>恢复默认</button></p></form>'''
    return page('<a class=back href="/">← 首页</a><h2>⚙ 设置</h2>' + clinic + colors + flow + keys + cards)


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
    return "/settings"


def save_colors(f):  # POST /settings/colors: c<index in FLUIDS> = #rrggbb
    colors = {int(k[1:]): x for k, x in f.items() if re.fullmatch(r"c[0-9]", k)}
    if not colors or max(colors) >= len(FLUIDS) or not all(COLOR.fullmatch(x) for x in colors.values()):
        raise ValueError("颜色：#rrggbb")
    with db:
        db.executemany("INSERT OR REPLACE INTO setting VALUES(?,?)", [(f"fluid_color_{i}", x) for i, x in colors.items()])
    return "/settings"


def save_flow(f):  # POST /settings/flow: ml a minute, see portal.comeback
    flow = float(f["flow"])
    if not 0.1 <= flow <= 50:  # also refuses nan
        raise ValueError("输液速度：0.1–50 ml/分钟")
    with db:
        db.execute("INSERT OR REPLACE INTO setting VALUES('iv_flow', ?)", (num(flow),))
    return "/settings"


def save_keys(f):  # POST /settings/keys: one for each of KEYS, e.g. Meta+ArrowLeft; or reset
    keys = {} if "reset" in f else {k: f[k] for k in KEYS}
    for x in keys.values():
        if not re.fullmatch(r"(?=(Meta|Control|Alt)\+|(Shift\+)?F\d)(Meta\+)?(Control\+)?(Alt\+)?(Shift\+)?[A-Z][A-Za-z0-9]{1,20}", x):
            raise ValueError("快捷键要带 ⌘、⌃ 或 ⌥")
    if len(set(keys.values())) < len(keys):
        raise ValueError("快捷键不能相同")
    with db:
        db.executemany("DELETE FROM setting WHERE key=?", [("key_" + k,) for k in KEYS])
        db.executemany("INSERT INTO setting VALUES(?,?)", [("key_" + k, x) for k, x in keys.items()])
    return "/settings"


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
            return tree(row and row[0]) if f["kind"] in ("disease", "disease_class") else "/settings"
        if "id" in f and f["kind"] in MARKS:
            change("UPDATE choice SET color=? WHERE kind=? AND id=?", (color, f["kind"], int(f["id"])))
            return "/settings"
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
