"""Verify temporary synthetic LCD wrappers and emit a build matrix."""
import csv
from hashlib import sha256
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from architecture.phase4.audit_firstboot import require, verified_files
from recovery.phase4.check_ram_map import (
    check_decompression, check_dtb, legacy_payload, validate_intervals,
)

KERNEL = REPO / "buildroot/full-system/kernel"
PACK = runpy.run_path(str(KERNEL / "pack-hardware-checkpoint.py"))


def synthetic_dtb(base, work, config):
    inventory = work / "synthetic.ini"
    inventory.write_text("[eth0]\naddress=02:00:00:00:00:01\nPHYAD: 0\n"
                         "[eth1]\naddress=02:00:00:00:00:02\nPHYAD: 1\n")
    stage, uart = work / "stage.dtb", work / "uart.dtb"
    dtc = shutil.which("dtc")
    subprocess.run([sys.executable, "-B", KERNEL / "prepare-stage-dtb.py",
                    "--base", base, "--inventory", inventory,
                    "--fdtget", shutil.which("fdtget"), "--fdtput", shutil.which("fdtput"),
                    "--output", stage], check=True)
    subprocess.run([sys.executable, "-B", REPO / "buildroot/thermal-autonomy/prepare-uart1-dtb.py",
                    stage, uart, "--dtc", dtc], check=True)
    return PACK["lcd_dtb"](uart.read_bytes(), dtc, config)


def inspect(bundle, dtb, path):
    names = verified_files(bundle)
    require({"zImage", "vmlinux", "compressed-vmlinux", "notes", ".config",
             "mv643xx_eth.c", "mv643xx_eth.o"} <= names, "incomplete build")
    body = (bundle / "zImage").read_bytes()
    wire = PACK["LEGACY"](body + dtb, 2, 0, 0x04000000, ("LCD Lab " + bundle.name).encode())
    require(len(wire) <= 7 * 0x40000, "larger than LCD checkpoint budget")
    path.write_bytes(wire)
    payload, start, entry = legacy_payload(path, 2, 0)
    require(payload == body + dtb and start == entry == 0x04000000, "wrapper")
    offset = check_dtb(payload, dtb)
    resident = check_decompression(payload, offset, bundle / "vmlinux", bundle / "compressed-vmlinux")
    validate_intervals([(0, 0x8000, "early parameters and page table"),
                        (0x8000, 0x8000 + resident, "kernel"),
                        (0x800000, 0xa00000, "kernel staging"),
                        (0xa00000, 0x1300000, "RootFS1"),
                        (start, start + len(payload) + (4 << 20), "zImage, DTB and workspace")],
                       print_map=False)
    require((bundle / "notes").stat().st_size, "missing build identity")
    hashes = [sha256((bundle / name).read_bytes()).hexdigest()
              for name in ("notes", ".config", "mv643xx_eth.c", "mv643xx_eth.o")]
    relocs = subprocess.check_output(["readelf", "-rW", bundle / "mv643xx_eth.o"], text=True)
    clocks = sum("R_ARM_CALL" in row and row.endswith(" ktime_get") for row in relocs.splitlines())
    require(clocks == (2 if bundle.name.endswith("-on") else 0), "unexpected clock probe sites")
    return [bundle.name, len(body), sha256(body).hexdigest(), len(wire), 0x200000 - len(wire),
            *hashes, sha256(wire).hexdigest(), clocks]


def main(artifacts, base, output):
    variants = ["stock-off"] + [f"eth0{i}-{m}" for i in range(5) for m in ("off", "on")]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        dtb = synthetic_dtb(base, work, (artifacts / "stock-off/.config").read_text())
        print("Synthetic DTB SHA-256", sha256(dtb).hexdigest())
        rows = [inspect(artifacts / variant, dtb, work / "wrapper.fixture") for variant in variants]
    with output.open("x", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["variant", "zImage_B", "zImage_sha256", "synthetic_wrapper_B",
                         "margin_2MiB_B", "notes_sha256", "config_sha256", "driver_sha256",
                         "object_sha256", "synthetic_wrapper_sha256", "ktime_get_call_sites"])
        writer.writerows(rows)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
