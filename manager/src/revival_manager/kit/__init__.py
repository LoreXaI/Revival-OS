"""Desktop and CLI entry points for the versioned offline adapter."""

import getpass
import json
import os
from pathlib import Path

from ..device import PROFILE
from ..platform import TOOLS, inspect_host
from ..secrets import import_identity
from .runner import Enrollment, Recipe, prepare


def _catalog(config: dict) -> Recipe:
    from ..catalog import Catalog
    from ..core import CACHE

    catalog = Catalog(CACHE / "official")
    offline = config.get("offline", False)
    catalog.refresh(offline=offline)
    mode = config["mode"]
    release = catalog.select(
        operation="update" if mode == "update" else "build",
        channel=config.get("channel", "stable"),
        current=config.get("current"),
        release_id=config.get("release_id"),
    )
    if not release or release["build_environment"]["recipe"] != PROFILE["recipe"]:
        raise ValueError("KIT_RELEASE_UNAVAILABLE")
    assets = release["artifacts"]
    source = next(a for a in assets if a["id"] == release["source_archive"])
    kits = [a for a in assets if a["role"] == "kit"]
    if mode != "developer" and len(kits) != 1:
        raise ValueError("KIT_ASSET_MISSING")
    rid = release["release_id"]
    path = catalog.fetch(rid, source["id"], offline=offline)
    kit = kits[0] if mode != "developer" else None
    return Recipe(
        path,
        source["sha256"],
        release["source_commit"],
        catalog.fetch(rid, kit["id"], offline=offline) if kit else None,
        kit["sha256"] if kit else "",
        rid,
        release["workspace_bytes"],
    )


def run_config(
    config_path: Path,
    password: str,
    *,
    trust_local_code: bool = False,
    allow_build: bool = False,
    expected_mode: str | None = None,
    force_offline: bool = False,
    progress=lambda step: None,
) -> dict:
    """Resolve relative paths beside the owner's configuration, never from a release."""
    path = Path(config_path).absolute()
    if not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("KIT_CONFIG_INVALID")
    config = json.loads(path.read_text(encoding="utf-8"))
    mode = config.get("mode")
    if mode not in TOOLS or config.get("contract") != 1:
        raise ValueError("KIT_CONTRACT_UNSUPPORTED")

    if expected_mode is not None and mode != expected_mode:
        raise ValueError("KIT_MODE_MISMATCH")
    if force_offline:
        config["offline"] = True
    if mode == "developer" and config.get("offline") and "prepared" not in config:
        raise ValueError("KIT_NETWORK_BUILD_BLOCKED")

    def local(field):
        return path.parent / config[field]

    if mode == "developer" and not allow_build:
        raise ValueError("KIT_BUILD_CONSENT_REQUIRED")
    target = None
    if mode != "developer":
        target = Enrollment(
            local("vault"),
            config["device"],
            config["kernel_release"],
            config["panel"],
            inventory=local("inventory") if mode == "standard" else None,
            image_bytes=config.get("image_bytes", 0),
            before=local("before") if mode == "update" else None,
            rollback=local("rollback")
            if mode == "update" and not config.get("extract_rollback")
            else None,
        )
    if "source" in config:
        if not trust_local_code:
            raise ValueError("KIT_LOCAL_CODE_CONSENT_REQUIRED")
        recipe = Recipe(
            local("source"),
            config["source_sha256"],
            config["commit"],
            local("kit") if target else None,
            config.get("kit_sha256", ""),
            prepared=local("prepared")
            if mode == "developer" and "prepared" in config
            else None,
            prepared_sha256=config.get("prepared_sha256", ""),
        )
    else:
        if "prepared" in config:
            raise ValueError("KIT_LOCAL_CODE_CONSENT_REQUIRED")
        recipe = _catalog(config)
    if os.name == "nt":
        from ..platform.bridge import windows_prepare

        return windows_prepare(
            recipe, local("output"), mode, target, password, progress
        )
    return prepare(recipe, local("output"), mode, target, password, progress=progress)


def _kit(args):
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if config.get("mode") == "developer":
        if not args.allow_build:
            raise ValueError("KIT_BUILD_CONSENT_REQUIRED")
        password = ""
    else:
        password = getpass.getpass("Passphrase vault: ")
    return run_config(
        args.config,
        password,
        trust_local_code=args.trust_local_code,
        allow_build=args.allow_build,
        force_offline=args.offline,
        expected_mode=config["mode"],
    )


def _import(args):
    password = getpass.getpass("Nuova passphrase vault: ")
    if password != getpass.getpass("Ripeti passphrase: "):
        raise ValueError("VAULT_CONFIRMATION_MISMATCH")
    import_identity(args.source, args.output, args.device, password)
    return {"vault": "created"}


def add_commands(subparsers):
    from ..platform.wsl import add_command

    add_command(subparsers)
    env = subparsers.add_parser("environment", help="Controlla strumenti e spazio")
    env.add_argument("--workspace", type=Path, default=Path.cwd())
    env.add_argument("--mode", choices=TOOLS, default="standard")
    env.add_argument("--required-bytes", type=int, default=0)
    env.set_defaults(
        handler=lambda args: inspect_host(
            args.workspace, args.mode, args.required_bytes
        )
    )
    vault = subparsers.add_parser(
        "vault", help="Importa le chiavi del kit in un nuovo vault"
    )
    vault.add_argument("source", type=Path)
    vault.add_argument("output", type=Path)
    vault.add_argument("--device", required=True)
    vault.set_defaults(handler=_import)
    kit = subparsers.add_parser(
        "kit", help="Prepara immagini o firma un bundle offline"
    )
    kit.add_argument("config", type=Path)
    kit.add_argument(
        "--trust-local-code",
        action="store_true",
        help="Esegui codice locale già verificato",
    )
    kit.add_argument(
        "--allow-build",
        action="store_true",
        help="Consenti la build e i download Buildroot",
    )
    kit.add_argument("--offline", action="store_true", help="Blocca i download")
    kit.set_defaults(handler=_kit)
