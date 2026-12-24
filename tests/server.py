"""Runs the real FastAPI app with uvicorn in a thread, with all paths in a temp folder."""
from __future__ import annotations

import json
import socket
import stat
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from backend import config
from backend.core.engine import TorrentEngine
from backend.main import create_app
from backend.service import AppService
from tests.helpers import QUIET

# Stands in for VLC: reads the first 200,000 bytes of the stream URL (its last argument),
# writes how many bytes it got, and exits, like a viewer closing VLC.
FAKE_VLC = """
import sys, urllib.request
request = urllib.request.Request(sys.argv[-1], headers={{"Range": "bytes=0-199999"}})
data = urllib.request.urlopen(request, timeout=60).read()
open({out!r}, "w").write(str(len(data)))
"""


def write_fake_vlc(root: Path, output: Path) -> Path:
    """A runnable fake VLC: a .cmd launcher on Windows, a shell launcher elsewhere."""
    script = root / "fake_vlc.py"
    script.write_text(FAKE_VLC.format(out=str(output)))
    if sys.platform.startswith("win"):
        launcher = root / "vlc.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\r\n')
    else:
        launcher = root / "vlc.sh"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
    return launcher

CLIENT_HEADERS = {"X-MTL-Client": "1"}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TestServer:
    def __init__(self, root: Path, vlc: bool = True, keep_watched: bool = False):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        (root / "state.json").write_text(json.dumps({"keep_watched": keep_watched}))
        config.WATCH_CACHE = root / "cache"
        config.DEFAULT_LIBRARY = root / "library"
        config.SETTINGS_FILE = root / "state.json"
        config.THUMBNAIL_CACHE = root / "thumbs"
        config.TORRENTS_DIR = root / "saved"
        self.vlc_output = root / "vlc_read.txt"
        fake = write_fake_vlc(root, self.vlc_output)
        finder = (lambda: str(fake)) if vlc else (lambda: None)
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        app = create_app(
            lambda: AppService(TorrentEngine(QUIET, torrents_dir=root / "saved"), vlc_finder=finder),
            base_url=self.url,
        )
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.client = httpx.Client(base_url=self.url, headers=CLIENT_HEADERS, timeout=30)

    def __enter__(self):
        self.thread.start()
        deadline = time.time() + 10
        while not self.server.started and time.time() < deadline:
            time.sleep(0.05)
        return self

    def __exit__(self, *exc):
        self.client.close()
        self.server.should_exit = True
        self.thread.join(15)

    @property
    def service(self) -> AppService:
        return self.server.config.loaded_app  # not used; kept for clarity

    def wait(self, condition, timeout=60, interval=0.2):
        deadline = time.time() + timeout
        while time.time() < deadline:
            value = condition()
            if value:
                return value
            time.sleep(interval)
        return None
