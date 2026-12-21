"""小诊所 EMR server (see README.md):   python3 -m emr     (real data in ~/小诊所数据; dummy data: EMR_DB=test.db python3 -m emr)
Doctor: http://localhost/    Nurse: http://xiaoyiyuan.local/nurse    Doctor's phone: http://xiaoyiyuan.local/camera
"""
import email, email.policy, os, signal, sqlite3, subprocess
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from . import backup, search
from .db import DB_PATH
from .pages import combo, drug, nurse, patient, photo, portal, settings

GET = {"/": portal.portal, "/station": portal.station, "/p": patient.patient_page, "/drug": drug.drug_page,
       "/settings": settings.settings_page, "/nurse": nurse.nurse_page, "/nurse/history": nurse.history_page, "/match": search.match,
       "/combo": combo.combo_page, "/camera": photo.camera_page, "/photos": photo.photos, "/img": photo.image}
POST = {"/patient": patient.add_patient, "/visit": patient.save_visit,
        "/disease": patient.edit_diseases, "/send_iv": patient.send_iv, "/pay": patient.pay, "/iv": nurse.iv_done, "/iv/undo": nurse.iv_undo,
        "/drug": drug.save_drug, "/drug/delete": drug.delete_drug,
        "/combo": combo.save_combo, "/combo/delete": combo.delete_combo, "/settings": settings.save_settings, "/settings/clinic": settings.save_clinic, "/photo": photo.upload}
MAX_UPLOAD = 100_000_000  # bytes; a few phone photos at once


class Handler(BaseHTTPRequestHandler):
    # GET handlers return a page (str) or (bytes, content type); POST handlers return where to go next.
    def do_GET(self):
        url = urlparse(self.path)
        self.route(GET, url.path, {k: v[0] for k, v in parse_qs(url.query).items()})

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if size > MAX_UPLOAD:
            return self.send_error(413)
        body, ctype = self.rfile.read(size), self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):  # file upload -> {field name: [(bytes, content type), ...]}
            msg = email.message_from_bytes(f"Content-Type: {ctype}\r\n\r\n".encode() + body, policy=email.policy.HTTP)
            form = {}
            for part in msg.iter_parts():
                form.setdefault(part.get_param("name", header="content-disposition"), []).append(
                    (part.get_payload(decode=True), part.get_content_type()))
        else:
            form = {k: v[0] for k, v in parse_qs(body.decode()).items()}
        self.route(POST, self.path, form)

    def route(self, table, path, form):
        if path not in table:
            return self.send_error(404)
        try:
            out = table[path](form)
        except (KeyError, ValueError, sqlite3.IntegrityError) as e:
            return self.send_error(400, explain=str(e))  # explain goes in the page body, which can be Chinese
        if table is POST:  # redirect after POST so refresh doesn't resubmit
            self.send_response(303)
            self.send_header("Location", out)
            return self.end_headers()
        body, ctype = (out.encode(), "text/html; charset=utf-8") if isinstance(out, str) else out
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if ctype.startswith("image/"):  # photos never change; don't re-download them on every refresh
            self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    # Announce "xiaoyiyuan.local" -> this Mac's Wi-Fi IP on the local network (Bonjour), without renaming the Mac.
    # ponytail: IP read once at start; restart after switching networks.
    # en0 is Wi-Fi on a MacBook but Ethernet on a desktop Mac (whose Wi-Fi is en1): take the first that has an address
    ips = (subprocess.run(["ipconfig", "getifaddr", i], capture_output=True, text=True).stdout.strip() for i in ("en0", "en1"))
    ip = next(filter(None, ips), "")
    if not ip:
        print("No network address: phones cannot reach xiaoyiyuan.local until this Mac is on the clinic network", flush=True)
    announcer = subprocess.Popen(["dns-sd", "-P", "EMR", "_http._tcp", "local", "80", "xiaoyiyuan.local", ip], stdout=subprocess.DEVNULL)
    print("Doctor: http://localhost/   Nurse: http://xiaoyiyuan.local/nurse   Doctor's phone: http://xiaoyiyuan.local/camera")
    print("Database:", Path(DB_PATH).resolve(), flush=True)
    backup.start(Path(os.environ.get("EMR_BACKUPS") or Path(DB_PATH).resolve().parent / "backups"))
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # `kill` stops cleanly, like Ctrl+C
    try:
        HTTPServer(("0.0.0.0", 80), Handler).serve_forever()  # ponytail: single-threaded, fine for one clinic
    finally:
        announcer.terminate()
