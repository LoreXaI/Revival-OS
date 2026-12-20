#!/usr/bin/env python3
"""Exercise offline boot guards on private disposable copies with fresh manifests."""
import json
from pathlib import Path
import sys
import tempfile

from bundle import KIT, NOR, RESCUE, data, digest, need, verify_pair


def run(target):
    pair = target/"pair"
    k, r = KIT["KERNEL_NAME"], KIT["ROOTFS_NAME"]
    correct = data(target/"receipt.json")["wrapper"]
    verify_pair(pair, correct)
    image = (pair/k).read_bytes()
    root = (pair/r).read_bytes()
    body, entry, _ = NOR["payload"](image, 2, 0)
    cases = [
        ("header_crc", image[:4]+bytes([image[4]^1])+image[5:], root, "bad legacy length or CRC"),
        ("payload_crc", image[:-1]+bytes([image[-1]^1]), root, "bad legacy length or CRC"),
        ("wrong_load", NOR["legacy"](body,2,0,entry+4096,b"negative"), root,
         "unexpected direct kernel uImage staging"),
        ("wrong_dtb", NOR["legacy"](body[:-1]+bytes([body[-1]^1]),2,0,entry,b"negative"), root,"DTB"),
        ("wrong_rootfs", image, root[:-1]+b"\x01", "pair pins"),
    ]
    failed = {}
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        dst = Path(tmp)
        for label, blob, ramdisk, error in cases:
            (dst/k).write_bytes(blob)
            (dst/r).write_bytes(ramdisk)
            (dst/"SHA256SUMS").write_text(f"{digest(blob)}  {k}\n{digest(ramdisk)}  {r}\n")
            try:
                verify_pair(dst, digest(blob))
            except ValueError as exc:
                need(str(exc) == error, (label, str(exc)))
                failed[label] = error
            else:
                raise ValueError(f"{label} accepted")
    verify_pair(pair, correct)
    need(digest(root) == RESCUE, "source changed")
    return failed


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2, sort_keys=True))
