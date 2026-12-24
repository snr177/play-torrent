"""AppService: the one object that owns the engine, watch sessions, library and converter.

A background task calls tick() every second: it handles libtorrent alerts, advances watch
sessions, and pushes the full state to every connected browser over WebSocket.
"""
from __future__ import annotations

import asyncio
import collections
import dataclasses
import json
import os
import secrets
import shutil
import time
from pathlib import Path
from typing import Optional

import libtorrent as lt
from fastapi import WebSocket

from . import APP_VERSION, config
from .core import library, osutils, subtitles
from .core.convert import Converter
from .core.compat import CompatStreams
from .core.engine import TorrentEngine, TorrentRecord
from .core.media import parse_media
from .core.utils import find_vlc, pretty_title
from .core.watch import WatchManager, video_files


class AppService:
    def __init__(self, engine: Optional[TorrentEngine] = None, vlc_finder=find_vlc):
        settings = self._load_settings()
        self.library_dir = settings["library_dir"]
        self.keep_watched = settings["keep_watched"]
        self.stop_sharing = settings["stop_sharing"]
        # True while the library folder can't be reached (e.g. an unplugged drive).
        self.library_missing = not self._library_reachable()
        shutil.rmtree(config.WATCH_CACHE, ignore_errors=True)  # leftovers from a crash
        self.engine = engine or TorrentEngine(torrents_dir=config.TORRENTS_DIR)
        self.vlc_finder = vlc_finder
        self.watch = WatchManager(self.engine, vlc_finder)
        self.converter = Converter()
        self.compat = CompatStreams()
        self.probes: dict[str, dict] = {}  # what's inside each played video, by stream/library id
        self.thumbnails = library.Thumbnails()
        self.media_token = secrets.token_urlsafe(24)
        self.clients: set[WebSocket] = set()
        self.notices: collections.deque = collections.deque(maxlen=30)
        self._notice_id = 0
        self.library_version = 0
        self._library_cache: Optional[list[library.VideoEntry]] = None
        self._incomplete: set[str] = set()
        self._convert_state = None
        # Finished torrents that couldn't stop sharing yet (a player was open, or it was still a
        # Watch Now stream). Checked every tick until they can be stopped.
        self._stop_later: set[str] = set()
        self._ticks = 0
        self._task: Optional[asyncio.Task] = None
        for problem in self.engine.restore():
            self.notify("error", f"Could not restore a torrent: {problem}")

    # ---- settings -----------------------------------------------------------
    @staticmethod
    def _load_settings() -> dict:
        data = {}
        try:
            if config.SETTINGS_FILE.exists():
                data = json.loads(config.SETTINGS_FILE.read_text())
        except (OSError, ValueError):
            pass
        folder = Path(data["library_dir"]).expanduser() if data.get("library_dir") else config.DEFAULT_LIBRARY
        return {
            "library_dir": folder,
            "keep_watched": bool(data.get("keep_watched", config.KEEP_WATCHED_DEFAULT)),
            "stop_sharing": bool(data.get("stop_sharing", config.STOP_SHARING_DEFAULT)),
        }

    def _library_reachable(self) -> bool:
        try:
            self.library_dir.mkdir(parents=True, exist_ok=True)
            return True
        except OSError:
            return False

    def _save_settings(self):
        config.SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        config.SETTINGS_FILE.write_text(json.dumps(
            {"library_dir": str(self.library_dir), "keep_watched": self.keep_watched, "stop_sharing": self.stop_sharing}, indent=2,
        ))

    def set_library_dir(self, folder: Path):
        folder = folder.expanduser()
        if not folder.is_absolute():
            raise ValueError("Choose a full folder path.")
        folder.mkdir(parents=True, exist_ok=True)
        self.library_dir = folder
        self.library_missing = False
        self._save_settings()
        self.invalidate_library()

    def set_keep_watched(self, value: bool):
        self.keep_watched = bool(value)
        self._save_settings()

    def set_stop_sharing(self, value: bool):
        self.stop_sharing = bool(value)
        self._save_settings()
        if self.stop_sharing:
            # Also stop what is already complete and sharing right now.
            for record in list(self.engine.records.values()):
                if not self.stop_if_done(record) and (record.watch or self.watch.for_key(record.key)):
                    self._stop_later.add(record.key)  # being watched: stops when the player closes
        else:
            self._stop_later.clear()

    def stop_if_done(self, record: TorrentRecord) -> bool:
        """Stop uploading a finished download (never a video being watched)."""
        if record.watch or self.watch.for_key(record.key) or not self.engine.valid(record):
            return False
        status = record.handle.status()
        if not status.is_seeding or status.flags & lt.torrent_flags.paused:
            return False
        self.engine.pause(record)
        self.engine.request_save(record)
        return True

    def _stop_waiting(self):
        """Stop sharing the finished torrents that had to wait (once their player closes)."""
        for key in list(self._stop_later):
            record = self.engine.records.get(key)
            if record is None or not self.stop_sharing:
                self._stop_later.discard(key)
            elif record.watch or self.watch.for_key(key):
                continue  # still a Watch Now stream, or still being watched
            else:
                self._stop_later.discard(key)
                if self.stop_if_done(record):
                    self.notify("info", f"Stopped sharing {record.name or 'a finished download'}.")

    async def choose_library_dir(self) -> Optional[Path]:
        """Show the native folder picker (Finder, Explorer, zenity/kdialog)."""
        chosen = await asyncio.to_thread(osutils.choose_folder, self.library_dir)
        if chosen:
            self.set_library_dir(Path(chosen))
            return self.library_dir
        return None

    # ---- notices ------------------------------------------------------------
    def notify(self, kind: str, text: str):
        self._notice_id += 1
        self.notices.append({"id": self._notice_id, "kind": kind, "text": text, "at": time.time()})

    # ---- library ------------------------------------------------------------
    def invalidate_library(self):
        self._library_cache = None
        self.library_version += 1

    async def library_entries(self, refresh: bool = False) -> list[library.VideoEntry]:
        if refresh or self._library_cache is None:
            self._library_cache = await asyncio.to_thread(library.scan, self.library_dir)
            if refresh:
                self.library_version += 1
        incomplete = self.incomplete_files()
        return [e for e in self._library_cache if os.path.normcase(e.path) not in incomplete]

    def incomplete_files(self) -> set[str]:
        """Videos still downloading. They play from Downloads, which waits for missing pieces."""
        found = set()
        for record in self.engine.records.values():
            if record.watch or not self.engine.valid(record):
                continue
            status = record.handle.status()
            if status.is_seeding or str(status.state).split(".")[-1].startswith("checking"):
                continue
            info = record.handle.torrent_file()
            if info is None:
                continue
            progress = record.handle.file_progress()
            found.update(os.path.normcase(record.save_path / path)
                         for index, path, size in video_files(info) if progress[index] < size)
        return found

    def library_dict(self, entry: library.VideoEntry) -> dict:
        thumb = self.thumbnails.get(entry)
        media = parse_media(entry.path, self.library_dir)
        return {
            "id": entry.id,
            "name": entry.path.name,
            "title": media.label,
            "media": media.to_dict(),
            "folder": entry.path.parent.name,
            # The folder directly inside the library holding this video ("" if it sits at the top).
            "top_folder": _top_folder(entry.path, self.library_dir),
            "size": entry.size,
            "modified": entry.modified,
            "thumbnail": f"/media/thumb/{entry.id}?t={self.media_token}" if thumb else None,
            "url": f"/media/library/{entry.id}?t={self.media_token}",
            "browser_playable": entry.path.suffix.lower() in config.BROWSER_PLAYABLE,
        }

    def library_path(self, video_id: str) -> Path:
        return library.decode_id(self.library_dir, video_id)

    # ---- deleting -----------------------------------------------------------
    def library_targets(self, video_ids: list[str], whole_folder: bool) -> list[Path]:
        """What deleting these library videos removes: each video (with its own subtitles),
        or, with whole_folder, the top folder holding it inside the library."""
        root = self.library_dir.resolve()
        found: list[Path] = []
        for video_id in video_ids:
            path = self.library_path(video_id)  # refuses anything outside the library
            parts = path.relative_to(root).parts
            if whole_folder and len(parts) > 1:
                found.append(root / parts[0])
            else:
                found.append(path)
                stem = path.stem.lower()
                found += [p for p in path.parent.iterdir()
                          if p.is_file() and subtitles.is_subtitle(p.name) and p.name.lower().startswith(stem + ".")]
        unique = []
        for path in sorted(set(found), key=lambda p: len(p.parts)):
            if not any(within(path, kept) for kept in unique):
                unique.append(path)
        return unique

    def release(self, targets: list[Path]) -> bool:
        """Stop torrents from using files about to be deleted. A torrent whose folder goes is
        removed from Downloads; one that loses some videos stops downloading them (and is
        removed when it has no video left). True if a torrent was removed."""
        removed = False
        for record in list(self.engine.records.values()):
            if record.watch:
                continue
            if any(within(record.save_path, target) for target in targets):
                self._remove_record(record)
                removed = True
                continue
            if not self.engine.valid(record) or record.handle.torrent_file() is None:
                continue
            info = record.handle.torrent_file()
            videos = video_files(info)
            hit = [index for index, path, _ in videos
                   if any(within(record.save_path / path, target) for target in targets)]
            if not hit:
                continue
            if len(hit) == len(videos):
                self._remove_record(record)
                removed = True
            else:
                for index in hit:
                    record.handle.file_priority(index, 0)
                self.engine.request_save(record)
        return removed

    def _remove_record(self, record: TorrentRecord):
        session = self.watch.for_key(record.key)
        if session is not None:
            self.watch.stop(session.id)
        self.engine.remove(record, delete_files=False)

    def torrent_targets(self, record: TorrentRecord) -> list[Path]:
        """What moving a download to the Trash takes: its own folder, or (for an old download
        saved straight into a shared folder) just its files."""
        folder = record.save_path.resolve()
        library_dir = self.library_dir.resolve()
        shared = folder == osutils.HOME.resolve() or within(library_dir, folder) or len(folder.parts) < 3
        if not shared:
            return [folder]
        return [p for p in self.engine._own_files(record) if os.path.lexists(p)]

    async def discard(self, targets: list[Path], trash: bool):
        """Move to the Trash or delete for good, then rescan the library."""
        try:
            await asyncio.to_thread(osutils.move_to_trash if trash else osutils.delete_permanently, targets)
        finally:
            self.invalidate_library()

    # ---- torrents -----------------------------------------------------------
    def record(self, key: str) -> TorrentRecord:
        record = self.engine.records.get(key)
        if record is None:
            raise KeyError(key)
        return record

    def torrent_videos(self, record: TorrentRecord) -> list[dict]:
        handle = record.handle
        if not self.engine.valid(record) or handle.torrent_file() is None:
            return []
        progress = handle.file_progress()
        return [
            # Forward slashes on every OS, so the UI can split out the file name.
            {"index": index, "path": path.replace("\\", "/"), "size": size,
             "progress": (progress[index] / size) if size else 1.0}
            for index, path, size in video_files(handle.torrent_file())
        ]

    # ---- state --------------------------------------------------------------
    def state(self) -> dict:
        torrents = []
        down = up = 0
        for record in list(self.engine.records.values()):
            snap = self.engine.snapshot(record)
            if snap is None:
                continue
            down += snap.down
            up += snap.up
            session = self.watch.for_key(record.key)
            item = dataclasses.asdict(snap)
            item.update({
                "temporary": record.watch,
                "from_watch": record.watch or record.from_watch,
                "title": pretty_title(snap.name),
                "save_path": str(record.save_path),
                "added_at": record.added_at,
                "session": session.id if session and session.phase != "failed" else None,
            })
            torrents.append(item)
        torrents.sort(key=lambda t: t["added_at"], reverse=True)
        job = self.converter.job
        return {
            "torrents": torrents,
            "sessions": [self.watch.to_dict(s) for s in self.watch.sessions.values()],
            "convert": job.to_dict() if job else None,
            "notices": list(self.notices),
            "library_version": self.library_version,
            "system": {
                "version": APP_VERSION,
                "library_dir": str(self.library_dir),
                "library_missing": self.library_missing,
                "keep_watched": self.keep_watched,
                "stop_sharing": self.stop_sharing,
                "vlc": self.vlc_finder() is not None,
                "ffmpeg": shutil.which("ffmpeg") is not None,
                "platform": osutils.NAME,
                "file_manager": osutils.FILE_MANAGER,
                "folder_picker": osutils.folder_picker_available(),
                "trash": osutils.trash_available(),
                "trash_name": osutils.TRASH_NAME,
                "install": osutils.INSTALL_HINTS,
                "down": down,
                "up": up,
            },
        }

    # ---- background loop ----------------------------------------------------
    def tick(self):
        for event in self.engine.poll():
            record = self.engine.records.get(event.key)
            if record is None:
                continue
            if event.kind == "finished" and self.stop_sharing and record.watch:
                self._stop_later.add(record.key)  # stops if it is kept in the library
            elif event.kind == "finished":
                stopped = self.stop_sharing and self.stop_if_done(record)
                if self.stop_sharing and not stopped:
                    self._stop_later.add(record.key)  # e.g. still open in the player
                if record.seen_incomplete:
                    self.notify("success", f"Finished downloading {record.name}" + (". Stopped sharing it." if stopped else ""))
                    self.invalidate_library()
            elif event.kind == "error":
                self.notify("error", f"{record.name or record.key[:12]}: {event.message}")
        for kind, session in self.watch.tick():
            if kind == "failed":
                self.notify("error", f"Could not play: {session.error}")
            elif kind == "expired":
                self.notify("info", "Stopped an unwatched stream and freed its space.")
        self._stop_waiting()
        job = self.converter.job
        state = (job.id, job.state) if job else None
        if state != self._convert_state:
            self._convert_state = state
            if job and job.state == "done":
                self.notify("success", f"Converted: {job.output.name}")
                self.invalidate_library()
            elif job and job.state == "failed":
                self.notify("error", job.error)
        self._ticks += 1
        if self._ticks % 5 == 0:
            incomplete = self.incomplete_files()
            if self._incomplete - incomplete:  # a video finished: show it in the library
                self.invalidate_library()
            self._incomplete = incomplete
        if self._ticks % config.AUTOSAVE_INTERVAL == 0:
            self.engine.request_save()

    async def run(self):
        while True:
            try:
                self.tick()
                if self.library_missing and self._ticks % 5 == 0 and await asyncio.to_thread(self._library_reachable):
                    self.library_missing = False
                    self.invalidate_library()
                await self.broadcast()
            except Exception as exc:  # keep the loop alive; report the problem
                self.notify("error", f"Internal error: {exc}")
            await asyncio.sleep(1)

    async def broadcast(self):
        if not self.clients:
            return
        payload = json.dumps(self.state())
        for client in list(self.clients):
            try:
                await client.send_text(payload)
            except Exception:
                self.clients.discard(client)

    def start(self):
        self._task = asyncio.get_running_loop().create_task(self.run())

    async def stop(self):
        if self._task:
            self._task.cancel()
        self.watch.close_all()
        self.compat.stop_all()
        self.converter.cancel()
        self.thumbnails.shutdown()
        await asyncio.to_thread(self.engine.shutdown)
        shutil.rmtree(config.WATCH_CACHE, ignore_errors=True)


def within(path: Path, folder: Path) -> bool:
    """True if path is folder or inside it."""
    try:
        path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
        return os.path.commonpath((path, folder)) == folder
    except ValueError:  # another drive (Windows)
        return False


def _top_folder(path: Path, library_dir: Path) -> str:
    try:
        parts = path.relative_to(library_dir).parts
    except ValueError:
        return ""
    return parts[0] if len(parts) > 1 else ""
