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
# 先皮试: red, then orange, then done; only the red card's own button turns it
from emr.pages.patient import save_visit, send_iv, visit_card
from emr.pages.portal import station
with db:
    db.execute("INSERT INTO drug(id, name, maker, unit, route) VALUES(1, '头孢', '<厂>', 'g', 1), (2, '地塞米松', NULL, 'mg', 1), (3, '布洛芬', NULL, '粒', 0)")
v = int(save_visit({"id": "1", "t1": "on", "n1": "2", "t2": "on", "n2": "5", "t3": "on", "n3": "6"}).split("v=")[1])
card = lambda: nurse.nurse_page({}).split(f"value={v}>")
skin = lambda: db.execute("SELECT skin, iv_done IS NOT NULL FROM visit WHERE id=?", (v,)).fetchone()
nurse.skin_done({"v": str(v)}); assert skin() == (None, 0)  # not sent yet: nothing to tap
assert "先皮试" in visit_card(v)
send_iv({"v": str(v), "skin": "1"})
assert card()[0].endswith('<button class="card wait skin" formaction=/iv/skin name=v ') and "<p>皮试｜头孢（&lt;厂&gt;）、地塞米松</p>" in card()[1]
assert "等待皮试" in visit_card(v) and "等待皮试" in station({})
nurse.iv_done({"v": str(v)}); assert skin() == (1, 0)  # no IV before the 皮试
n = len(sent)
nurse.skin_done({"v": str(v)}); nurse.skin_done({"v": str(v)})  # tapped twice: still only the 皮试
assert skin() == (2, 0) and sent[n:] == ["皮试通过，等待注射"]
assert card()[0].endswith('<button class="card wait" name=v ') and "头孢（&lt;厂&gt;） 2g" in card()[1] and "皮试通过" in visit_card(v)
nurse.iv_done({"v": str(v)}); assert skin() == (2, 1)
nurse.iv_undo({"v": str(v)}); assert skin() == (2, 0) and "皮试｜" not in nurse.nurse_page({})  # 撤回: orange, no second 皮试
# the 处方 changed while the nurse has it: a drug the 皮试 did not cover is tested first; no IV drug left, no card
db.execute("INSERT INTO drug(id, name, unit, route) VALUES(4, '新加', 'g', 1)")
two = {"id": "1", "v": str(v), "t1": "on", "n1": "2", "t2": "on", "n2": "5"}
save_visit({**two, "n1": "3"}); assert skin() == (2, 0)  # another amount, or one drug fewer: still passed
save_visit({**two, "t4": "on", "n4": "1"}); assert skin() == (1, 0) and "<p>皮试｜头孢（&lt;厂&gt;）、地塞米松、新加</p>" in nurse.nurse_page({})
save_visit({"id": "1", "v": str(v), "t3": "on", "n3": "6"}); assert skin() == (None, 0) and v not in queue()
save_visit(two); assert v not in queue() and "先皮试" in visit_card(v)  # to be sent again
print("ok")
