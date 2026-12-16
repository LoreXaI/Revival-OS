"""Stream fixed local adapter code, typed jobs and digest-checked files over WSL pipes."""

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path, PureWindowsPath

from ..kit.archive import digest
from .wsl import executable, guest_command, require_managed

PACKAGE = Path(__file__).resolve().parents[1]
MODULES = (
    "platform/__init__.py",
    "secrets/__init__.py",
    "device/__init__.py",
    "profiles/ts419pplus.json",
    "kit/__init__.py",
    "kit/archive.py",
    "kit/guided.py",
    "kit/runner.py",
)


def _argv():
    # Static, locally packaged code only. Secrets and paths never appear on argv.
    worker = (PACKAGE / "platform/guest.py").read_text(encoding="utf-8")
    return [executable(), *guest_command("/usr/bin/python3", "-I", "-B", "-c", worker)]


def _event(stream):
    data = stream.readline(2 << 20)
    if not data.endswith(b"\n"):
        raise ValueError("WSL_TRANSFER_INTERRUPTED")
    event = json.loads(data)
    if "error" in event:
        raise ValueError(event["error"])
    return event


def _receive(stream, folder, files):
    if not files or len(files) > 10000:
        raise ValueError("WSL_OUTPUT_COUNT")
    if sum(info[0] for info in files.values()) > shutil.disk_usage(folder).free:
        raise ValueError("WSL_SPACE_INSUFFICIENT")
    seen = set()
    for name, (size, expected) in files.items():
        if (
            not re.fullmatch(r"[a-zA-Z0-9_.+/-]+", name)
            or name.casefold() in seen
            or any(
                not part or part.endswith(".") or PureWindowsPath(part).is_reserved()
                for part in name.split("/")
            )
            or size < 0
        ):
            raise ValueError("WSL_OUTPUT_NAME")
        seen.add(name.casefold())
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            while size:
                chunk = stream.read(min(1 << 20, size))
                if not chunk:
                    raise ValueError("WSL_TRANSFER_INTERRUPTED")
                file.write(chunk)
                size -= len(chunk)
            file.flush()
            os.fsync(file.fileno())
        if digest(path) != expected:
            raise ValueError("WSL_OUTPUT_DIGEST")


def exchange(
    operation, params, inputs, folder, password="", progress=lambda step: None
):
    runtime = {name: (PACKAGE / name).read_text(encoding="utf-8") for name in MODULES}
    runtime["__init__.py"] = ""
    files = {name: [path.stat().st_size, digest(path)] for name, path in inputs.items()}
    packet = (
        json.dumps(
            {
                "operation": operation,
                "params": params,
                "inputs": files,
                "password": password,
                "runtime": runtime,
            }
        ).encode()
        + b"\n"
    )
    if len(packet) > 1 << 20:
        raise ValueError("WSL_REQUEST_SIZE")
    with subprocess.Popen(
        _argv(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as proc:
        try:
            if operation == "probe":
                out, _ = proc.communicate(packet, timeout=45)
                if proc.returncode:
                    raise ValueError("WSL_PROBE_FAILED")
                return json.loads(out)["result"]
            proc.stdin.write(packet)
            proc.stdin.flush()
            if _event(proc.stdout) != {"ready": True}:
                raise ValueError("WSL_HANDSHAKE")
            for key, path in inputs.items():
                with path.open("rb") as file:
                    left = files[key][0]
                    while left:
                        chunk = file.read(min(left, 1 << 20))
                        if not chunk:
                            raise ValueError("WSL_TRANSFER_INTERRUPTED")
                        proc.stdin.write(chunk)
                        left -= len(chunk)
            proc.stdin.close()
            while True:
                event = _event(proc.stdout)
                if "step" not in event:
                    break
                progress(event["step"])
            payload = event["files"]
            result = event["result"]
            if operation == "identity":
                if set(payload) != {"device.vault", "administrator"}:
                    raise ValueError("WSL_IDENTITY_INCOMPLETE")
            elif (
                result["commit"] != params["recipe"]["commit"]
                or result["mode"] != params["mode"]
                or result["inputs"] != {k: v[1] for k, v in files.items()}
                or result["outputs"]
                != {k: v[1] for k, v in payload.items() if k != "report.json"}
            ):
                raise ValueError("WSL_REPORT_MISMATCH")
            progress("wsl-readback")
            _receive(proc.stdout, folder, payload)
            if proc.stdout.read(1) or proc.wait(timeout=60) != 0:
                raise ValueError("WSL_TRANSFER_INTERRUPTED")
            if (
                operation == "prepare"
                and json.loads((folder / "report.json").read_bytes()) != result
            ):
                raise ValueError("WSL_REPORT_MISMATCH")
            return result
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            raise


def windows_prepare(recipe, output, mode, target, password, progress):
    require_managed()
    if os.path.lexists(output) or not output.parent.is_dir():
        raise ValueError("KIT_NEW_OUTPUT_REQUIRED")
    params = {
        "mode": mode,
        "recipe": asdict(recipe),
        "target": asdict(target) if target else None,
    }
    inputs = {}
    for obj in (params["recipe"], params["target"] or {}):
        for name, path in obj.items():
            if isinstance(path, Path):
                inputs[name] = path
                obj[name] = None
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        progress("wsl-transfer")
        folder = Path(stage) / "output"
        folder.mkdir(mode=0o700)
        result = exchange("prepare", params, inputs, folder, password, progress)
        folder.rename(output)
        return result


def windows_identity(folder, device, password):
    require_managed()
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        exchange("identity", {"device": device}, {}, Path(temp), password)
        for name in ("administrator", "device.vault"):
            (Path(temp) / name).rename(folder / name)
