"""Run every test, side by side:  python3 -m tests   (each in its own process: they all open their own database)"""
import subprocess, sys
from pathlib import Path

runs = {p.stem: subprocess.Popen([sys.executable, "-m", f"tests.{p.stem}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for p in sorted(Path(__file__).parent.glob("test_*.py"))}
failed = 0
for name, run in runs.items():
    out = run.communicate()[0]
    print(name, "ok" if run.returncode == 0 else "FAILED\n" + out)
    failed += run.returncode != 0
sys.exit(f"{failed} failed" if failed else 0)
