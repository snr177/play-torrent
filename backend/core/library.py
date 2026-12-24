"""Video library: scanning the library folder, stable ids, and FFmpeg thumbnails."""
from __future__ import annotations

import base64
import hashlib
import os
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .. import config
from .utils import find_video_files, is_video


@dataclass(frozen=True)
class VideoEntry:
    id: str
    path: Path
    size: int
    modified: float


def encode_id(relative: Path) -> str:
    # Forward slashes on every OS, so ids look the same on Windows.
    return base64.urlsafe_b64encode(relative.as_posix().encode()).decode().rstrip("=")


def decode_id(library_dir: Path, video_id: str) -> Path:
    """Map an id back to a video, refusing anything outside the library folder and anything
    the library doesn't list (so a media URL can never read other files, e.g. documents)."""
    try:
        padded = video_id + "=" * (-len(video_id) % 4)
        relative = base64.urlsafe_b64decode(padded.encode()).decode()
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Unknown video.") from exc
    root = library_dir.resolve()
    path = (root / relative).resolve()
    try:
        inside = os.path.commonpath((str(root), str(path))) == str(root)
    except ValueError:  # another drive (Windows)
        inside = False
    if not inside or not is_video(path) or path.name.startswith(".") or not path.is_file():
        raise ValueError("Unknown video.")
    return path


def scan(library_dir: Path) -> list[VideoEntry]:
    entries = []
    for path in find_video_files(library_dir):
        try:
            stat = path.stat()
        except OSError:
            continue
        entries.append(VideoEntry(encode_id(Path(path.relative_to(library_dir).as_posix())), path, stat.st_size, stat.st_mtime))
    return entries


class Thumbnails:
    """FFmpeg frame grabs, made in the background and cached on disk."""

    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="thumb")
        self._pending: set[str] = set()
        self._lock = threading.Lock()

    @staticmethod
    def path_for(entry: VideoEntry) -> Path:
        digest = hashlib.sha1(f"{entry.path}|{entry.modified}".encode()).hexdigest()
        return config.THUMBNAIL_CACHE / f"{digest}.jpg"

    def get(self, entry: VideoEntry) -> Optional[Path]:
        """The thumbnail if it exists; otherwise start making it and return None."""
        target = self.path_for(entry)
        if target.exists():
            return target
        with self._lock:
            if str(target) in self._pending or shutil.which("ffmpeg") is None:
                return None
            self._pending.add(str(target))
        self._pool.submit(self._make, entry.path, target)
        return None

    def _make(self, video: Path, target: Path):
        try:
            make_thumbnail(video, target)
        finally:
            with self._lock:
                self._pending.discard(str(target))

    def shutdown(self):
        self._pool.shutdown(wait=False, cancel_futures=True)


def make_thumbnail(video: Path, target: Path) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part.jpg")
    for seek in ("30", "3", "0"):  # short clips have no frame at 30 s
        try:
            subprocess.run(
                [ffmpeg, "-v", "error", "-y", "-ss", seek, "-i", str(video),
                 "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(tmp)],
                timeout=30, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if tmp.exists() and tmp.stat().st_size > 0:
                tmp.replace(target)
                return True
        except (subprocess.SubprocessError, OSError):
            continue
    tmp.unlink(missing_ok=True)
    return False
