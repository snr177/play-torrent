"""What a video is, from its file name and the folders around it: movie or episode, title, year, season.

Works offline. The file name says the most; the folders fill in what it leaves out:
  TorrentLibrary/Night.Harbor.S02.1080p/e04.mkv          -> Night Harbor, season 2, episode 4
  TorrentLibrary/Blade Runner 2049 (2017)/movie.mkv     -> Blade Runner 2049, 2017
  TorrentLibrary/Show/Season 3/05 - Name.mkv            -> Show, season 3, episode 5
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

_EPISODE = re.compile(r"\bs(\d{1,2})[ ._-]?e(\d{1,3})(?:[ ._-]?-?e?(\d{1,3}))?\b", re.I)
_EPISODE_X = re.compile(r"\b(\d{1,2})x(\d{2,3})\b", re.I)
_SEASON_ONLY = re.compile(r"\b(?:s(\d{1,2})|season[ ._-]?(\d{1,2}))\b(?![ ._-]?e\d)", re.I)
_EPISODE_ONLY = re.compile(r"^(?:e|ep|episode)[ ._-]?(\d{1,3})\b|^(\d{1,3})(?:[ ._-]|$)", re.I)
_ABSOLUTE = re.compile(r"\s-\s(\d{1,3})(?:v\d)?(?=\s*(?:[\[(]|$))")  # [Group] Show - 05 [1080p]
_YEAR = re.compile(r"\b(19[2-9]\d|20[0-4]\d)\b")
_BRACKETS = re.compile(r"[\[\(\{][^\]\)\}]*[\]\)\}]")
# Where the release details start: quality, source, codecs, audio, groups.
_JUNK = re.compile(
    r"\b(2160p|1080p|1080i|720p|576p|480p|4k|uhd|hdr10?\+?|hdr|dv|dovi|imax|remux|bluray|blu-ray|brrip|bdrip|"
    r"web-?dl|web-?rip|webrip|web|hdtv|dvdrip|dvd|hdrip|amzn|nf|dsnp|hmax|atvp|hulu|x26[45]|h\.?26[45]|hevc|avc|"
    r"10bit|8bit|aac\d?|ac3|e-?ac-?3|ddp?\d?|dts(-hd)?|truehd|atmos|flac|opus|proper|repack|extended|unrated|"
    r"internal|limited|multi|dual|subbed|dubbed|complete)\b", re.I)
_SMALL = {"of", "the", "and", "a", "an", "in", "on", "to", "at", "for", "vs"}
# Folders that say nothing about the title.
_PLAIN_FOLDER = re.compile(r"^(?:season[ ._-]?\d+|s\d{1,2}|specials?|extras?|subs?|subtitles|featurettes?|sample|disc ?\d)$", re.I)
# File names that say nothing about the title (the folder has it).
_GENERIC = re.compile(r"^(?:movie|film|video|main|feature|sample|\w{1,4}-\w{2,10})$", re.I)


@dataclass
class Media:
    kind: str  # "movie" or "episode"
    title: str
    year: Optional[int] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    episode_end: Optional[int] = None
    quality: list[str] = field(default_factory=list)
    name: str = ""  # an episode's own name, when the file has it ("The Merger")
    group: str = ""  # same for every episode of one show (and for one movie)
    label: str = ""  # "Night Harbor · S2 E4", "Blade Runner 2049 (2017)"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class _Parsed:
    title: str = ""
    year: Optional[int] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    episode_end: Optional[int] = None
    quality: list[str] = field(default_factory=list)
    name: str = ""


def _words(text: str) -> str:
    text = re.sub(r"(?<=\w)[._](?=\w)|_", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tidy(title: str) -> str:
    title = re.sub(r"[\s\-–.,:]+$", "", title).strip(" -–")
    title = re.sub(r"\s+", " ", title)
    if title and (title == title.lower() or title == title.upper()):
        title = " ".join(w if w in _SMALL and i else w.capitalize() for i, w in enumerate(title.lower().split()))
    return title


def _quality(text: str) -> list[str]:
    found = []
    low = text.lower()
    for pattern, label in ((r"2160p|\b4k\b|\buhd\b", "4K"), (r"1080[pi]", "1080p"), (r"720p", "720p"), (r"480p|576p", "SD")):
        if re.search(pattern, low):
            found.append(label)
            break
    if re.search(r"\b(hdr10\+?|hdr|dv|dovi)\b", low):
        found.append("HDR")
    if re.search(r"\bremux\b", low):
        found.append("Remux")
    elif re.search(r"blu-?ray|bdrip|brrip", low):
        found.append("Blu-ray")
    elif re.search(r"\bweb(-?dl|-?rip)?\b", low):
        found.append("WEB")
    return found


def _parse(raw: str) -> _Parsed:
    out = _Parsed(quality=_quality(raw))
    absolute = _ABSOLUTE.search(raw)
    text = _words(_BRACKETS.sub(" ", raw))
    episode = _EPISODE.search(text) or _EPISODE_X.search(text)
    cut = len(text)
    if episode:
        out.season, out.episode = int(episode.group(1)), int(episode.group(2))
        if episode.re is _EPISODE and episode.group(3) and int(episode.group(3)) > out.episode:
            out.episode_end = int(episode.group(3))
        cut = episode.start()
        out.name = _after(text[episode.end():])
    else:
        season = _SEASON_ONLY.search(text)
        if season:
            out.season = int(season.group(1) or season.group(2))
            cut = season.start()
        elif absolute:
            out.season, out.episode = 1, int(absolute.group(1))
            cut = min(cut, text.find(" - ") if " - " in text else cut)
    junk = _JUNK.search(text)
    if junk:
        cut = min(cut, junk.start())
    years = [m for m in _YEAR.finditer(_words(raw)) if m.start() > 0]
    if years:
        out.year = int(years[-1].group(1))  # the last year is the release year (Blade Runner 2049 2017)
        in_text = [m for m in _YEAR.finditer(text) if m.start() > 0 and m.group(1) == years[-1].group(1)]
        if in_text:
            cut = min(cut, in_text[-1].start())
    out.title = _tidy(text[:cut])
    return out


def _after(rest: str) -> str:
    """The episode's name after its number: '.Rose.720p' -> 'Rose'."""
    stop = len(rest)
    for pattern in (_JUNK, _YEAR):
        match = pattern.search(rest)
        if match:
            stop = min(stop, match.start())
    name = _tidy(rest[:stop].strip(" -–.")) if rest[:stop].strip(" -–.") else ""
    return name if len(name) > 1 and not name.isdigit() else ""


