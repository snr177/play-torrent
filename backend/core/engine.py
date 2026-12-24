"""Torrent engine: owns the libtorrent session, the torrent records and their persistence.

No Qt widgets here; the UI calls these methods and calls poll() on a timer.
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import libtorrent as lt

from ..config import SESSION_SETTINGS, TORRENTS_DIR
from .utils import file_layout, unique_folder

_STATE_NAMES = {
    "checking_files": "Checking files",
    "checking_resume_data": "Checking files",
    "downloading_metadata": "Fetching info",
    "downloading": "Downloading",
    "finished": "Finished",
    "seeding": "Seeding",
    "allocating": "Allocating",
}


@dataclass
class TorrentRecord:
    key: str
    handle: object
    save_path: Path
    magnet: Optional[str] = None
    watch: bool = False  # Watch Now: temporary, never saved, deleted after playback
    name: str = ""
    added_at: float = field(default_factory=time.time)
    seen_incomplete: bool = False
    # Started from Watch Now (and kept by the "keep what I watch" setting): not listed under
    # Downloads, since the user asked to watch it, not to download it.
    from_watch: bool = False


@dataclass
class Snapshot:
    key: str
    name: str
    progress: float
    done: int
    total: int
    down: int
    up: int
    eta: Optional[float]
    peers: int
    seeds: int
    leechers: int
    state: str
    paused: bool
    has_metadata: bool
    error: str = ""


@dataclass
class EngineEvent:
    kind: str  # "metadata" | "finished" | "error"
    key: str
    message: str = ""


class TorrentEngine:
    def __init__(self, settings: Optional[dict] = None, torrents_dir: Path = TORRENTS_DIR):
        settings = dict(settings or SESSION_SETTINGS)
        settings.setdefault(
            "alert_mask",
            lt.alert_category.error | lt.alert_category.status | lt.alert_category.storage,
        )
        self.session = lt.session(settings)
        self.records: dict[str, TorrentRecord] = {}
        self.torrents_dir = torrents_dir
        self._pending_saves: set[str] = set()
        # Piece reads in flight: (torrent key, piece) -> futures waiting for the data.
        self._reads: dict[tuple[str, int], list[asyncio.Future]] = {}
        # Events found by pump(), returned by poll(). Alerts themselves are never kept:
        # libtorrent frees them on the next pop_alerts(), so each is handled right away.
        self._events: list[EngineEvent] = []
        self._alert_lock = threading.Lock()
        self._reader: Optional[asyncio.Task] = None

    # ---- alert delivery -------------------------------------------------------
    # No set_alert_notify: libtorrent would call into Python from its own thread, and
    # that deadlocks when the session shuts down (or blocks) while holding the GIL.
    # Instead, while piece reads are waiting, alerts are checked every few milliseconds.
    async def _pump_while_reading(self):
        while True:
            self.pump()
            # Drop waiters that gave up (timed out or disconnected).
            for read in [r for r, waiters in self._reads.items() if all(f.done() for f in waiters)]:
                del self._reads[read]
            if not self._reads:
                return
            await asyncio.sleep(0.004)

    def pump(self):
        """Pop and handle all pending alerts (each must be used before the next pop)."""
        with self._alert_lock:
            for alert in self.session.pop_alerts():
                self._handle(alert)

    def _handle(self, alert):
        if isinstance(alert, lt.read_piece_alert):
            self._finish_read(alert)
            return
        handle = getattr(alert, "handle", None)
        key = self._key_for(handle) if handle is not None else None
        if key is None:
            return
        if isinstance(alert, lt.save_resume_data_alert):
            self._write_resume(key, alert.params)
            self._pending_saves.discard(key)
        elif isinstance(alert, lt.save_resume_data_failed_alert):
            self._pending_saves.discard(key)
        elif isinstance(alert, lt.metadata_received_alert):
            self._events.append(EngineEvent("metadata", key))
            if not self.records[key].watch:
                self.request_save(self.records[key])
        elif isinstance(alert, lt.torrent_finished_alert):
            self._events.append(EngineEvent("finished", key))
            if not self.records[key].watch:
                self.request_save(self.records[key])
        elif isinstance(alert, (lt.torrent_error_alert, lt.file_error_alert)):
            self._events.append(EngineEvent("error", key, alert.message()))

    def _finish_read(self, alert):
        key = self._key_for(alert.handle)
        waiters = self._reads.pop((key, alert.piece), []) if key else []
        error = alert.error.message() if alert.error.value() else ""
        data = b"" if error else bytes(alert.buffer)
        for future in waiters:
            if error:
                _settle(future, None, RuntimeError(f"Could not read piece: {error}"))
            else:
                _settle(future, data, None)

    def read_piece(self, record: TorrentRecord, piece: int) -> asyncio.Future:
        """Read a downloaded piece through libtorrent (correct even before it reaches disk)."""
        future = asyncio.get_running_loop().create_future()
        waiters = self._reads.setdefault((record.key, piece), [])
        waiters.append(future)
        if len(waiters) == 1:
            record.handle.read_piece(piece)
        if self._reader is None or self._reader.done():
            self._reader = asyncio.get_running_loop().create_task(self._pump_while_reading())
        return future

    # ---- adding -------------------------------------------------------------
    @staticmethod
    def parse_magnet(magnet: str):
        """Return (params, key) for a magnet link; raise ValueError if it is not one."""
        magnet = (magnet or "").strip()
        if not magnet.lower().startswith("magnet:?"):
            raise ValueError("Paste a magnet link that starts with magnet:?")
        magnet = "magnet:?" + magnet[8:]
        try:
            params = lt.parse_magnet_uri(magnet)
        except Exception as exc:
            raise ValueError(f"This magnet link could not be read: {exc}") from exc
        return params, str(params.info_hashes.get_best()).lower()

    def _check_new(self, key: str):
        existing = self.records.get(key)
        if existing is not None and existing.from_watch:
            raise AlreadyWatched(existing)
        if existing is not None:
            where = " It is being watched right now." if existing.watch else ""
            raise ValueError("This torrent is already in the list." + where)

    def add_magnet(self, magnet: str, library_dir: Path, watch_dir: Optional[Path] = None) -> TorrentRecord:
        """Add a magnet as a download, or as a Watch Now torrent when watch_dir is given."""
        params, key = self.parse_magnet(magnet)
        self._check_new(key)
        if watch_dir is not None:
            # Never reuse a folder: the previous one may still be waiting to be deleted.
            folder = watch_dir / f"{key}-{secrets.token_hex(4)}"
            folder.mkdir(parents=True, exist_ok=True)
            # New torrents start paused for the queue manager to start. A watched torrent
            # must never be queued or paused by it, so take it out of the queue and start it.
            params.flags &= ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
        else:
            folder = unique_folder(library_dir, params.name or key[:12], key)
        params.save_path = str(folder)
        params.storage_mode = lt.storage_mode_t.storage_mode_sparse
        handle = self.session.add_torrent(params)
        record = TorrentRecord(key, handle, folder, magnet=magnet.strip(),
                               watch=watch_dir is not None, name=params.name or "")
        self.records[key] = record
        self._write_meta(record)
        return record

    def add_torrent_file(self, path: Path, library_dir: Path) -> TorrentRecord:
        return self.add_torrent_bytes(Path(path).read_bytes(), library_dir)

    def add_torrent_bytes(self, data: bytes, library_dir: Path) -> TorrentRecord:
        """Add a torrent from the contents of a .torrent file."""
        try:
            info = lt.torrent_info(data)
        except Exception as exc:
            raise ValueError(f"This is not a valid .torrent file: {exc}") from exc
        key = str(info.info_hashes().get_best()).lower()
        self._check_new(key)
        folder = unique_folder(library_dir, info.name(), key)
        params = lt.add_torrent_params()
        params.ti = info
        params.save_path = str(folder)
        params.storage_mode = lt.storage_mode_t.storage_mode_sparse
        handle = self.session.add_torrent(params)
        record = TorrentRecord(key, handle, folder, name=info.name())
        self.records[key] = record
        self.torrents_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write(self.torrents_dir / f"{key}.torrent", data)
        self._write_meta(record)
        return record

    # ---- control ------------------------------------------------------------
    @staticmethod
    def valid(record: TorrentRecord) -> bool:
        return record.handle is not None and record.handle.is_valid()

    def pause(self, record: TorrentRecord):
        if self.valid(record):
            # Auto-managed torrents can be restarted by the queue; take manual control.
            record.handle.unset_flags(lt.torrent_flags.auto_managed)
            record.handle.pause()

    def resume(self, record: TorrentRecord):
        if self.valid(record):
            if not record.watch:
                record.handle.set_flags(lt.torrent_flags.auto_managed)
            record.handle.clear_error()
            record.handle.resume()

    def remove(self, record: TorrentRecord, delete_files: bool = False):
        own_files = self._own_files(record) if delete_files and not record.watch else []
        if self.valid(record):
            if delete_files:
                self.session.remove_torrent(record.handle, lt.session.delete_files)
            else:
                self.session.remove_torrent(record.handle)
        record.handle = None
        self.records.pop(record.key, None)
        self._pending_saves.discard(record.key)
        # Reads in flight will never be answered; fail them so a re-added torrent can read again.
        for read in [r for r in self._reads if r[0] == record.key]:
            for future in self._reads.pop(read):
                _settle(future, None, RuntimeError("The torrent was removed."))
        for suffix in (".json", ".resume", ".torrent"):
            (self.torrents_dir / f"{record.key}{suffix}").unlink(missing_ok=True)
        if delete_files:
            folder = record.save_path
            if record.watch:
                # A Watch Now folder is the app's own temporary folder: remove all of it.
                def sweep():
                    shutil.rmtree(folder, ignore_errors=True)
            else:
                # libtorrent deletes asynchronously; remove what is left of the torrent's own
                # files, then the folders that are now empty. Anything else (a converted copy,
                # subtitles the user added) stays.
                def sweep():
                    for path in own_files:
                        try:
                            path.unlink(missing_ok=True)
                        except OSError:
                            pass
                    _remove_empty_dirs(folder)
            return sweep
        return None

    def _own_files(self, record: TorrentRecord) -> list[Path]:
        """The files libtorrent writes for this torrent, inside its folder."""
        root = record.save_path
        found = [root / f".{record.key}.parts"]  # libtorrent's part file (skipped files' edges)
        if not self.valid(record):
            return found
        info = record.handle.torrent_file()
        if info is None:
            return found
        files = file_layout(info)
        for index in range(files.num_files()):
            path = root / files.file_path(index)
            if _inside(root, path):
                found.append(path)
        return found

    def keep_watched(self, record: TorrentRecord, library_dir: Path):
        """Turn a Watch Now torrent into a normal download in the library."""
        status = record.handle.status()
        folder = unique_folder(library_dir, status.name or record.key[:12], record.key)
        record.handle.move_storage(str(folder))
        record.save_path = folder
        record.watch = False
        record.from_watch = False  # the user chose to keep downloading it
        record.name = status.name or record.name
        record.handle.unset_flags(lt.torrent_flags.sequential_download)
        torrent_file = record.handle.torrent_file()
        if torrent_file is not None:
            record.handle.prioritize_files([4] * torrent_file.num_files())
        record.handle.set_flags(lt.torrent_flags.auto_managed)
        self._write_meta(record)
        self.request_save(record)

    # ---- status -------------------------------------------------------------
    def snapshot(self, record: TorrentRecord) -> Optional[Snapshot]:
        if not self.valid(record):
            return None
        s = record.handle.status()
        if s.name:
            record.name = s.name
        paused = bool(s.flags & lt.torrent_flags.paused)
        error = s.errc.message() if s.errc.value() else ""
        total = int(s.total_wanted)
        done = int(s.total_wanted_done)
        if s.has_metadata and done < total:
            record.seen_incomplete = True
        # A stopped torrent has no connections; libtorrent's rate is a slowly fading average.
        down = 0 if paused else int(s.download_rate)
        eta = (total - done) / down if down > 0 and total > done else (0 if total and done >= total else None)
        state_name = str(s.state).split(".")[-1]
        if error:
            state = f"Error: {error}"
        elif paused:
            state = "Done" if s.is_seeding or (total and done >= total) else "Paused"
        else:
            state = _STATE_NAMES.get(state_name, state_name.replace("_", " ").capitalize())
        return Snapshot(
            key=record.key,
            name=record.name or record.key[:12],
            progress=float(s.progress),
            done=done,
            total=total,
            down=down,
            up=0 if paused else int(s.upload_rate),
            eta=eta,
            peers=int(s.num_peers),
            seeds=int(s.num_complete) if s.num_complete >= 0 else int(s.num_seeds),
            leechers=int(s.num_incomplete) if s.num_incomplete >= 0 else int(s.num_peers - s.num_seeds),
            state=state,
            paused=paused,
            has_metadata=bool(s.has_metadata),
            error=error,
        )

    def poll(self) -> list[EngineEvent]:
        """Handle pending alerts; return the events the UI cares about since the last call."""
        self.pump()
        events, self._events = self._events, []
        return events

    def _key_for(self, handle) -> Optional[str]:
        for key, record in self.records.items():
            if record.handle is not None and record.handle == handle:
                return key
        return None

    # ---- persistence --------------------------------------------------------
    def _write_meta(self, record: TorrentRecord):
        if record.watch:
            return
        self.torrents_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "key": record.key,
            "save_path": str(record.save_path),
            "magnet": record.magnet,
            "name": record.name,
            "added_at": record.added_at,
            "from_watch": record.from_watch,
        }
        _atomic_write(self.torrents_dir / f"{record.key}.json", json.dumps(meta, indent=2).encode())

    def _write_resume(self, key: str, params):
        record = self.records.get(key)
        if record is None or record.watch:
            return
        _atomic_write(self.torrents_dir / f"{key}.resume", lt.write_resume_data_buf(params))
        self._write_meta(record)

    def request_save(self, record: Optional[TorrentRecord] = None):
        """Ask libtorrent for resume data (written when the alert arrives in poll())."""
        targets = [record] if record else list(self.records.values())
        for rec in targets:
            if rec.watch or not self.valid(rec):
                continue
            rec.handle.save_resume_data(lt.torrent_handle.save_info_dict)
            self._pending_saves.add(rec.key)

    def save_all(self, timeout: float = 5.0):
        self.request_save()
        deadline = time.monotonic() + timeout
        while self._pending_saves and time.monotonic() < deadline:
            self.session.wait_for_alert(200)
            self.poll()

    def restore(self) -> list[str]:
        """Re-add every saved torrent. Returns messages about any that failed."""
        problems = []
        if not self.torrents_dir.exists():
            return problems
        for meta_path in sorted(self.torrents_dir.glob("*.json")):
            try:
                meta = json.loads(meta_path.read_text())
                key = meta["key"]
                if key in self.records:
                    continue
                resume = self.torrents_dir / f"{key}.resume"
                torrent = self.torrents_dir / f"{key}.torrent"
                if resume.exists():
                    params = lt.read_resume_data(resume.read_bytes())
                elif torrent.exists():
                    params = lt.add_torrent_params()
                    params.ti = lt.torrent_info(str(torrent))
                elif meta.get("magnet"):
                    params = lt.parse_magnet_uri(meta["magnet"])
                else:
                    raise ValueError("nothing saved to restore from")
                params.save_path = meta["save_path"]
                params.storage_mode = lt.storage_mode_t.storage_mode_sparse
                handle = self.session.add_torrent(params)
                self.records[key] = TorrentRecord(
                    key, handle, Path(meta["save_path"]), magnet=meta.get("magnet"),
                    name=meta.get("name", ""), added_at=meta.get("added_at", time.time()),
                    from_watch=meta.get("from_watch", False),
                )
            except Exception as exc:
                problems.append(f"{meta_path.stem[:12]}: {exc}")
        return problems

    def shutdown(self):
        self.save_all()
        self.session.pause()


class AlreadyWatched(ValueError):
    """Downloading a torrent that Watch Now already saves: just list it under Downloads."""

    def __init__(self, record: TorrentRecord):
        super().__init__("This torrent is already being saved.")
        self.record = record

    def show(self, engine: "TorrentEngine") -> TorrentRecord:
        self.record.from_watch = False
        engine._write_meta(self.record)
        return self.record


def _settle(future: asyncio.Future, result, error):
    if not future.done():
        if error is not None:
            future.set_exception(error)
        else:
            future.set_result(result)


def _inside(root: Path, path: Path) -> bool:
    try:
        root, path = root.resolve(), path.resolve()
        return os.path.commonpath((str(root), str(path))) == str(root) and path != root
    except (OSError, ValueError):
        return False


def _remove_empty_dirs(folder: Path):
    """Remove `folder` and the folders under it, deepest first, wherever they are empty."""
    if not folder.is_dir():
        return
    for current, _, _ in sorted(os.walk(folder), key=lambda item: item[0].count(os.sep), reverse=True):
        try:
            os.rmdir(current)
        except OSError:
            pass  # not empty


def _atomic_write(path: Path, data: bytes):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
