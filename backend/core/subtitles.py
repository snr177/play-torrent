"""Subtitles for the browser player: find them, and serve them as WebVTT.

Sources: subtitle files in the torrent or next to a library video (.srt, .vtt, .ass, .ssa),
and text subtitles built into the video (MKV/MP4). Built-in ones need FFmpeg and the
whole file, so for a torrent they're offered only once the video is fully downloaded.
"""
from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .compat import NO_WINDOW, ffmpeg_path

SUBTITLE_EXTENSIONS = {".srt", ".vtt", ".ass", ".ssa"}
TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}
SUBTITLE_FOLDERS = {"subs", "sub", "subtitles", "subtitle"}

LANGUAGES = {
    "en": "English", "eng": "English", "english": "English",
    "hi": "Hindi", "hin": "Hindi", "hindi": "Hindi",
    "te": "Telugu", "tel": "Telugu", "telugu": "Telugu",
    "ta": "Tamil", "tam": "Tamil", "tamil": "Tamil",
    "es": "Spanish", "spa": "Spanish", "spanish": "Spanish",
    "fr": "French", "fre": "French", "fra": "French", "french": "French",
    "de": "German", "ger": "German", "deu": "German", "german": "German",
    "it": "Italian", "ita": "Italian", "italian": "Italian",
    "pt": "Portuguese", "por": "Portuguese", "portuguese": "Portuguese",
    "ru": "Russian", "rus": "Russian", "russian": "Russian",
    "ja": "Japanese", "jpn": "Japanese", "japanese": "Japanese",
    "ko": "Korean", "kor": "Korean", "korean": "Korean",
    "zh": "Chinese", "chi": "Chinese", "zho": "Chinese", "chinese": "Chinese",
    "ar": "Arabic", "ara": "Arabic", "arabic": "Arabic",
}
CODES = {"English": "en", "Hindi": "hi", "Telugu": "te", "Tamil": "ta", "Spanish": "es", "French": "fr",
         "German": "de", "Italian": "it", "Portuguese": "pt", "Russian": "ru", "Japanese": "ja",
         "Korean": "ko", "Chinese": "zh", "Arabic": "ar"}


@dataclass
class Subtitle:
    id: str
    label: str
    language: Optional[str]  # two-letter code when known, e.g. "en"
    path: Optional[Path] = None  # an external file
    stream: Optional[int] = None  # a built-in subtitle stream (n-th subtitle stream)
    source: Optional[str] = None  # the video, for built-in streams
    ready: bool = True  # the file has downloaded

    def to_dict(self) -> dict:
        return {"id": self.id, "label": self.label, "language": self.language}


def is_subtitle(name: str) -> bool:
    return Path(name).suffix.lower() in SUBTITLE_EXTENSIONS


def language_of(text: Optional[str]) -> Optional[str]:
    """English / eng / en -> "English"."""
    if not text:
        return None
    for token in reversed(re.split(r"[\s._\-()\[\]]+", text.lower())):
        if token in LANGUAGES:
            return LANGUAGES[token]
    return None


def describe_file(name: str, video_name: str, extra: str = "") -> tuple[str, Optional[str]]:
    stem = Path(name).stem
    video_stem = Path(video_name).stem
    rest = stem[len(video_stem):] if stem.lower().startswith(video_stem.lower()) else stem
    language = language_of(rest) or language_of(extra)
    hearing = bool(re.search(r"\b(sdh|cc|hi)\b", rest.lower())) and language != "Hindi"
    forced = "forced" in rest.lower()
    label = language or (rest.strip(" ._-") or stem)
    if forced:
        label += " (forced)"
    elif hearing:
        label += " (SDH)"
    return label, CODES.get(language or "")


def rank(video_name: str, name: str) -> tuple:
    """Same name as the video first, then English, then by name."""
    same = Path(name).stem.lower().startswith(Path(video_name).stem.lower())
    english = language_of(Path(name).stem) == "English"
    return (not same, not english, name.lower())


def library_files(video: Path) -> list[Path]:
    """Subtitle files beside a video, or in a Subs folder next to it."""
    found = []
    folders = [video.parent] + [p for p in video.parent.iterdir() if p.is_dir() and p.name.lower() in SUBTITLE_FOLDERS]
    for folder in folders:
        for path in folder.iterdir():
            if path.is_file() and is_subtitle(path.name):
                found.append(path)
    if len([p for p in found if p.parent == video.parent]) > 1:
        # Several videos share a folder (a season): keep the ones named after this video.
        named = [p for p in found if p.stem.lower().startswith(video.stem.lower())]
        found = named + [p for p in found if p.parent != video.parent]
    return sorted(found, key=lambda p: rank(video.name, p.name))


def embedded(info: Optional[dict], source: str) -> list[Subtitle]:
    subs = []
    for track in (info or {}).get("subtitles", []):
        if track["codec"] not in TEXT_CODECS:
            continue  # picture-based (PGS, VobSub): can't be shown as text
        language = LANGUAGES.get((track.get("language") or "").lower())
        label = track.get("title") or language or f"Track {track['index'] + 1}"
        if track.get("title") and language and language.lower() not in track["title"].lower():
            label = f"{language} · {track['title']}"
        subs.append(Subtitle(f"e{track['index']}", label, CODES.get(language or ""),
                             stream=track["index"], source=source))
    return subs


# ---- conversion to WebVTT ------------------------------------------------------
def decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(encoding)
            if encoding == "utf-16" and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return text
        except UnicodeDecodeError:
            continue
    return data.decode("cp1252", errors="replace")


TIME = re.compile(r"(\d+:\d{2}:\d{2}),(\d{3})")


def srt_to_vtt(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    text = TIME.sub(r"\1.\2", text)
    return "WEBVTT\n\n" + text + "\n"


def to_vtt(subtitle: Subtitle) -> str:
    if subtitle.path is not None:
        suffix = subtitle.path.suffix.lower()
        if suffix == ".srt":
            return srt_to_vtt(decode(subtitle.path.read_bytes()))
        if suffix == ".vtt":
            text = decode(subtitle.path.read_bytes())
            return text if text.lstrip().startswith("WEBVTT") else "WEBVTT\n\n" + text
        return _ffmpeg_vtt(str(subtitle.path), None)
    return _ffmpeg_vtt(subtitle.source, subtitle.stream)


def file_to_vtt(data: bytes, suffix: str) -> str:
    """A subtitle file the user picked: .srt/.vtt here, .ass/.ssa through FFmpeg."""
    suffix = suffix.lower()
    if suffix not in SUBTITLE_EXTENSIONS:
        raise ValueError("Choose a .srt, .vtt, .ass or .ssa subtitle file.")
    if suffix == ".srt":
        return srt_to_vtt(decode(data))
    if suffix == ".vtt":
        text = decode(data)
        return text if text.lstrip().startswith("WEBVTT") else "WEBVTT\n\n" + text
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / f"subtitle{suffix}"
        source.write_bytes(data)
        return _ffmpeg_vtt(str(source), None)


def _ffmpeg_vtt(target: str, stream: Optional[int]) -> str:
    ffmpeg = ffmpeg_path()
    if ffmpeg is None:
        raise RuntimeError("FFmpeg is needed for these subtitles.")
    command = [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", target]
    if stream is not None:
        command += ["-map", f"0:s:{stream}"]
    command += ["-f", "webvtt", "pipe:1"]
    out = subprocess.run(command, capture_output=True, timeout=300, check=True, **NO_WINDOW)
    return decode(out.stdout)
