"""Check the nurse's tap (IV set up) and 撤回:  python3 -m tests.test_nurse   (uses an in-memory database)"""
import os

os.environ["EMR_DB"] = ":memory:"
from emr.db import db
from emr.pages import nurse

nurse.notify = lambda vid, title: sent.append(title)  # no real Mac notifications in a test
sent = []
with db:
    db.execute("INSERT INTO patient(id, name) VALUES(1, '王芳')")
    db.execute("INSERT INTO visit(id, patient_id, iv_sent) VALUES(1, 1, datetime('now')), (2, 1, datetime('now'))")
    db.execute("UPDATE visit SET iv_done = datetime('now'), paid = datetime('now') WHERE id = 2")
queue = lambda: [v for v, *_ in nurse.iv_queue()]
assert queue() == [1]
nurse.iv_done({"v": "1"})
assert queue() == [] and sent == ["输液已开始"]
nurse.iv_undo({"v": "1"})  # 撤回: back in the queue, doctor told
assert queue() == [1] and sent[-1] == "护士撤回：重新等待注射"
nurse.iv_undo({"v": "2"})  # paid already: stays done, no message
assert len(sent) == 2 and db.execute("SELECT iv_done IS NOT NULL FROM visit WHERE id = 2").fetchone() == (1,)
assert "王芳" in nurse.history_page({})
print("ok")
