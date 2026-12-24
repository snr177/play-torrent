from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from ..config import VIDEO_EXTENSIONS
from .osutils import find_vlc  # noqa: F401  (re-exported)

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SPACES = re.compile(r"\s+")


def safe_name(value: str, fallback: str = "Torrent") -> str:
    """Make a torrent name safe to use as a folder name."""
    value = _UNSAFE.sub("_", value or "")
    value = _SPACES.sub(" ", value).strip(" .")
    return value[:100] or fallback


def human_bytes(value: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = max(0.0, float(value))
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def human_speed(value: float) -> str:
    return human_bytes(value) + "/s"


def human_eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "∞"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {seconds:02d}s"
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return f"{hours}h {minutes:02d}m"
    return f"{hours // 24}d"


def is_video(path: str | Path) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXTENSIONS


def find_video_files(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    return sorted(
        (p for p in folder.rglob("*") if p.is_file() and is_video(p) and not p.name.startswith(".")),
        key=lambda p: p.name.lower(),
    )


def file_layout(torrent_info):
    """The list of files in a torrent. libtorrent 2.1 renamed files() to layout() and warns
    about the old name; 2.0 only has files()."""
    layout = getattr(torrent_info, "layout", None)
    return layout() if layout is not None else torrent_info.files()


def unique_folder(parent: Path, name: str, key: str) -> Path:
    """A new folder for a torrent; falls back to a hash suffix if the name is taken."""
    base = safe_name(name, key[:12])
    candidate = parent / base
    if candidate.exists():
        candidate = parent / f"{base}_{key[:8]}"
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


# ---- readable titles -----------------------------------------------------------
_EPISODE = re.compile(r"\bs(\d{1,2})[ ._-]?e(\d{1,3})(?:[ ._-]?e(\d{1,3}))?\b", re.I)
_EPISODE_X = re.compile(r"\b(\d{1,2})x(\d{2,3})\b", re.I)
_YEAR = re.compile(r"\b(19[2-9]\d|20[0-4]\d)\b")
# Where the release details start: quality, source, codecs, audio, groups.
_JUNK = re.compile(
    r"\b(2160p|1080p|1080i|720p|576p|480p|4k|uhd|hdr10?\+?|hdr|dv|dovi|imax|remux|bluray|blu-ray|brrip|bdrip|"
    r"web-?dl|web-?rip|webrip|web|hdtv|dvdrip|dvd|hdrip|amzn|nf|dsnp|hmax|atvp|hulu|x26[45]|h\.?26[45]|hevc|avc|"
    r"10bit|8bit|aac\d?|ac3|e-?ac-?3|ddp?\d?|dts(-hd)?|truehd|atmos|flac|opus|proper|repack|extended|unrated|"
    r"internal|limited|multi|dual|subbed|dubbed)\b", re.I)


def pretty_title(name: str) -> str:
    """night.harbor.s02e04.1080p.web.h264-group[site.example].mkv -> Night Harbor · S2 E4"""
    stem = Path(name).stem if Path(name).suffix.lower() in VIDEO_EXTENSIONS else name
    text = re.sub(r"[\[\(\{][^\]\)\}]*[\]\)\}]", " ", stem)  # [site.example], (2019) handled below
    years = _YEAR.findall(stem)
    text = re.sub(r"(?<=\w)[._](?=\w)|_", " ", text)
    episode = _EPISODE.search(text) or _EPISODE_X.search(text)
    cut = len(text)
    for match in (episode, _JUNK.search(text)):
        if match:
            cut = min(cut, match.start())
    year_matches = [m for m in _YEAR.finditer(text) if m.start() > 0]
    if year_matches:
        cut = min(cut, year_matches[-1].start())  # the last year is the release year (Blade Runner 2049 2017)
    title = re.sub(r"[\s\-–.]+$", "", text[:cut]).strip(" -")
    title = re.sub(r"\s+", " ", title)
    if not title:
        return stem
    if title == title.lower() or title == title.upper():
        title = " ".join(w if w in {"of", "the", "and", "a", "in", "on", "to"} and i else w.capitalize()
                         for i, w in enumerate(title.lower().split()))
    if episode:
        season, first = int(episode.group(1)), int(episode.group(2))
        last = episode.group(3) if episode.re is _EPISODE else None
        return f"{title} · S{season} E{first}" + (f"–{int(last)}" if last else "")
    if years and not episode:
        return f"{title} ({years[-1]})"
    return title
