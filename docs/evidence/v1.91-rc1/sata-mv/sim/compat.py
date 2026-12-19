"""Offline cross-check of r4 OFF and C2+C0 copies. Do not output device identifiers."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[5]
KIT = runpy.run_path(str(ROOT / "kit/preflight-nor.py"))
LCD = "5149f1f9ebe725505d1b3e8a78b57f7bee2bdf67e4c91aff77fbc414ea5a9b79"
CONFIG = "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06"
EXPORTS = "10870567d0fe42df5792cc4edc298776cc617963d13dae0185bff2d5ece0aa3c"
KERNELS = {
    "r4-off": "58fe7dd5eb837bd23ace00593e7da98313b056f8d6b993fd4469dba8e6d54039",
    "c2-c0-base": "2df1393de4a8df2577603eecf9d02db97e45f8dbcae77aec8c599623cce6ed9b",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def validate_dtb(blob):
    with tempfile.TemporaryDirectory() as work:
        dtb = Path(work) / "copy.dtb"
        dtb.write_bytes(blob)
        # Replacing both MACs must reproduce the exact, already checked stock LCD DTB.
        for i, addr in enumerate(("72000", "76000")):
            node = f"/ocp@f1000000/ethernet-controller@{addr}/ethernet{i}-port@0"
            subprocess.run(["fdtput", "-t", "bx", dtb, node, "local-mac-address",
                            "2", "0", "0", "0", "0", str(i+1)], check=True)
        require(sha256(dtb.read_bytes()).hexdigest() == LCD, "different r4 LCD topology")


def inspect(base):
    reference = None
    for stage, digest in KERNELS.items():
        folder = base / "images" / stage
        for name, expected in ((".config", CONFIG), ("vmlinux.symvers", EXPORTS),
                               ("zImage", digest)):
            data = KIT["read_file"](folder / name, 4 << 20)
            require(sha256(data).hexdigest() == expected, f"{stage} {name}")
        pair = base / ("pair-" + stage)
        padded, rootfs = KIT["rescue_pair"](pair, 9 << 20)
        payload, _, _ = KIT["NOR"]["payload"](padded, 2, 0)
        require(payload.startswith(data), "different kernel in wrapper")
        dtb = payload[len(data):]
        validate_dtb(dtb)
        if reference is None:
            reference = (dtb, rootfs)
        require(reference == (dtb, rootfs), "DTB or rescue changed")
        print(stage, "PASS zImage, CRC, DTB, config, exports, RootFS1")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("copies", type=Path)
    inspect(parser.parse_args().copies)
