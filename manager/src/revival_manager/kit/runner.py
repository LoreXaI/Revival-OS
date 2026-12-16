"""Version 1 of the TS-419P+ LCD Net offline kit adapter."""

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from ..device import PROFILE

from ..platform import inspect_host, linux_path
from ..secrets import unlock
from .archive import digest, unpack


@dataclass(frozen=True)
class Recipe:
    source: Path
    source_sha256: str
    commit: str
    kit: Path | None = None
    kit_sha256: str = ""
    release_id: str | None = None
    workspace_bytes: int = 0
    prepared: Path | None = None
    prepared_sha256: str = ""


@dataclass(frozen=True)
class Enrollment:
    vault: Path
    device: str
    kernel_release: str
    panel: str
    inventory: Path | None = None
    image_bytes: int = 0
    before: Path | None = None
    rollback: Path | None = None


def _check_manifest(folder: Path) -> dict:
    entries = {}
    for line in (folder / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) [ *](?:\./)?([a-zA-Z0-9_.+/-]+)", line)
        if (
            not match
            or ".." in Path(match[2]).parts
            or match[2].startswith("/")
            or match[2] in entries
        ):
            raise ValueError("KIT_INVALID_CHECKSUMS")
        if digest(folder / match[2]) != match[1]:
            raise ValueError("KIT_CHECKSUM_MISMATCH")
        entries[match[2]] = match[1]
    if not entries:
        raise ValueError("KIT_EMPTY_CHECKSUMS")
    return entries


