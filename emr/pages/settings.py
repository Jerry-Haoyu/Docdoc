"""Settings page: the clinic's address (new patients' addresses are looked up near it), and the fixed lists the doctor
picks from (基础疾病, 药物过敏, 简单普通外科手术, 联合用药分类)."""
from ..db import db, setting
from ..ui import SAVED, esc, map_box, page

KINDS = {"disease": "基础疾病", "allergy": "药物过敏", "surgery": "简单普通外科手术", "combo_group": "联合用药分类"}


def settings_page(q):
    cards = ""
    for kind, title in KINDS.items():
        items = "".join(f'<li>{esc(n)} <button class=link name=del value={i} formnovalidate>✕</button>'
                        for i, n in db.execute("SELECT id, name FROM choice WHERE kind=? AND NOT deleted ORDER BY name", (kind,)))
        # the add button comes first so Enter in the text box adds, rather than pressing the first ✕
        cards += f'''<form class=card method=post action=/settings><h3>{title}</h3><input type=hidden name=kind value={kind}>
            <input name=name required placeholder="新增{title}"> <button>⊕ 添加</button><ul>{items}</ul></form>'''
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


def save_settings(f):  # POST /settings: ✕ hides an entry (patients who have it keep it), ⊕ adds one
    if f["kind"] not in KINDS:
        raise ValueError(f["kind"])
    with db:
        if "del" in f:
            db.execute("UPDATE choice SET deleted=1 WHERE id=?", (int(f["del"]),))
        else:
            db.execute("INSERT INTO choice(kind, name) VALUES(?,?)", (f["kind"], f["name"]))
    return "/settings"
