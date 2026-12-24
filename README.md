<div align="center">

# 🎬 Play Torrent

**Paste a magnet link and start watching in seconds, in your browser or in VLC.**
A free, open-source torrent player and library for **macOS, Windows and Linux**, built with FastAPI, React and libtorrent.

[![CI](https://github.com/snr177/play-torrent/actions/workflows/ci.yml/badge.svg)](https://github.com/snr177/play-torrent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/reddysainae)

<img src="docs/screenshots/watch.png" alt="Watch page" width="860">

</div>

## Features

- **▶ Watch Now**: playback starts after a few megabytes. Only the video you're watching is fetched first, and skipping ahead jumps the download to that point.
- **Browser or VLC**: videos play right in the page, with a full player (seek anywhere, sound tracks, speed, keyboard shortcuts). Browsers can't play the AC3, E-AC3 or DTS sound most movies have, so with FFmpeg installed the app converts the sound on the fly (the picture is copied, not re-encoded). MKV files play in the browser the same way. VLC plays everything, one click away.
- **Subtitles**: subtitle files in the torrent or next to a video (`.srt`, `.vtt`, `.ass`) and subtitles built into MKV/MP4 files are found and turned on automatically. Pick another language, or turn them off, from the player.
- **Keyboard**: Space play/pause · ←/→ 5 seconds · J/L 10 seconds · ↑/↓ volume · F full screen · M mute · C subtitles.
- **Keep or don't**: videos you watch are saved to your library, or turn that off in Settings so they're deleted when you stop.
- **Downloads**: only what you chose to download (Watch Now shows just the video, no download numbers). Live progress, speeds, time left, peers and seeds. Pause and resume, play before a download finishes, and remove with or without the files. Downloads come back after a restart.
- **Library**: thumbnail grid, search, sorting, play anywhere, Show in Finder, and FFmpeg conversion to MP4/MKV that never touches the original.
- **Easy to use**: drop `.torrent` files on the window, press ⌘V / Ctrl+V anywhere to paste a magnet link, and get notified when a download finishes.
- **Private**: everything runs on your computer. The server accepts connections only from your own computer.

<table>
  <tr>
    <td><img src="docs/screenshots/downloads.png" alt="Downloads"></td>
    <td><img src="docs/screenshots/library.png" alt="Library"></td>
  </tr>
</table>

## Quick start

You only need **Python 3.10+** (3.12 recommended). **VLC** and **FFmpeg** are optional: VLC plays every format, and FFmpeg gives browser playback its sound for AC3/DTS movies, plays MKV in the browser, and makes thumbnails and conversions. **Node.js isn't needed**, because the interface comes prebuilt. You only need it if you change the frontend (see [Development](#development)).

### macOS

```bash
brew install python@3.12 ffmpeg
brew install --cask vlc

git clone https://github.com/snr177/play-torrent.git
cd play-torrent
python3.12 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py
```

### Windows (PowerShell)

```powershell
winget install Python.Python.3.12 Git.Git
winget install VideoLAN.VLC Gyan.FFmpeg        # optional
# close and reopen PowerShell so the new commands are found

git clone https://github.com/snr177/play-torrent.git
cd play-torrent
py -3.12 -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python run.py
```

- If Windows Firewall asks, allow Python on **private networks**, so peers can connect and downloads go faster.
- To start it later, double-click a shortcut to `venv\Scripts\python.exe run.py`, or run the last line again.

### Linux (Ubuntu / Debian)

```bash
sudo apt update
sudo apt install python3 python3-venv git vlc ffmpeg zenity

git clone https://github.com/snr177/play-torrent.git
cd play-torrent
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py
```

- **Fedora:** `sudo dnf install python3 git vlc ffmpeg zenity` (VLC and FFmpeg come from RPM Fusion).
- **Arch:** `sudo pacman -S python git vlc ffmpeg zenity`
- VLC from Flatpak (`flatpak install flathub org.videolan.VLC`) or Snap is detected too.
- `zenity` (or `kdialog` on KDE) powers the "Choose…" folder dialog. Without it, type the folder path in Settings.

### Then

Your browser opens at **http://127.0.0.1:8765**. Press **Ctrl+C** in the terminal to quit.

| | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Start | `venv/bin/python run.py` | `venv\Scripts\python run.py` | `venv/bin/python run.py` |
| Don't open the browser | add `--no-browser` | add `--no-browser` | add `--no-browser` |
| Use another port | add `--port 9000` | add `--port 9000` | add `--port 9000` |

## Usage

1. **Watch something:** paste a magnet link on the **Watch** page (or press ⌘V / Ctrl+V anywhere), choose **Browser** or **VLC**, and press **Watch Now**. Buffering progress appears, then the video plays.
2. **Keep it or not:** with **Settings → Keep videos I watch in my library** on (the default), the video is saved like a download. Turn it off to make Watch Now temporary. When you stop, you can choose **Keep in Library** or **Delete**.
3. **Download:** press **Download** instead of Watch Now, or drop a `.torrent` file anywhere on the window. On the **Downloads** page you can pause, resume, remove, open the folder, or **Play** while it's still downloading.
4. **Library:** every video in your library folder, with thumbnails. Play it in the page or in VLC, show it in Finder / Explorer / your file manager, or convert it to MP4/MKV.

Browsers play MP4, M4V, MOV and WebM (H.264/AAC). MKV, HEVC and AC3 audio need VLC; the player offers **Open in VLC** when the browser can't play a file.

## How it works

```
Browser (React + TypeScript)  ──REST + WebSocket──▶  FastAPI (Python)  ──▶  libtorrent
        ▲   <video>                                         │
        └────────── /stream/<token>/film.mp4 ◀──────────────┘  ◀── VLC reads the same URL
```

1. `POST /api/watch` adds the magnet link. When the torrent's info arrives, the app picks the largest video.
2. libtorrent downloads the video's start and its last piece first. The UI shows buffering progress live over a WebSocket.
3. The browser or VLC plays `/stream/<token>/…`. Every seek is an HTTP Range request that moves the download priority to that position.
4. When you stop, the video stays in your library, or its temporary data is deleted, depending on your setting.

### Project layout

```
run.py                   one command to build the UI, start the server and open the browser
backend/
  main.py                FastAPI app; serves the built UI
  service.py             owns everything; ticks every second and pushes state over WebSocket
  security.py            localhost-only rules
  api/routes.py          REST + WebSocket API (interactive docs at /api/docs)
  core/engine.py         libtorrent session, saving and restoring torrents
  core/watch.py          watch sessions: buffer → play → keep or delete
  core/streaming.py      Range streaming of files that are still downloading
  core/library.py        library scan and thumbnails
  core/convert.py        FFmpeg conversion jobs
  core/compat.py         checks a video's formats; live sound conversion for browser playback
  core/subtitles.py      finds subtitles and serves them as WebVTT
frontend/src/            React app: pages, components, WebSocket store
tests/                   unit tests and end-to-end tests against a real server with a local seeder
```

## Development

Changing the interface needs **Node.js 20+** (`brew install node`, `winget install OpenJS.NodeJS.LTS`, or [nodejs.org](https://nodejs.org)).

```bash
venv/bin/python run.py --dev              # API on :8765  (Windows: venv\Scripts\python)
cd frontend && npm install && npm run dev # UI with live reload on :5173
venv/bin/python run.py --build            # rebuild frontend/dist, then commit it
venv/bin/python -m unittest discover -s tests -t .
```

The built interface in `frontend/dist` is committed, so users don't need Node.js. If you edit the frontend, `run.py` rebuilds it automatically (when Node is installed), or run `--build`. CI fails if `frontend/dist` doesn't match the sources.

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports go through [SECURITY.md](SECURITY.md).

## Where things are stored

| What | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Library (downloads) | `~/Downloads/TorrentLibrary` | `%USERPROFILE%\Downloads\TorrentLibrary` | `~/Downloads/TorrentLibrary` |
| Settings and saved torrents | `~/Library/Application Support/PlayTorrent` | `%APPDATA%\PlayTorrent` | `~/.local/share/play-torrent` |
| Temporary streams and thumbnails | `~/Library/Caches/PlayTorrent` | `%LOCALAPPDATA%\PlayTorrent\Cache` | `~/.cache/play-torrent` |

You can change the library folder in Settings. Settings from before the app was renamed (folders named `MacTorrentLibrary`, `TorrentCinema` or `torrent-cinema`) are moved over automatically.

## Support

Play Torrent is free and always will be. If it's useful to you, you can support its development:

<a href="https://buymeacoffee.com/reddysainae"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>

⭐ Starring the repository helps too.

## Legal

Play Torrent is a general-purpose BitTorrent client, like any other. Use it only for content you have the right to download and share, such as public-domain films, Creative Commons media and Linux ISOs. It does not get around DRM or other access controls. You are responsible for complying with the laws of your country.

## Credits

The frontend (React + TypeScript interface) was written by [Claude](https://claude.ai), Anthropic's AI assistant, using Claude Code.

## License

[MIT](LICENSE)
