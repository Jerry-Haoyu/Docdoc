"""Check the page's script (dragging into a bottle, adding a drug, the amounts) in a real, invisible Chrome with a new, empty
profile:  python3 -m tests.test_browser   (dummy data; the checks are in browser.mjs; skipped without Chrome or Node.js 22+)"""
import os, shutil, socket, subprocess, sys, tempfile, threading
from pathlib import Path

CHROME = next((c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"), shutil.which("chrome"))
               if c and Path(c).exists()), None)


def serve():  # one part's own server, in its own process: prints its port
    os.environ["EMR_DB"] = ":memory:"
    from emr import __main__ as app
    from emr.db import db
    from emr.pages import nurse
    nurse.notify = lambda vid, title: None
    app.Handler.log_message = lambda *a: None
    with db:
        db.execute("INSERT INTO patient(id, name) VALUES(1, '测试')")
        db.execute("""INSERT INTO drug(id, name, unit, route, price, dose, count) VALUES(1, '头孢', 'g', 1, 1, 0.75, 3), (2, '地塞米松', 'g', 1, 1, NULL, 5),
            (3, '维生素C', 'g', 1, 1, NULL, NULL), (4, '利巴韦林', 'g', 1, 1, NULL, 1), (5, '布洛芬', 'g', 0, 1, NULL, 2)""")
    app.LOGIN = Path(tempfile.mkdtemp()) / "login.txt"
    app.LOGIN.write_text("doctor\npw\n")
    srv = app.server(0)
    print(srv.server_port, flush=True)
    srv.serve_forever()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(part, failed):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        cdp, quiet = free_port(), {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        web = subprocess.Popen([sys.executable, "-m", "tests.test_browser", "serve"], stdout=subprocess.PIPE, text=True)
        chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={cdp}", f"--user-data-dir={profile}", "--no-first-run", "about:blank"], **quiet)
        try:
            r = subprocess.run(["node", Path(__file__).with_name("browser.mjs"), part, web.stdout.readline().strip(), str(cdp)],
                               capture_output=True, text=True, timeout=60)
            if r.returncode:
                failed.append(f"{part}:\n{r.stdout}{r.stderr}")
        except subprocess.TimeoutExpired as e:
            failed.append(f"{part}: no end after 60 s\n{e.stdout}")
        finally:
            for p in (chrome, web):
                p.terminate()
                p.wait()


if __name__ == "__main__":
    if "serve" in sys.argv:
        serve()
    elif not CHROME or not shutil.which("node"):
        print("skipped: needs Google Chrome and Node.js")
    else:
        failed = []
        parts = [threading.Thread(target=run, args=(p, failed)) for p in ("drag", "drugs", "dose", "keys", "autosave", "dates", "history", "order", "twice", "forms", "nav", "tabs", "nurse", "windows")]
        for t in parts: t.start()
        for t in parts: t.join()
        assert not failed, "\n".join(failed)
        print("ok")
