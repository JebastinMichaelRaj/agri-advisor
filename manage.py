#!/usr/bin/env python3
"""One-command task runner (standard library only).

The first run creates a virtual environment in .venv and installs
requirements.txt; later runs reuse it.

    python manage.py run        # start the web app (add --production if wanted)
    python manage.py test       # run the automated tests
    python manage.py sample     # regenerate the files in samples/
    python manage.py explain    # ask Claude to explain a recommendation
    python manage.py setup      # only create the environment
"""
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = VENV / ".requirements.sha256"

COMMANDS = {
    "run": ["run.py"],
    "test": ["-m", "pytest"],
    "sample": ["scripts/build_sample_output.py"],
    "explain": ["scripts/claude_explain.py"],
}


def ensure_environment() -> None:
    """Create .venv and (re)install packages when requirements.txt changes."""
    digest = hashlib.sha256((ROOT / "requirements.txt").read_bytes()).hexdigest()
    if PYTHON.exists() and STAMP.exists() and STAMP.read_text() == digest:
        return
    if not PYTHON.exists():
        print("Creating virtual environment in .venv ...")
        venv.create(VENV, with_pip=True)
    print("Installing dependencies ...")
    subprocess.check_call(
        [str(PYTHON), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")]
    )
    STAMP.write_text(digest)


def main() -> int:
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required.")
        return 1
    command, extra = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if command != "setup" and command not in COMMANDS:
        print(__doc__)
        return 1
    ensure_environment()
    if command == "setup":
        print("Environment ready.")
        return 0
    try:
        return subprocess.call([str(PYTHON), *COMMANDS[command], *extra], cwd=ROOT)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
