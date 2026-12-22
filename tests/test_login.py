"""Check the doctor's login:  python3 -m tests.test_login   (in-memory database, a temporary login.txt)"""
import base64, os, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path

os.environ["EMR_DB"] = ":memory:"
from emr import __main__ as app
from emr.db import db

app.Handler.log_message = lambda *a: None
app.time.sleep, naps = (lambda s: naps.append(s)), []  # the pause after a wrong password
app.LOGIN = Path(tempfile.mkdtemp()) / "login.txt"
srv = app.server(0)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ask(path, login=None, data=None, header=None):  # -> status
    auth = header or login and "Basic " + base64.b64encode(login.encode()).decode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", data, {"Authorization": auth} if auth else {}), timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        assert e.code != 401 or e.headers["WWW-Authenticate"].startswith("Basic ")
        return e.code


assert ask("/") == 401 and ask("/", "doctor:") == 401  # no login.txt yet: closed, not open
app.make_login()
user, password = app.LOGIN.read_text(encoding="utf-8").splitlines()[:2]
assert user == "doctor" and len(password) == 8 and (os.name == "nt" or app.LOGIN.stat().st_mode & 0o077 == 0)
app.make_login()
assert app.LOGIN.read_text(encoding="utf-8").splitlines()[1] == password  # made once
assert ask("/", f"{user}:{password}") == 200
# everything but the nurse's and the camera's pages is closed, forms too
for path in app.GET:
    assert (ask(path) == 401) == (path not in app.OPEN), path
for path in app.POST:
    assert (ask(path, data=b"") == 401) == (path not in app.OPEN), path
assert {"/nurse", "/camera"} <= app.OPEN < set(app.GET) | set(app.POST)
ask("/patient", data="name=x".encode())
assert db.execute("SELECT COUNT(*) FROM patient").fetchone() == (0,)  # nothing saved without the password
naps.clear()
assert ask("/", f"{user}:wrong") == 401 and naps == [1]  # guessing is slowed down
assert ask("/", header="Basic %%%") == 401 and ask("/", header="Bearer x") == 401
app.LOGIN.write_text("\ufeff 王医生 \r\n 密码:1 \r\n", encoding="utf-8")  # changed, as Windows' Notepad saves it: counts at once
assert ask("/", "王医生:密码:1") == 200 and ask("/", f"{user}:{password}") == 401
for empty in ("", "doctor", "\n\n", "doctor\n\n"):  # emptied by mistake: closed
    app.LOGIN.write_text(empty)
    assert ask("/", ":") == 401 and ask("/", "doctor:") == 401, repr(empty)
srv.shutdown()
print("ok")
