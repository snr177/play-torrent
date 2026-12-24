import tempfile
import time
import unittest
from pathlib import Path

import libtorrent as lt

from backend.core.engine import TorrentEngine
from tests.helpers import QUIET, Seeder, make_torrent


def wait(condition, timeout=20, engine=None):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if engine is not None:
            engine.poll()
        if condition():
            return True
        time.sleep(0.1)
    return False


class EngineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows keeps files locked briefly
        self.root = Path(self._tmp.name)
        self.library = self.root / "library"
        self.library.mkdir()
        self.saved = self.root / "saved"

    def tearDown(self):
        self._tmp.cleanup()

    def engine(self):
        return TorrentEngine(QUIET, torrents_dir=self.saved)

    def test_rejects_bad_and_duplicate_magnets(self):
        ti, _ = make_torrent(self.root, {"a.mp4": 100_000})
        engine = self.engine()
        with self.assertRaises(ValueError):
            engine.add_magnet("http://example.com", self.library)
        magnet = lt.make_magnet_uri(ti)
        engine.add_magnet(magnet, self.library)
        with self.assertRaises(ValueError):
            engine.add_magnet(magnet, self.library)

    def test_watch_torrent_starts_unpaused_and_is_not_saved(self):
        ti, _ = make_torrent(self.root, {"a.mp4": 100_000})
        engine = self.engine()
        record = engine.add_magnet(lt.make_magnet_uri(ti), self.library, watch_dir=self.root / "watch")
        flags = record.handle.flags()
        self.assertFalse(flags & lt.torrent_flags.paused)
        self.assertFalse(flags & lt.torrent_flags.auto_managed)
        self.assertEqual(record.save_path.parent, self.root / "watch")
        self.assertTrue(record.save_path.name.startswith(record.key))
        self.assertFalse(list(self.saved.glob("*.json")) if self.saved.exists() else [])

    def test_download_pause_persists_across_restart(self):
        ti, torrent_path = make_torrent(self.root, {"film.mp4": 2_000_000})
        seeder = Seeder(self.root, ti)
        engine = self.engine()
        record = engine.add_magnet(seeder.magnet, self.library)
        self.assertEqual(record.save_path.name, "Big Film 2024 1080p")
        self.assertTrue(wait(lambda: engine.snapshot(record).progress >= 1.0, engine=engine))
        engine.pause(record)
        self.assertTrue(wait(lambda: engine.snapshot(record).paused, engine=engine))
        engine.save_all()
        self.assertTrue((self.saved / f"{record.key}.resume").exists())
        del engine

        restored = self.engine()
        self.assertEqual(restored.restore(), [])
        again = restored.records[record.key]
        self.assertTrue(wait(lambda: restored.snapshot(again).has_metadata, engine=restored))
        snap = restored.snapshot(again)
        self.assertTrue(snap.paused)
        self.assertEqual(snap.name, "Big Film 2024 1080p")
        self.assertTrue(wait(lambda: restored.snapshot(again).progress >= 1.0, engine=restored))

        # A file the user made beside the download (e.g. a converted copy) survives "delete files".
        extra = again.save_path / "Big Film_converted.mp4"
        extra.write_bytes(b"mine")
        downloaded = [p for p in again.save_path.rglob("*") if p.is_file() and p != extra]
        self.assertTrue(downloaded)
        sweep = restored.remove(again, delete_files=True)
        sweep()
        self.assertFalse(list(self.saved.iterdir()))
        self.assertTrue(extra.exists())
        self.assertFalse(any(p.exists() for p in downloaded))
        extra.unlink()
        sweep()  # with only the torrent's own files gone, its now-empty folder goes too
        self.assertFalse(again.save_path.exists())

    def test_torrent_file_is_copied_for_restore(self):
        ti, torrent_path = make_torrent(self.root, {"a.mp4": 100_000})
        engine = self.engine()
        record = engine.add_torrent_file(torrent_path, self.library)
        self.assertTrue((self.saved / f"{record.key}.torrent").exists())


if __name__ == "__main__":
    unittest.main()