def _key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", title.lower().replace("&", "and"))


def parse_media(path: Path, root: Optional[Path] = None) -> Media:
    """Movie or episode, title, year, season and episode: from the file name, helped by its folders."""
    file = _parse(path.stem)
    folders = []
    for parent in path.parents:
        if root is not None and (parent == root or parent == parent.parent):
            break
        if root is None and len(folders) >= 2:
            break
        if parent.name and not _PLAIN_FOLDER.match(parent.name.strip()):
            folders.append(_parse(parent.name))
        elif parent.name:
            plain = _parse(parent.name)  # "Season 3": the season, but no title
            if plain.season and file.season is None:
                file.season = plain.season
    folder = next((f for f in folders if f.title), None)

    title, year = file.title, file.year
    season, episode = file.season, file.episode
    if folder:
        generic = not title or _GENERIC.match(path.stem.strip()) or re.fullmatch(r"(?:e|ep|episode)?\s*\d{1,3}", title, re.I)
        if generic:
            title = folder.title
        if year is None and folder.year and _key(folder.title) == _key(title):
            year = folder.year
        if season is None and folder.season is not None:
            season = folder.season
    if episode is None and season is not None:
        # Inside a season folder: "05 - Name.mkv", "e05.mkv", "Episode 5.mkv"
        only = _EPISODE_ONLY.search(_words(path.stem))
        if only:
            episode = int(only.group(1) or only.group(2))
            file.name = file.name or _after(_words(path.stem)[only.end():])
            if folder and (not file.title or re.fullmatch(r"(?:e|ep|episode)?\s*\d{1,3}.*", file.title, re.I) or _EPISODE_ONLY.match(file.title)):
                title = folder.title
    title = title or _tidy(_words(path.stem)) or path.stem
    quality = file.quality or (folder.quality if folder else [])

    if episode is not None:
        season = season or 1
        label = f"{title} · S{season} E{episode}" + (f"–{file.episode_end}" if file.episode_end else "")
        return Media("episode", title, year, season, episode, file.episode_end, quality, file.name, "tv:" + _key(title), label)
    label = f"{title} ({year})" if year else title
    return Media("movie", title, year, None, None, None, quality, "", f"movie:{_key(title)}:{year or ''}", label)
