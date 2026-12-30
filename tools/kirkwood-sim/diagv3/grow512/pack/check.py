# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only cross-check, including damage simulated solely in memory."""
from copy import deepcopy
from pathlib import Path
import sys
import package_512 as p


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("unexpected acceptance")


def verify(old, final, replica):
    src, base = p.read_pair(old, p.SEAL)
    new, report = p.read_pair(final, p.FINAL_SEAL)
    assert new == p.read_pair(replica, p.FINAL_SEAL)[0]
    assert all(not (replica / key).samefile(final / key) for key in p.FILES)
    assert all(src[k] == new[k] for k in p.FILES if k.startswith("return/") or k.endswith(p.ROOT))
    kernel = "forward/" + p.KERNEL
    assert src[kernel][64:] != new[kernel][64:]
    p.verify_metadata(base, report)
    p.verify_image(new[kernel], report)
    assert report["ra_source_sha256"] == p.RA_SOURCE
    reject(p.read_pair, old, p.FINAL_SEAL)
    reject(p.verify_metadata, base, base)
    for k in ("rollback", "p1", "symvers", "modules_digest", "dtb"):
        reject(p.verify_metadata, base, dict(report, **{k: "0" * 64}))
    bad = deepcopy(report)
    bad["artifacts"][p.MAC] = "0" * 64
    reject(p.verify_metadata, base, bad)
    reject(p.verify_image, src[kernel], report)
    for offset in (4, 32, 75, -1):
        changed = bytearray(new[kernel])
        changed[offset] ^= 1
        reject(p.verify_image, bytes(changed), report)
    print("PASS 7 distinct files, H3 rollback, 13 negative controls")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    verify(*map(Path, sys.argv[1:]))
