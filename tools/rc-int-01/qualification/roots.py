"""Read-only check of per-variant p1 handoff records, declared deltas and MD module identities."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp

HISTORICAL = "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc"
LAB = "lib/modules/6.12.119-lcd-lab-revival-direct-services/"
MD = {LAB + "kernel/drivers/md/md-mod.ko":
      "49d31b9489efe34fa69d70c2446d51f668d745d18bfd0eda290f3286a409247f",
      LAB.replace("-lab-", "-net-") + "kernel/drivers/md/md-mod.ko":
      "1cabb0891cdc4b00979b3e32eff8a17cdd383b35e37c844aa521cb2ade30c53b"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def readback(root, name):
    require(re.fullmatch(r"[a-zA-Z0-9._+/-]+", name) and ".." not in name.split("/"), name)
    def read(op):
        return sp.check_output(["debugfs", "-R", f"{op} /{name}", root], stderr=sp.DEVNULL)
    metadata = read("stat").decode()
    if not metadata:
        return None, None
    mode = re.search(r"Type:\s+regular\s+Mode:\s+(0[0-7]+)", metadata)
    owner = re.search(r"User:\s+0\s+Group:\s+0\s+Project:\s+0\s+Size:\s+(\d+)", metadata)
    require(mode and owner, f"invalid type or owner {name}")
    content = read("cat")
    require(len(content) == int(owner[1]), f"incomplete read {name}")
    return hashlib.sha256(content).hexdigest(), oct(int(mode[1], 8))


S1_FILES = {
    "usr/sbin/revival-smb-read-only",
    "usr/sbin/revival-discovery",
    "usr/lib/revival/samba-s1/tx.so",
    "usr/libexec/revival/samba-s1/smbd",
    "usr/share/revival/samba-s1/SHA256SUMS",
}


def verify(old, folder, keys, overlay):
    require(sha(old) == HISTORICAL, "r4")
    measurements = {}
    base = None
    for target, key in keys.items():
        path = folder / f"{target}.ext4"
        record = folder / f"{target}.json"
        data = json.loads(record.read_text())
        require(sha(path) == key == data["sha256"] and HISTORICAL == data["base"], target)
        require(path.stat().st_size == data["size"] == 128 * 1024**2, target)
        changed = data["changes"]
        if base is None:
            base = changed
        elif target == "S1":
            require({k:v for k,v in changed.items() if k not in S1_FILES} == base, "non-Samba drift")
            require(set(changed) - set(base) == S1_FILES, "S1 delta")
            for name in S1_FILES:
                require(sha(overlay / name) == changed[name]["sha256"], f"S1 input {name}")
        elif target in {"X0", "X1"}:
            require({k:v for k,v in changed.items() if not k.startswith(LAB)} == base, "non-module drift")
        for name, row in changed.items():
            previous, _ = readback(old, name)
            require(previous == row["old"], f"incumbent {name}")
            require(readback(path, name) == (row["sha256"], row["mode"]), f"{target} {name}")
        for name, digest in MD.items():
            require(readback(path, name)[0] == digest, f"unexpected MD core {target}")
        measurements[target] = dict(root_sha256=key, manifest_sha256=sha(record),
                                     declared_changes=len(changed), md_core_sha256=MD,
                                     lcd_lab_delta=sorted(k for k in changed if k.startswith(LAB)))
    return measurements


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("r4", type=Path)
    cli.add_argument("roots", type=Path)
    cli.add_argument("overlay", type=Path)
    targets = ("S0", "S1", "X0", "X1")
    for name in targets:
        cli.add_argument(name)
    args = cli.parse_args()
    print(json.dumps(verify(args.r4, args.roots, {k:vars(args)[k] for k in targets}, args.overlay),
                     sort_keys=True, indent=2))
