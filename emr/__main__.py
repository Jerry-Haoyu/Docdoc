"""小诊所 EMR server (see README.md):   python3 -m emr     (real data in ~/小诊所数据; dummy data: EMR_DB=test.db python3 -m emr)
Doctor: http://localhost/    Nurse: http://xiaoyiyuan.local/nurse    Doctor's phone: http://xiaoyiyuan.local/camera
"""
import base64, email, email.policy, hmac, html, os, secrets, signal, socket, sqlite3, subprocess, sys, threading, time, traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import backup, search
from .db import DB_PATH
from .pages import combo, drug, nurse, patient, photo, portal, settings

GET = {"/": portal.portal, "/station": portal.station, "/queue": portal.queue, "/patients": portal.find_patients, "/p": patient.patient_page, "/drug": drug.drug_page, "/drugs": drug.drugs_page, "/drug/row": drug.drug_row_page,
       "/settings": settings.settings_page, "/nurse": nurse.nurse_page, "/nurse/history": nurse.history_page, "/nurse/patient": patient.nurse_records, "/nurse/search": nurse.search_page, "/match": search.match,
       "/combo": combo.combo_page, "/combos": combo.combos_page, "/camera": photo.camera_page, "/photos": photo.photos, "/img": photo.image}
POST = {"/patient": patient.add_patient, "/patient/delete": patient.delete_patient, "/patient/history": patient.save_history, "/visit": patient.save_visit, "/visit/delete": patient.delete_visit, "/vitals": patient.save_vitals,
        "/disease": patient.edit_diseases, "/disease/care": patient.save_care, "/send_iv": patient.send_iv, "/iv/order": patient.swap_bottles, "/pay": patient.pay, "/iv": nurse.iv_done, "/iv/skin": nurse.skin_done, "/iv/seen": nurse.seen, "/iv/undo": nurse.iv_undo,
        "/drug": drug.save_drug, "/drug/delete": drug.delete_drug, "/drug/defaults": drug.save_defaults,
        "/combo": combo.save_combo, "/combo/delete": combo.delete_combo, "/settings": settings.save_settings, "/settings/clinic": settings.save_clinic, "/settings/keys": settings.save_keys, "/settings/colors": settings.save_colors, "/settings/flow": settings.save_flow, "/photo": photo.upload, "/photo/delete": photo.delete_photo}
# The doctor's username and password: the first two lines of login.txt, next to the database. Read at every request, so a change
# counts at once. The nurse's and the camera's pages need none (OPEN); everything else does, on this computer too.
LOGIN = Path(DB_PATH).resolve().parent / "login.txt"
OPEN = {"/nurse", "/nurse/history", "/nurse/patient", "/nurse/search", "/iv", "/iv/skin", "/iv/undo", "/iv/seen", "/camera", "/photo"}
MAX_UPLOAD = 100_000_000  # bytes; a few phone photos at once
# Each connection gets its own thread: browsers (the phone's Safari too) open spare connections and send nothing on them,
# and a one-at-a-time server waits on such a connection while a real request (a photo upload) waits behind it.
# The pages themselves still run one at a time, under LOCK: one database connection, and photo.open_visit.
LOCK = threading.Lock()


def make_login():  # the first start: a random password, never an open door
    if not LOGIN.exists():
        LOGIN.touch(mode=0o600)  # readable by this user only
        LOGIN.write_text(f"doctor\n{secrets.token_hex(4)}\n\n第一行是用户名，第二行是密码。改好保存即可，不用重启。\n", encoding="utf-8")


def logged_in(header):  # header: "Basic <base64 of username:password>", from the browser's own login box
    try:
        user, password = (line.strip() for line in LOGIN.read_text(encoding="utf-8-sig").splitlines()[:2])
        given = base64.b64decode(header.removeprefix("Basic "))
    except (OSError, ValueError):  # no login.txt, fewer than two lines, or nonsense sent: nobody gets in
        return False
    return bool(user and password) and hmac.compare_digest(given, f"{user}:{password}".encode())


