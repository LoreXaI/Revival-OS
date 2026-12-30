"""Reconcile the RX-PAGE dependencies with an archived kernel, without loading modules."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

PREFIX = ("shmem_rx_", "rxext_")
IMPORTS = {"tmpfs_nfsd": ["shmem_rx_register", "shmem_rx_withdraw"],
           "combined_nfsd": ["shmem_rx_register", "shmem_rx_withdraw"],
           "ext4": ["rxext_get_folio"]}


def equal(value, expected, label):
    if value != expected:
        raise ValueError(f"{label} mismatch")


def checked(path, expected):
    data = path.read_bytes()
    equal(hashlib.sha256(data).hexdigest(), expected, path.name)
    return data


def verify(record):
    equal(set(record["objects"]), set(IMPORTS), "object set")
    for mode in ("tmpfs", "ext4"):
        equal(record[mode]["config"], record["diag"]["config"], "selected options")
        equal(record[mode]["config_sha256"], record["diag"]["config_sha256"], "configuration")
    for module, dependencies in IMPORTS.items():
        equal(record["objects"][module]["imports"], dependencies, module)
        source = "tmpfs" if module == "tmpfs_nfsd" else "ext4"
        for symbol in dependencies:
            equal(record[source]["exports"].get(symbol), "vmlinux", symbol)
            if symbol in record["diag"]["exports"]:
                raise ValueError(f"reassess availability of {symbol}")
    equal(record["driver_replay"]["cases"], 524288, "RX-SYNC geometry")
    equal(record["patches"]["rxsync/h3-rxsync.patch"],
          record["driver_replay"]["controls"]["rxsync"]["patch"], "RX-SYNC patch")


def check_sim(record, path):
    evidence = path / "wiki/docs/testing/evidence/asym01-selezione/v1"
    for name, digest in record["input"].items():
        checked(evidence / name, digest)
    equal(json.loads((evidence / "results.json").read_bytes())["wall_percent"],
          record["series"], "guest contrasts")
    for name, digest in record["patches"].items():
        checked(path / "tools/kirkwood-sim/asym01" / name, digest)


def check_objects(record, paths):
    for name, root in zip(("diag", "tmpfs", "ext4"), paths[:3]):
        kernel = record[name]
        config = checked(root / ".config", kernel["config_sha256"]).decode().splitlines()
        for option, value in kernel["config"].items():
            if f"{option}={value}" not in config:
                raise ValueError(option)
        table = checked(root / "Module.symvers", kernel["symvers_sha256"])
        rows = (line.split() for line in table.decode().splitlines())
        exports = {row[1]: row[2] for row in rows if row[1].startswith(PREFIX)}
        equal(exports, kernel["exports"], name)
    for name, path in zip(IMPORTS, paths[3:]):
        module = record["objects"][name]
        checked(path, module["sha256"])
        lines = subprocess.check_output(["readelf", "-Ws", str(path)], text=True).splitlines()
        imports = [r[7] for r in map(str.split, lines)
                   if len(r) >= 8 and r[6] == "UND" and r[7].startswith(PREFIX)]
        equal(sorted(imports), module["imports"], name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--sim", type=Path)
    parser.add_argument("--objects", nargs=6, type=Path,
                        metavar=("DIAG", "SHMEM", "EXT4", "NFSD_TMPFS", "NFSD_COMBINED", "EXT4_KO"))
    args = parser.parse_args()
    report = json.loads(args.report.read_bytes())
    verify(report)
    if args.sim:
        check_sim(report, args.sim)
    if args.objects:
        check_objects(report, args.objects)
    print("DIAG v2 lacks the three RX-PAGE exports recorded in experimental kernels")
