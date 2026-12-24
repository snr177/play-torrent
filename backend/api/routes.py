"""REST + WebSocket API. All handlers run on the event loop, so engine state is never
touched from two threads at once."""
from __future__ import annotations

import asyncio
import math
import secrets
import threading
import time
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import config
from ..core import compat, osutils, subtitles as subs
from ..core.engine import AlreadyWatched
from ..core.streaming import range_response
from ..core.utils import file_layout
from ..core.watch import launch_vlc
from ..security import origin_is_local
from ..service import AppService, within

api = APIRouter(prefix="/api")
media = APIRouter()

Player = Literal["browser", "vlc"]


def service(request: Request) -> AppService:
    return request.app.state.service


def bad_request(exc: Exception):
    if isinstance(exc, OSError):
        raise HTTPException(status_code=400, detail=f"The folder can't be used: {exc.strerror or exc} ({exc.filename})")
    raise HTTPException(status_code=400, detail=str(exc))


def find_record(svc: AppService, key: str):
    try:
        return svc.record(key)
    except KeyError:
        raise HTTPException(status_code=404, detail="Torrent not found.")


# ---- state ------------------------------------------------------------------
@api.get("/state")
async def get_state(request: Request):
    return service(request).state()


@api.websocket("/ws")
async def websocket(ws: WebSocket):
    if not origin_is_local(ws.headers.get("origin")):
        await ws.close(code=1008)
        return
    svc: AppService = ws.app.state.service
    await ws.accept()
    svc.clients.add(ws)
    try:
        await ws.send_json(svc.state())
        while True:
            await ws.receive_text()  # keepalive; the client sends nothing meaningful
    except WebSocketDisconnect:
        pass
    finally:
        svc.clients.discard(ws)


# ---- torrents ---------------------------------------------------------------
class MagnetBody(BaseModel):
    magnet: str = Field(min_length=8, max_length=20000)


@api.post("/torrents/magnet")
async def add_magnet(body: MagnetBody, request: Request):
    svc = service(request)
    try:
        record = svc.engine.add_magnet(body.magnet, svc.library_dir)
    except AlreadyWatched as already:
        record = already.show(svc.engine)
    except (ValueError, OSError) as exc:
        bad_request(exc)
    return {"key": record.key, "save_path": str(record.save_path)}


@api.post("/torrents/file")
async def add_torrent_file(request: Request):
    svc = service(request)
    data = await request.body()
    if not data or len(data) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Send the .torrent file (max 20 MB).")
    try:
        record = svc.engine.add_torrent_bytes(data, svc.library_dir)
    except AlreadyWatched as already:
        record = already.show(svc.engine)
    except (ValueError, OSError) as exc:
        bad_request(exc)
    return {"key": record.key, "name": record.name}


@api.post("/torrents/{key}/pause")
async def pause(key: str, request: Request):
    svc = service(request)
    record = find_record(svc, key)
    svc.engine.pause(record)
    svc.engine.request_save(record)
    return {"ok": True}


@api.post("/torrents/{key}/resume")
async def resume(key: str, request: Request):
    svc = service(request)
    record = find_record(svc, key)
    svc.engine.resume(record)
    svc.engine.request_save(record)
    return {"ok": True}


@api.delete("/torrents/{key}")
async def remove(key: str, request: Request, delete_files: bool = False, trash: bool = False):
    svc = service(request)
    record = find_record(svc, key)
    if trash and not record.watch:
        # Move the download's folder to the Trash, where it can be put back from.
        targets = svc.torrent_targets(record)
        svc._remove_record(record)
        await asyncio.sleep(0.5)  # let libtorrent close the files
        try:
            await svc.discard(targets, trash=True)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=f"Removed from Downloads, but: {exc}")
        return {"ok": True}
    session = svc.watch.for_key(key)
    if session is not None:
        svc.watch.stop(session.id, keep=False)
        if record.watch:
            return {"ok": True}
    sweep = svc.engine.remove(record, delete_files=delete_files or record.watch)
    if sweep:
        loop = asyncio.get_running_loop()

        def finish():
            sweep()
            try:  # the files are gone only now, so the library must be scanned again
                loop.call_soon_threadsafe(svc.invalidate_library)
            except RuntimeError:
                pass  # the app is closing
        threading.Timer(3.0, finish).start()
    svc.invalidate_library()
    return {"ok": True}


