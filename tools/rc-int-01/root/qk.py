"""Run the pinned QK-01 RAID1 campaign against a verified integration p1."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp

QK = "174b2cfd0d7ae93f27d7656d7f0de9072908ad67"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bridge", "lab", "image", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("digest")
    a = parser.parse_args()
    base = a.lab.resolve(strict=True)
    image = a.image.resolve(strict=True)
    if sha(image) != a.digest:
        raise ValueError("p1 mismatch")
    out = a.output.absolute()
    out.mkdir()
    source = out/"src"
    source.mkdir()
    git = ["git", "-C", str(a.bridge)]
    if sp.check_output(git+["rev-parse", "HEAD"], text=True).strip() != QK:
        raise ValueError("QK checkout mismatch")
    archive = sp.check_output(git+["archive", QK, "tools/kirkwood-sim", "buildroot"])
    sp.run(["tar", "-x", "-C", source], input=archive, check=True)
    cwd = source/"tools/kirkwood-sim/qk01"
    file = cwd/"inputs.json"
    manifest = json.loads(file.read_text())
    # Preserve the upstream runner, select a new, explicit SHA for the RAID1 input.
    mount = out/"inputs"
    mount.mkdir()
    for key, name in manifest["paths"].items():
        link = mount/name
        link.parent.mkdir(exist_ok=True, parents=True)
        link.symlink_to(image if key == "root" else (base/name).resolve(strict=True))
    manifest["sha256"]["root"] = a.digest
    file.write_text(json.dumps(manifest, indent=2)+"\n")
    for runner, digest in manifest["runner_sha256"].items():
        if sha(Path(__file__).resolve().parents[3]/runner) != digest:
            raise ValueError("runner drift: "+runner)
    # Distinguish this acquisition from the historical calibration family.
    script = cwd/"qk.py"
    stamp = 'family="r4.virtual-md-v1"'
    if script.read_text().count(stamp) != 1:
        raise ValueError("family drift")
    script.write_text(script.read_text().replace(stamp, 'family="RC-INT-01.virtual-md-v1"'))
    # Diagnostics restricted to synthetic NFS jobs, never record a serial transcript.
    services = cwd/"services.py"
    source_text = services.read_text()
    hook = '            reply = sh("wait $qkpid && grep -Fx good /run/qk.ok && "'
    guard = """            status = sh("wait $qkpid; echo QK_JOB_RC=$?")
            if "QK_JOB_RC=0" not in status:
                diagnostic = sh("wc -c /run/qk.data /run/qk.return /srv/revival/data/qk/nfs 2>/dev/null; "
                                "cat /run/qk.log /run/qk.nfsdd; df -k /run; true")
                raise ValueError((job["id"],diagnostic[-900:]))
            reply = sh("grep -Fx good /run/qk.ok && " """
    if source_text.count(hook) != 1:
        raise ValueError("NFS diagnostics drift")
    services.write_text(source_text.replace(hook, guard.rstrip()))
    env = dict(os.environ, GIT_DIR=sp.check_output(git+["rev-parse", "--absolute-git-dir"],
                                                  text=True).strip())
    cmd = [base/"smb-191-server/env/bin/python", "-B", script, "pipeline",
           "--lab", mount, "--scenario", "raid1-full", "--out", out/"pair"]
    sp.run(cmd, check=True, env=env, cwd=cwd)
    if sha(image) != a.digest:
        raise ValueError("p1 drift")


if __name__ == "__main__":
    os.umask(0o077)
    main()
