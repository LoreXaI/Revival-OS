from dataclasses import asdict
from pathlib import Path
from .core import CACHE, Journal, plan
from .device import inventory, PROFILE


def perform(journal: Journal, op: str, params: dict, progress=lambda step: None):
    params = dict(params)
    password = params.pop("password", "")

    def work():
        if op == "wsl":
            from .platform.wsl import setup_wsl

            return setup_wsl(
                params["action"],
                consent=params.get("consent") is True,
                progress=progress,
            )
        if op == "releases":
            from .catalog.public import PublicCatalog
            from .catalog import CatalogError
            from uuid import uuid4
            import json

            cat = PublicCatalog(CACHE / "github", tuf_cache_dir=CACHE / "official")
            offline = params.get("offline", False)
            cat.refresh(offline=offline)
            items = cat.list(channel=params["channel"], kind=params["kind"])
            result = dict(items=items, last_sync=cat.last_sync)
            if params.get("destination"):
                parent = Path(params["destination"])
                if not parent.is_absolute() or not parent.is_dir():
                    raise ValueError("DESTINATION")
                item = next((x for x in items if x["tag"] == params.get("tag")), None)
                if not item or not item["pinned"]:
                    raise CatalogError("selection-changed")
                dest = parent / ("Revival-download-" + uuid4().hex[:8])
                report = cat.download(
                    item["tag"],
                    dest,
                    asset=params.get("asset") or None,
                    offline=offline,
                    progress=progress,
                )
                result["download"] = report
                journal.put("downloadFolder", str(dest))
                config = dest / "kit.json"
                if config.is_file():
                    mode = json.loads(config.read_bytes())["mode"]
                    if mode == "standard":
                        from .kit.guided import inspect_folder

                        result["kit"] = inspect_folder(dest)
                    elif mode == "developer":
                        result["developer"] = str(config)
            return result
        if op == "resident":
            from .resident import operate

            return operate(journal.get("device"), params, password, progress)
        if op == "discover":
            from .device.discovery import discover

            return discover()
        if op == "folder":
            from .kit.guided import inspect_folder

            return inspect_folder(Path(params["folder"]))
        if op == "quick":
            from .kit.guided import quick

            current = journal.get("device")
            if current and current.get("model") != PROFILE["model"]:
                raise ValueError("KIT_MODEL_MISMATCH")
            result = quick(
                params,
                password,
                progress,
                lambda folder: journal.put("lastFolder", folder),
            )
            return result
        if op == "configure":
            from .kit.guided import configure

            return configure(params, password)
        if op == "assembly":
            from .kit import run_config

            if params.get("consent") is not True:
                raise ValueError("KIT_CONSENT")
            return run_config(
                Path(params["config"]),
                password,
                trust_local_code=True,
                progress=progress,
                expected_mode=params["mode"],
                allow_build=params["mode"] == "developer",
                force_offline=params["offline"],
            )
        if op == "vault":
            from .secrets import import_identity

            if not all(Path(params[k]).is_absolute() for k in ("source", "output")):
                raise ValueError("VAULT_PATH")
            import_identity(
                Path(params["source"]),
                Path(params["output"]),
                params["device"],
                password,
            )
            return {"vault": "created"}
        if op == "inventory":
            target = inventory(**params)
            journal.put("device", target)
            return target
        if op == "plan":
            return plan(params["operation"], journal.get("device"))
        if op == "host":
            from .platform import inspect_host

            return inspect_host(journal.root, params.get("mode", "standard"))
        if op == "disks":
            from .storage import inventory as disks

            return [asdict(d) for d in disks()]
        if op in ("capture", "simulate", "verify"):
            from . import storage

            source = Path(params["source"])
            if op == "verify":
                return {
                    "size": storage.verify(source, params["sha256"]),
                    "sha256": params["sha256"],
                }
            dest = Path(params["output"])
            return asdict(
                storage.capture(source, dest)
                if op == "capture"
                else storage.simulate(source, dest, params["sha256"])
            )
        if op == "catalog":
            from .catalog import Catalog

            demo = params.get("demo", False)
            offline = params.get("offline", False)
            cat = Catalog(CACHE / ("fixture" if demo else "official"), demo=demo)
            releases = cat.refresh(offline=offline)
            selection = cat.select(
                operation="build",
                channel="preview" if params.get("preview") else "stable",
                model=PROFILE["model"],
                profile=PROFILE["id"],
                release_id=params.get("release_id") or None,
            )
            files = []
            if params.get("download"):
                if not selection:
                    raise ValueError("NO_SELECTION")
                for asset in selection["artifacts"]:
                    files.append(
                        str(
                            cat.fetch(
                                selection["release_id"], asset["id"], offline=offline
                            )
                        )
                    )
            return dict(
                demo=demo,
                last_sync=cat.last_sync,
                selected=selection,
                files=files,
                count=len(releases),
            )
        raise ValueError("OPERATION")

    def verify(result):
        if op in ("capture", "simulate"):
            from .storage import verify as readback

            return readback(Path(result["path"]), result["sha256"]) == result["size"]
        if op == "plan":
            return result == plan(params["operation"], journal.get("device"))
        return isinstance(result, (dict, list))

    return journal.run(op, [params, journal.get("device")], work, verify)


def error_code(exc):
    import re

    if type(exc).__name__ == "CatalogError":
        return exc.code
    if re.fullmatch(
        r"(?:KIT_|VAULT_|WSL_|WSL2_|NAS_)[A-Z_0-9]{1,60}|MODEL|VERSION|LAN_IPV4",
        str(exc),
    ):
        return str(exc)
    if re.fullmatch(
        r"KIT_STEP_FAILED [a-z0-9-]+ \([0-9-]+\)|KIT_HOST [a-zA-Z0-9_,.+-]+", str(exc)
    ):
        return str(exc)
    return type(exc).__name__
