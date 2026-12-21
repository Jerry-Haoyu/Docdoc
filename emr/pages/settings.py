"""Settings page: the fixed lists the doctor picks from (基础疾病, 简单普通外科手术)."""
from ..db import db
from ..ui import esc, page

KINDS = {"disease": "基础疾病", "surgery": "简单普通外科手术"}


def settings_page(q):
    cards = ""
    for kind, title in KINDS.items():
        items = "".join(f'<li>{esc(n)} <button class=link name=del value={i} formnovalidate>✕</button>'
                        for i, n in db.execute("SELECT id, name FROM choice WHERE kind=? AND NOT deleted ORDER BY name", (kind,)))
        # the add button comes first so Enter in the text box adds, rather than pressing the first ✕
        cards += f'''<form class=card method=post action=/settings><h3>{title}</h3><input type=hidden name=kind value={kind}>
            <input name=name required placeholder="新增{title}"> <button>⊕ 添加</button><ul>{items}</ul></form>'''
    return page('<a href="/">← 首页</a><h2>⚙ 设置</h2>' + cards)


def save_settings(f):  # POST /settings: ✕ hides an entry (patients who have it keep it), ⊕ adds one
    if f["kind"] not in KINDS:
        raise ValueError(f["kind"])
    with db:
        if "del" in f:
            db.execute("UPDATE choice SET deleted=1 WHERE id=?", (int(f["del"]),))
        else:
            db.execute("INSERT INTO choice(kind, name) VALUES(?,?)", (f["kind"], f["name"]))
    return "/settings"
