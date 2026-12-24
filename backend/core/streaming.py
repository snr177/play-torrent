"""Serving video files over HTTP with Range support, including files still downloading.

`TorrentFile` knows which pieces back each byte and steers libtorrent's piece deadlines to
wherever the player is reading. `range_response` turns any file (complete, or a TorrentFile)
into a FastAPI response that browsers and VLC can seek in.
"""
from __future__ import annotations

import asyncio
import mimetypes
import os
import time
from pathlib import Path
from threading import Lock
from collections import OrderedDict
from typing import AsyncIterator, Awaitable, Callable, Optional

import libtorrent as lt
from fastapi import Request
from fastapi.responses import Response, StreamingResponse

from .utils import file_layout

CHUNK = 256 * 1024
# How far ahead of the player's read position libtorrent is asked to hurry.
READAHEAD_BYTES = 24 * 1024 * 1024
# How long a read waits for missing pieces (slow peers, or the download is paused).
WAIT_TIMEOUT = 600


class RangeError(ValueError):
    pass


def parse_range(value: Optional[str], size: int) -> tuple[int, int, bool]:
    """Return (start, end, partial) for a single HTTP byte range."""
    if not value:
        if size == 0:
            return 0, -1, False
        return 0, size - 1, False
    if not value.startswith("bytes=") or "," in value:
        raise RangeError("Only one byte range is supported.")
    start_text, _, end_text = value[6:].partition("-")
    try:
        if not start_text:
            suffix = int(end_text)
            if suffix <= 0:
                raise RangeError("Invalid byte range.")
            start, end = max(0, size - suffix), size - 1
        else:
            start = int(start_text)
            end = min(int(end_text), size - 1) if end_text else size - 1
    except ValueError as exc:
        raise RangeError("Invalid byte range.") from exc
    if size == 0 or start < 0 or start >= size or end < start:
        raise RangeError("Invalid byte range.")
    return start, end, True


class TorrentFile:
    """One file inside a torrent, readable while it downloads."""

    def __init__(self, handle, torrent_info, save_path: Path, file_index: int,
                 read_piece: Optional[Callable[[int], Awaitable[bytes]]] = None):
        self.handle = handle
        self._read_piece = read_piece
        self._cache: "OrderedDict[int, bytes]" = OrderedDict()
        files = file_layout(torrent_info)
        save_path = save_path.resolve()
        relative = Path(files.file_path(file_index))
        self.path = (save_path / relative).resolve()
        if os.path.commonpath((str(save_path), str(self.path))) != str(save_path):
            raise ValueError("Torrent file path is outside the download folder.")
        self.name = relative.name
        self.size = files.file_size(file_index)
        self._offset = files.file_offset(file_index)
        self._piece_length = torrent_info.piece_length()
        self._lock = Lock()
        self._head = -1
        self.last_read = time.monotonic()

    def _piece(self, position: int) -> int:
        return (self._offset + position) // self._piece_length

    def pieces(self, start: int, end: int) -> range:
        return range(self._piece(start), self._piece(max(start, end)) + 1)

    def prime(self, head_bytes: int):
        """Fetch the start of the file and its last piece (MP4 moov / MKV cues) first."""
        self.retarget(0, head_bytes)
        try:
            self.handle.set_piece_deadline(self._piece(self.size - 1), 0)
        except Exception:
            pass

    def buffered_fraction(self, head_bytes: int) -> float:
        wanted = set(self.pieces(0, min(self.size, head_bytes) - 1))
        wanted.add(self._piece(self.size - 1))
        have = sum(1 for index in wanted if self.handle.have_piece(index))
        return have / len(wanted) if wanted else 1.0

    def retarget(self, position: int, length: int = READAHEAD_BYTES):
        """Point libtorrent's time-critical window at `position`."""
        head = self._piece(position)
        with self._lock:
            if head == self._head:
                return
            jumped = self._head < 0 or not (self._head <= head <= self._head + 2)
            self._head = head
        try:
            if jumped:
                self.handle.clear_piece_deadlines()
            end = min(self.size - 1, position + length)
            for order, index in enumerate(self.pieces(position, end)):
                if not self.handle.have_piece(index):
                    self.handle.set_piece_deadline(index, 200 + order * 150)
        except Exception:
            pass

    async def read(self, position: int, length: int) -> bytes:
        """Up to `length` bytes at `position`, read through libtorrent (stops at a piece end).

        Reading the file on disk right after a piece completes can return zeros: libtorrent
        may still be writing it (seen on Windows). libtorrent's own read is always correct.
        """
        if self._read_piece is None:
            return await asyncio.to_thread(_read, self.path, position, length)
        absolute = self._offset + position
        piece, inside = divmod(absolute, self._piece_length)
        data = self._cache.get(piece)
        if data is None:
            data = await asyncio.wait_for(self._read_piece(piece), timeout=60)
            self._cache[piece] = data
            while len(self._cache) > 4:  # a few pieces is plenty for sequential playback
                self._cache.popitem(last=False)
        else:
            self._cache.move_to_end(piece)
        return data[inside:inside + length]

    def available(self, start: int, end: int) -> bool:
        return all(self.handle.have_piece(index) for index in self.pieces(start, end))

    async def wait_for(self, start: int, end: int, closed: asyncio.Event) -> bool:
        deadline = time.monotonic() + WAIT_TIMEOUT
        while not closed.is_set() and time.monotonic() < deadline:
            try:
                if not self.handle.is_valid():
                    return False
                if self.available(start, end):
                    return True
                # A paused download just stalls the player until it is resumed; an error ends it.
                if self.handle.flags() & lt.torrent_flags.paused and self.handle.status().errc.value():
                    return False
            except Exception:
                return False
            await asyncio.sleep(0.2)
        return False


def _read(path: Path, position: int, length: int) -> bytes:
    with path.open("rb") as media:
        media.seek(position)
        return media.read(length)


def content_type(name: str) -> str:
    kind = mimetypes.guess_type(name)[0]
    if name.lower().endswith(".mkv"):
        kind = "video/x-matroska"
    return kind or "application/octet-stream"


def range_response(
    request: Request,
    path: Path,
    size: int,
    name: str,
    source: Optional[TorrentFile] = None,
    closed: Optional[asyncio.Event] = None,
) -> Response:
    """A 200/206 response for `path`; waits for torrent pieces when `source` is given."""
    closed = closed or asyncio.Event()
    try:
        start, end, partial = parse_range(request.headers.get("range"), size)
    except RangeError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(max(0, end - start + 1)),
        "Cache-Control": "no-store",
    }
    if partial:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    status = 206 if partial else 200
    if request.method == "HEAD" or end < start:
        return Response(status_code=status, headers=headers, media_type=content_type(name))

    async def body() -> AsyncIterator[bytes]:
        position = start
        while position <= end and not closed.is_set():
            chunk_end = min(end, position + CHUNK - 1)
            if source is not None:
                source.last_read = time.monotonic()
                source.retarget(position)
                if not await source.wait_for(position, chunk_end, closed):
                    return
                try:
                    data = await source.read(position, chunk_end - position + 1)
                except (asyncio.TimeoutError, RuntimeError):
                    return
            else:
                data = await asyncio.to_thread(_read, path, position, chunk_end - position + 1)
            if not data:
                return
            yield data
            position += len(data)

    return StreamingResponse(body(), status_code=status, headers=headers, media_type=content_type(name))
