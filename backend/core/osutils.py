"""Everything that differs between macOS, Windows and Linux lives here.

- where the app keeps its data and cache,
- where VLC is installed and how to start it,
- how to show a file in Finder / Explorer / the Linux file manager,
- the native "choose folder" dialog,
- install commands shown to the user.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

HOME = Path.home()

if sys.platform == "darwin":
    NAME = "macos"
elif sys.platform.startswith("win"):
    NAME = "windows"
else:
    NAME = "linux"

FILE_MANAGER = {"macos": "Finder", "windows": "Explorer", "linux": "file manager"}[NAME]

# Value find_vlc() returns when VLC is only available as a Flatpak (Linux).
FLATPAK_VLC = "flatpak:org.videolan.VLC"


def _data_dirs(names: tuple[str, str, str]) -> tuple[Path, Path]:
    mac, windows, linux = names
    if NAME == "macos":
        return HOME / "Library" / "Application Support" / mac, HOME / "Library" / "Caches" / mac
    if NAME == "windows":
        roaming = Path(os.environ.get("APPDATA") or HOME / "AppData" / "Roaming")
        local = Path(os.environ.get("LOCALAPPDATA") or HOME / "AppData" / "Local")
        return roaming / windows, local / windows / "Cache"
    data = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share")
    cache = Path(os.environ.get("XDG_CACHE_HOME") or HOME / ".cache")
    return data / linux, cache / linux


# Folder names: now, and from before the app was called Play Torrent.
DATA_NAMES = ("PlayTorrent", "PlayTorrent", "play-torrent")
OLD_DATA_NAMES = ("MacTorrentLibrary", "TorrentCinema", "torrent-cinema")


def data_dirs() -> tuple[Path, Path]:
    """(support_dir, cache_dir) following each platform's conventions."""
    return _data_dirs(DATA_NAMES)


def move_old_data() -> None:
    """Move settings, saved torrents and caches from the folders the app used before its new
    name, so nothing is lost. Does nothing once the new folders exist."""
    for old, new in zip(_data_dirs(OLD_DATA_NAMES), _data_dirs(DATA_NAMES)):
        if old.is_dir() and not new.exists():
            try:
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(new))
            except OSError:
                pass  # left where it is; the app starts with fresh settings


def downloads_dir() -> Path:
    """The user's Downloads folder (XDG-aware on Linux)."""
    if NAME == "linux":
        try:
            out = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=3)
            path = Path(out.stdout.strip())
            if out.returncode == 0 and path.is_absolute() and path != HOME:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    return HOME / "Downloads"


def vlc_candidates() -> list[Path]:
    if NAME == "macos":
        return [Path("/Applications/VLC.app/Contents/MacOS/VLC"),
                HOME / "Applications" / "VLC.app" / "Contents" / "MacOS" / "VLC"]
    if NAME == "windows":
        roots = [os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"),
                 os.environ.get("LOCALAPPDATA") and str(Path(os.environ["LOCALAPPDATA"]) / "Programs")]
        return [Path(root) / "VideoLAN" / "VLC" / "vlc.exe" for root in roots if root]
    return [Path("/usr/bin/vlc"), Path("/snap/bin/vlc"), Path("/usr/local/bin/vlc")]


_flatpak_checked: Optional[tuple[float, bool]] = None


def _flatpak_has_vlc() -> bool:
    """Asking Flatpak is slow and the UI asks every second, so remember the answer for a minute."""
    global _flatpak_checked
    if _flatpak_checked is None or time.monotonic() - _flatpak_checked[0] > 60:
        try:
            found = subprocess.run(["flatpak", "info", "org.videolan.VLC"],
                                   capture_output=True, timeout=5).returncode == 0
        except (OSError, subprocess.SubprocessError):
            found = False
        _flatpak_checked = (time.monotonic(), found)
    return _flatpak_checked[1]


def find_vlc() -> Optional[str]:
    for candidate in vlc_candidates():
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("vlc")
    if found:
        return found
    if NAME == "linux" and shutil.which("flatpak") and _flatpak_has_vlc():
        return FLATPAK_VLC
    return None


def vlc_command(vlc: str) -> list[str]:
    if vlc == FLATPAK_VLC:
        return ["flatpak", "run", "org.videolan.VLC"]
    return [vlc]


def _spawn(command: list[str]):
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_folder(path: Path):
    """Open a folder in the platform's file manager."""
    if NAME == "macos":
        _spawn(["open", str(path)])
    elif NAME == "windows":
        os.startfile(str(path))  # type: ignore[attr-defined]  # Windows only
    else:
        _spawn(["xdg-open", str(path)])


def reveal(path: Path):
    """Show a file selected in its folder."""
    if NAME == "macos":
        _spawn(["open", "-R", str(path)])
    elif NAME == "windows":
        _spawn(["explorer", f"/select,{path}"])
    else:
        # Most Linux file managers support this D-Bus call; fall back to opening the folder.
        uri = path.resolve().as_uri()
        try:
            result = subprocess.run(
                ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                 "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                 f"array:string:{uri}", "string:"],
                capture_output=True, timeout=5,
            )
            if result.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
        open_folder(path.parent)


def folder_picker_available() -> bool:
    if NAME in ("macos", "windows"):
        return True
    return bool(shutil.which("zenity") or shutil.which("kdialog"))


def _powershell(script: str) -> list[str]:
    # PowerShell writes in the console's old code page by default, which garbles accented names.
    utf8 = "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false;"
    return ["powershell", "-NoProfile", "-STA", "-Command", utf8 + script]


def choose_folder(start: Path, prompt: str = "Choose the library folder") -> Optional[str]:
    """Show the native folder dialog (blocking). None if cancelled or unavailable.

    The folder and prompt are passed as data (arguments / environment), never pasted into the
    script, so a folder name with quotes (' " or ’) can't break or change it."""
    env = None
    if NAME == "macos":
        command = ["osascript",
                   "-e", "on run argv",
                   "-e", "POSIX path of (choose folder with prompt (item 1 of argv) "
                         "default location (POSIX file (item 2 of argv)))",
                   "-e", "end run",
                   prompt, str(start)]
    elif NAME == "windows":
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
            "$d.Description = $env:TC_PICKER_PROMPT;"
            "$d.SelectedPath = $env:TC_PICKER_START;"
            "$d.ShowNewFolderButton = $true;"
            "$f = New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
            "if ($d.ShowDialog($f) -eq 'OK') { Write-Output $d.SelectedPath }"
        )
        command = _powershell(ps)
        env = {**os.environ, "TC_PICKER_PROMPT": prompt, "TC_PICKER_START": str(start)}
    elif shutil.which("zenity"):
        command = ["zenity", "--file-selection", "--directory", f"--title={prompt}", f"--filename={start}/"]
    elif shutil.which("kdialog"):
        command = ["kdialog", "--getexistingdirectory", str(start), "--title", prompt]
    else:
        return None
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    except OSError:
        return None
    chosen = result.stdout.strip()
    return chosen if result.returncode == 0 and chosen else None


INSTALL_HINTS = {
    "macos": {"vlc": "brew install --cask vlc", "ffmpeg": "brew install ffmpeg"},
    "windows": {"vlc": "winget install VideoLAN.VLC", "ffmpeg": "winget install Gyan.FFmpeg"},
    "linux": {"vlc": "sudo apt install vlc", "ffmpeg": "sudo apt install ffmpeg"},
}[NAME]