@api.get("/torrents/{key}/videos")
async def torrent_videos(key: str, request: Request):
    svc = service(request)
    return svc.torrent_videos(find_record(svc, key))


@api.post("/torrents/{key}/reveal")
async def reveal_torrent(key: str, request: Request):
    record = find_record(service(request), key)
    if record.save_path.exists():
        osutils.open_folder(record.save_path)
    return {"ok": True}


# ---- watching ---------------------------------------------------------------
class WatchBody(BaseModel):
    magnet: Optional[str] = Field(default=None, max_length=20000)
    key: Optional[str] = None
    file_index: Optional[int] = None
    player: Player = "browser"


@api.post("/watch")
async def start_watch(body: WatchBody, request: Request):
    """Watch Now (magnet) or play a torrent already in the list (key)."""
    svc = service(request)
    try:
        if body.magnet:
            existing = None
            try:
                _, key = svc.engine.parse_magnet(body.magnet)
                existing = svc.engine.records.get(key)
            except ValueError:
                pass
            if existing is not None:
                record, only_this = existing, existing.watch
            else:
                if body.player == "vlc" and svc.vlc_finder() is None:
                    raise ValueError(f"VLC is not installed. Install it with: {osutils.INSTALL_HINTS['vlc']}")
                if svc.keep_watched:
                    # Saved like a normal download; the watched video is fetched first.
                    record = svc.engine.add_magnet(body.magnet, svc.library_dir)
                    record.from_watch = True
                    svc.engine._write_meta(record)
                    only_this = False
                else:
                    record = svc.engine.add_magnet(body.magnet, svc.library_dir, watch_dir=config.WATCH_CACHE)
                    only_this = True
        elif body.key:
            record = find_record(svc, body.key)
            only_this = record.watch
        else:
            raise ValueError("Give a magnet link or a torrent key.")
        session = svc.watch.start(record, body.player, body.file_index, only_this_file=only_this)
    except (ValueError, OSError) as exc:
        bad_request(exc)
    return svc.watch.to_dict(session)


@api.get("/watch/{session_id}")
async def get_watch(session_id: str, request: Request):
    svc = service(request)
    session = svc.watch.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="This video is no longer playing.")
    return svc.watch.to_dict(session)


async def probe_cached(svc: AppService, key: str, target: str, suffix: str) -> dict:
    if key not in svc.probes:
        info = await asyncio.to_thread(compat.probe, target)
        if info is None:  # no ffprobe, or the file couldn't be read yet: don't remember that
            return compat.describe(None, suffix)
        svc.probes[key] = info
    return compat.describe(svc.probes[key], suffix)


async def compat_response(svc: AppService, owner: str, target: str, info: Optional[dict],
                          start: float, audio: int) -> StreamingResponse:
    if compat.ffmpeg_path() is None:
        raise HTTPException(status_code=404, detail="FFmpeg is not installed.")
    # A start time must be a real time in the film (not nan, inf or years away); sound tracks count from 0.
    if not math.isfinite(start) or not 0 <= start <= 7 * 24 * 3600 or not 0 <= audio <= 99:
        raise HTTPException(status_code=400, detail="Bad start time or sound track.")
    video_codec = info.get("video") if info else "h264"
    # The player places the stream at this time, so the clock, sound and subtitles line up.
    begins = await asyncio.to_thread(compat.stream_start, target, start)
    body = svc.compat.stream(owner, target, start, max(0, audio), video_codec)
    return StreamingResponse(body, media_type="video/mp4", headers={"Cache-Control": "no-store", "X-Stream-Start": f"{begins:.3f}"})


