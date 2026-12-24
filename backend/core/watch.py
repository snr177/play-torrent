"""Watch sessions: play a torrent's video while it downloads (in the browser or VLC).

Phases: metadata -> buffering -> ready -> ended (VLC closed) | failed.
Watch Now torrents (record.watch) are temporary; their data is deleted when the session
is stopped, unless the user keeps them.
"""
from __future__ import annotations

import asyncio
import secrets
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

import libtorrent as lt

from ..config import BROWSER_PLAYABLE, HOST, PORT, STARTUP_BUFFER, WATCH_IDLE_TIMEOUT
from .engine import TorrentEngine, TorrentRecord
from .streaming import TorrentFile
from .osutils import INSTALL_HINTS, vlc_command
from .subtitles import is_subtitle
from .utils import file_layout, find_vlc, is_video, pretty_title


def video_files(torrent_info) -> list[tuple[int, str, int]]:
    """(index, path, size) of each video in the torrent, largest first."""
    files = file_layout(torrent_info)
    found = [
        (index, files.file_path(index), files.file_size(index))
        for index in range(files.num_files())
        if is_video(files.file_path(index))
    ]
    return sorted(found, key=lambda item: item[2], reverse=True)


def launch_vlc(target: str, title: str, vlc: Optional[str] = None) -> subprocess.Popen:
    vlc = vlc or find_vlc()
    if vlc is None:
        raise RuntimeError(f"VLC is not installed. Install it with: {INSTALL_HINTS['vlc']}")
    return subprocess.Popen(
        [*vlc_command(vlc), "--network-caching=5000", "--meta-title", title, target],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


@dataclass
class WatchSession:
    id: str
    key: str
    player: str  # "browser" | "vlc"
    only_this_file: bool
    file_index: Optional[int] = None
    phase: str = "metadata"
    buffered: float = 0.0
    error: str = ""
    file: Optional[TorrentFile] = None
    process: Optional[subprocess.Popen] = None
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    created: float = field(default_factory=time.monotonic)
    ended_at: Optional[float] = None
    last_seen: float = field(default_factory=time.monotonic)  # last heartbeat from an open watch page
    closed: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def active(self) -> bool:
        return self.phase in ("metadata", "buffering", "ready")

    @property
    def vlc_running(self) -> bool:
        return self.process is not None and self.process.poll() is None


class WatchManager:
    def __init__(self, engine: TorrentEngine, vlc_finder: Callable[[], Optional[str]] = find_vlc,
                 idle_timeout: float = WATCH_IDLE_TIMEOUT):
        self.engine = engine
        self.vlc_finder = vlc_finder
        self.idle_timeout = idle_timeout
        self.sessions: dict[str, WatchSession] = {}
        self.base_url = f"http://{HOST}:{PORT}"  # set to the real address at startup
        self._last_tick = time.monotonic()

    # ---- lookup -------------------------------------------------------------
    def get(self, session_id: str) -> Optional[WatchSession]:
        return self.sessions.get(session_id)

    def by_token(self, token: str) -> Optional[WatchSession]:
        for session in self.sessions.values():
            if secrets.compare_digest(session.token, token):
                return session
        return None

    def for_key(self, key: str) -> Optional[WatchSession]:
        for session in self.sessions.values():
            if session.key == key and session.phase != "failed":
                return session
        return None

    # ---- lifecycle ----------------------------------------------------------
    def start(self, record: TorrentRecord, player: str, file_index: Optional[int] = None,
              only_this_file: bool = False) -> WatchSession:
        if player not in ("browser", "vlc"):
            raise ValueError("player must be 'browser' or 'vlc'")
        if player == "vlc" and self.vlc_finder() is None:
            raise ValueError(f"VLC is not installed. Install it with: {INSTALL_HINTS['vlc']}")
        existing = self.for_key(record.key)
        if existing is not None and existing.active:
            if file_index is None or existing.file_index == file_index:
                if player == "vlc" and existing.phase == "ready" and not existing.vlc_running:
                    self.open_in_vlc(existing.id)
                return existing
            self._close(existing, restore=False)
            self.sessions.pop(existing.id, None)
        session = WatchSession(
            id=secrets.token_hex(8), key=record.key, player=player,
            only_this_file=only_this_file, file_index=file_index,
        )
        self.sessions[session.id] = session
        self._advance(session)
        return session

    def tick(self) -> list[tuple[str, WatchSession]]:
        """Advance every session. Returns (event, session) pairs: "ready", "ended", "failed", "expired"."""
        events = []
        now = time.monotonic()
        if now - self._last_tick > 30:
            # The computer was asleep: that time does not count as nobody watching.
            for session in self.sessions.values():
                session.last_seen = now
                if session.ended_at:
                    session.ended_at = now
        self._last_tick = now
        for session in list(self.sessions.values()):
            before = session.phase
            self._advance(session)
            if session.phase != before and session.phase in ("ready", "ended", "failed"):
                events.append((session.phase, session))
            record = self.engine.records.get(session.key)
            if session.phase == "ended" and (record is None or not record.watch):
                self.sessions.pop(session.id, None)  # a normal download needs no decision
                continue
            idle_since = session.file.last_read if session.file else session.created
            if session.phase == "ended" and session.ended_at:
                idle_since = max(idle_since, session.ended_at)
            else:
                # A browser stops reading while paused, or once the whole file is loaded.
                idle_since = max(idle_since, session.last_seen)
            idle = now - idle_since > self.idle_timeout and not session.vlc_running
            if idle and session.phase != "metadata":
                if record is not None and record.watch:
                    self.stop(session.id, keep=False)
                else:
                    self._close(session)
                    self.sessions.pop(session.id, None)
                events.append(("expired", session))
            elif session.phase == "failed" and now - session.created > 60:
                self.sessions.pop(session.id, None)
        return events

    def _advance(self, session: WatchSession):
        try:
            self._step(session)
        except Exception as exc:
            session.error = str(exc)
            session.phase = "failed"
            record = self.engine.records.get(session.key)
            self._close(session)
            if record is not None and record.watch:
                self._discard(record)

    def _step(self, session: WatchSession):
        record = self.engine.records.get(session.key)
        if not session.active:
            return
        if record is None or not self.engine.valid(record):
            if session.active:
                raise RuntimeError("The torrent was removed.")
            return
        handle = record.handle

        if session.phase == "metadata":
            if not handle.status().has_metadata:
                return
            torrent_info = handle.torrent_file()
            videos = video_files(torrent_info)
            if not videos:
                raise RuntimeError("This torrent contains no recognized video file.")
            if session.file_index is None:
                session.file_index = videos[0][0]
            elif session.file_index not in {index for index, _, _ in videos}:
                raise RuntimeError("That file is not a video.")
            # One call: skipping every file first, even briefly, makes libtorrent treat the
            # torrent as finished and disconnect its seeds.
            priorities = (
                [0] * torrent_info.num_files() if session.only_this_file
                else list(handle.get_file_priorities())
            )
            priorities[session.file_index] = 7
            for index in range(torrent_info.num_files()):
                if is_subtitle(file_layout(torrent_info).file_path(index)):
                    priorities[index] = 7  # tiny, and wanted from the start
            handle.prioritize_files(priorities)
            handle.set_flags(lt.torrent_flags.sequential_download)
            if not record.watch:
                # Don't let the queue pause a download someone is watching.
                handle.unset_flags(lt.torrent_flags.auto_managed)
                handle.resume()
            session.file = TorrentFile(
                handle, torrent_info, record.save_path, session.file_index,
                read_piece=lambda piece, r=record: self.engine.read_piece(r, piece),
            )
            session.file.prime(STARTUP_BUFFER)
            session.phase = "buffering"

        if session.phase == "buffering":
            session.buffered = session.file.buffered_fraction(STARTUP_BUFFER)
            if session.buffered < 1.0:
                return
            session.phase = "ready"
            session.file.last_read = time.monotonic()
            if session.player == "vlc":
                self._launch(session)

        if session.phase == "ready" and session.process is not None and not session.vlc_running:
            session.process = None
            if session.player == "vlc":
                session.phase = "ended"
                session.ended_at = time.monotonic()
                if not record.watch:
                    self._close(session)

    # ---- actions ------------------------------------------------------------
    def _launch(self, session: WatchSession):
        url = self.stream_url(session)
        session.process = launch_vlc(url, session.file.name, self.vlc_finder())

    def open_in_vlc(self, session_id: str):
        session = self.sessions.get(session_id)
        if session is None or session.phase not in ("ready", "ended"):
            raise ValueError("The video is not ready yet.")
        if session.vlc_running:
            return
        session.player = "vlc"
        session.phase = "ready"
        session.ended_at = None
        self._launch(session)

    def stop(self, session_id: str, keep: bool = False, library_dir: Optional[Path] = None):
        """End a session. For Watch Now torrents: delete the data, or keep downloading it."""
        session = self.sessions.get(session_id)
        if session is None:
            raise KeyError(session_id)
        record = self.engine.records.get(session.key)
        if keep and record is not None and record.watch:
            if library_dir is None:
                raise ValueError("library_dir is required to keep a watched torrent")
            library_dir.mkdir(parents=True, exist_ok=True)  # fail before anything is stopped
        self.sessions.pop(session_id)
        if record is not None and record.watch:
            self._close(session, restore=False)
            if keep:
                self.engine.keep_watched(record, library_dir)
            else:
                self._discard(record)
        else:
            self._close(session)
        return session

    def close_all(self):
        for session in list(self.sessions.values()):
            record = self.engine.records.get(session.key)
            if record is not None and record.watch:
                self._close(session, restore=False)
                self._discard(record)
            else:
                self._close(session)
        self.sessions.clear()

    def _close(self, session: WatchSession, restore: bool = True):
        session.closed.set()
        if session.process is not None:
            if session.process.poll() is None:
                session.process.terminate()
            session.process = None
        if session.phase in ("metadata", "buffering", "ready"):
            session.phase = "ended"
            session.ended_at = time.monotonic()
        record = self.engine.records.get(session.key)
        if restore and record is not None and not record.watch and self.engine.valid(record):
            handle = record.handle
            handle.unset_flags(lt.torrent_flags.sequential_download)
            if not handle.flags() & lt.torrent_flags.paused:  # respect a manual pause
                handle.set_flags(lt.torrent_flags.auto_managed)

    def _discard(self, record: TorrentRecord):
        sweep = self.engine.remove(record, delete_files=True)
        if sweep:
            # libtorrent deletes asynchronously; remove what is left shortly after.
            timer = threading.Timer(3.0, sweep)
            timer.daemon = True
            timer.start()

    # ---- serialisation -------------------------------------------------------
    def stream_url(self, session: WatchSession) -> str:
        """The full local address of a session's stream (for VLC and FFmpeg)."""
        return f"{self.base_url}/stream/{session.token}/{quote(session.file.name)}"

    def to_dict(self, session: WatchSession) -> dict:
        record = self.engine.records.get(session.key)
        name = session.file.name if session.file else (record.name if record else "")
        return {
            "id": session.id,
            "key": session.key,
            "player": session.player,
            "phase": session.phase,
            "buffered": round(session.buffered, 3),
            "error": session.error,
            "file_name": name,
            "title": pretty_title(name) if name else "",
            "file_index": session.file_index,
            "size": session.file.size if session.file else None,
            "temporary": bool(record and record.watch),
            "vlc_running": session.vlc_running,
            "stream_url": (
                f"/stream/{session.token}/{quote(session.file.name)}" if session.file else None
            ),
            "browser_playable": bool(session.file and Path(session.file.name).suffix.lower() in BROWSER_PLAYABLE),
        }
