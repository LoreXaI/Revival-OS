# SPDX-License-Identifier: GPL-3.0-or-later
"""Run only on synthetic QK-01 disks. No client, host NIC or physical device."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "web": ("package/revival-lan-observer/web-access-policy.sh",
            "/usr/lib/revival/web-access-policy.sh",
            "1ecde8e9dfbdc6c0ce0f4e23953be857b441bcf644212c17fca77bc38b8c7d1c"),
    "fan": ("thermal-autonomy/stable/fan-sensors.sh",
            "/usr/libexec/revival/thermal/fan-sensors.sh",
            "2ea7ddaffb3e009c59841079dc0299ed10fdc46a39a0155f2aef849f6b5e0fde"),
}
ARMS = {"ref": (), "web": ("web",), "fan": ("fan",), "both": ("fan", "web")}
# Two distinct boots per full arm at default timing. Stress clocks are separate.
CASES = {f"{arm}-{rep}": (arm, 2047, 36000, 3) for rep in ("a", "b") for arm in ARMS}
for tag, arms, mask, temp, shift in (
        ("web", ("ref", "web"), 32, 36000, 3),
        ("thermal", ("ref", "fan"), 3, 36000, 3),
        ("hot", ("ref", "fan"), 2047, 52000, 3),
        ("clock", ("ref", "both"), 2047, 36000, 2)):
    for arm in arms:
        CASES[arm+"-"+tag] = (arm, mask, temp, shift)


def digest(data):
    return sha256(data).hexdigest()


def read(image, path):
    return sp.check_output(["debugfs", "-R", "cat "+path, image], stderr=sp.DEVNULL)


def prepare(work, idle):
    work.mkdir(mode=0o700)
    (work/"module").mkdir()
    shutil.copyfile(Path(os.environ["K"]).parent/"module/meter.ko", work/"module/meter.ko")
    ref = work / "ref"
    sp.run([sys.executable, "-B", idle/"compose.py", ref, "--auto"], check=True)
    inputs = {}
    for arm, changes in ARMS.items():
        dest = work/arm
        image = dest/"base.ext4"
        if changes:
            dest.mkdir()
            shutil.copyfile(ref/"base.ext4", image)
        edits = []
        expected = {}
        for role, (source, path, original) in FILES.items():
            raw = read(image, path)
            if digest(raw) != original:
                raise ValueError("unexpected guest file "+role)
            if role in changes:
                raw = (ROOT/"buildroot"/source).read_bytes()
                if digest(raw) == original:
                    raise ValueError("missing change "+role)
                (dest/role).write_bytes(raw)
                edits += ["rm "+path, f"write {role} {path}", f"set_inode_field {path} mode 0100644"]
            expected[role] = digest(raw)
        if edits:
            sp.run(["debugfs", "-w", "-f", "-", image], input="\n".join(edits)+"\n",
                   cwd=dest, text=True, check=True)
            sp.run(["e2fsck", "-fn", image], check=True)
        for role, (_, path, _) in FILES.items():
            if digest(read(image, path)) != expected[role]:
                raise ValueError("overlay "+role)
        inputs[arm] = expected
    (work/"pins.json").write_text(json.dumps(inputs, sort_keys=True, indent=2)+"\n")


def main():
    os.umask(0o077)
    work = Path(sys.argv[1]).resolve()
    idle = Path(os.environ["Q"])/"eth06/observer/idle"
    prepare(work, idle)

    def launch(name):
        arm, mask, temp, shift = CASES[name]
        rc = sp.call(["bash", idle/"launch.sh", work/arm, work/name, str(mask),
                      "300", str(temp), str(shift)])
        if rc == 0 and mask & 32:
            log = (work/name/"console").read_text()
            if "QK_AUTO_READY" not in log or log.count("/usr/sbin/lighttpd -D -f /run/") != 2:
                raise RuntimeError("web startup "+name)
        print(name, rc, flush=True)
        return rc
    with ThreadPoolExecutor(max_workers=4) as pool:
        return int(any(list(pool.map(launch, CASES))))


if __name__ == "__main__":
    sys.exit(main())
