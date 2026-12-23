"""Settings page: the clinic's address (new patients' addresses are looked up near it), and the fixed lists the doctor
picks from (基础疾病 and its classes, 药物过敏, 简单普通外科手术, 联合用药分类)."""
from ..db import change, db, one, setting
from ..ui import SAVED, esc, map_box, options, page

KINDS = {"disease_class": "基础疾病分类", "disease": "基础疾病", "allergy": "药物过敏", "surgery": "简单普通外科手术", "combo_group": "联合用药分类"}


def settings_page(q):  # GET /settings [?add=kind &class=: after a change, ready for the next one there]
    add, cards = q.get("add"), ""

    def new(kind, cls="", focus=False):  # the box that adds one
        return f'''<form method=post action=/settings><input type=hidden name=kind value={kind}>{f"<input type=hidden name=class value={cls}>" if cls else ""}
            <input name=name required{" autofocus" if focus else ""} placeholder="新增{KINDS[kind]}，回车添加" size=30></form>'''

    def items(kind, rows, box=lambda: ""):
        return "<ul>" + "".join(f'''<li><form class=inline method=post action=/settings><input type=hidden name=kind value={kind}><input type=hidden name=id value={i}>
            {esc(n)} {box()} <button class=link name=del value={i} title="删除">✕</button></form>''' for i, n in rows) + "</ul>"

    for kind, title in KINDS.items():
        if kind == "disease_class":
            cards += f"<div class=card><h3>基础疾病</h3>{disease_tree(q, new, items)}{new(kind)}</div>"
        elif kind != "disease":
            rows = db.execute("SELECT id, name FROM choice WHERE kind=? AND NOT deleted ORDER BY name", (kind,))
            cards += f"<div class=card><h3>{title}</h3>{new(kind, focus=add == kind)}{items(kind, rows)}</div>"
    clinic = f'''<form class=card method=post action=/settings/clinic data-autosave=on data-back="/"><h3>医院地址 {SAVED}</h3>
        <input name=address size=40 value="{esc(setting("clinic_address"))}" onchange="locate(this)" placeholder="如：北京市朝阳区建国路">
        <input type=hidden name=lat value="{esc(setting("clinic_lat"))}"><input type=hidden name=lon value="{esc(setting("clinic_lon"))}">
        {map_box(setting("clinic_address"), setting("clinic_lat"), setting("clinic_lon"))}
        <small>新病人的住址会在医院附近（约 30 公里内）的地图上查找</small></form>'''
    return page('<a class=back href="/">← 首页</a><h2>⚙ 设置</h2>' + clinic + cards)


def disease_tree(q, new, items):  # each class opens to its diseases, a box to add one there, and a list to move one elsewhere; 未分类 last
    classes = db.execute("SELECT id, name FROM choice WHERE kind = 'disease_class' AND NOT deleted ORDER BY id").fetchall()
    inside = {i: [] for i, _ in classes} | {"": []}
    for i, n, c in db.execute("SELECT id, name, class_id FROM choice WHERE kind = 'disease' AND NOT deleted ORDER BY name"):
        inside[c if c in inside else ""].append((i, n))  # its class was deleted: 未分类
    at = next((i for i, _ in classes if str(i) == q.get("class")), "") if q.get("add") == "disease" else None  # the one to show open
    out = ""
    for c, name in [*classes, ("", "未分类")]:
        box = lambda: f'''<select name=class title="移到其他分类" onchange="this.form.submit()"><option value="">未分类</option>{options(classes, c)}</select>'''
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


def save_settings(f):  # POST /settings: ✕ hides an entry (patients who have it keep it), ⊕ adds one; with id: a 基础疾病 was moved to another class.
    # 基础疾病 and classes: back to the class concerned, open
    if f["kind"] not in KINDS:
        raise ValueError(f["kind"])
    cls = int(f["class"]) if f["kind"] == "disease" and "class" in f else None
    if cls is not None:
        one("SELECT 1 FROM choice WHERE kind = 'disease_class' AND id=?", (cls,))
    tree = lambda c: "/settings?add=disease" + (f"&class={c}" if c else "")
    with db:
        if "del" in f:
            i = int(f["del"])
            row = db.execute("SELECT class_id FROM choice WHERE id=?", (i,)).fetchone()
            db.execute("UPDATE choice SET deleted=1 WHERE id=?", (i,))
            return tree(row and row[0]) if f["kind"] in ("disease", "disease_class") else "/settings"
        if "id" in f:
            change("UPDATE choice SET class_id=? WHERE kind = 'disease' AND id=?", (cls, int(f["id"])))
            return tree(cls)
        kind, name = f["kind"], f["name"].strip()
        if not name:
            raise ValueError("名字是空的")
        db.execute("""INSERT INTO choice(kind, name, class_id) SELECT ?1, ?2, ?3
            WHERE NOT EXISTS (SELECT 1 FROM choice WHERE kind = ?1 AND name = ?2 AND NOT deleted)""", (kind, name, cls))
        i, now = one("SELECT id, class_id FROM choice WHERE kind=? AND name=? AND NOT deleted", (kind, name))
        if kind == "disease_class":
            return tree(i)
        if kind != "disease":
            return f"/settings?add={kind}"
        if cls and now != cls and not db.execute("SELECT 1 FROM choice WHERE id=? AND NOT deleted", (now,)).fetchone():
            db.execute("UPDATE choice SET class_id=? WHERE id=?", (cls, i))  # it was there, 未分类: now in this class
            now = cls
        return tree(now)  # already in another class: shows it there
