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

    def test_move_to_trash_passes_paths_as_data(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "it's $(odd) `x`.mkv")  # would break or run code if pasted into PowerShell
            target.write_text("x")
            seen = []

            def fake_run(command, **kwargs):
                seen.append((command, kwargs.get("env")))
                target.unlink()
            with mock.patch.object(osutils, "NAME", "windows"), mock.patch("subprocess.run", fake_run):
                osutils.move_to_trash([target])
            command, env = seen[0]
            self.assertNotIn(str(target), " ".join(command))  # never pasted into the script
            self.assertEqual(env["PT_TRASH"], str(target))

    def test_move_to_trash_reports_what_is_left(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "film.mkv")
            target.write_text("x")
            with mock.patch.object(osutils, "NAME", "linux"), mock.patch("shutil.which", return_value=None):
                with self.assertRaises(RuntimeError):
                    osutils.move_to_trash([target])
            with mock.patch.object(osutils, "NAME", "linux"), mock.patch("shutil.which", return_value="/usr/bin/gio"), \
                    mock.patch("subprocess.run"):  # pretends to work but leaves the file
                with self.assertRaises(RuntimeError):
                    osutils.move_to_trash([target])
            osutils.move_to_trash([Path(tmp, "missing.mkv")])  # nothing to do
            folder = Path(tmp, "folder")
            (folder / "sub").mkdir(parents=True)
            osutils.delete_permanently([folder, target])
            self.assertFalse(folder.exists() or target.exists())

    def test_vlc_command(self):
        self.assertEqual(osutils.vlc_command("/usr/bin/vlc"), ["/usr/bin/vlc"])
        self.assertEqual(osutils.vlc_command(osutils.FLATPAK_VLC), ["flatpak", "run", "org.videolan.VLC"])

    def test_install_hints_exist(self):
        self.assertTrue(osutils.INSTALL_HINTS["vlc"])
        self.assertTrue(osutils.INSTALL_HINTS["ffmpeg"])


if __name__ == "__main__":
    unittest.main()