class Runner:
    def __init__(self, work: Path, progress: Callable[[str], None]):
        self.work = work
        self.src, self.inputs, self.out = (
            work / "source",
            work / "inputs",
            work / "output",
        )
        self.out.mkdir(mode=0o700)
        self.steps = []
        self.progress = progress

    def run(self, step: str, *argv, capture=False, cwd=None) -> bytes:
        self.progress(step)
        result = subprocess.run(
            argv,
            check=False,
            cwd=cwd or self.src,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            umask=0o077,
            env={
                "PATH": linux_path(),
                "LC_ALL": "C",
                "HOME": str(self.work),
                "TMPDIR": str(self.work),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        if result.returncode:
            raise ValueError(f"KIT_STEP_FAILED {step} ({result.returncode})")
        self.steps.append(step)
        return result.stdout or b""

    def script(self, name, *args):
        self.run(name, "python3", "-I", self.src / "kit" / (name + ".py"), *args)

    def enroll(self, target: Enrollment, keys: Path, template_sha: str, update: bool):
        template = self.inputs / "root-template.ext4"
        candidate = self.out / "root.ext4"
        ssh = [
            "--host-key",
            keys / "host-key",
            "--authorized-key",
            keys / "administrator.pub",
        ]
        release = ["--release-key", keys / "release.pub"]
        options = ["--lcd-a125"] if target.panel == "a125" else []
        if update:
            if target.rollback:
                rollback = target.rollback.resolve(strict=True)
            else:
                rollback = self.work / "rollback.ext4"
                # Ask the checked-out kit for its actual GPT layout, never assume offsets.
                self.run(
                    "extract-rollback",
                    "python3",
                    "-I",
                    "-c",
                    """
import runpy,sys
kit=runpy.run_path(sys.argv[1])
with open(sys.argv[2],"rb") as src, open(sys.argv[3],"xb") as dst:
    region=kit["layout"](src)["p1"]
    src.seek(region["offset"])
    left=region["bytes"]
    if left>2**30: raise ValueError("p1 exceeds workspace")
    while left:
        block=src.read(min(left,1048576))
        if not block: raise ValueError("short read")
        dst.write(block)
        left-=len(block)
""",
                    self.src / "buildroot/full-system/usb-release-update.py",
                    target.before.resolve(),
                    rollback,
                )
            # Refuse silent changes to either trust anchor, the host or the admin.
            for field, local in (
                ("/etc/revival/usb-release-signers.pem", "release.pub"),
                ("/etc/revival/app-signers.pem", "swupdate.pub"),
                ("/etc/dropbear/host_key", "host-key"),
                ("/root/.ssh/authorized_keys", "administrator.pub"),
            ):
                incumbent = self.run(
                    "identity-check",
                    "debugfs",
                    "-R",
                    f"cat {field}",
                    rollback,
                    capture=True,
                )
                if incumbent != (keys / local).read_bytes():
                    raise ValueError("KIT_IDENTITY_MISMATCH")
            root = self.run(
                "root-uuid",
                "blkid",
                "-p",
                "-s",
                "UUID",
                "-o",
                "value",
                rollback,
                capture=True,
            )
            state = self.run(
                "state-uuid",
                "debugfs",
                "-R",
                "cat /etc/revival/state-uuid",
                rollback,
                capture=True,
            )
            options.extend(["--root-uuid", root.strip(), "--state-uuid", state.strip()])
        self.script(
            "provision-root",
            "--template",
            template,
            "--sha256",
            template_sha,
            *ssh,
            *release,
            "--swupdate-key",
            keys / "swupdate.pub",
            *options,
            "--output",
            candidate,
        )
        if update:
            self.script(
                "sign-update",
                "--before",
                target.before.resolve(),
                "--candidate",
                candidate,
                "--rollback",
                rollback,
                "--kernel-release",
                target.kernel_release,
                "--ed25519-key",
                keys / "release.key",
                "--ed25519-public-key",
                keys / "release.pub",
                "--rsa-key",
                keys / "swupdate.key",
                "--rsa-public-key",
                keys / "swupdate.pub",
                "--output",
                self.out / "signed",
            )
            _check_manifest(self.out / "signed")
            return
        kernel = self.out / "kernel"
        self.script(
            "provision-kernel",
            "--inputs",
            self.inputs / "kernel",
            "--inventory",
            target.inventory.resolve(),
            "--output",
            kernel,
        )
        self.script(
            "assemble-usb",
            candidate,
            self.out / "usb",
            "--kernel-release",
            target.kernel_release,
            "--image-bytes",
            str(target.image_bytes),
        )
        rescue = self.inputs / "rescue"
        cpio = self.work / "gen_init_cpio"
        self.run("gen-init-cpio", "cc", "-O2", rescue / "gen_init_cpio.c", "-o", cpio)
        self.script(
            "pack-rescue",
            "--usb-image",
            self.out / "usb/usb.img",
            "--kernel-build",
            kernel,
            "--gen-init-cpio",
            cpio,
            "--busybox",
            rescue / "busybox/busybox",
            "--dropbear",
            rescue / "dropbear",
            *ssh,
            *release,
            "--update-runtime",
            rescue / "runtime",
            "--uart1-fan-bundle",
            rescue / "fan",
            "--lcd-panel",
            rescue / "qcontrol-lcd",
            "--fdtget",
            shutil.which("fdtget", path=linux_path()),
            "--output",
            self.out / "rescue",
        )
        _check_manifest(self.out / "rescue")


def prepare(
    recipe: Recipe,
    output: Path,
    mode: str,
    target: Enrollment | None = None,
    password: str = "",
    *,
    progress: Callable[[str], None] = lambda step: None,
) -> dict:
    """Run only on trusted, pinned inputs. Never writes devices or mutates an incumbent."""
    output = output.absolute()
    if os.path.lexists(output) or not output.parent.is_dir():
        raise ValueError("KIT_NEW_OUTPUT_REQUIRED")
    minimum = max(recipe.workspace_bytes, (12 if mode == "developer" else 2) << 30)
    inputs = {"source": recipe.source_sha256}
    if mode != "developer":
        if not target or target.panel not in ("a125", "none") or not recipe.kit:
            raise ValueError("KIT_ENROLLMENT_REQUIRED")
        inputs["kit"] = recipe.kit_sha256
        if mode == "update":
            if not target.before:
                raise ValueError("KIT_INCUMBENT_REQUIRED")
            files = {"before": target.before}
            if target.rollback:
                files["rollback"] = target.rollback
        else:
            if not target.inventory or target.image_bytes <= 0:
                raise ValueError("KIT_INVENTORY_REQUIRED")
            files = {"inventory": target.inventory}
            minimum += target.image_bytes
        files["vault"] = target.vault
    host = inspect_host(output.parent, mode, minimum)
    if not host["ready"]:
        raise ValueError("KIT_HOST " + ",".join(host["blockers"]))
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".kit-") as temp:
        job = Runner(Path(temp), progress)
        unpack(recipe.source, recipe.source_sha256, job.src, 512 << 20, recipe.commit)
        scope = {
            "standard": "offline-assembly",
            "update": "signed-bundle",
            "developer": "services-base",
        }[mode]
        if mode == "developer" and recipe.prepared:
            scope = "integrated-template"
            inputs["prepared"] = recipe.prepared_sha256
            unpack(
                recipe.prepared,
                recipe.prepared_sha256,
                job.inputs,
                8 << 30,
                allow_links=True,
            )
            template = job.out / "root-template.ext4"
            job.run(
                "build-preview-template",
                "bash",
                job.src / "kit/build-preview-template.sh",
                job.inputs,
                template,
            )
            job.run("verify-template", "e2fsck", "-fn", template)
        elif mode == "developer":
            job.script("build-root", job.out / "services")
            _check_manifest(job.out / "services")
        else:
            unpack(recipe.kit, recipe.kit_sha256, job.inputs, 512 << 20)
            metadata = (job.inputs / "BUILD-INFO.txt").read_text().splitlines()
            commits = [s for s in metadata if s.startswith("Source commit:")]
            if commits != [f"Source commit: {recipe.commit}"]:
                raise ValueError("KIT_COMMIT_MISMATCH")
            manifest = _check_manifest(job.inputs)
            kernel = (
                (job.inputs / "kernel/include/config/kernel.release")
                .read_text()
                .strip()
            )
            if kernel != target.kernel_release or "root-template.ext4" not in manifest:
                raise ValueError("KIT_PROFILE_MISMATCH")
            inputs.update({key: digest(path) for key, path in files.items()})
            with unlock(target.vault, target.device, password, job.work) as keys:
                job.enroll(
                    target, keys, manifest["root-template.ext4"], mode == "update"
                )
            if any(digest(path) != inputs[key] for key, path in files.items()):
                raise ValueError("KIT_INPUT_CHANGED")
        outputs = {
            str(f.relative_to(job.out)): digest(f)
            for f in job.out.rglob("*")
            if f.is_file()
        }
        if mode == "standard":
            witness = json.loads((job.out / "usb/assembly.json").read_text())
            for name in ("root.ext4", "usb.img", "state.ext4"):
                if (
                    witness["sha256"][name]
                    != outputs[name if name == "root.ext4" else "usb/" + name]
                ):
                    raise ValueError("KIT_WITNESS_MISMATCH")
        report = {
            "contract": 1,
            "profile": PROFILE["id"],
            "mode": mode,
            "steps": job.steps,
            "scope": scope,
            "release_id": recipe.release_id,
            "commit": recipe.commit,
            "tools": host["tools"],
            "inputs": inputs,
            "outputs": outputs,
        }
        (job.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        if os.path.lexists(output):
            raise ValueError("KIT_NEW_OUTPUT_REQUIRED")
        job.out.rename(output)
        return report
