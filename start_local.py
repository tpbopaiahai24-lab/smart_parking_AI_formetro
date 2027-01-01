"""Set up and run SmartPark AI on this computer:  python start_local.py

First run installs everything and creates a local SQLite database. Needs Python 3.11+ and Node.js 20.19+.
Options: --demo adds sample facilities, --no-models skips the 34 MB vehicle-finder download.
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
PYTHON = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(*command, cwd, env=None, required=True):
    result = subprocess.run([str(c) for c in command], cwd=cwd, env=env)
    if result.returncode and required:
        raise SystemExit(f"\nStopped: this step failed: {' '.join(map(str, command))}")
    return result.returncode == 0


def newer(source, stamp):
    return not stamp.is_file() or source.stat().st_mtime > stamp.stat().st_mtime


def main():
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11 or newer is needed.")
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Node.js is needed. Install it from https://nodejs.org and run this again.")
    if not PYTHON.is_file():
        print("Creating the Python environment...")
        venv.create(BACKEND / ".venv", with_pip=True)
    stamp = BACKEND / ".venv" / "installed.stamp"
    if newer(BACKEND / "requirements.txt", stamp):
        print("Installing backend packages...")
        run(PYTHON, "-m", "pip", "install", "-q", "-r", "requirements.txt", cwd=BACKEND)
        stamp.touch()
    settings = BACKEND / ".env"
    if not settings.is_file():
        shutil.copy(BACKEND / ".env.example", settings)
    env = dict(os.environ)
    configured = any(line.strip().startswith("DATABASE_URL=") and line.split("=", 1)[1].strip()
                     for line in settings.read_text(encoding="utf-8").splitlines())
    if not configured:
        env.setdefault("DATABASE_URL", "sqlite:///smartpark.db")
    run(PYTHON, "-m", "alembic", "upgrade", "head", cwd=BACKEND, env=env)
    if "--no-models" not in sys.argv and not run(PYTHON, "tools/get_models.py", cwd=BACKEND, required=False):
        print("The vehicle finder was not downloaded. Everything else works; run backend/tools/get_models.py later.")
    stamp = FRONTEND / "node_modules" / "installed.stamp"
    if newer(FRONTEND / "package-lock.json", stamp):
        print("Installing frontend packages...")
        run(npm, "install", "--no-fund", "--no-audit", cwd=FRONTEND)
        stamp.touch()
    services = [subprocess.Popen([str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"], cwd=BACKEND, env=env)]
    try:
        for _ in range(60):
            if services[0].poll() is not None:
                raise SystemExit("The backend stopped. Is another program already using port 8000?")
            try:
                urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=2)
                break
            except (urllib.error.URLError, OSError):
                time.sleep(.5)
        if "--demo" in sys.argv:
            run(PYTHON, "tools/seed_demo.py", cwd=BACKEND, required=False)
        services.append(subprocess.Popen([npm, "run", "dev", "--", "--port", "5173", "--strictPort"], cwd=FRONTEND))
        print("\nSmartPark AI: http://localhost:5173    API: http://localhost:8000/docs    Stop: Ctrl+C\n")
        while all(s.poll() is None for s in services):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for service in services:
            service.terminate()


if __name__ == "__main__":
    main()
