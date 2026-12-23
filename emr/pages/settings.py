"""Settings page: the clinic's address (new patients' addresses are looked up near it), and the fixed lists the doctor
picks from (基础疾病 and its classes, 药物过敏, 简单普通外科手术, 联合用药分类)."""
from ..db import change, db, one, setting
from ..ui import SAVED, esc, map_box, options, page

KINDS = {"disease_class": "基础疾病分类", "disease": "基础疾病", "allergy": "药物过敏", "surgery": "简单普通外科手术", "combo_group": "联合用药分类"}


def settings_page(q):  # GET /settings [?add=kind &class=: after adding one]
    cards = ""
    classes = db.execute("SELECT id, name FROM choice WHERE kind = 'disease_class' AND NOT deleted ORDER BY id").fetchall()
    class_box = lambda c=None: f'''<select name=class title="分类"><option value="">未分类</option>{options(classes, c)}</select>'''
    for kind, title in KINDS.items():
        disease = kind == "disease"  # each with its class, saved as soon as it is changed (autosave in app.js)
        items = "".join(f'''<li><form class=inline method=post action=/settings{" data-autosave=on" if disease else ""}><input type=hidden name=kind value={kind}><input type=hidden name=id value={i}>
            {esc(n)} {class_box(c) if disease else ""} <button class=link name=del value={i} formaction=/settings>✕</button> <small class=saved></small></form>'''
                        for i, n, c in db.execute("SELECT id, name, class_id FROM choice WHERE kind=? AND NOT deleted ORDER BY name", (kind,)))
        again = q.get("add") == kind  # one was just added: ready for the next, in the same class
        cards += f'''<div class=card><form method=post action=/settings><h3>{title}</h3><input type=hidden name=kind value={kind}>
            <input name=name required{" autofocus" if again else ""} placeholder="新增{title}，回车添加" size=30> {class_box(int(q["class"]) if again and "class" in q else None) if disease else ""}</form><ul>{items}</ul></div>'''
    clinic = f'''<form class=card method=post action=/settings/clinic data-autosave=on data-back="/"><h3>医院地址 {SAVED}</h3>
        <input name=address size=40 value="{esc(setting("clinic_address"))}" onchange="locate(this)" placeholder="如：北京市朝阳区建国路">
        <input type=hidden name=lat value="{esc(setting("clinic_lat"))}"><input type=hidden name=lon value="{esc(setting("clinic_lon"))}">
        {map_box(setting("clinic_address"), setting("clinic_lat"), setting("clinic_lon"))}
        <small>新病人的住址会在医院附近（约 30 公里内）的地图上查找</small></form>'''
    return page('<a class=back href="/">← 首页</a><h2>⚙ 设置</h2>' + clinic + cards)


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


def save_settings(f):  # POST /settings: ✕ hides an entry (patients who have it keep it), ⊕ adds one; with id: a 基础疾病's class was changed
    if f["kind"] not in KINDS:
        raise ValueError(f["kind"])
    cls = int(f["class"]) if f["kind"] == "disease" and "class" in f else None
    if cls is not None:
        one("SELECT 1 FROM choice WHERE kind = 'disease_class' AND id=?", (cls,))
    with db:
        if "del" in f:
            db.execute("UPDATE choice SET deleted=1 WHERE id=?", (int(f["del"]),))
        elif "id" in f:
            change("UPDATE choice SET class_id=? WHERE kind = 'disease' AND id=?", (cls, int(f["id"])))
        else:
            kind, name = f["kind"], f["name"].strip()
            if not name:
                raise ValueError("名字是空的")
            db.execute("""INSERT INTO choice(kind, name, class_id) SELECT ?1, ?2, ?3
                WHERE NOT EXISTS (SELECT 1 FROM choice WHERE kind = ?1 AND name = ?2 AND NOT deleted)""", (kind, name, cls))
            return f"/settings?add={kind}" + (f"&class={cls}" if cls else "")
    return "/settings"
