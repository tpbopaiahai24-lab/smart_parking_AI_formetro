"""Set up and run SmartPark AI on this computer (Windows, macOS or Linux):  python start_local.py

On Windows you can also double-click start_windows.bat.
First run installs everything and creates a local SQLite database. Needs Python 3.11+ and Node.js 20.19+ or 22.12+.
Options: --demo adds sample facilities, --no-models skips the 34 MB vehicle-finder download, --no-browser opens no window.
"""
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
import time
import urllib.error
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
WINDOWS = os.name == "nt"
PYTHON = BACKEND / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
WEB = "http://localhost:5173"


def run(*command, cwd, env=None, required=True):
    result = subprocess.run([str(c) for c in command], cwd=cwd, env=env)
    if result.returncode and required:
        raise SystemExit(f"\nStopped: this step failed: {' '.join(map(str, command))}")
    return result.returncode == 0


def newer(source, stamp):
    return not stamp.is_file() or source.stat().st_mtime > stamp.stat().st_mtime


def check_node():
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise SystemExit("Node.js is needed. Install the LTS version from https://nodejs.org, open a new window and run this again.")
    found = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    version = tuple(int(n) for n in re.findall(r"\d+", found)[:2])
    if version < (20, 19) or (22, 0) <= version < (22, 12) or version[0] == 21:
        raise SystemExit(f"Node.js {found} is too old. Install the LTS version from https://nodejs.org and run this again.")
    return node, npm


def check_port(port):
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                busy = probe.connect_ex((address, port)) == 0
        except OSError:
            continue                                # this computer has no IPv6
        if busy:
            raise SystemExit(f"Port {port} is already in use. Close the other SmartPark window or program using it, then run this again.")


def wait_for(url, service, name):
    for _ in range(120):
        if service.poll() is not None:
            raise SystemExit(f"The {name} stopped. The reason is shown above.")
        try:
            urllib.request.urlopen(url, timeout=2).close()
            return
        except (urllib.error.URLError, OSError):
            time.sleep(.5)
    raise SystemExit(f"The {name} did not start within a minute.")


def stop(service):
    if service.poll() is not None:
        return
    if WINDOWS:                                     # also ends the programs that it started
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(service.pid)], capture_output=True)
    else:
        service.terminate()
    try:
        service.wait(timeout=10)
    except subprocess.TimeoutExpired:
        service.kill()


def main():
    if sys.version_info < (3, 11):
        raise SystemExit(f"Python 3.11 or newer is needed. This is {sys.version.split()[0]}. Get it from https://www.python.org/downloads/")
    if sysconfig.get_platform() == "win-arm64":
        raise SystemExit("This is the ARM version of Python, which cannot read videos yet.\n"
                         "Uninstall it, then install \"Windows installer (64-bit)\" from https://www.python.org/downloads/windows/\n"
                         "Windows 11 runs that version on ARM laptops too.")
    node, npm = check_node()
    print(f"Python {platform.python_version()} ({sysconfig.get_platform()}) on {platform.platform()}", flush=True)
    for port in (8000, 5173):
        check_port(port)
    if not PYTHON.is_file() or subprocess.run([str(PYTHON), "-c", ""], capture_output=True).returncode:
        print("Creating the Python environment...", flush=True)
        venv.create(BACKEND / ".venv", with_pip=True, clear=True)
    stamp = BACKEND / ".venv" / "installed.stamp"
    if newer(BACKEND / "requirements.txt", stamp):
        print("Installing backend packages. The first time takes a few minutes...", flush=True)
        run(PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt", cwd=BACKEND)
        stamp.touch()
    settings = BACKEND / ".env"
    if not settings.is_file():
        shutil.copyfile(BACKEND / ".env.example", settings)
    env = dict(os.environ, PYTHONUTF8="1")
    lines = settings.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if not any(line.strip().startswith("DATABASE_URL=") and line.split("=", 1)[1].strip() for line in lines):
        env.setdefault("DATABASE_URL", "sqlite:///smartpark.db")
    run(PYTHON, "-m", "alembic", "upgrade", "head", cwd=BACKEND, env=env)
    if "--no-models" not in sys.argv and not run(PYTHON, "tools/get_models.py", cwd=BACKEND, env=env, required=False):
        print("The vehicle finder was not downloaded. Everything else works; run backend/tools/get_models.py later.")
    stamp = FRONTEND / "node_modules" / "installed.stamp"
    if newer(FRONTEND / "package-lock.json", stamp):
        print("Installing frontend packages...", flush=True)
        run(npm, "install", "--no-fund", "--no-audit", cwd=FRONTEND)
        stamp.touch()
    services = []
    try:
        services.append(subprocess.Popen([str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"], cwd=BACKEND, env=env))
        wait_for("http://127.0.0.1:8000/api/health", services[0], "backend")
        if "--demo" in sys.argv:
            run(PYTHON, "tools/seed_demo.py", cwd=BACKEND, env=env, required=False)
        # Start Vite through Node directly. On Windows, npm would leave it running after this window closes.
        services.append(subprocess.Popen([node, str(FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"), "--port", "5173", "--strictPort"], cwd=FRONTEND))
        wait_for(WEB, services[1], "website")
        print(f"\nSmartPark AI is running: {WEB}\nAPI: http://127.0.0.1:8000/docs\nKeep this window open. Press Ctrl+C to stop.\n", flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(WEB)
        while all(s.poll() is None for s in services):
            time.sleep(1)
        raise SystemExit("A part of SmartPark stopped. The reason is shown above.")
    except KeyboardInterrupt:
        print("Stopping...")
    finally:
        for service in reversed(services):
            stop(service)


if __name__ == "__main__":
    main()
