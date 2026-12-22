"""Check that a silent connection can't hold up other requests (the phone's photo upload once waited for the next
photo because of one):  python3 -m tests.test_server   (uses an in-memory database and port 8767)"""
import base64, os, socket, tempfile, threading, time, urllib.request
from pathlib import Path

os.environ["EMR_DB"] = ":memory:"
from emr import __main__ as app

app.LOGIN = Path(tempfile.mkdtemp()) / "login.txt"
app.LOGIN.write_text("doctor\npw\n")
srv = app.server(8767)
threading.Thread(target=srv.serve_forever, daemon=True).start()
idle = socket.create_connection(("127.0.0.1", 8767))  # a browser's spare connection: open, nothing sent
time.sleep(0.2)
t = time.time()
answers, auth = [], {"Authorization": "Basic " + base64.b64encode(b"doctor:pw").decode()}
def get(path):
    answers.append(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8767" + path, headers=auth), timeout=5).status)
threads = [threading.Thread(target=get, args=(p,)) for p in ("/camera", "/", "/settings", "/camera")]  # several at once
for th in threads: th.start()
for th in threads: th.join()
assert answers == [200] * 4 and time.time() - t < 3, (answers, time.time() - t)
idle.close()
srv.shutdown()
print("ok")
