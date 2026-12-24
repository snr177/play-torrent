"""Bugs that were fixed once and should stay fixed."""
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.core import osutils
from backend.core.convert import Converter, subtitle_options
from tests.helpers import Seeder, make_torrent
from tests.server import TestServer

FILM = 3_000_000


class ServerRegressions(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        self.ti, self.torrent_path = make_torrent(self.root, {"film.mp4": FILM})

    def tearDown(self):
        self._tmp.cleanup()

    def watch(self, server, magnet):
        """Start Watch Now and wait until it can play."""
        session_id = server.client.post("/api/watch", json={"magnet": magnet}).json()["id"]

        def ready():
            session = server.client.get(f"/api/watch/{session_id}").json()
            return session if session.get("phase") == "ready" else None
        session = server.wait(ready, timeout=30)
        self.assertTrue(session, "stream never became ready")
        return session

    def test_watching_again_right_after_stopping_keeps_the_new_data(self):
        seeder = Seeder(self.root, self.ti)
        with TestServer(self.root) as server:
            first = self.watch(server, seeder.magnet)
            server.client.delete(f"/api/watch/{first['id']}")
            again = self.watch(server, seeder.magnet)
            time.sleep(4)  # the first session's delayed cleanup has run
            self.assertEqual(len(server.client.get(again["stream_url"]).content), FILM)

    def test_open_page_keeps_a_paused_video_alive(self):
        seeder = Seeder(self.root, self.ti)
        with TestServer(self.root) as server:
            session = self.watch(server, seeder.magnet)
            server.server.config.app.state.service.watch.idle_timeout = 3
            url = f"/api/watch/{session['id']}"
            for _ in range(6):
                self.assertEqual(server.client.post(url + "/alive").status_code, 200)
                time.sleep(1)
            self.assertEqual(server.client.get(url).status_code, 200)
            # With the page closed it is still cleaned up.
            self.assertTrue(server.wait(lambda: server.client.get(url).status_code == 404, timeout=10))

    def test_starts_when_the_library_drive_is_missing(self):
        blocker = self.root / "unplugged"
        blocker.write_text("a file, so no folder can be made below it")
        with TestServer(self.root) as server:
            pass  # writes the temp settings paths
        server = TestServer(self.root)
        (self.root / "state.json").write_text(json.dumps({"library_dir": str(blocker / "Movies")}))
        with server:
            state = server.client.get("/api/state").json()
            self.assertTrue(state["system"]["library_missing"])
            response = server.client.post("/api/torrents/file", content=self.torrent_path.read_bytes())
            self.assertEqual(response.status_code, 400)
            self.assertIn("folder", response.json()["detail"])
            # The folder comes back by itself once the drive does.
            blocker.unlink()
            self.assertTrue(server.wait(
                lambda: not server.client.get("/api/state").json()["system"]["library_missing"], timeout=15))

    def test_unfinished_downloads_are_not_in_the_library(self):
        with TestServer(self.root) as server:  # nobody seeds yet, so it stays incomplete
            server.client.post("/api/torrents/file", content=self.torrent_path.read_bytes())
            torrent = server.client.get("/api/state").json()["torrents"][0]
            video = Path(torrent["save_path"]) / self.ti.name() / "film.mp4"
            video.parent.mkdir(parents=True, exist_ok=True)
            video.write_bytes(b"partial")
            (self.root / "library" / "own.mp4").write_bytes(b"my own video")

            def names():
                videos = server.client.get("/api/library", params={"refresh": "true"}).json()["videos"]
                return {v["name"] for v in videos}
            self.assertTrue(server.wait(lambda: names() == {"own.mp4"}, timeout=10), names())


class ConvertRegressions(unittest.TestCase):
    def test_subtitle_tracks_fit_the_format(self):
        codecs = ["hdmv_pgs_subtitle", "subrip", "mov_text"]
        self.assertEqual(subtitle_options(codecs, ".mp4"),
                         ["-map", "0:s:1", "-c:s:0", "mov_text", "-map", "0:s:2", "-c:s:1", "mov_text"])
        self.assertEqual(subtitle_options(codecs, ".mkv"),
                         ["-map", "0:s:0", "-c:s:0", "copy", "-map", "0:s:1", "-c:s:1", "copy",
                          "-map", "0:s:2", "-c:s:2", "srt"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_ten_bit_video_with_subtitles_converts(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            (root / "s.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
            source = root / "in.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=320x240", "-i", str(root / "s.srt"),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p10le", "-c:s", "mov_text", str(source)], check=True)
            for extension, subtitle in (("mp4", "mov_text"), ("mkv", "subrip")):
                converter = Converter()
                job = converter.start(source, extension, False)
                deadline = time.time() + 30
                while converter.busy and time.time() < deadline:
                    time.sleep(0.05)
                self.assertEqual(job.state, "done", job.error)
                out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,pix_fmt", "-of", "json",
                                      str(job.output)], capture_output=True, text=True).stdout
                streams = json.loads(out)["streams"]
                self.assertEqual(streams[0]["pix_fmt"], "yuv420p")
                self.assertEqual(streams[1]["codec_name"], subtitle)


class FolderPickerRegressions(unittest.TestCase):
    @unittest.skipUnless(osutils.NAME == "windows", "Windows only")
    def test_accented_folder_names_survive(self):
        real = osutils._powershell
        fake = "Write-Output ('C:\\Vid' + [char]0xE9 + 'os ' + [char]0x65E5)"
        with mock.patch.object(osutils, "_powershell", lambda script: real(fake)):  # no dialog
            self.assertEqual(osutils.choose_folder(Path("C:/")), "C:\\Vid\u00e9os \u65e5")

    def test_quotes_in_the_folder_name_stay_data(self):
        # ' " and ’ (PowerShell also ends a '...' string at ’) must never reach the script text.
        start = Path("/films/Reddy\u2019s \"best\" 'movies'; calc")
        for name in ("windows", "macos"):
            with mock.patch.object(osutils, "NAME", name), \
                    mock.patch.object(osutils.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, stdout="/chosen\n")
                self.assertEqual(osutils.choose_folder(start), "/chosen")
                command, kwargs = run.call_args.args[0], run.call_args.kwargs
                script = " ".join(part for part in command if part != str(start))
                self.assertNotIn("Reddy", script, name)
                passed = (kwargs.get("env") or {}).get("TC_PICKER_START") if name == "windows" else command[-1]
                self.assertEqual(passed, str(start), name)


if __name__ == "__main__":
    unittest.main()
