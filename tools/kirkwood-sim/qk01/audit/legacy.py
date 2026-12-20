"""Run unmodified historical system tests on their own disposable media."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

QK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(QK))
from inputs import check, sha
from guest import make_state, seed_dtb

REPO = QK.parents[2]
RUNNERS = {
    "md": ("buildroot/full-system/storage-layout/test-raid-personalities-qemu.py", "root_md",
           ("PASS passive status,",)),
    "services": ("buildroot/full-system/test-data-write-services-qemu.py", "root",
                 ("PASS NFS inspection distinguishes", "PASS independent policies,",
                  "PASS NFS autostart changes", "PASS live SMB/NFS status",
                  "PASS root partition SHA-256 unchanged")),
}


def run(profile, paths, manifest):
    runner, root, checks = RUNNERS[profile]
    count = len(checks)
    digest = manifest["runner_sha256"][runner]
    with tempfile.TemporaryDirectory(prefix="qk-legacy-") as name:
        work = Path(name)
        dtb = work / "seeded.dtb"
        seed_dtb(paths, dtb)
        command = [sys.executable, "-B", REPO / runner, "--root", paths[root],
                   "--kernel", paths["kernel"], "--qemu", paths["qemu"],
                   "--dtb", dtb, "--console", work / "console"]
        if profile == "services":
            state = work / "state.ext4"
            make_state(paths[root], state)
            command += ["--state", state, "--smbclient", paths["smbclient"],
                        "--qemu-data", paths["qemu_data"]]
        # The runner owns guest timeouts and its pexpect finally block. Keep
        # logs local and short-lived and do not forward raw guest transcripts.
        env = dict(os.environ, TMPDIR=name, PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONOPTIMIZE", None)  # historical tests use assert
        result = sp.run(command, cwd=REPO, env=env, capture_output=True, text=True, errors="replace")
        passed = [x for x in result.stdout.splitlines() if x.startswith("PASS ")]
        frames = re.findall(r'File "[^"]*/([\w.-]+\.py)", line (\d+)', result.stderr)
    if sha(paths[root]) != manifest["sha256"][root] or work.exists():
        raise ValueError(f"{profile} base or cleanup")
    if (result.returncode or len(passed) != count
            or any(sum(row.startswith(prefix) for row in passed) != 1 for prefix in checks)):
        raise ValueError(f"{profile} rc={result.returncode} checks={len(passed)}/{count} {frames}")
    return dict(runner=runner, runner_sha256=digest, root=root, base_unchanged=True, checks=passed,
                accounts=False, access=False, status_fixture=profile == "services",
                temporary_files_removed=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("lab", type=Path)
    cli.add_argument("--profile", choices=["all", *RUNNERS], default="all")
    args = cli.parse_args()
    paths, manifest = check(args.lab)
    profiles = list(RUNNERS) if args.profile == "all" else [args.profile]
    report = [run(p, paths, manifest) for p in profiles]
    check(args.lab)
    print(json.dumps(dict(profile=args.profile, seeded_versatile_dtb=True, inputs_unchanged=True,
                          inputs_sha256=sha(QK / "inputs.json"), historical=report), indent=2))
