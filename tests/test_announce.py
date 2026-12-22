"""Check that xiaoyiyuan.local is announced again when the address changes or dns-sd dies, and that stopping stops dns-sd:
python3 -m tests.test_announce   (`dns-sd` is faked, nothing is really announced)"""
import os, subprocess, sys, threading, time

os.environ["EMR_DB"] = ":memory:"
from emr import __main__ as app

ip, started, real = "10.0.0.1", [], subprocess.Popen
def fake(cmd, **kw):
    proc = real([sys.executable, "-c", "import time; time.sleep(60)"], **kw)
    started.append((cmd[-1], proc))
    return proc
def wait_for(ok):
    end = time.time() + 5
    while not ok():
        assert time.time() < end, started
        time.sleep(0.02)

app.lan_ip, app.subprocess.Popen = lambda: ip, fake
stop = threading.Event()
loop = threading.Thread(target=app.announce, args=(stop, 0.02), daemon=True)
loop.start()
try:
    wait_for(lambda: len(started) == 1)
    time.sleep(0.2)
    assert len(started) == 1  # nothing changed: left alone
    started[0][1].kill()  # dns-sd dies
    wait_for(lambda: len(started) == 2)
    ip = "10.0.0.2"  # another network
    wait_for(lambda: len(started) == 3)
    assert [a for a, _ in started] == ["10.0.0.1", "10.0.0.1", "10.0.0.2"] and started[1][1].poll() is not None
    ip = ""  # Wi-Fi off
    wait_for(lambda: started[2][1].poll() is not None)
    ip = "10.0.0.2"  # and back
    wait_for(lambda: len(started) == 4)
    stop.set()
    loop.join(5)
    assert not loop.is_alive()
    started[3][1].wait(5)
finally:
    for _, proc in started: proc.kill()
print("ok")
