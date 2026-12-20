"""Recreate compact evidence from reviewed reports. No kernel build or guest needed."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ARM = "1cc2d9d60e43b19789fff39cbc44b0726d6bfd8c"
CHANNEL = "5ebb51e5f42e3919e8d7ec74b72ef235646bba0c"
MD = "e734e1ad873172ca589e9e4f2ced2966f71d9628"


def excerpt(path, *args):
    return subprocess.check_output([sys.executable, "-B", HERE/path, *args], cwd=HERE)


def publish(target):
    files = {"arm.json": excerpt("arm/excerpt.py", "arm/reports"),
             "channel.json": excerpt("channel/summary.py", "channel/evidence", CHANNEL),
             "md.json": excerpt("md/excerpt.py", "md/report.json")}
    arm, channel, md = (json.loads(files[k]) for k in ("arm.json", "channel.json", "md.json"))
    for mode in ("OFF", "ON"):
        if (channel["profiles"][mode]["total_cases"] != 42
                or md["profiles"][mode]["boots"] != 12
                or arm["profiles"][mode]["async_tx_dma"] != ("y" if mode == "ON" else "n")):
            raise ValueError(f"{mode}: campaign coverage changed")
    hashes = {k: sha256(v).hexdigest() for k, v in files.items()}
    manifest = dict(topic="xor-dma-01", version="v1", campaign="XOR-DMA-01",
                    sources={"arm/reports": ARM, "channel/summary input recipe": CHANNEL,
                             "channel/evidence": "e2d855de05d5c7e4e4c913541411e3defaa91fb4", "md/report.json": MD},
                    reproduce=["cd tools/async-tx-dma", "python3 -B export_wiki.py NEW_DIR"],
                    transform="Three summary scripts. See receipt hashes and per-profile checks.",
                    units="bytes, map and descriptor counts, checks and boots",
                    limits="Static LCD build, host fixture and ARM926. No physical DMA or timing evidence.",
                    fit_allowed=False, attachments=hashes)
    files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    checks = "".join(f"{sha256(data).hexdigest()}  {name}\n"
                     for name, data in sorted(files.items()))
    target.mkdir(parents=True)
    for name, data in files.items():
        (target / name).write_bytes(data)
    (target / "SHA256SUMS.txt").write_text(checks, encoding="utf-8")


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
