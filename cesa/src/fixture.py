"""Create metadata for a deterministic three-file BitTorrent v1 fixture."""

import hashlib
from pathlib import Path
import sys


def bencode(value):
    if isinstance(value, int):
        return f"i{value}e".encode()
    if isinstance(value, bytes):
        return str(len(value)).encode() + b":" + value
    if isinstance(value, list):
        return b"l" + b"".join(map(bencode, value)) + b"e"
    if isinstance(value, dict):
        entries = (bencode(key) + bencode(value[key]) for key in sorted(value))
        return b"d" + b"".join(entries) + b"e"
    raise TypeError(type(value))


def main(output):
    piece_length = 256 * 1024
    lengths = (65494, 4 * 1024**2 + 17, 12 * 1024**2 + 101)
    combined = bytes(sum(lengths))
    pieces = [
        hashlib.sha1(combined[offset : offset + piece_length]).digest()
        for offset in range(0, len(combined), piece_length)
    ]
    info = {
        b"files": [
            {b"length": length, b"path": [f"{index}.bin".encode()]}
            for index, length in enumerate(lengths)
        ],
        b"name": b"cesa-fixture",
        b"piece length": piece_length,
        b"pieces": b"".join(pieces),
        b"private": 1,
    }
    torrent = {b"announce": b"http://127.0.0.1:1/announce", b"info": info}
    (output / "fixture.torrent").write_bytes(bencode(torrent))

    info_hash = hashlib.sha1(bencode(info)).hexdigest().upper()
    fields = (info_hash, len(pieces), *lengths)
    (output / "fixture.info").write_text(" ".join(map(str, fields)) + "\n", encoding="ascii")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
