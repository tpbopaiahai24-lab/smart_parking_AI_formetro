"""Windows only. Start the app a second time in its own console, press Ctrl+C there, and check that nothing keeps running."""
import ctypes
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

APP, LOG = sys.argv[1], sys.argv[2]


def busy(port):
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def inside():
    started = time.time()
    with open(LOG, "w", encoding="utf-8") as log:
        def say(text):
            print(text, file=log, flush=True)
        app = subprocess.Popen([sys.executable, "start_local.py", "--no-browser"], cwd=APP, stdout=log, stderr=log)
        for _ in range(90):
            try:
                urllib.request.urlopen("http://localhost:5173", timeout=2).close()
                break
            except OSError:
                time.sleep(1)
        else:
            say("RESULT did not start")
            return 1
        say(f"SECOND START took {time.time() - started:.0f} s")
        time.sleep(3)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        ctypes.windll.kernel32.GenerateConsoleCtrlEvent(0, 0)       # Ctrl+C for every program in this console
        try:
            code = app.wait(40)
        except subprocess.TimeoutExpired:
            say("RESULT still running after Ctrl+C")
            return 1
        time.sleep(2)
        left = [p for p in (8000, 5173) if busy(p)]
        say(f"RESULT exit code {code}, ports still in use: {left}")
        return 1 if left else 0


if "--inside" in sys.argv:
    os._exit(inside())
result = subprocess.run([sys.executable, __file__, APP, LOG, "--inside"], creationflags=subprocess.CREATE_NEW_CONSOLE)
print(open(LOG, encoding="utf-8", errors="replace").read())
sys.exit(result.returncode)