@api.get("/watch/{session_id}/probe")
async def watch_probe(session_id: str, request: Request):
    """What's inside the video, and whether the browser needs it converted (e.g. AC3 sound)."""
    svc = service(request)
    session = svc.watch.get(session_id)
    if session is None or session.file is None:
        raise HTTPException(status_code=404, detail="This video is no longer playing.")
    info = await probe_cached(svc, session.token, svc.watch.stream_url(session), Path(session.file.name).suffix)
    return {**info, "compat_url": f"/compat/{session.token}"}


def live_session(svc: AppService, session_id: str):
    session = svc.watch.get(session_id)
    if session is None or session.file is None:
        raise HTTPException(status_code=404, detail="This video is no longer playing.")
    return session


def session_subtitles(svc: AppService, session) -> list[subs.Subtitle]:
    record = svc.engine.records.get(session.key)
    if record is None or not svc.engine.valid(record):
        return []
    handle = record.handle
    files = file_layout(handle.torrent_file())
    progress = handle.file_progress()
    video = files.file_path(session.file_index)
    have_ffmpeg = compat.ffmpeg_path() is not None
    found = []
    for index in range(files.num_files()):
        name = files.file_path(index)
        if not subs.is_subtitle(name) or (Path(name).suffix.lower() in (".ass", ".ssa") and not have_ffmpeg):
            continue
        label, language = subs.describe_file(Path(name).name, Path(video).name, extra=str(Path(name).parent))
        found.append((name, subs.Subtitle(f"f{index}", label, language, path=record.save_path / name,
                                          ready=progress[index] >= files.file_size(index))))
    named = [item for item in found if Path(item[0]).stem.lower().startswith(Path(video).stem.lower())]
    found = sorted(named or found, key=lambda item: subs.rank(Path(video).name, Path(item[0]).name))
    result = [sub for _, sub in found]
    if have_ffmpeg and progress[session.file_index] >= files.file_size(session.file_index):
        result += subs.embedded(svc.probes.get(session.token), str(record.save_path / video))
    return unique_labels(result)


def library_subtitles(svc: AppService, video_id: str, path: Path) -> list[subs.Subtitle]:
    have_ffmpeg = compat.ffmpeg_path() is not None
    result = []
    for index, file in enumerate(subs.library_files(path)):
        if file.suffix.lower() in (".ass", ".ssa") and not have_ffmpeg:
            continue
        label, language = subs.describe_file(file.name, path.name, extra=file.parent.name)
        result.append(subs.Subtitle(f"x{index}", label, language, path=file))
    if have_ffmpeg:
        result += subs.embedded(svc.probes.get(f"library:{video_id}"), str(path))
    return unique_labels(result)


def unique_labels(found: list[subs.Subtitle]) -> list[subs.Subtitle]:
    seen: dict[str, int] = {}
    for sub in found:
        seen[sub.label] = seen.get(sub.label, 0) + 1
        if seen[sub.label] > 1:
            sub.label = f"{sub.label} {seen[sub.label]}"
    return found


async def subtitle_response(found: list[subs.Subtitle], sub_id: str) -> Response:
    sub = next((s for s in found if s.id == sub_id), None)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subtitle not found.")
    if not sub.ready:
        raise HTTPException(status_code=409, detail="The subtitle is still downloading.")
    try:
        text = await asyncio.to_thread(subs.to_vtt, sub)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Couldn't read this subtitle: {exc}")
    return Response(text, media_type="text/vtt; charset=utf-8", headers={"Cache-Control": "no-store"})


@api.post("/subtitles/convert")
async def convert_subtitle(request: Request, ext: str = Query(...)):
    """A subtitle file chosen by the user, turned into WebVTT for the player."""
    data = await request.body()
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Choose a subtitle file (max 10 MB).")
    try:
        text = await asyncio.to_thread(subs.file_to_vtt, data, "." + ext.lstrip("."))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Couldn't read this subtitle: {exc}")
    return Response(text, media_type="text/vtt; charset=utf-8")


@api.get("/watch/{session_id}/subtitles")
async def watch_subtitles(session_id: str, request: Request):
    svc = service(request)
    return [s.to_dict() for s in session_subtitles(svc, live_session(svc, session_id))]


