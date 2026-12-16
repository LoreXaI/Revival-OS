"""Compare firmware contracts at two immutable commits, independent of the working tree."""

import argparse, json, subprocess
from pathlib import Path
from revival_manager.device import PROFILE
from revival_manager.core import changes

SCOPES = {
    "build": [
        "kit/build-root.py",
        "kit/build-preview-template.sh",
        "kit/build-kernel.sh",
        "buildroot/phase5/build-services.sh",
    ],
    "identity": [
        "kit/provision-root.py",
        "kit/provision-kernel.py",
        "recovery/firstboot-qualification/prepare-dtb.py",
    ],
    "usb": ["kit/assemble-usb.py", "buildroot/full-system/usb-release-update.py"],
    "rescue": [
        "kit/pack-rescue.py",
        "kit/preflight-nor.py",
        "buildroot/full-system/direct-rootfs1",
    ],
    "update": [
        "kit/sign-update.py",
        "buildroot/full-system/swupdate",
        "buildroot/full-system/revival-system-update",
        "buildroot/full-system/usb-release-update.py",
    ],
    "apps": ["apps", "buildroot/full-system/apps"],
    "management": ["buildroot/package/revival-lan-observer", "ui/phase4/settings.js"],
    "release": ["docs/releasing.md", "docs/releases", "wiki/docs/flows"],
}


def audit(repo, ref):
    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True
        ).strip()

    def snapshot(commit):
        return {
            key: git("ls-tree", commit, "--", *paths).splitlines()
            for key, paths in SCOPES.items()
        }

    new = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    old = PROFILE["baseline"]
    before, after = snapshot(old), snapshot(new)
    files = git("diff", "--name-only", old, new).splitlines()
    unclassified = [
        name
        for name in files
        if not any(
            name == p or name.startswith(p + "/")
            for paths in SCOPES.values()
            for p in paths
        )
    ]
    return dict(
        previous=old,
        current=new,
        review=changes(before, after),
        unclassified=unclassified,
        previous_contracts=before,
        current_contracts=after,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    print(json.dumps(audit(args.repo, args.revision), indent=2))
