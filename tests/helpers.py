"""Builds a real torrent and seeds it from a local libtorrent session."""
from __future__ import annotations

import os
import time
from pathlib import Path

import libtorrent as lt

QUIET = {
    "listen_interfaces": "127.0.0.1:0",
    "enable_dht": False, "enable_lsd": False, "enable_upnp": False, "enable_natpmp": False,
}


def make_torrent(root: Path, files: dict[str, int], name: str = "Big Film 2024 1080p"):
    folder = root / "seed" / name
    folder.mkdir(parents=True)
    for file_name, size in files.items():
        (folder / file_name).write_bytes(os.urandom(size))
    entries = lt.list_files(str(folder))
    ct = lt.create_torrent(entries, 65536)
    lt.set_piece_hashes(ct, str(root / "seed"))
    data = lt.bencode(ct.generate())
    torrent_path = root / "film.torrent"
    torrent_path.write_bytes(data)
    return lt.torrent_info(data), torrent_path


class Seeder:
    def __init__(self, root: Path, ti):
        self.session = lt.session(QUIET)
        params = lt.add_torrent_params()
        params.ti = ti
        params.save_path = str(root / "seed")
        self.handle = self.session.add_torrent(params)
        deadline = time.time() + 20
        while time.time() < deadline:
            if self.handle.status().is_seeding and self.session.listen_port():
                break
            time.sleep(0.05)
        time.sleep(0.3)
        self.magnet = lt.make_magnet_uri(ti) + f"&x.pe=127.0.0.1:{self.session.listen_port()}"
