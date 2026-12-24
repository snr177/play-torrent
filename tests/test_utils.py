import unittest

from backend.core.utils import file_layout, human_bytes, human_eta, safe_name


class FileLayoutTests(unittest.TestCase):
    def test_new_and_old_libtorrent(self):
        class New:  # libtorrent 2.1: layout(), and files() warns
            def layout(self):
                return "files"

            def files(self):
                raise AssertionError("the deprecated files() was called")

        class Old:  # libtorrent 2.0: only files()
            def files(self):
                return "files"
        self.assertEqual(file_layout(New()), "files")
        self.assertEqual(file_layout(Old()), "files")


class SafeNameTests(unittest.TestCase):
    def test_keeps_digits_and_capitals(self):
        self.assertEqual(safe_name("Big Film 2024 1080p [x264]"), "Big Film 2024 1080p [x264]")

    def test_replaces_unsafe_characters_and_collapses_spaces(self):
        self.assertEqual(safe_name('a/b:c*d?  "e"\n'), "a_b_c_d_ _e__")

    def test_fallback_and_trailing_dots(self):
        self.assertEqual(safe_name(" ... ", "abc"), "abc")
        self.assertEqual(safe_name("Name."), "Name")


class FormatTests(unittest.TestCase):
    def test_human_bytes(self):
        self.assertEqual(human_bytes(1536), "1.5 KB")

    def test_eta(self):
        self.assertEqual(human_eta(None), "∞")
        self.assertEqual(human_eta(75), "1m 15s")
        self.assertEqual(human_eta(3 * 3600 + 120), "3h 02m")


if __name__ == "__main__":
    unittest.main()


class PrettyTitleTests(unittest.TestCase):
    def test_release_names_become_titles(self):
        from backend.core.utils import pretty_title
        cases = {
            "night.harbor.s02e04.1080p.web.h264-group[site.example].mkv": "Night Harbor · S2 E4",
            "Show_Name_1x05_HDTV.avi": "Show Name · S1 E5",
            "Movie Title 2019 720p WEBRip x264-GROUP.mp4": "Movie Title (2019)",
            "Blade.Runner.2049.2017.mkv": "Blade Runner 2049 (2017)",
            "Spider-Man.No.Way.Home.2021.1080p.mkv": "Spider-Man No Way Home (2021)",
            "Aurora Nights (2024) 1080p.mp4": "Aurora Nights (2024)",
            "Mandelbrot.Dreams.mp4": "Mandelbrot Dreams",
        }
        for name, title in cases.items():
            self.assertEqual(pretty_title(name), title, name)
