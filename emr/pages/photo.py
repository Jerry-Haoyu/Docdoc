"""Photos from the doctor's phone (e.g. records from another hospital), attached to the 病史 open on the laptop."""
from ..db import db
from ..ui import esc, page

IMAGE_TYPES = {"image/jpeg", "image/png", "image/heic", "image/webp"}  # never serve uploaded SVG/HTML back as a page
open_visit = None  # set by the patient page: the record last opened on the laptop. ponytail: in memory, one doctor


def camera_page(q):  # GET /camera, on the doctor's phone. Only #live updates itself (the record to upload to),
    # so switching records on the laptop shows up here within 2 s without disturbing a photo being taken.
    done = '<div class="card green" style="color:#fff">✓ 已上传</div>' if "ok" in q else ""
    row = db.execute("""SELECT p.name, v.created, (SELECT COUNT(*) FROM photo WHERE visit_id = v.id)
        FROM visit v JOIN patient p ON p.id = v.patient_id WHERE v.id=? AND NOT v.deleted AND NOT p.deleted""", (open_visit,)).fetchone()
    target = f'''<div class=card>上传到：<b>{esc(row[0])}</b> 的病史 {row[1][:16]}<br><small>已有 {row[2]} 张图片</small></div>
        <input type=hidden name=v value={open_visit}>''' if row else "<div class=card>请先在电脑上打开一个病史</div>"
    # after an upload, drop ?ok from the address, so the next update clears the ✓
    again = '<script>history.replaceState(null, "", "/camera")</script>' if done else ""
    return page(f'''<h2>📷 拍照上传</h2><form method=post action=/photo enctype=multipart/form-data><div id=live>{done}{target}</div>
        <label class=cam>📷 拍照 / 选择图片<input type=file name=photo accept="image/*" multiple hidden onchange="this.form.submit()"></label>
        </form>{again}''', refresh=True, title="拍照")


def upload(f):  # POST /photo (multipart): f = {field name: [(bytes, content type), ...]}
    vid = int(f["v"][0][0])
    with db:
        for data, mime in f["photo"]:
            if mime not in IMAGE_TYPES or not data:
                raise ValueError(f"not a photo: {mime}")
            db.execute("INSERT INTO photo(visit_id, mime, data) VALUES(?,?,?)", (vid, mime, data))
    return "/camera?ok=1"


def photos(q):  # GET /photos?v=: the 图片 section of a record (an iframe that refreshes, so new uploads appear); ✕ deletes one
    delete = '''<form method=post action=/photo/delete><input type=hidden name=id value={}>
        <button onclick="return confirm('确定删除这张图片？\\n删除后无法恢复。')" title="删除图片">✕</button></form>'''
    imgs = "".join(f'<span class=ph><a href="/img?id={i}" target=_blank><img class=thumb src="/img?id={i}"></a>{delete.format(i)}</span>'
                   for i, in db.execute("SELECT id FROM photo WHERE visit_id=? ORDER BY id", (int(q["v"]),)))
    return page("<body class=bare>" + (imgs or "<small>暂无图片。手机打开 小医院-📷 拍照上传</small>"), refresh=True)


def delete_photo(f):  # POST /photo/delete: really removed (unlike patients and 病史), as the confirm says; daily backups still have it
    row = db.execute("SELECT visit_id FROM photo WHERE id=?", (int(f["id"]),)).fetchone()
    if not row:
        raise KeyError(f["id"])
    with db:
        db.execute("DELETE FROM photo WHERE id=?", (int(f["id"]),))
    return f"/photos?v={row[0]}"


def image(q):  # GET /img?id= -> (bytes, content type)
    row = db.execute("SELECT data, mime FROM photo WHERE id=?", (int(q["id"]),)).fetchone()
    if not row:
        raise KeyError(q["id"])
    return row
