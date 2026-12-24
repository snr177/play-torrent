"""Browser sound fix: a video with AC3 sound (no sound in browsers) is converted to AAC."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import httpx
import libtorrent as lt

from backend.core import compat
from tests.helpers import Seeder
from tests.server import TestServer
from tests.test_api import session_of


def has_encoders(*names: str) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None or shutil.which("ffprobe") is None:
        return False
    listed = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return all(f" {name} " in listed for name in names)


def codecs(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "json", str(path)],
        capture_output=True, check=True,
    )
    return {s["codec_type"]: s["codec_name"] for s in json.loads(out.stdout)["streams"]}


class DescribeTests(unittest.TestCase):
    def test_decides_when_the_browser_needs_help(self):
        mp4_aac = {"duration": 60.0, "video": "h264", "audio": [{"index": 0, "codec": "aac"}]}
        self.assertFalse(compat.describe(mp4_aac, ".mp4")["needs_compat"])
        ac3 = {**mp4_aac, "audio": [{"index": 0, "codec": "ac3"}]}
        self.assertEqual(compat.describe(ac3, ".mp4")["reason"], "Browsers can't play AC3 sound")
        self.assertTrue(compat.describe(mp4_aac, ".mkv")["needs_compat"])
        self.assertTrue(compat.describe({**mp4_aac, "video": "mpeg4"}, ".mp4")["needs_compat"])
        self.assertFalse(compat.describe(None, ".mp4")["known"])

    def test_copies_the_picture_and_converts_only_the_sound(self):
        command = compat.build_command("ffmpeg", "in.mkv", 90, 1, "h264")
        self.assertEqual(command[command.index("-ss") + 1], "90.000")
        self.assertEqual(command[command.index("-c:v") + 1], "copy")
        self.assertIn("0:a:1?", command)
        self.assertEqual(command[command.index("-c:a") + 1], "aac")
        self.assertNotIn("-ss", compat.build_command("ffmpeg", "in.mkv", 0, 0, "h264"))
        self.assertIn("hvc1", compat.build_command("ffmpeg", "in.mkv", 0, 0, "hevc"))
        self.assertIn("libx264", compat.build_command("ffmpeg", "in.avi", 0, 0, "mpeg4"))


@unittest.skipUnless(has_encoders("libx264", "ac3", "aac"), "needs FFmpeg with libx264, ac3 and aac")
class AudioFixTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        folder = self.root / "seed" / "AC3 Film"
        folder.mkdir(parents=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25",
             "-f", "lavfi", "-i", "sine=frequency=440", "-t", "12", "-c:v", "libx264", "-g", "25",
             "-c:a", "ac3", str(folder / "film.mp4")],
            check=True,
        )
        ct = lt.create_torrent(lt.list_files(str(folder)), 16384)
        lt.set_piece_hashes(ct, str(self.root / "seed"))
        self.seeder = Seeder(self.root, lt.torrent_info(lt.bencode(ct.generate())))

    def tearDown(self):
        del self.seeder
        self._tmp.cleanup()

    def test_ac3_sound_is_converted_for_the_browser(self):
        with TestServer(self.root / "app") as server:
            response = server.client.post("/api/watch", json={"magnet": self.seeder.magnet, "player": "browser"})
            self.assertEqual(response.status_code, 200, response.text)
            session_id = response.json()["id"]
            self.assertTrue(server.wait(lambda: (s := session_of(server, session_id)) and s["phase"] == "ready"))

            info = server.client.get(f"/api/watch/{session_id}/probe").json()
            self.assertTrue(info["needs_compat"])
            self.assertEqual(info["audio"][0]["codec"], "ac3")
            self.assertEqual(info["video"], "h264")
            self.assertAlmostEqual(info["duration"], 12, delta=0.5)

            # Start 5 seconds in, like a seek. The result must be AAC sound with the picture copied.
            converted = httpx.get(server.url + info["compat_url"], params={"start": 5}, timeout=120)
            self.assertEqual(converted.status_code, 200)
            self.assertEqual(converted.headers["content-type"], "video/mp4")
            out = self.root / "converted.mp4"
            out.write_bytes(converted.content)
            self.assertEqual(codecs(out), {"video": "h264", "audio": "aac"})
            seconds = float(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                capture_output=True, text=True, check=True).stdout)
            self.assertAlmostEqual(seconds, 7, delta=1.5)

            # A wrong token gets nothing.
            self.assertEqual(httpx.get(server.url + "/compat/not-a-token").status_code, 404)


def packet_times(path: Path, stream: str) -> list[float]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    return sorted(float(t) for t in out)


@unittest.skipUnless(has_encoders("libx264", "ac3", "aac"), "needs FFmpeg with libx264, ac3 and aac")
class SyncTests(unittest.TestCase):
    """Starting between key frames (a seek) must keep sound and picture together.

    Key frames here are 3 s apart, like many films. The picture can only start at one, so the
    stream starts there, sound included, and says where that is (X-Stream-Start).
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        self.film = self.root / "app" / "library" / "Sync Test.mkv"
        self.film.parent.mkdir(parents=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25",
             "-f", "lavfi", "-i", "sine=frequency=440", "-t", "20", "-c:v", "libx264", "-g", "75",
             "-bf", "2", "-c:a", "ac3", str(self.film)],
            check=True,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_sound_and_picture_start_together(self):
        begins = compat.stream_start(str(self.film), 7.5)
        self.assertIn(round(begins, 2), {0.0, 3.0, 6.0})  # a key frame at or before 7.5 s
        out = self.root / "seek.mp4"
        command = compat.build_command(compat.ffmpeg_path(), str(self.film), 7.5, 0, "h264")
        subprocess.run(command[:-1] + [str(out)], check=True)
        video, audio = packet_times(out, "v:0"), packet_times(out, "a:0")
        self.assertLess(abs(video[0] - audio[0]), 0.1, "sound and picture start apart")
        gaps = [b - a for a, b in zip(audio, audio[1:])]
        self.assertLess(max(gaps), 0.1, "a hole in the sound")
        # The stream covers from `begins` to the end: so `begins` is where its zero is.
        self.assertAlmostEqual(video[-1], 20 - begins, delta=0.25)

    def test_the_stream_says_where_it_starts(self):
        with TestServer(self.root / "app") as server:
            videos = server.client.get("/api/library").json()["videos"]
            video_id = videos[0]["id"]
            info = server.client.get(f"/api/library/{video_id}/probe").json()
            self.assertTrue(info["needs_compat"])  # MKV with AC3 sound
            with httpx.stream("GET", f"{server.url}{info['compat_url']}&start=7.5", timeout=60) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(float(response.headers["x-stream-start"]), round(compat.stream_start(str(self.film), 7.5), 3))

    def test_impossible_start_times_are_refused(self):
        with TestServer(self.root / "app") as server:
            video_id = server.client.get("/api/library").json()["videos"][0]["id"]
            url = server.client.get(f"/api/library/{video_id}/probe").json()["compat_url"]
            for query in ("start=nan", "start=inf", "start=-1", "start=1e308", "audio=-1", "audio=1000"):
                with self.subTest(query):
                    self.assertEqual(httpx.get(f"{server.url}{url}&{query}", timeout=30).status_code, 400)


if __name__ == "__main__":
    unittest.main()
