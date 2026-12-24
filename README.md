<div align="center">

<img src="docs/banner.png" alt="Play Torrent: paste a magnet link, start watching in seconds" width="100%">

<br>

[![CI](https://github.com/snr177/play-torrent/actions/workflows/ci.yml/badge.svg)](https://github.com/snr177/play-torrent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-41d6a8?style=flat)](LICENSE)
![Platforms](https://img.shields.io/badge/macOS%20·%20Windows%20·%20Linux-8b6cff?style=flat)
![Python](https://img.shields.io/badge/Python-3.10%2B-ff9b54?style=flat&logo=python&logoColor=white)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-ffd23f?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/reddysainae)

### A free, open-source torrent player and library that runs on your own computer.

**[Quick start](#-quick-start)** · **[User guide](NAVIGATION.md)** · **[Features](#-features)** · **[How it works](#%EF%B8%8F-how-it-works)** · **[Development](#%EF%B8%8F-development)**

<br>

<img src="docs/screenshots/home.png" alt="The Watch page: paste a magnet link, choose Browser or VLC, press Watch Now" width="92%">

</div>

<br>

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### ▶️ Watch in seconds
Paste a magnet link and press **Watch Now**. Playback starts after a few megabytes. The part you're watching downloads first, and skipping ahead moves the download there too.

### 🎧 Every sound track, every subtitle
Plays in the browser with sound for AC3, E-AC3 and DTS movies, and MKV files too (FFmpeg converts the sound live, the picture is untouched). Subtitles inside the file or next to it are found and switched on by themselves. Or open it in **VLC** with one click.

### 🎬 A library that knows your shows
Videos sort themselves into **Movies** and **TV Shows** from their file and folder names. Every show has its own page with seasons, episode names and the next episode ready to play.

</td>
<td width="50%" valign="top">

### ⬇️ Downloads you control
Live progress, speed and time left, with clear **Pause**, **Resume** and **Stop** buttons (Stop goes away once it's finished; the bin removes or deletes it). Play a video before it finishes. When a download is done, choose to keep sharing it or stop.

### ⌨️ Made for the keyboard
Space, arrows, **F** full screen, **V** subtitles, **A** picture size, **Esc** to leave. Press ⌘V / Ctrl+V anywhere to paste a link. It picks up where you stopped watching.

### 🔒 Private by design
Everything runs on your computer. The server only answers your own computer, other websites can't control it, and nothing is sent anywhere else.

</td>
</tr>
</table>

<table>
<tr>
<td width="50%"><img src="docs/screenshots/library.png" alt="Library with Movies and TV Shows"><p align="center"><b>Library</b>: movies and shows, each with its own poster</p></td>
<td width="50%"><img src="docs/screenshots/show.png" alt="A show's page with seasons and episodes"><p align="center"><b>Show page</b>: seasons, episodes, up next</p></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/player.png" alt="The browser player with subtitles"><p align="center"><b>Player</b>: subtitles, sound tracks, full screen</p></td>
<td width="50%"><img src="docs/screenshots/tour.png" alt="The guided tour"><p align="center"><b>Guided tour</b>: shows newcomers around</p></td>
</tr>
</table>

<div align="center">
<img src="docs/screenshots/downloads.png" alt="Downloads with Play, Pause and Stop buttons" width="92%">
<p><b>Downloads</b>: Play, Pause, Resume and Stop</p>
</div>

<br>

## 🚀 Quick start

You need **Python 3.10 or newer** (3.12 recommended). Two optional helpers make it better:

| Helper | What it adds |
| --- | --- |
| **FFmpeg** | Sound for AC3/DTS movies and MKV playback in the browser, thumbnails, and conversion to MP4/MKV |
| **VLC** | A second player that opens every format |

Node.js is **not** needed: the interface comes ready-built.

<details open>
<summary><b>🍎 macOS</b></summary>

```bash
brew install python@3.12 ffmpeg
brew install --cask vlc

git clone https://github.com/snr177/play-torrent.git
cd play-torrent
python3.12 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py
```

</details>

<details>
<summary><b>🪟 Windows (PowerShell)</b></summary>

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

- If Windows Firewall asks, allow Python on **private networks**, so other people can connect and downloads go faster.
- To start it later, run the last line again, or make a shortcut to `venv\Scripts\python.exe run.py`.

</details>

<details>
<summary><b>🐧 Linux (Ubuntu / Debian)</b></summary>

```bash
sudo apt update
sudo apt install python3 python3-venv git vlc ffmpeg zenity

git clone https://github.com/snr177/play-torrent.git
cd play-torrent
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py
```

- **Fedora:** `sudo dnf install python3 git vlc ffmpeg zenity` (VLC and FFmpeg come from RPM Fusion)
- **Arch:** `sudo pacman -S python git vlc ffmpeg zenity`
- VLC from Flatpak or Snap is found too. `zenity` (or `kdialog` on KDE) shows the folder picker.

</details>

Your browser opens **http://127.0.0.1:8765** and a short tour shows you around. Press **Ctrl+C** in the terminal to quit.

| Option | What it does |
| --- | --- |
| `--no-browser` | Start without opening the browser |
| `--port 9000` | Use another port |

> [!TIP]
> New here? The **[user guide](NAVIGATION.md)** walks through every page and button.

<br>

## ⌨️ Player shortcuts

| Key | Action | Key | Action |
| :---: | --- | :---: | --- |
| <kbd>Space</kbd> / <kbd>K</kbd> | Play / pause | <kbd>F</kbd> | Full screen |
| <kbd>←</kbd> <kbd>→</kbd> | Back / forward 5 seconds | <kbd>A</kbd> | Picture size (fit, fill, 16:9…) |
| <kbd>J</kbd> <kbd>L</kbd> | Back / forward 10 seconds | <kbd>V</kbd> | Next subtitle language |
| <kbd>↑</kbd> <kbd>↓</kbd> | Volume | <kbd>C</kbd> | Subtitles on / off |
| <kbd>M</kbd> | Mute | <kbd>B</kbd> | Next sound track |
| <kbd>Esc</kbd> | Leave full screen, then the player | | |

<br>

## ⚙️ How it works

```mermaid
flowchart LR
    A["🌐 Browser<br/>React + TypeScript"] -- "REST + WebSocket" --> B["🐍 FastAPI<br/>Python"]
    B --> C["🧲 libtorrent"]
    C -- "pieces in playing order" --> B
    B -- "video stream" --> A
    B -- "same stream" --> D["🎦 VLC"]
    B -. "sound converted live" .-> E["🎞️ FFmpeg"]
```

1. **Watch Now** adds the magnet link. When the torrent's details arrive, the largest video is chosen.
2. libtorrent fetches the video's start and end first, then the parts just ahead of where you are. Buffering progress appears live.
3. The browser (or VLC) plays a local stream. Every jump is a range request, which moves the download to that point.
4. When you stop, the video stays in your library or its temporary data is deleted, whichever you chose.

<details>
<summary><b>Project layout</b></summary>

```
run.py                   one command: (re)build the UI if needed, start the server, open the browser
backend/
  main.py                FastAPI app; serves the built UI
  service.py             owns everything; ticks every second and pushes state over WebSocket
  security.py            localhost-only rules and security headers
  api/routes.py          REST + WebSocket API (interactive docs at /api/docs)
  core/engine.py         libtorrent session, saving and restoring torrents
  core/watch.py          Watch Now sessions: buffer, play, keep or delete
  core/streaming.py      range streaming of files that are still downloading
  core/compat.py         format checks and live sound conversion for the browser
  core/media.py          movie or episode, title, season and episode from file and folder names
  core/library.py        library scan and thumbnails
  core/subtitles.py      finds subtitles and serves them as WebVTT
  core/convert.py        FFmpeg conversion jobs
frontend/src/            React app: pages, components, player, guided tour
tests/                   unit tests and end-to-end tests against a real server and a local seeder
```

</details>

<br>

## 🛠️ Development

Changing the interface needs **Node.js 20+**.

```bash
venv/bin/python run.py --dev               # API on :8765   (Windows: venv\Scripts\python)
cd frontend && npm install && npm run dev  # interface with live reload on :5173
venv/bin/python run.py --build             # rebuild frontend/dist, then commit it
venv/bin/python -m unittest discover -s tests -t .
```

The built interface in `frontend/dist` is committed, so people running the app don't need Node.js. CI runs the tests on Windows, macOS and Linux, and fails if `frontend/dist` doesn't match its sources. See [CONTRIBUTING.md](CONTRIBUTING.md); security reports go through [SECURITY.md](SECURITY.md).

<br>

## 📁 Where things are stored

| What | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Library (your videos) | `~/Downloads/TorrentLibrary` | `%USERPROFILE%\Downloads\TorrentLibrary` | `~/Downloads/TorrentLibrary` |
| Settings and saved torrents | `~/Library/Application Support/PlayTorrent` | `%APPDATA%\PlayTorrent` | `~/.local/share/play-torrent` |
| Temporary streams and thumbnails | `~/Library/Caches/PlayTorrent` | `%LOCALAPPDATA%\PlayTorrent\Cache` | `~/.cache/play-torrent` |

You can choose another library folder in Settings. Settings from before the app was renamed (`MacTorrentLibrary`, `TorrentCinema` or `torrent-cinema`) move over by themselves.

<br>

## ☕ Support

Play Torrent is free and always will be. If it saves you time, you can support it:

<a href="https://buymeacoffee.com/reddysainae"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-ffd23f?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>

A ⭐ on the repository helps too.

## ⚖️ Legal

Play Torrent is a general-purpose BitTorrent client. Use it only for content you have the right to download and share, such as public-domain films, Creative Commons media and Linux ISOs. It does not get around DRM or other access controls. You are responsible for following the laws of your country.

## 💜 Credits

The interface (React + TypeScript) was written by [Claude](https://claude.ai), Anthropic's AI assistant, using Claude Code. Fonts: [Chewy](https://fonts.google.com/specimen/Chewy), [Baloo 2](https://fonts.google.com/specimen/Baloo+2) and [Nunito](https://fonts.google.com/specimen/Nunito) (SIL Open Font License), bundled with the app.

## 📄 License

[MIT](LICENSE)
