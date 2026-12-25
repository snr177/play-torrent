"""End-to-end tests against the real server: Watch Now in the browser and in VLC,
downloads, library and security rules."""
import json
import tempfile
import time
import unittest
from pathlib import Path

import httpx

from tests.helpers import Seeder, make_torrent
from tests.server import TestServer


def state(server):
    return server.client.get("/api/state").json()


def session_of(server, session_id):
    for session in state(server)["sessions"]:
        if session["id"] == session_id:
            return session
    return None


def library_videos(server, names):
    """The library's videos once exactly `names` are listed, else the last list seen.

    Waits because the library hides a video until libtorrent counts its torrent as seeding,
    which can come a moment after the torrent's progress reaches 100%.
    """
    seen = []

    def listed():
        seen[:] = server.client.get("/api/library", params={"refresh": "true"}).json()["videos"]
        return {v["name"] for v in seen} == set(names)
    server.wait(listed)
    return seen


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows keeps files locked briefly
        self.root = Path(self._tmp.name)
        self.ti, self.torrent_path = make_torrent(self.root, {"film.mp4": 12 * 1024 * 1024, "sample.mkv": 400_000})
        self.seeder = Seeder(self.root, self.ti)
        self.blob = (self.root / "seed" / "Big Film 2024 1080p" / "film.mp4").read_bytes()

    def tearDown(self):
        self._tmp.cleanup()

    def test_watch_now_in_browser_streams_and_cleans_up(self):
        with TestServer(self.root) as server:
            response = server.client.post("/api/watch", json={"magnet": self.seeder.magnet, "player": "browser"})
            self.assertEqual(response.status_code, 200, response.text)
            session_id = response.json()["id"]
            ready = server.wait(lambda: (s := session_of(server, session_id)) and s["phase"] == "ready" and s)
            self.assertTrue(ready, "stream never became ready")
            self.assertEqual(ready["file_name"], "film.mp4")
            self.assertTrue(ready["temporary"])
            self.assertTrue(ready["browser_playable"])

            # Seek like a browser does: a range in the middle, then the whole file.
            ranged = httpx.get(server.url + ready["stream_url"], headers={"Range": "bytes=5000000-5000999"}, timeout=60)
            self.assertEqual(ranged.status_code, 206)
            self.assertEqual(ranged.content, self.blob[5000000:5001000])
            full = httpx.get(server.url + ready["stream_url"], timeout=120)
            self.assertEqual(full.content, self.blob)

            key = ready["key"]
            cache = Path(next(t for t in state(server)["torrents"] if t["key"] == key)["save_path"])
            self.assertEqual(cache.parent, self.root / "cache")
            self.assertTrue(cache.exists())
            self.assertEqual(server.client.delete(f"/api/watch/{session_id}").status_code, 200)
            self.assertIsNone(session_of(server, session_id))
            self.assertFalse(any(t["key"] == key for t in state(server)["torrents"]))
            self.assertTrue(server.wait(lambda: not cache.exists(), timeout=10), "cache not deleted")
            self.assertEqual(httpx.get(server.url + ready["stream_url"]).status_code, 404)

    def test_watch_now_in_vlc_then_keep_in_library(self):
        with TestServer(self.root) as server:
            response = server.client.post("/api/watch", json={"magnet": self.seeder.magnet, "player": "vlc"})
            session_id = response.json()["id"]
            ended = server.wait(lambda: (s := session_of(server, session_id)) and s["phase"] == "ended" and s)
            self.assertTrue(ended, "VLC session never ended")
            self.assertEqual(server.vlc_output.read_text().strip(), "200000")

            response = server.client.delete(f"/api/watch/{session_id}", params={"keep": "true"})
            self.assertEqual(response.status_code, 200)
            torrent = next(t for t in state(server)["torrents"] if t["key"] == ended["key"])
            self.assertFalse(torrent["temporary"])
            self.assertEqual(Path(torrent["save_path"]).name, "Big Film 2024 1080p")
            done = server.wait(lambda: next(t for t in state(server)["torrents"])["progress"] >= 1.0)
            self.assertTrue(done)
            # The kept download shows up in the library and plays from there.
            videos = library_videos(server, {"film.mp4", "sample.mkv"})
            self.assertEqual({v["name"] for v in videos}, {"film.mp4", "sample.mkv"})
            film = next(v for v in videos if v["name"] == "film.mp4")
            media = httpx.get(server.url + film["url"], headers={"Range": "bytes=0-99"})
            self.assertEqual((media.status_code, media.content), (206, self.blob[:100]))

    def test_keep_watched_saves_into_library(self):
        with TestServer(self.root, keep_watched=True) as server:
            self.assertTrue(state(server)["system"]["keep_watched"])
            session_id = server.client.post("/api/watch", json={"magnet": self.seeder.magnet, "player": "browser"}).json()["id"]
            ready = server.wait(lambda: (s := session_of(server, session_id)) and s["phase"] == "ready" and s)
            self.assertTrue(ready)
            self.assertFalse(ready["temporary"])
            torrent = state(server)["torrents"][0]
            self.assertEqual(Path(torrent["save_path"]).parts[-2:], ("library", "Big Film 2024 1080p"))
            self.assertEqual(server.client.delete(f"/api/watch/{session_id}").status_code, 200)
            # Stopping keeps the torrent; the whole thing finishes in the library.
            done = server.wait(lambda: state(server)["torrents"] and state(server)["torrents"][0]["progress"] >= 1.0)
            self.assertTrue(done)
            self.assertTrue((self.root / "library" / "Big Film 2024 1080p" / "Big Film 2024 1080p" / "sample.mkv").exists())
            # The switch can be turned off and is saved.
            response = server.client.put("/api/settings", json={"keep_watched": False})
            self.assertEqual(response.json()["keep_watched"], False)
            self.assertFalse(json.loads((self.root / "state.json").read_text())["keep_watched"])

    def test_download_pause_resume_remove(self):
        with TestServer(self.root) as server:
            response = server.client.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet})
            self.assertEqual(response.status_code, 200, response.text)
            key = response.json()["key"]
            duplicate = server.client.post("/api/torrents/file", content=self.torrent_path.read_bytes())
            self.assertEqual(duplicate.status_code, 400)
            self.assertIn("already", duplicate.json()["detail"])
            junk = server.client.post("/api/torrents/file", content=b"not a torrent")
            self.assertEqual(junk.status_code, 400)
            server.client.post(f"/api/torrents/{key}/pause")
            paused = server.wait(lambda: state(server)["torrents"][0]["paused"])
            self.assertTrue(paused)
            time.sleep(1.5)
            self.assertTrue(state(server)["torrents"][0]["paused"], "pause did not stick")
            server.client.post(f"/api/torrents/{key}/resume")
            self.assertTrue(server.wait(lambda: state(server)["torrents"][0]["progress"] >= 1.0))
            videos = server.client.get(f"/api/torrents/{key}/videos").json()
            self.assertEqual(videos[0]["path"].split("/")[-1], "film.mp4")
            self.assertEqual(videos[0]["progress"], 1.0)
            save_path = Path(state(server)["torrents"][0]["save_path"])
            server.client.delete(f"/api/torrents/{key}", params={"delete_files": "true"})
            self.assertEqual(state(server)["torrents"], [])
            self.assertTrue(server.wait(lambda: not save_path.exists(), timeout=10))

    def test_delete_from_library_and_trash_a_download(self):
        from unittest import mock
        from backend.core import osutils
        with TestServer(self.root) as server:
            key = server.client.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet}).json()["key"]
            self.assertTrue(server.wait(lambda: state(server)["torrents"][0]["progress"] >= 1.0))
            save_path = Path(state(server)["torrents"][0]["save_path"])
            self.assertEqual(len([p for p in save_path.rglob("*") if p.name == "film.mp4"]), 1)
            (save_path / "notes.txt").write_text("kept until the folder goes")
            videos = {v["name"]: v for v in library_videos(server, {"film.mp4", "sample.mkv"})}
            self.assertEqual(set(videos), {"film.mp4", "sample.mkv"})
            self.assertEqual(videos["film.mp4"]["top_folder"], save_path.name)

            # One video, for good: the torrent stays (it has another video) but stops fetching it.
            response = server.client.post("/api/library/delete", json={"ids": [videos["film.mp4"]["id"]], "trash": False})
            self.assertEqual(response.status_code, 200, response.text)
            files = {p.name for p in save_path.rglob("*") if p.is_file()}
            self.assertNotIn("film.mp4", files)
            self.assertIn("sample.mkv", files)
            self.assertEqual(len(state(server)["torrents"]), 1)
            names = [v["name"] for v in server.client.get("/api/library").json()["videos"]]
            self.assertEqual(names, ["sample.mkv"])

            # Its whole folder, to the Trash: the download leaves the list too.
            trashed = []

            def fake_trash(paths):
                trashed.extend(paths)
                osutils.delete_permanently(paths)
            with mock.patch.object(osutils, "move_to_trash", fake_trash):
                response = server.client.post("/api/library/delete", json={
                    "ids": [videos["sample.mkv"]["id"]], "trash": True, "whole_folder": True})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual([p.name for p in trashed], [save_path.name])
            self.assertFalse(save_path.exists())
            self.assertEqual(state(server)["torrents"], [])

            # A download moved to the Trash from Downloads goes as its whole folder.
            key = server.client.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet}).json()["key"]
            self.assertTrue(server.wait(lambda: state(server)["torrents"][0]["progress"] >= 1.0))
            save_path = Path(state(server)["torrents"][0]["save_path"])
            trashed.clear()
            with mock.patch.object(osutils, "move_to_trash", fake_trash):
                response = server.client.delete(f"/api/torrents/{key}", params={"trash": "true"})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual([p.resolve() for p in trashed], [save_path.resolve()])
            self.assertEqual(state(server)["torrents"], [])

            # Nothing outside the library, and never the library folder itself.
            import base64
            library_dir = Path(server.client.get("/api/settings").json()["library_dir"])
            (library_dir / "private.txt").write_text("secret")
            for relative in (b"../../etc/hosts", b"private.txt", b"", b"."):
                bad = base64.urlsafe_b64encode(relative).decode().rstrip("=")
                response = server.client.post("/api/library/delete", json={"ids": [bad], "trash": False, "whole_folder": True})
                self.assertEqual(response.status_code, 404, relative)
            self.assertTrue(library_dir.is_dir() and (library_dir / "private.txt").exists())

    def test_security_rules(self):
        with TestServer(self.root, vlc=False) as server:
            plain = httpx.Client(base_url=server.url)
            # Changes need the client header (blocks cross-site form posts / fetches).
            self.assertEqual(plain.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet}).status_code, 403)
            evil = {"X-MTL-Client": "1", "Origin": "https://evil.example"}
            self.assertEqual(plain.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet}, headers=evil).status_code, 403)
            # DNS rebinding: wrong Host header.
            self.assertEqual(plain.get("/api/state", headers={"Host": "evil.example"}).status_code, 403)
            # Media needs the token.
            self.assertEqual(plain.get("/media/library/abc").status_code, 403)
            # Path traversal through a library id.
            token = server.client.get("/api/settings").json()["media_token"]
            import base64
            bad = base64.urlsafe_b64encode(b"../../etc/hosts").decode().rstrip("=")
            self.assertEqual(plain.get(f"/media/library/{bad}", params={"t": token}).status_code, 404)
            # Only videos the library lists, never other files in the folder (e.g. documents).
            library_dir = Path(server.client.get("/api/settings").json()["library_dir"])
            (library_dir / "private.txt").write_text("secret")
            other = base64.urlsafe_b64encode(b"private.txt").decode().rstrip("=")
            self.assertEqual(plain.get(f"/media/library/{other}", params={"t": token}).status_code, 404)
            # The test-only host name is not trusted.
            self.assertEqual(plain.get("/api/state", headers={"Host": "testserver"}).status_code, 403)
            # No framing by other sites (clickjacking), and tokens never leak through Referer.
            for response in (plain.get("/"), plain.get("/api/state", headers={"Host": "evil.example"})):
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
                self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
            # No VLC: a clear message instead of a crash.
            response = server.client.post("/api/watch", json={"magnet": self.seeder.magnet, "player": "vlc"})
            self.assertEqual(response.status_code, 400)
            self.assertIn("VLC", response.json()["detail"])
            self.assertEqual(server.client.post("/api/torrents/magnet", json={"magnet": "not a magnet"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
