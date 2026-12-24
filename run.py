#!/usr/bin/env python3
"""Start Play Torrent: starts the server and opens the browser (rebuilds the UI if its sources changed).

    python run.py                # normal use (macOS/Linux: venv/bin/python, Windows: venv\\Scripts\\python)
    python run.py --no-browser
    python run.py --dev          # API only; run `npm run dev` in frontend/ for hot reload
    python run.py --build        # rebuild frontend/dist after editing the frontend
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"


DIST = FRONTEND / "dist"
# Kept outside dist/: Vite empties dist/ on every build.
HASH_FILE = FRONTEND / "dist.source-hash"
# Everything the built interface depends on.
UI_SOURCES = ["index.html", "package.json", "package-lock.json", "vite.config.ts",
              "tsconfig.json", "tsconfig.app.json", "tsconfig.node.json", "src", "public"]


def source_hash() -> str:
    """Fingerprint of the frontend sources, the same on every OS.

    Line endings are normalised, and files are ordered by their path as text: Windows sorts
    Path objects ignoring case (api.ts before App.tsx), which gave Windows a different hash.
    Hidden files (.DS_Store and the like) aren't sources.
    """
    digest = hashlib.sha256()
    files = []
    for name in UI_SOURCES:
        path = FRONTEND / name
        if path.is_dir():
            found = (p for p in path.rglob("*") if p.is_file() and not p.name.startswith("."))
            files += sorted(found, key=lambda p: p.relative_to(FRONTEND).as_posix())
        elif path.exists():
            files.append(path)
    for path in files:
        digest.update(path.relative_to(FRONTEND).as_posix().encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def ui_up_to_date() -> bool:
    return (DIST / "index.html").exists() and HASH_FILE.exists() and HASH_FILE.read_text().strip() == source_hash()


def find_npm() -> str | None:
    npm = shutil.which("npm")
    if npm:
        return npm
    if sys.platform.startswith("win"):
        # A fresh Node install isn't on PATH until a new terminal is opened.
        roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
        for root in filter(None, roots):
            candidate = Path(root) / "nodejs" / "npm.cmd"
            if candidate.exists():
                return str(candidate)
    return None


NODE_HELP = {
    "win": "winget install OpenJS.NodeJS.LTS   (then close and reopen PowerShell)",
    "darwin": "brew install node",
    "linux": "see https://nodejs.org/en/download (distro packages are often too old)",
}


def build_frontend(force: bool = False):
    """Build the interface only when its sources changed. The repository ships a prebuilt
    copy in frontend/dist, so Node.js is needed only by people who edit the frontend."""
    if ui_up_to_date() and not force:
        return
    npm = find_npm()
    if npm is None:
        if (DIST / "index.html").exists() and not force:
            print("Note: the interface sources changed, but Node.js isn't installed; using the included build.")
            return
        platform = next((k for k in NODE_HELP if sys.platform.startswith(k)), "linux")
        sys.exit(f"Node.js 20+ is needed to build the interface. Install it with: {NODE_HELP[platform]}")
    try:
        if not (FRONTEND / "node_modules").exists():
            print("Installing interface packages (first time only)…")
            subprocess.run([npm, "install"], cwd=FRONTEND, check=True)
        print("Building the interface…")
        subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        if (DIST / "index.html").exists() and not force:
            print(f"Note: rebuilding the interface failed ({exc}); using the included build.")
            return
        raise SystemExit(f"Building the interface failed: {exc}")
    HASH_FILE.write_text(source_hash() + "\n")


def port_free(host: str, port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex((host, port)) != 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--dev", action="store_true", help="skip the frontend build")
    parser.add_argument("--build", action="store_true", help="rebuild the interface and exit")
    parser.add_argument("--check-ui", action="store_true",
                        help="exit with an error if frontend/dist is out of date (used by CI)")
    args = parser.parse_args()

    if args.check_ui:
        if ui_up_to_date():
            print("frontend/dist matches the sources.")
            return
        sys.exit("frontend/dist is out of date: run `python run.py --build` and commit frontend/dist.")
    if args.build:
        build_frontend(force=True)
        print("Interface built.")
        return

    from backend.core import osutils
    osutils.move_old_data()  # before the app opens its folders (only here, never in tests)
    from backend import config
    import uvicorn
    from backend.main import create_app

    if not args.dev:
        build_frontend()
    port = args.port or config.PORT
    if not port_free(config.HOST, port):
        sys.exit(f"Port {port} is busy. Is the app already running? Otherwise use --port.")
    url = f"http://{config.HOST}:{port}"
    app = create_app(base_url=url)
    if not args.no_browser and not args.dev:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"Play Torrent is running at {url}  (Ctrl+C to quit)")
    uvicorn.run(app, host=config.HOST, port=port, log_level="warning",
                timeout_graceful_shutdown=3)  # don't let an open video stream block Ctrl+C


if __name__ == "__main__":
    main()
