"""Offline cross-check of two clean MD 1.0 snapshots before and after BBL."""
from pathlib import Path
import stat
import struct
import sys

from archive import require, saved_member


def check(pairs):
    """Inputs in role order. Each pre or post record is 4 KiB log + 4 KiB MD."""
    require(len(pairs) == 2, "pair")
    before, events, ids = [], [], set()
    for role, (sectors, raw, current) in enumerate(pairs):
        require(len(raw) == len(current) == 8192, "capture size")
        before.append(saved_member(raw, role, sectors))
        pre, post = raw[4096:], current[4096:]
        ids.add(pre[168:184])
        require(int.from_bytes(pre[144:152], "little") == (sectors - 16) & ~7, "position")
        require(current[:4096] == raw[:4096], "log payload")
        # These are mounted observations. The clean stop and reassembly
        # can advance utime and events. The cold writer is stricter.
        require(pre[:186] == post[:186] and pre[208:216] == post[208:216]
                and pre[220:] == post[220:], "immutable fields")
        require(post[186:192] == struct.pack("<Hi", 8, -8), "BBL reservation")
        count = struct.unpack_from("<I", post, 220)[0]
        area = post[:216] + bytes(4) + post[220:256 + 2 * count]
        words = struct.iter_unpack("<I", area + bytes(-len(area) % 4))
        total = sum(v for v, in words)
        require(struct.unpack_from("<I", post, 216)[0] ==
                ((total & 0xffffffff) + (total >> 32)) & 0xffffffff, "MD checksum")
        event = int.from_bytes(post[200:208], "little")
        require(event >= int.from_bytes(pre[200:208], "little"), "events regressed")
        events.append(event)
    require(before[0] == before[1] and len(ids) == 2 and events[0] == events[1], "pair agreement")


def read(path, size):
    require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size == size, "regular snapshot")
    return path.read_bytes()


if __name__ == "__main__":
    require(len(sys.argv) == 6, "input directories: gap pre post, then sectors0 sectors1")
    gap, pre, post = map(Path, sys.argv[1:4])
    length = 131072
    check([(int(sys.argv[4+i]), read(gap/f"rd{i}.bin", length)[-4096:] +
            read(pre/f"super-rd{i}.bin", 4096), read(post/f"rd{i}.bin", 8192)) for i in range(2)])
    print("PASS both checksums, roles, identity, geometry, event progression and empty reservations")
