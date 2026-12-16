"""One private job on a managed Linux filesystem. Called by the Windows adapter only."""

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path


def send(**event):
    sys.stdout.buffer.write(json.dumps(event).encode() + b"\n")
    sys.stdout.buffer.flush()


def worker():
    if os.geteuid() == 0 or Path.home().is_relative_to("/mnt"):
        raise ValueError("WSL_PRIVATE_HOME_REQUIRED")
    os.umask(0o077)
    incoming = sys.stdin.buffer
    request = json.loads(incoming.readline(1 << 20))
    with tempfile.TemporaryDirectory(prefix=".manager-", dir=Path.home()) as private:
        work = Path(private)
        for name, content in request["runtime"].items():
            dest = work / "revival_manager" / name
            if not dest.resolve().is_relative_to(work):
                raise ValueError("WSL_PACKAGE_PATH")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        sys.path.insert(0, str(work))
        from revival_manager.platform import inspect_host

        op = request["operation"]
        args = request["params"]
        if op == "probe":
            result = inspect_host(work, args["mode"], args["minimum"])
            if not shutil.which("dropbearkey"):
                result["blockers"].append("MISSING_dropbearkey")
            send(result=result, files={})
            return
        from revival_manager.kit.archive import digest
        from revival_manager.kit.guided import new_identity
        from revival_manager.kit.runner import Enrollment, Recipe, prepare

        if (
            sum(item[0] for item in request["inputs"].values())
            > shutil.disk_usage(work).free
        ):
            raise ValueError("WSL_SPACE_INSUFFICIENT")
        send(ready=True)
        for key, (size, expected) in request["inputs"].items():
            if not re.fullmatch("[a-z_]+", key) or size < 0:
                raise ValueError("WSL_INPUT_NAME")
            path = work / key
            with path.open("xb") as file:
                while size:
                    chunk = incoming.read(min(1 << 20, size))
                    if not chunk:
                        raise ValueError("WSL_TRANSFER_INTERRUPTED")
                    file.write(chunk)
                    size -= len(chunk)
            if digest(path) != expected:
                raise ValueError("WSL_INPUT_DIGEST")
        output = work / "output"
        if op == "identity":
            output.mkdir()
            new_identity(output, args["device"], request["password"])
            result = {"created": True}
        elif op == "prepare":
            for key in request["inputs"]:
                obj = (
                    args["recipe"]
                    if key in ("source", "kit", "prepared")
                    else args["target"]
                )
                obj[key] = work / key
            target = Enrollment(**args["target"]) if args["target"] else None
            result = prepare(
                Recipe(**args["recipe"]),
                output,
                args["mode"],
                target,
                request["password"],
                progress=lambda step: send(step=step),
            )
        else:
            raise ValueError("WSL_OPERATION")
        files = {}
        for path in output.rglob("*"):
            if path.is_symlink():
                raise ValueError("WSL_OUTPUT_NAME")
            if path.is_file():
                files[path.relative_to(output).as_posix()] = [
                    path.stat().st_size,
                    digest(path),
                ]
        send(result=result, files=files)
        for name in files:
            with (output / name).open("rb") as file:
                shutil.copyfileobj(file, sys.stdout.buffer, 1 << 20)
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        worker()
    except Exception as exc:  # noqa: BLE001 - conceal raw exceptions across the process boundary
        code = str(exc)
        send(
            error=code
            if re.fullmatch(r"(?:KIT_|WSL_|VAULT_)[\w,+. ()-]{1,200}", code)
            else "WSL_WORKER_FAILED"
        )
        sys.exit(1)
