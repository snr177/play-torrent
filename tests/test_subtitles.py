"""Subtitles for the browser player, and keeping Watch Now torrents out of Downloads."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import libtorrent as lt

from backend.core import subtitles as subs
from tests.helpers import Seeder
from tests.server import TestServer
from tests.test_api import session_of, state

SRT = """1
00:00:01,500 --> 00:00:03,000
Hello <i>there</i>

2
00:01:02,250 --> 00:01:04,000
Second line
"""


class SubtitleTextTests(unittest.TestCase):
    def test_srt_becomes_webvtt(self):
        vtt = subs.srt_to_vtt(SRT.replace("\n", "\r\n"))
        self.assertTrue(vtt.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:01.500 --> 00:00:03.000", vtt)
        self.assertIn("00:01:02.250 --> 00:01:04.000", vtt)
        self.assertNotIn("\r", vtt)

    def test_old_encodings_are_read(self):
        self.assertEqual(subs.decode("Café".encode("cp1252")), "Café")
        self.assertEqual(subs.decode("\ufeffCafé".encode("utf-8")), "Café")

    def test_names_become_labels(self):
        video = "Big.Film.2024.1080p.mkv"
        self.assertEqual(subs.describe_file("Big.Film.2024.1080p.en.srt", video), ("English", "en"))
        self.assertEqual(subs.describe_file("Big.Film.2024.1080p.eng.forced.srt", video), ("English (forced)", "en"))
        self.assertEqual(subs.describe_file("2_English.srt", video, extra="Subs"), ("English", "en"))
        self.assertEqual(subs.describe_file("Big.Film.2024.1080p.hi.srt", video), ("Hindi", "hi"))
        self.assertEqual(subs.describe_file("commentary.srt", video), ("commentary", None))

    def test_library_picks_the_files_for_this_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            video = folder / "Show.S01E01.mkv"
            for name in ("Show.S01E01.mkv", "Show.S01E02.mkv", "Show.S01E01.en.srt", "Show.S01E02.en.srt"):
                (folder / name).write_text("x")
            (folder / "Subs").mkdir()
            (folder / "Subs" / "Spanish.srt").write_text("x")
            found = [p.name for p in subs.library_files(video)]
            self.assertEqual(found, ["Show.S01E01.en.srt", "Spanish.srt"])

    def test_picture_subtitles_are_skipped(self):
        info = {"subtitles": [{"index": 0, "codec": "hdmv_pgs_subtitle", "language": "eng", "title": None},
                              {"index": 1, "codec": "subrip", "language": "eng", "title": None}]}
        found = subs.embedded(info, "film.mkv")
        self.assertEqual([(s.id, s.label, s.language) for s in found], [("e1", "English", "en")])


class TorrentSubtitleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        folder = self.root / "seed" / "Big Film 2024"
        folder.mkdir(parents=True)
        (folder / "Big.Film.2024.mp4").write_bytes(os.urandom(3_000_000))
        (folder / "Big.Film.2024.en.srt").write_text(SRT)
        (folder / "sample.mp4").write_bytes(os.urandom(200_000))
        ct = lt.create_torrent(lt.list_files(str(folder)), 65536)
        lt.set_piece_hashes(ct, str(self.root / "seed"))
        self.seeder = Seeder(self.root, lt.torrent_info(lt.bencode(ct.generate())))

    def tearDown(self):
        del self.seeder
        self._tmp.cleanup()

    def start(self, server):
        response = server.client.post("/api/watch", json={"magnet": self.seeder.magnet, "player": "browser"})
        self.assertEqual(response.status_code, 200, response.text)
        session_id = response.json()["id"]
        self.assertTrue(server.wait(lambda: (s := session_of(server, session_id)) and s["phase"] == "ready"))
        return session_id

    def test_subtitle_in_the_torrent_is_offered(self):
        with TestServer(self.root / "app") as server:
            session_id = self.start(server)
            listed = server.client.get(f"/api/watch/{session_id}/subtitles").json()
            self.assertEqual(listed, [{"id": listed[0]["id"], "label": "English", "language": "en"}])
            # The subtitle downloads alongside the video, even in Watch Now (only this file) mode.
            url = f"/api/watch/{session_id}/subtitles/{listed[0]['id']}"
            response = server.wait(lambda: (r := server.client.get(url)).status_code == 200 and r, timeout=30)
            self.assertTrue(response, "subtitle never became available")
            self.assertTrue(response.headers["content-type"].startswith("text/vtt"))
            self.assertIn("00:00:01.500 --> 00:00:03.000", response.text)
            self.assertEqual(server.client.get(f"/api/watch/{session_id}/subtitles/f99").status_code, 404)

    def test_watch_now_is_not_a_download_until_asked(self):
        with TestServer(self.root / "app", keep_watched=True) as server:
            self.start(server)
            torrent = state(server)["torrents"][0]
            self.assertFalse(torrent["temporary"])  # kept in the library...
            self.assertTrue(torrent["from_watch"])  # ...but not listed under Downloads
            # Asking to download the same magnet just lists it.
            response = server.client.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertFalse(state(server)["torrents"][0]["from_watch"])


if __name__ == "__main__":
    unittest.main()
