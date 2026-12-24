<div align="center">

<img src="docs/banner.png" alt="Play Torrent" width="100%">

# 🧭 User guide

**Everything Play Torrent can do, page by page.**

[Start](#1-start-and-the-guided-tour) · [Sidebar](#2-the-sidebar) · [Watch](#3-watch-paste-and-play) · [Player](#4-the-player) · [Downloads](#5-downloads) · [Library](#6-library) · [Show pages](#7-show-pages) · [Settings](#8-settings) · [Problems](#9-if-something-goes-wrong)

</div>

---

## 1. Start and the guided tour

Start the app (see [Quick start](README.md#-quick-start)) and your browser opens **http://127.0.0.1:8765**.

The first time, a **guided tour** lights up each part of the screen and explains it in nine short steps. It moves between pages by itself.

| In the tour | Do this |
| --- | --- |
| Next step | <kbd>→</kbd>, <kbd>Enter</kbd> or **Next** |
| Step back | <kbd>←</kbd> or **Back** |
| Close it | <kbd>Esc</kbd>, **Skip** or **✕** |
| See it again | **Settings → Guided tour → Show the tour** |

<img src="docs/screenshots/tour.png" alt="The guided tour lighting up the magnet link box" width="100%">

---

## 2. The sidebar

The sidebar is always on the left. The coloured highlight slides to the page you're on.

| Item | Colour | What's there |
| --- | --- | --- |
| **Watch** | pink | Paste a link and start watching. Continue watching and recently added. |
| **Downloads** | mint | Everything you're downloading, with Pause, Resume and Stop. |
| **Library** | violet | Your finished videos, as Movies and TV Shows. |
| **Settings** | peach | Library folder, what is kept, sharing, tools, the tour. |

At the bottom: the total download ↓ and upload ↑ speed right now.

---

## 3. Watch: paste and play

<img src="docs/screenshots/home.png" alt="The Watch page" width="100%">

### Add something

There are three ways:

1. **Paste a magnet link** in the big box. The box gives a little "gulp" when the link is valid.
2. Press <kbd>⌘V</kbd> (Mac) or <kbd>Ctrl V</kbd> (Windows, Linux) **anywhere** in the app. The link goes straight into the box.
3. **Drop a `.torrent` file** anywhere on the window, or press **.torrent file** to pick one.

### Choose where it plays

| Choice | Best for |
| --- | --- |
| **Browser** | Watching right in the page, with subtitles, every sound track and keyboard shortcuts. |
| **VLC** | Opening it in VLC instead. VLC plays every format. Shown greyed out until VLC is installed. |

The app remembers your choice.

### Watch Now or Download

| Button | What happens |
| --- | --- |
| **▶ Watch Now** | Starts playing after a few megabytes. The part you're watching downloads first. |
| **Download** | Saves the whole torrent to your library. Follow it on the **Downloads** page. |

While a video gets ready you'll see a round loading circle. Then it plays.

**When you stop watching** (the **Stop watching** button, or closing VLC) you choose:

- **Keep in Library**: it carries on downloading into your library.
- **Delete**: the temporary data is removed.

If **Settings → Keep videos I watch** is on, videos you watch are always kept.

### Also on this page

- **Download finished**: when a download completes, a card asks whether to **Stop sharing** or **Keep sharing** it (see [Sharing](#sharing-after-a-download-finishes)).
- **Continue watching**: videos you stopped part-way, with how much is left. Click to carry on.
- **Recently added**: the newest movies and shows in your library. A show opens its own page.

---

## 4. The player

<img src="docs/screenshots/player.png" alt="The player with subtitles" width="100%">

Move the mouse over the video to show the controls. They hide again while it plays.

### Controls

| Control | What it does |
| --- | --- |
| ▶ / ❚❚ | Play or pause (or click the video) |
| ↺ ↻ | 5 seconds back / forward |
| 🔊 | Volume and mute |
| Timeline | Click or drag to jump anywhere. The download follows. |
| 💬 | Subtitles on / off |
| ⚙ | Settings menu: subtitles, sound track, picture size, speed (0.75× to 2×), shortcuts |
| ⛶ | Full screen |

### Keyboard

| Key | Action | Key | Action |
| :---: | --- | :---: | --- |
| <kbd>Space</kbd> / <kbd>K</kbd> | Play / pause | <kbd>F</kbd> | Full screen |
| <kbd>←</kbd> <kbd>→</kbd> | 5 seconds back / forward | <kbd>A</kbd> | Picture size |
| <kbd>J</kbd> <kbd>L</kbd> | 10 seconds back / forward | <kbd>V</kbd> | Next subtitle language |
| <kbd>↑</kbd> <kbd>↓</kbd> | Volume | <kbd>C</kbd> | Subtitles on / off |
| <kbd>M</kbd> | Mute | <kbd>B</kbd> | Next sound track |

### Leaving with Esc

- In **full screen**, <kbd>Esc</kbd> leaves full screen.
- Not in full screen, <kbd>Esc</kbd> leaves the player: back to the **Library**, or to **Watch** for Watch Now.
- If the ⚙ menu is open, <kbd>Esc</kbd> closes the menu first.

### Subtitles

- Subtitles **inside the video** and subtitle files **next to it** (`.srt`, `.vtt`, `.ass`, `.ssa`) are found and switched on by themselves.
- Pick another language with <kbd>V</kbd> or the ⚙ menu. Extra languages sit under **More languages**.
- Have your own subtitle file? **Drop it on the window** while a video plays, or use **Load a subtitle file…** in the menu.

### Sound tracks

Movies with several languages or commentary list them under ⚙ → **Sound track**, or press <kbd>B</kbd>.

> [!NOTE]
> Browsers can't play AC3, E-AC3 or DTS sound, which many movies use. With **FFmpeg** installed, the app converts the sound while you watch (the picture isn't changed), so every movie has sound. MKV files play the same way.

### Picture size

Press <kbd>A</kbd> to cycle: **Fit** → **Fill screen** → **Stretch** → **16:9** → **4:3** → **21:9**.

### Picking up where you left off

The player remembers where you stopped. Open the video again and it carries on from there, and **Continue watching** shows it on the Watch page. Videos watched to the end are marked as watched.

---

## 5. Downloads

<img src="docs/screenshots/downloads.png" alt="Downloads" width="100%">

Each download shows its progress, size, speed ↓ ↑, time left and how many people it's connected to. The coloured stripe on the left shows its state:

| Stripe | State |
| --- | --- |
| blue | Downloading |
| green | Finished (sharing, or stopped) |
| yellow | Paused |
| red | Something went wrong |

### Buttons

| Button | What it does |
| --- | --- |
| **▶ Play** | Watch it now, even while it's still downloading. With several videos, pick one first. |
| **❚❚ Pause** (yellow) | Pause the download. On a finished one, this stops sharing. |
| **▶ Resume** (green) | Carry on downloading. Reads **Share again** on a finished one, or **Retry** after an error. |
| **■ Stop** | Only while downloading. Stop it and remove it from the list. You choose what happens to the files (below). |
| 🗑 | Delete it: **Move to Trash** (Recycle Bin on Windows) or **Delete permanently**. On a finished download it can also **Remove, keep the video**. |
| 📁 | Show the files in Finder / Explorer / your file manager. |

**Stop** (or 🗑 on a finished download) asks first:

| While downloading | When finished |
| --- | --- |
| **Stop, keep what downloaded** | **Remove, keep the video** |
| **Move to Trash** | **Move to Trash** |
| **Delete permanently** | **Delete permanently** |

**Move to Trash** moves the download's whole folder to the Trash, where you can put it back. **Delete permanently** removes only the torrent's own files, for good. Converted copies or subtitles you added stay.

> [!TIP]
> Want to carry on later? Use **Pause**, not Stop.

Things you only watched with **Watch Now** are hidden here. Press **Show … from Watch Now** at the top to see them.

### Sharing after a download finishes

A finished torrent keeps **sharing** with other people. That's why the speed still moves after it reaches 100%. You can:

- press **Stop sharing** on the **Download finished** card (Watch page), or **Pause** here;
- turn on **Settings → Stop sharing when a download finishes** to always stop by itself.

---

## 6. Library

<img src="docs/screenshots/library.png" alt="Library" width="100%">

Every video in your library folder appears here. The app reads the **file and folder names** to tell movies from episodes, and finds the title, year, season and episode. For example, a folder `Night.Harbor.S02.1080p` holding `e05.mkv` becomes **Night Harbor, season 2, episode 5**. Your files are never moved or renamed.

### Finding things

| Tool | What it does |
| --- | --- |
| **All · Movies · TV Shows** | Show everything, or one kind |
| 🔍 **Search titles** | Find by title, file name or episode name |
| **Newest / Name / Largest** | Sort |
| ⟳ | Scan the folder again (after you add files by hand) |

### Posters

Each title gets its own **poster**: its own colour and shape, the title, a frame from the video, and quality badges (4K, 1080p, HDR, WEB, Blu-ray). A bar along the bottom shows how far you've watched.

### A movie

Click a movie poster to open its details on the right (double-click to play straight away):

- **Play** or **Continue from …**
- **Play in VLC**
- **Show in Finder** (Explorer / file manager)
- **Convert**: make an MP4 or MKV copy that plays anywhere. Choose **High quality** for the best picture. The original isn't changed.
- **Delete…**: see below.

### Deleting

Point at any poster (in the Library or on the Watch page) and press the 🗑 in its corner, or use **Delete…** in a movie's details. On a show's page there's **Delete show…**, **Delete season…**, and a 🗑 on each episode.

| Choice | What happens |
| --- | --- |
| **Move to Trash** | Goes to the Trash (Recycle Bin on Windows). You can put it back from there. |
| **Delete permanently** | Gone for good. |
| **Also delete the whole folder** | Tick it to remove the video's folder with everything else in it (extras, subtitles, converted copies). |

If the video is still in **Downloads**, it is removed from there too (or, for a pack with several videos, it just stops downloading the one you deleted).

---

## 7. Show pages

<img src="docs/screenshots/show.png" alt="A show's page" width="100%">

Click a show's poster to open its page.

- The big button plays the **next episode**: the one you're part-way through, or the one after the last you finished.
- **Season tabs** switch between seasons.
- In the list, **Up next** marks the next episode, a ✓ marks the ones you've watched, and a bar shows how far you got. Episode names appear when the file names include them.
- On each episode: **play** (click its picture), **VLC**, **show in folder**, and **ⓘ** for details and conversion.

---

## 8. Settings

| Setting | What it does |
| --- | --- |
| **Library folder** | Where downloads and kept videos go. **Choose…** opens a folder picker, or type a path. |
| **Keep videos I watch in my library** | On: everything you watch is saved like a download. Off: Watch Now is temporary and deleted when you stop. |
| **Stop sharing when a download finishes** | Finished downloads stop sharing by themselves. |
| **Players and tools** | Shows whether VLC and FFmpeg are installed, and the command to install them if not. |
| **Guided tour** | **Show the tour** runs the walkthrough again. |

---

## 9. If something goes wrong

| Problem | Try this |
| --- | --- |
| No sound in the browser | Install **FFmpeg** (see [Quick start](README.md#-quick-start)) and restart the app. Or press **Open in VLC**. |
| "Your browser can't play this format" | Install FFmpeg, or use **Open in VLC**. |
| The VLC button is grey | Install VLC, then restart the app. |
| The loading circle never finishes | The torrent may have few people sharing it. Give it a minute, or try another link. |
| Slow downloads on Windows | Allow Python through Windows Firewall on **private networks**. |
| "Port 8765 is busy" | The app is already running (open http://127.0.0.1:8765), or start with `--port 9000`. |
| "Your library folder can't be reached" | Reconnect the drive, or choose another folder in **Settings**. |
| A show is split in two, or an episode looks like a movie | The file name has no season/episode. Rename it like `Show Name S01E02.mkv`, then press ⟳ in the Library. |

---

## 10. Privacy

- Everything runs **on your computer**. The app's page and server are only reachable from your own computer.
- Other websites can't control it, and video links need a secret key that changes every time the app starts.
- Nothing is sent anywhere except the normal BitTorrent traffic for what you download and share.

<div align="center">

<br>

**Enjoy the show 🍿**

[Back to the README](README.md)

</div>