@api.get("/watch/{session_id}/subtitles/{sub_id}")
async def watch_subtitle(session_id: str, sub_id: str, request: Request):
    svc = service(request)
    return await subtitle_response(session_subtitles(svc, live_session(svc, session_id)), sub_id)


@api.post("/watch/{session_id}/alive")
async def watch_alive(session_id: str, request: Request):
    """Sent regularly by an open watch page, so a paused video isn't cleaned up."""
    session = service(request).watch.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="This video is no longer playing.")
    session.last_seen = time.monotonic()
    return {"ok": True}


@api.post("/watch/{session_id}/vlc")
async def watch_in_vlc(session_id: str, request: Request):
    svc = service(request)
    try:
        svc.watch.open_in_vlc(session_id)
    except (ValueError, RuntimeError) as exc:
        bad_request(exc)
    return {"ok": True}


@api.delete("/watch/{session_id}")
async def stop_watch(session_id: str, request: Request, keep: bool = False):
    svc = service(request)
    try:
        svc.watch.stop(session_id, keep=keep, library_dir=svc.library_dir)
    except KeyError:
        raise HTTPException(status_code=404, detail="This video is no longer playing.")
    except OSError as exc:
        bad_request(exc)
    return {"ok": True}


# ---- library ----------------------------------------------------------------
@api.get("/library")
async def get_library(request: Request, refresh: bool = False):
    svc = service(request)
    entries = await svc.library_entries(refresh)
    return {"version": svc.library_version, "videos": [svc.library_dict(e) for e in entries]}


def library_file(svc: AppService, video_id: str) -> Path:
    try:
        return svc.library_path(video_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Video not found.")


@api.get("/library/{video_id}/probe")
async def library_probe(video_id: str, request: Request):
    svc = service(request)
    path = library_file(svc, video_id)
    info = await probe_cached(svc, f"library:{video_id}", str(path), path.suffix)
    return {**info, "compat_url": f"/media/compat/{video_id}?t={svc.media_token}"}


@api.get("/library/{video_id}/subtitles")
async def library_subtitle_list(video_id: str, request: Request):
    svc = service(request)
    path = library_file(svc, video_id)
    return [s.to_dict() for s in await asyncio.to_thread(library_subtitles, svc, video_id, path)]


@api.get("/library/{video_id}/subtitles/{sub_id}")
async def library_subtitle(video_id: str, sub_id: str, request: Request):
    svc = service(request)
    path = library_file(svc, video_id)
    return await subtitle_response(await asyncio.to_thread(library_subtitles, svc, video_id, path), sub_id)


@api.post("/library/{video_id}/vlc")
async def library_vlc(video_id: str, request: Request):
    path = library_file(service(request), video_id)
    try:
        launch_vlc(str(path), path.name, service(request).vlc_finder())
    except RuntimeError as exc:
        bad_request(exc)
    return {"ok": True}


class LibraryDeleteBody(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=5000)
    whole_folder: bool = False
    trash: bool = True


@api.post("/library/delete")
async def library_delete(body: LibraryDeleteBody, request: Request):
    """Move library videos (or their folders) to the Trash, or delete them for good."""
    svc = service(request)
    try:
        targets = svc.library_targets(body.ids, body.whole_folder)
    except ValueError:
        raise HTTPException(status_code=404, detail="Video not found. Rescan the library and try again.")
    job = svc.converter.job
    if job is not None and job.state == "running" and any(within(job.source, t) for t in targets):
        svc.converter.cancel()  # its source is about to go
    if svc.release(targets):
        await asyncio.sleep(0.5)  # let libtorrent close the files
    try:
        await svc.discard(targets, trash=body.trash)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"ok": True, "removed": len(targets)}


@api.post("/library/{video_id}/reveal")
async def library_reveal(video_id: str, request: Request):
    path = library_file(service(request), video_id)
    osutils.reveal(path)
    return {"ok": True}


class ConvertBody(BaseModel):
    id: str
    format: Literal["mp4", "mkv"] = "mp4"
    high_quality: bool = True


