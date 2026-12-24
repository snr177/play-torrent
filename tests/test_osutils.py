import unittest
from pathlib import Path
from unittest import mock

from backend.core import osutils


class OsUtilsTests(unittest.TestCase):
    def test_data_dirs_per_platform(self):
        with mock.patch.object(osutils, "NAME", "macos"):
            support, cache = osutils.data_dirs()
            self.assertIn("Application Support", str(support))
            self.assertIn("Caches", str(cache))
        with mock.patch.object(osutils, "NAME", "windows"), \
                mock.patch.dict("os.environ", {"APPDATA": "C:/Users/a/AppData/Roaming", "LOCALAPPDATA": "C:/Users/a/AppData/Local"}):
            support, cache = osutils.data_dirs()
            self.assertEqual(support, Path("C:/Users/a/AppData/Roaming/PlayTorrent"))
            self.assertEqual(cache, Path("C:/Users/a/AppData/Local/PlayTorrent/Cache"))
        with mock.patch.object(osutils, "NAME", "linux"), \
                mock.patch.dict("os.environ", {"XDG_DATA_HOME": "/d", "XDG_CACHE_HOME": "/c"}):
            self.assertEqual(osutils.data_dirs(), (Path("/d/play-torrent"), Path("/c/play-torrent")))

    def test_old_folders_move_to_the_new_name(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(osutils, "NAME", "linux"), \
                mock.patch.dict("os.environ", {"XDG_DATA_HOME": f"{tmp}/d", "XDG_CACHE_HOME": f"{tmp}/c"}):
            old = Path(tmp, "d", "torrent-cinema")
            old.mkdir(parents=True)
            (old / "state.json").write_text("{}")
            osutils.move_old_data()
            self.assertEqual((Path(tmp, "d", "play-torrent", "state.json")).read_text(), "{}")
            self.assertFalse(old.exists())
            (old).mkdir()  # a leftover old folder never replaces the new one
            osutils.move_old_data()
            self.assertTrue(old.exists() and Path(tmp, "d", "play-torrent", "state.json").exists())

    def test_vlc_command(self):
        self.assertEqual(osutils.vlc_command("/usr/bin/vlc"), ["/usr/bin/vlc"])
        self.assertEqual(osutils.vlc_command(osutils.FLATPAK_VLC), ["flatpak", "run", "org.videolan.VLC"])

    def test_install_hints_exist(self):
        self.assertTrue(osutils.INSTALL_HINTS["vlc"])
        self.assertTrue(osutils.INSTALL_HINTS["ffmpeg"])


if __name__ == "__main__":
    unittest.main()
