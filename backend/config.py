"""Paths and settings. Data and cache folders follow each OS's conventions (see core/osutils.py)."""
from __future__ import annotations

from pathlib import Path

from .core import osutils

HOME = Path.home()
DEFAULT_LIBRARY = osutils.downloads_dir() / "TorrentLibrary"
SUPPORT_DIR, CACHE_DIR = osutils.data_dirs()

SETTINGS_FILE = SUPPORT_DIR / "state.json"
# Saved torrents (resume data) so downloads come back after a restart.
TORRENTS_DIR = SUPPORT_DIR / "torrents"
# "Watch Now" torrents download here and are deleted once you stop watching.
WATCH_CACHE = CACHE_DIR / "watch"
THUMBNAIL_CACHE = CACHE_DIR / "thumbnails"

# VLC opens once this much of the file's start (plus its last piece) is downloaded.
STARTUP_BUFFER = 8 * 1024 * 1024
# How often resume data is saved while the app runs (seconds).
AUTOSAVE_INTERVAL = 120

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v",
    ".mpg", ".mpeg", ".wmv", ".flv", ".ts", ".mts", ".m2ts",
}


SESSION_SETTINGS = {
    "listen_interfaces": "0.0.0.0:6881,[::]:6881",
    "enable_dht": True,
    "enable_lsd": True,
    "enable_upnp": True,
    "enable_natpmp": True,
    "user_agent": "PlayTorrent/3.1",
}

# Web server. Bound to this computer only; the UI opens at http://127.0.0.1:PORT
HOST = "127.0.0.1"
PORT = 8765
# Watch Now saves into the library (instead of a temporary cache) unless the user turns it off.
KEEP_WATCHED_DEFAULT = True
# Stop uploading (seeding) a download as soon as it is complete.
STOP_SHARING_DEFAULT = False
# A Watch Now torrent nobody is watching (no stream reads, VLC closed) is deleted after this.
WATCH_IDLE_TIMEOUT = 15 * 60
BROWSER_PLAYABLE = {".mp4", ".m4v", ".webm", ".mov"}