@api.post("/convert")
async def convert(body: ConvertBody, request: Request):
    svc = service(request)
    path = library_file(svc, body.id)
    try:
        job = svc.converter.start(path, body.format, body.high_quality)
    except ValueError as exc:
        bad_request(exc)
    return job.to_dict()


@api.delete("/convert")
async def cancel_convert(request: Request):
    service(request).converter.cancel()
    return {"ok": True}


# ---- settings ---------------------------------------------------------------
class SettingsBody(BaseModel):
    library_dir: Optional[str] = None
    keep_watched: Optional[bool] = None
    stop_sharing: Optional[bool] = None


def settings_dict(svc: AppService) -> dict:
    return {"library_dir": str(svc.library_dir), "keep_watched": svc.keep_watched, "stop_sharing": svc.stop_sharing}


@api.get("/settings")
async def get_settings(request: Request):
    svc = service(request)
    return {**settings_dict(svc), "media_token": svc.media_token}


@api.put("/settings")
async def put_settings(body: SettingsBody, request: Request):
    svc = service(request)
    try:
        if body.library_dir is not None:
            svc.set_library_dir(Path(body.library_dir))
        if body.keep_watched is not None:
            svc.set_keep_watched(body.keep_watched)
        if body.stop_sharing is not None:
            svc.set_stop_sharing(body.stop_sharing)
    except (ValueError, OSError) as exc:
        bad_request(exc)
    return settings_dict(svc)


@api.post("/settings/choose-library")
async def choose_library(request: Request):
    if not osutils.folder_picker_available():
        return {"library_dir": None, "available": False}
    chosen = await service(request).choose_library_dir()
    return {"library_dir": str(chosen) if chosen else None, "available": True}


# ---- media (embeddable URLs) ------------------------------------------------
def check_media_token(svc: AppService, token: str):
    if not secrets.compare_digest(token, svc.media_token):
        raise HTTPException(status_code=403, detail="Forbidden")


@media.api_route("/stream/{token}/{name:path}", methods=["GET", "HEAD"])
async def stream(token: str, name: str, request: Request):
    """The watch stream that the browser player and VLC read from."""
    svc = service(request)
    session = svc.watch.by_token(token)
    if session is None or session.file is None or session.phase == "failed":
        raise HTTPException(status_code=404, detail="Stream not found.")
    file = session.file
    return range_response(request, file.path, file.size, file.name, source=file, closed=session.closed)


@media.get("/compat/{token}")
async def watch_compat(token: str, request: Request, start: float = 0, audio: int = 0):
    """The watch stream converted for browsers (sound to AAC, picture copied)."""
    svc = service(request)
    session = svc.watch.by_token(token)
    if session is None or session.file is None or session.phase == "failed":
        raise HTTPException(status_code=404, detail="Stream not found.")
    return await compat_response(svc, token, svc.watch.stream_url(session), svc.probes.get(token), start, audio)


@media.get("/media/compat/{video_id}")
async def library_compat(video_id: str, request: Request, t: str = Query(""), start: float = 0, audio: int = 0):
    svc = service(request)
    check_media_token(svc, t)
    path = library_file(svc, video_id)
    key = f"library:{video_id}"
    return await compat_response(svc, key, str(path), svc.probes.get(key), start, audio)


@media.api_route("/media/library/{video_id}", methods=["GET", "HEAD"])
async def library_media(video_id: str, request: Request, t: str = Query("")):
    svc = service(request)
    check_media_token(svc, t)
    path = library_file(svc, video_id)
    return range_response(request, path, path.stat().st_size, path.name)


@media.get("/media/thumb/{video_id}")
async def thumbnail(video_id: str, request: Request, t: str = Query("")):
    svc = service(request)
    check_media_token(svc, t)
    entries = await svc.library_entries()
    entry = next((e for e in entries if e.id == video_id), None)
    thumb = svc.thumbnails.get(entry) if entry else None
    if thumb is None:
        return Response(status_code=404)
    return FileResponse(thumb, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
