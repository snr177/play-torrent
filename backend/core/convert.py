"""FFmpeg conversion jobs with progress. The original file is never changed."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .osutils import INSTALL_HINTS

_TIME = re.compile(r"out_time_us=(\d+)")


_TEXT_SUBTITLES = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
_IMAGE_SUBTITLES = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle"}


def subtitle_options(codecs: list[str], extension: str) -> list[str]:
    """Keep each subtitle track the output format can hold; `codecs` is in track order."""
    options, kept = [], 0
    for index, codec in enumerate(codecs):
        if codec in _TEXT_SUBTITLES:
            if extension == ".mp4":
                target = "mov_text"
            else:
                target = "srt" if codec == "mov_text" else "copy"  # MKV can't hold mov_text
        elif codec in _IMAGE_SUBTITLES and extension != ".mp4":  # MP4 can't hold pictures
            target = "copy"
        else:
            continue
        options += ["-map", f"0:s:{index}", f"-c:s:{kept}", target]
        kept += 1
    return options


def build_command(ffmpeg: str, source: Path, output: Path, high_quality: bool,
                  subtitles: Optional[list[str]] = None) -> list[str]:
    command = [
        ffmpeg, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats",
        "-i", str(source),
        "-map", "0:v:0", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "slow" if high_quality else "medium",
        "-crf", "18" if high_quality else "23",
        "-pix_fmt", "yuv420p",  # browsers and many devices can't play 10-bit H.264
        "-c:a", "aac", "-b:a", "192k",
    ]
    command += subtitle_options(subtitles or [], output.suffix)
    if output.suffix == ".mp4":
        command += ["-movflags", "+faststart"]
    return command + [str(output)]


def probe_duration(source: Path) -> Optional[float]:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source)],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        return float(out) if out else None
    except (subprocess.SubprocessError, ValueError, OSError):
        return None


def probe_subtitles(source: Path) -> list[str]:
    """Codec name of each subtitle track, in order."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return []
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "s", "-show_entries", "stream=index,codec_name",
             "-of", "json", str(source)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        ).stdout
        return [s.get("codec_name", "") for s in json.loads(out or "{}").get("streams", [])]
    except (subprocess.SubprocessError, ValueError, OSError):
        return []


@dataclass
class ConvertJob:
    id: str
    source: Path
    output: Path
    state: str = "running"  # running | done | failed | cancelled
    progress: Optional[float] = 0.0  # 0..1, None when unknown
    error: str = ""
    started: float = field(default_factory=time.time)
    process: Optional[subprocess.Popen] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id, "source": self.source.name, "output": self.output.name,
            "state": self.state, "progress": self.progress, "error": self.error,
        }


class Converter:
    """Runs one conversion at a time on a worker thread."""

    def __init__(self):
        self.job: Optional[ConvertJob] = None

    @property
    def busy(self) -> bool:
        return self.job is not None and self.job.state == "running"

    def start(self, source: Path, extension: str, high_quality: bool) -> ConvertJob:
        if self.busy:
            raise ValueError("A conversion is already running.")
        if extension not in ("mp4", "mkv"):
            raise ValueError("Choose mp4 or mkv.")
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise ValueError(f"FFmpeg is not installed. Install it with: {INSTALL_HINTS['ffmpeg']}")
        output = source.with_name(f"{source.stem}_converted.{extension}")
        if output.exists():
            raise ValueError(f"{output.name} already exists. Rename or remove it first.")
        job = ConvertJob(secrets.token_hex(6), source, output)
        self.job = job
        threading.Thread(target=self._run, args=(job, ffmpeg, high_quality), daemon=True).start()
        return job

    def _run(self, job: ConvertJob, ffmpeg: str, high_quality: bool):
        duration = probe_duration(job.source)
        job.progress = 0.0 if duration else None
        subtitles = probe_subtitles(job.source)
        if job.state == "cancelled":
            return
        try:
            job.process = subprocess.Popen(
                build_command(ffmpeg, job.source, job.output, high_quality, subtitles),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
            if job.state == "cancelled":  # cancelled while FFmpeg was starting
                job.process.kill()
            for line in job.process.stdout:
                match = _TIME.search(line)
                if match and duration:
                    job.progress = max(0.0, min(0.99, int(match.group(1)) / 1e6 / duration))
            code = job.process.wait()
        except OSError as exc:
            code, job.error = -1, str(exc)
        if job.state == "cancelled":
            job.output.unlink(missing_ok=True)
        elif code == 0 and job.output.exists():
            job.state, job.progress = "done", 1.0
        else:
            job.output.unlink(missing_ok=True)  # never leave a half-written file
            job.state = "failed"
            job.error = job.error or "FFmpeg could not convert this file. The original is unchanged."

    def cancel(self):
        job = self.job
        if job is not None and job.state == "running":
            job.state = "cancelled"
            if job.process is not None and job.process.poll() is None:
                job.process.kill()
