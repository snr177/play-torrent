"""Finished downloads keep sharing (seeding) unless people choose to stop, and a stop survives a restart."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

import libtorrent as lt

from tests.helpers import Seeder
from tests.server import TestServer
from tests.test_api import state


class SharingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        folder = self.root / "seed" / "Small Film"
        folder.mkdir(parents=True)
        (folder / "Small.Film.2023.mp4").write_bytes(os.urandom(1_500_000))
        ct = lt.create_torrent(lt.list_files(str(folder)), 65536)
        lt.set_piece_hashes(ct, str(self.root / "seed"))
        self.seeder = Seeder(self.root, lt.torrent_info(lt.bencode(ct.generate())))

    def tearDown(self):
        del self.seeder
        self._tmp.cleanup()

    def download(self, server):
        response = server.client.post("/api/torrents/magnet", json={"magnet": self.seeder.magnet})
        self.assertEqual(response.status_code, 200, response.text)

    def torrent(self, server):
        torrents = state(server)["torrents"]
        return torrents[0] if torrents else None

    def test_choosing_to_stop_sharing_stops_finished_downloads(self):
        app = self.root / "app"
        with TestServer(app) as server:
            self.assertFalse(state(server)["system"]["stop_sharing"])
            self.download(server)
            # Complete, and still sharing: this is what the home screen offers to stop.
            self.assertTrue(server.wait(lambda: (t := self.torrent(server)) and t["state"] == "Seeding"))
            t = self.torrent(server)
            self.assertFalse(t["paused"])
            self.assertEqual(t["title"], "Small Film")
            response = server.client.put("/api/settings", json={"stop_sharing": True})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()["stop_sharing"])
            self.assertTrue(server.wait(lambda: self.torrent(server)["state"] == "Done"))
            self.assertTrue(self.torrent(server)["paused"])
            self.assertTrue(json.loads((app / "state.json").read_text())["stop_sharing"])
        # After a restart it stays stopped, and the setting is remembered.
        settings = (app / "state.json").read_text()
        restarted = TestServer(app)
        (app / "state.json").write_text(settings)  # the helper starts from defaults; keep what was saved
        with restarted as server:
            self.assertTrue(server.wait(lambda: (t := self.torrent(server)) and t["state"] == "Done", timeout=30))
            self.assertTrue(self.torrent(server)["paused"])
            self.assertTrue(state(server)["system"]["stop_sharing"])

    def test_with_the_setting_on_a_download_stops_when_it_finishes(self):
        app = self.root / "app"
        with TestServer(app) as server:
            server.client.put("/api/settings", json={"stop_sharing": True})
            self.download(server)
            self.assertTrue(server.wait(lambda: (t := self.torrent(server)) and t["state"] == "Done"))
            t = self.torrent(server)
            self.assertTrue(t["paused"])
            self.assertEqual(t["progress"], 1.0)
            self.assertTrue(server.wait(lambda: self.torrent(server)["up"] == 0, timeout=15))


if __name__ == "__main__":
    unittest.main()