class Handler(BaseHTTPRequestHandler):
    timeout = 60  # seconds a connection may sit silent before its thread gives up on it
    # GET handlers return a page (str) or (bytes, content type); POST handlers return where to go next.
    def do_GET(self):
        url = urlparse(self.path)
        self.route(GET, url.path, lambda: {k: v[0] for k, v in parse_qs(url.query).items()})

    def do_POST(self):
        size = self.headers.get("Content-Length", "0")
        if not size.isdecimal() or int(size) > MAX_UPLOAD:
            return self.send_error(413)
        body = self.rfile.read(int(size))
        self.route(POST, self.path, lambda: self.form(body, self.headers.get("Content-Type", "")))

    def form(self, body, ctype):
        if ctype.startswith("multipart/form-data"):  # file upload -> {field name: [(bytes, content type), ...]}
            msg = email.message_from_bytes(f"Content-Type: {ctype}\r\n\r\n".encode() + body, policy=email.policy.HTTP)
            form = {}
            for part in msg.iter_parts():
                form.setdefault(part.get_param("name", header="content-disposition"), []).append(
                    (part.get_payload(decode=True), part.get_content_type()))
            return form
        return {k: v[0] for k, v in parse_qs(body.decode()).items()}

    def route(self, table, path, read):  # read(): the fields sent; one left empty is not in there at all
        if path not in table:
            return self.send_error(404)
        given = self.headers.get("Authorization", "")
        if path not in OPEN and not logged_in(given):
            if given:
                time.sleep(1)  # a wrong password: slows down guessing
            body = f"<!doctype html><meta charset=utf-8><h2>请登录</h2><p>用户名和密码在诊所电脑的这个文件里：{html.escape(str(LOGIN))}</p>".encode()
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="EMR", charset="UTF-8"')  # the browser asks, and remembers
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            return self.wfile.write(body)
        try:
            with LOCK:
                out = table[path](read())
        except KeyError as e:
            return self.send_error(400, explain=f"缺少或找不到：{e}")  # explain goes in the page body, which can be Chinese
        except (ValueError, OverflowError, sqlite3.IntegrityError) as e:
            return self.send_error(400, explain=str(e))
        except Exception:  # a bug: details in emr.log, and still an answer; nothing half-saved (`with db:` undoes it)
            traceback.print_exc()
            return self.send_error(500, explain="程序出错，没有保存。请返回重试。")
        if table is POST:  # redirect after POST so refresh doesn't resubmit
            self.send_response(303)
            self.send_header("Location", out)
            return self.end_headers()
        body, ctype = (out.encode(), "text/html; charset=utf-8") if isinstance(out, str) else out
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if ctype.startswith("image/"):  # photos never change; don't re-download them on every refresh
            self.send_header("Cache-Control", "max-age=86400")
        elif path.startswith("/nurse"):  # patients' records: not kept on the nurse's phone
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def server(port=80):
    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def lan_ip():
    """This computer's address on the clinic network, "" if it has none."""
    if sys.platform == "darwin":  # en0 is Wi-Fi on a MacBook but Ethernet on a desktop Mac (whose Wi-Fi is en1)
        ips = (subprocess.run(["ipconfig", "getifaddr", i], capture_output=True, text=True).stdout.strip() for i in ("en0", "en1"))
        return next(filter(None, ips), "")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:  # Windows / Linux: the address on the way to the internet
        try:
            s.connect(("8.8.8.8", 80))  # a UDP "connect" sends nothing
            return s.getsockname()[0]
        except OSError:
            return ""


def announce(stop, every=5):
    """Keep "xiaoyiyuan.local" -> this computer's address announced on the local network (Bonjour), without renaming the
    computer, until `stop` is set. Announces again when the address changes (another Wi-Fi) or dns-sd dies.
    dns-sd comes with macOS; on Windows only with Apple's Bonjour installed, else phones use the address printed here."""
    announcer, ip = None, None
    try:
        while not stop.is_set():
            now = lan_ip()
            if now != ip:
                print(f"Phones can also use: http://{now}/nurse   http://{now}/camera" if now else
                      "No network address: phones cannot reach this computer until it is on the clinic network", flush=True)
            if now != ip or (announcer and announcer.poll() is not None):
                if announcer:
                    if announcer.poll() is not None:
                        print(f"dns-sd stopped (exit code {announcer.returncode})", flush=True)
                    announcer.terminate()
                    announcer.wait()
                announcer, ip = None, now
                if ip:
                    announcer = subprocess.Popen(["dns-sd", "-P", "EMR", "_http._tcp", "local", "80", "xiaoyiyuan.local", ip], stdout=subprocess.DEVNULL)
                    print(f"Announcing xiaoyiyuan.local -> {ip}", flush=True)
            stop.wait(every)
    except FileNotFoundError:
        print("No Bonjour (dns-sd), so no xiaoyiyuan.local", flush=True)
    finally:
        if announcer:
            announcer.terminate()


if __name__ == "__main__":
    print("Doctor: http://localhost/   Nurse: http://xiaoyiyuan.local/nurse   Doctor's phone: http://xiaoyiyuan.local/camera")
    print("Database:", Path(DB_PATH).resolve(), flush=True)
    make_login()
    print("Username and password:", LOGIN, flush=True)
    backup.start(Path(os.environ.get("EMR_BACKUPS") or Path(DB_PATH).resolve().parent / "backups"),
                 os.environ.get("EMR_CLOUD") and Path(os.environ["EMR_CLOUD"]))
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # `kill` stops cleanly, like Ctrl+C
    srv, stop = server(), threading.Event()
    announcing = threading.Thread(target=announce, args=(stop,))
    try:
        announcing.start()
        srv.serve_forever()
    finally:  # let the loop stop its dns-sd before we exit
        stop.set()
        announcing.join()
