"""The built-interface fingerprint must come out the same on Windows, macOS and Linux."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run


def expected(frontend: Path, files: list[str]) -> str:
    digest = hashlib.sha256()
    for name in files:
        digest.update(name.encode() + b"\0")
        digest.update((frontend / name).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


class FingerprintTests(unittest.TestCase):
    def test_same_on_every_os(self):
        with tempfile.TemporaryDirectory() as tmp:
            frontend = Path(tmp)
            (frontend / "src" / "components").mkdir(parents=True)
            for name, text in {"index.html": "<html>", "src/App.tsx": "a\r\n", "src/api.ts": "b\n",
                               "src/Zebra.ts": "z", "src/components/Box.tsx": "x", "src/.DS_Store": "junk"}.items():
                (frontend / name).write_bytes(text.encode())
            with mock.patch.object(run, "FRONTEND", frontend):
                # Upper case sorts first as text on every OS (Windows Path sorting would put api.ts first);
                # Windows line endings count as Unix ones; hidden files are left out.
                self.assertEqual(run.source_hash(),
                                 expected(frontend, ["index.html", "src/App.tsx", "src/Zebra.ts", "src/api.ts", "src/components/Box.tsx"]))

    def test_committed_interface_matches_its_sources(self):
        self.assertTrue(run.ui_up_to_date(), "frontend/dist is out of date: run `python run.py --build`")


if __name__ == "__main__":
    unittest.main()
