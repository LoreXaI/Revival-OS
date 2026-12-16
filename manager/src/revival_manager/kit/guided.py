"""Offline local preparation from a reviewed release descriptor and separate archives."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

from ..platform import linux_path
from ..secrets import import_identity
from .archive import digest


def new_identity(folder, device, password):
    if len(password) < 12:
        raise ValueError("VAULT_PASSPHRASE_TOO_SHORT")
    if os.name == "nt":
        from ..platform.bridge import windows_identity

        return windows_identity(folder, device, password)
    if os.name != "posix" or os.geteuid() == 0:
        raise ValueError("VAULT_LINUX_REQUIRED")
    admin = ed25519.Ed25519PrivateKey.generate()
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        keys = Path(temp)
        subprocess.run(
            ["dropbearkey", "-t", "ed25519", "-f", keys / "host-key"],
            check=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={"PATH": linux_path()},
            umask=0o077,
        )
        for name, key in (
            ("release", ed25519.Ed25519PrivateKey.generate()),
            ("swupdate", rsa.generate_private_key(65537, 3072)),
        ):
            (keys / (name + ".key")).write_bytes(
                key.private_bytes(
                    ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()
                )
            )
            (keys / (name + ".pub")).write_bytes(
                key.public_key().public_bytes(
                    ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo
                )
            )
        (keys / "administrator.pub").write_bytes(
            admin.public_key().public_bytes(
                ser.Encoding.OpenSSH, ser.PublicFormat.OpenSSH
            )
            + b"\n"
        )
        with (folder / "administrator").open("xb") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(
                admin.private_bytes(
                    ser.Encoding.PEM,
                    ser.PrivateFormat.OpenSSH,
                    ser.BestAvailableEncryption(password.encode()),
                )
            )
        import_identity(keys, folder / "device.vault", device, password)


def configure(params, password):
    """Output paths and owner selection are always local decisions."""
    if params.get("consent") is not True:
        raise ValueError("KIT_CONSENT")
    template = Path(params["descriptor"])
    if not template.is_file() or template.stat().st_size > 65536:
        raise ValueError("KIT_CONFIG_INVALID")
    raw = template.read_bytes()
    if (
        "descriptor_hash" in params
        and hashlib.sha256(raw).hexdigest() != params["descriptor_hash"]
    ):
        raise ValueError("KIT_DIGEST_MISMATCH")
    data = json.loads(raw)
    if data["contract"] != 1:
        raise ValueError("KIT_CONTRACT_UNSUPPORTED")
    device = params["device"].strip()
    if not re.fullmatch(r"[a-zA-Z0-9._+-]{1,64}", device):
        raise ValueError("VAULT_DEVICE_REQUIRED")
    target = Path(params["destination"])
    if not target.is_absolute() or target.exists():
        raise ValueError("KIT_NEW_OUTPUT_REQUIRED")
    config = {
        k: data[k] for k in ("commit", "source_sha256", "kit_sha256", "kernel_release")
    }
    for name in ("source", "kit"):
        path = Path(params[name])
        if not path.is_absolute() or digest(path) != config[name + "_sha256"]:
            raise ValueError("KIT_DIGEST_MISMATCH")
        config[name] = str(path)
    config.update(
        contract=1,
        offline=True,
        mode=params["mode"],
        device=device,
        panel=params["panel"],
        output="output",
    )
    if config["panel"] not in ("a125", "none"):
        raise ValueError("KIT_PANEL_REQUIRED")
    if config["mode"] == "standard":
        macs = [params["eth0"].lower(), params["eth1"].lower()]
        if macs[0] == macs[1] or any(
            not re.fullmatch(r"[0-9a-f][02468ace](:[0-9a-f]{2}){5}", m)
            or m == "00:00:00:00:00:00"
            for m in macs
        ):
            raise ValueError("KIT_MAC_INVALID")
        size = int(params["bytes"])
        if size <= 0 or size % 512:
            raise ValueError("KIT_SIZE_INVALID")
        config.update(inventory="ethernet.ini", image_bytes=size)
    elif config["mode"] == "update":
        for key in (
            ("before",) if params.get("auto_rollback") else ("before", "rollback")
        ):
            path = Path(params[key])
            if not path.is_absolute() or not path.is_file() or path.is_symlink():
                raise ValueError("KIT_INCUMBENT_REQUIRED")
            config[key] = str(path)
    else:
        raise ValueError("KIT_MODE_MISMATCH")
    if params.get("auto_rollback") and config["mode"] == "update":
        config["extract_rollback"] = True
    create = params.get("create") is True
    if create:
        if config["mode"] != "standard":
            raise ValueError("KIT_INCUMBENT_REQUIRED")
        config["vault"] = "device.vault"
    else:
        vault = Path(params["vault"])
        if not vault.is_absolute() or not vault.is_file():
            raise ValueError("VAULT_PATH")
        config["vault"] = str(vault)
    target.mkdir(mode=0o700)
    if create:
        new_identity(target, device, password)
    if config["mode"] == "standard":
        with (target / "ethernet.ini").open("x", newline="\n") as f:
            for i, mac in enumerate(macs):
                f.write(f"[eth{i}]\naddress={mac}\nPHYAD: {i}\n")
    with (target / "kit.json").open("x", encoding="utf8") as f:
        json.dump(config, f, indent=2)
    return {
        "config": str(target / "kit.json"),
        "commit": config["commit"],
        "device": device,
        "new_identity": create,
    }


def inspect_folder(folder: Path):
    """Recognize separate archives by a local, reviewed descriptor. Never execute it."""
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("KIT_FOLDER_REQUIRED")
    descriptor = folder / "kit.json"
    if (
        not descriptor.is_file()
        or descriptor.is_symlink()
        or descriptor.stat().st_size > 65536
    ):
        raise ValueError("KIT_FOLDER_REQUIRED")
    data = json.loads(descriptor.read_bytes())
    if data["contract"] != 1 or not re.fullmatch(r"[a-f0-9]{40}", data["commit"]):
        raise ValueError("KIT_CONFIG_INVALID")
    for role in ("source", "kit"):
        name = data[role]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,199}", name):
            raise ValueError("KIT_CONFIG_INVALID")
        file = folder / name
        if (
            not file.is_file()
            or file.stat().st_size > 512 << 20
            or digest(file) != data[role + "_sha256"]
        ):
            raise ValueError("KIT_DIGEST_MISMATCH")
    return {
        "folder": str(folder),
        "commit": data["commit"],
        "descriptor_hash": digest(descriptor),
        "kernel": data["kernel_release"],
    }


def quick(params, password, progress, on_created=lambda folder: None):
    from uuid import uuid4

    from ..platform import inspect_host
    from . import run_config

    mode = params["mode"]
    if mode not in ("standard", "update") or params.get("consent") is not True:
        raise ValueError("KIT_CONSENT")
    progress("preflight")
    folder = Path(params["folder"])
    descriptor = folder / "kit.json"
    if inspect_folder(folder)["descriptor_hash"] != params["descriptor_hash"]:
        raise ValueError("KIT_DIGEST_MISMATCH")
    template = json.loads(descriptor.read_bytes())
    parent = Path(params["parent"])
    if not parent.is_absolute() or not parent.is_dir():
        raise ValueError("KIT_FOLDER_REQUIRED")
    size = int(params.get("bytes") or 0) if mode == "standard" else 0
    host = inspect_host(parent, mode, (2 << 30) + size)
    if (
        params.get("create")
        and os.name != "nt"
        and not shutil.which("dropbearkey", path=linux_path())
    ):
        host["blockers"].append("MISSING_dropbearkey")
    if host["blockers"]:
        raise ValueError("KIT_HOST " + ",".join(host["blockers"]))
    destination = parent / ("Revival-" + uuid4().hex[:10])
    progress("identity")
    cfg = configure(
        dict(
            params,
            descriptor=str(descriptor),
            destination=str(destination),
            source=str(folder / template["source"]),
            kit=str(folder / template["kit"]),
            auto_rollback=True,
            descriptor_hash=params["descriptor_hash"],
        ),
        password,
    )
    on_created(str(destination))
    report = run_config(
        Path(cfg["config"]),
        password,
        trust_local_code=True,
        expected_mode=mode,
        force_offline=True,
        progress=progress,
    )
    return dict(**cfg, folder=str(destination), report=report)
