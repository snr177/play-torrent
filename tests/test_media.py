"""Movie or episode, title, year, season and episode, from file names and folders (offline)."""
from __future__ import annotations

import unittest
from pathlib import Path

from backend.core.media import parse_media

ROOT = Path("/library")

CASES = {
    # file (under the library folder): (kind, title, year-or-(season, episode))
    "night.harbor.s02e04.1080p.web.h264-group[site.example].mkv/night.harbor.s02e04.1080p.web.h264-group[site.example].mkv": ("episode", "Night Harbor", (2, 4)),
    "Night.Harbor.S02.1080p.WEB/e05.mkv": ("episode", "Night Harbor", (2, 5)),
    "The Office/Season 3/05 - The Merger.mkv": ("episode", "The Office", (3, 5)),
    "The Office/Season 3/Episode 7.mkv": ("episode", "The Office", (3, 7)),
    "Show_Name_1x05_HDTV.avi": ("episode", "Show Name", (1, 5)),
    "[SubsPlease] Frieren - 12 (1080p) [ABCD1234].mkv": ("episode", "Frieren", (1, 12)),
    "Fargo.2014.S05E03.720p.mkv": ("episode", "Fargo", (5, 3)),
    "Breaking Bad Complete Series/Season 2/Breaking.Bad.S02E03.mkv": ("episode", "Breaking Bad", (2, 3)),
    "Blade Runner 2049 (2017)/movie.mkv": ("movie", "Blade Runner 2049", 2017),
    "Blade.Runner.2049.2017.1080p.BluRay.x264/blade.runner.2049.2017.1080p.bluray.x264.mkv": ("movie", "Blade Runner 2049", 2017),
    "1917.2019.2160p.UHD.BluRay.REMUX.HDR.mkv": ("movie", "1917", 2019),
    "Spider-Man.No.Way.Home.2021.1080p.WEB-DL.mkv": ("movie", "Spider-Man No Way Home", 2021),
    "Inception.2010.1080p/abc-inception.mkv": ("movie", "Inception", 2010),
    "Mandelbrot.Dreams.mp4": ("movie", "Mandelbrot Dreams", None),
}


class ParseTests(unittest.TestCase):
    def test_names_and_folders(self):
        for path, (kind, title, extra) in CASES.items():
            with self.subTest(path):
                media = parse_media(ROOT / path, ROOT)
                self.assertEqual((media.kind, media.title), (kind, title))
                if kind == "episode":
                    self.assertEqual((media.season, media.episode), extra)
                else:
                    self.assertEqual(media.year, extra)

    def test_episodes_of_one_show_group_together(self):
        a = parse_media(ROOT / "Night.Harbor.S02.1080p.WEB/e05.mkv", ROOT)
        b = parse_media(ROOT / "night.harbor.s01e01.720p.mkv", ROOT)
        self.assertEqual(a.group, b.group)
        self.assertNotEqual(a.group, parse_media(ROOT / "Fargo.S01E01.mkv", ROOT).group)

    def test_labels_quality_and_episode_names(self):
        media = parse_media(ROOT / "Severance.S01E01E02.2160p.HDR.WEB.mkv", ROOT)
        self.assertEqual(media.label, "Severance · S1 E1–2")
        self.assertEqual(media.quality, ["4K", "HDR", "WEB"])
        self.assertEqual(parse_media(ROOT / "Doctor.Who.2005.S01E01.Rose.720p.mkv", ROOT).name, "Rose")
        self.assertEqual(parse_media(ROOT / "The Office/Season 3/05 - The Merger.mkv", ROOT).name, "The Merger")
        self.assertEqual(parse_media(ROOT / "1917.2019.mkv", ROOT).label, "1917 (2019)")


if __name__ == "__main__":
    unittest.main()
