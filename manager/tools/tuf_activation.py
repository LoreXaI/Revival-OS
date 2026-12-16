"""Public preflight before using online credentials on a managed runner."""

import hashlib
import json
import os
from pathlib import Path


def check(directory, approved):
    bootstrap = (directory / "1.root.json").read_bytes()
    monitor = json.loads((directory / "monitor.json").read_bytes())
    if (
        not bootstrap
        or bootstrap == (directory / "lab.root.json").read_bytes()
        or hashlib.sha256(bootstrap).hexdigest() != approved
        or monitor["sha256"] != approved
    ):
        raise ValueError("Unapproved bootstrap")


if __name__ == "__main__":
    check(Path("config"), os.environ["TUF_BOOTSTRAP_SHA256"])
