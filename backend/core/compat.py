"""Browser-friendly playback: find out what's inside a video, and convert on the fly when
the browser can't play it.

Browsers play AAC, MP3, Opus, Vorbis and FLAC sound only. Most movie torrents carry AC3,
E-AC3 or DTS, so the picture plays but there is no sound. FFmpeg fixes that live: it copies
the picture (no quality loss, little CPU) and converts only the sound to AAC, writing a
fragmented MP4 the browser can play while it is still being made.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import threading
from typing import AsyncIterator, Optional

BROWSER_AUDIO = {"aac", "mp3", "opus", "vorbis", "flac"}
BROWSER_VIDEO = {"h264", "vp8", "vp9", "av1"}
BROWSER_CONTAINERS = {".mp4", ".m4v", ".webm", ".mov"}
# Picture formats that can be copied into MP4 untouched; anything else is re-encoded.
COPY_VIDEO = {"h264", "hevc", "av1", "vp9"}
# Hide the console window FFmpeg would otherwise open on Windows.
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def ffmpeg_path() -> Optional[str]:
    return shutil.which("ffmpeg")


def ffprobe_path() -> Optional[str]:
    return shutil.which("ffprobe")


def probe(target: str, timeout: float = 60) -> Optional[dict]:
    """Duration, picture format and sound tracks of a file or URL (None without ffprobe)."""
    ffprobe = ffprobe_path()
    if ffprobe is None:
        return None
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,codec_name,channels:stream_tags=language,title",
             "-of", "json", target],
            capture_output=True, timeout=timeout, check=True, **NO_WINDOW,
        )
        data = json.loads(out.stdout or b"{}")
    except (subprocess.SubprocessError, OSError, ValueError):
        return None
    streams = data.get("streams") or []
    video = next((s.get("codec_name") for s in streams if s.get("codec_type") == "video"), None)
    audio = []
    for stream in (s for s in streams if s.get("codec_type") == "audio"):
        tags = stream.get("tags") or {}
        audio.append({
            "index": len(audio),
            "codec": stream.get("codec_name") or "unknown",
            "channels": stream.get("channels"),
            "language": tags.get("language") or tags.get("LANGUAGE"),
            "title": tags.get("title") or tags.get("TITLE"),
        })
    subtitles = []
    for stream in (s for s in streams if s.get("codec_type") == "subtitle"):
        tags = stream.get("tags") or {}
        subtitles.append({
            "index": len(subtitles),
            "codec": stream.get("codec_name") or "unknown",
            "language": tags.get("language") or tags.get("LANGUAGE"),
            "title": tags.get("title") or tags.get("TITLE"),
        })
    try:
        duration = float((data.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {"duration": duration, "video": video, "audio": audio, "subtitles": subtitles}


def stream_start(target: str, seconds: float, timeout: float = 30) -> float:
    """Where a converted stream asked to start at `seconds` really starts, in the video's time.

    Copying the picture has to begin at a key frame, and FFmpeg's seek picks one from the file's
    index, which can be several seconds before `seconds` (and isn't always the nearest one). So ask
    FFmpeg itself, with exactly the seek the stream uses: the answer is where the stream begins.
    """
    ffmpeg = ffmpeg_path()
    if ffmpeg is None or seconds <= 0:
        return max(0.0, seconds)
    try:
        out = subprocess.run(
            [ffmpeg, "-v", "error", "-nostdin", "-noaccurate_seek", "-ss", f"{seconds:.3f}", "-i", target,
             "-map", "0:v:0", "-c", "copy", "-copyts", "-frames:v", "1", "-f", "framecrc", "-"],
            capture_output=True, text=True, timeout=timeout, check=True, **NO_WINDOW,
        )
        lines = out.stdout.splitlines()
        num, den = next(line for line in lines if line.startswith("#tb")).split(":")[1].strip().split("/")
        row = next(line for line in lines if line and not line.startswith("#")).split(",")
        found = int(row[2]) * int(num) / int(den)  # the key frame's presentation time
        return found if 0 <= found <= seconds + 0.05 else seconds
    except (subprocess.SubprocessError, OSError, ValueError, IndexError, StopIteration):
        return seconds


def describe(info: Optional[dict], suffix: str) -> dict:
    """What the player needs to decide how to play: direct, or converted by FFmpeg."""
    have_ffmpeg = ffmpeg_path() is not None
    if info is None:
        return {"known": False, "duration": None, "video": None, "audio": [], "subtitles": [], "needs_compat": False,
                "reason": "", "ffmpeg": have_ffmpeg}
    first_audio = info["audio"][0]["codec"] if info["audio"] else None
    reason = ""
    if first_audio and first_audio not in BROWSER_AUDIO:
        reason = f"Browsers can't play {first_audio.upper()} sound"
    elif suffix.lower() not in BROWSER_CONTAINERS:
        reason = f"Browsers can't open {suffix.lstrip('.').upper() or 'this'} files"
    elif info["video"] and info["video"] not in BROWSER_VIDEO:
        reason = f"Browsers often can't play {info['video'].upper()} video"
    return {"known": True, **info, "needs_compat": bool(reason), "reason": reason, "ffmpeg": have_ffmpeg}


def build_command(ffmpeg: str, target: str, start: float, audio: int, video_codec: Optional[str]) -> list[str]:
    command = [ffmpeg, "-hide_banner", "-nostdin", "-v", "error"]
    if start > 0:
        # Seek to the key frame and keep everything from there: sound and picture start together.
        # (An exact seek would trim the sound to `start` while the copied picture starts at the key
        # frame before it, putting them seconds apart.)
        command += ["-noaccurate_seek", "-ss", f"{start:.3f}"]
    command += ["-i", target, "-map", "0:v:0", "-map", f"0:a:{audio}?"]
    if video_codec in COPY_VIDEO:
        command += ["-c:v", "copy"]
        if video_codec == "hevc":
            command += ["-tag:v", "hvc1"]  # the tag Safari, Edge and Chrome expect for HEVC in MP4
    else:
        command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]
    command += [
        "-c:a", "aac", "-ac", "2", "-b:a", "192k",
        "-sn", "-dn", "-avoid_negative_ts", "make_zero",
        "-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof",
        "pipe:1",
    ]
    return command


class CompatStreams:
    """Runs one FFmpeg per player. A new request from the same player (a seek) replaces the old one."""

    def __init__(self):
        self._running: dict[str, subprocess.Popen] = {}
        self._lock = threading.Lock()

    async def stream(self, owner: str, target: str, start: float, audio: int,
                     video_codec: Optional[str]) -> AsyncIterator[bytes]:
        ffmpeg = ffmpeg_path()
        if ffmpeg is None:
            raise RuntimeError("FFmpeg is not installed.")
        process = subprocess.Popen(
            build_command(ffmpeg, target, start, audio, video_codec),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **NO_WINDOW,
        )
        with self._lock:
            previous, self._running[owner] = self._running.get(owner), process
        _kill(previous)
        try:
            while True:
                chunk = await asyncio.to_thread(process.stdout.read1, 256 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            _kill(process)
            with self._lock:
                if self._running.get(owner) is process:
                    del self._running[owner]

    def stop(self, owner: str):
        with self._lock:
            process = self._running.pop(owner, None)
        _kill(process)

    def stop_all(self):
        with self._lock:
            processes, self._running = list(self._running.values()), {}
        for process in processes:
            _kill(process)


def _kill(process: Optional[subprocess.Popen]):
    if process is not None and process.poll() is None:
        try:
            process.kill()
        except OSError:
            pass
