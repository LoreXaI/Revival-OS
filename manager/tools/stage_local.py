"""Populate a fresh local developer workspace. Use only a trusted checkout and template."""

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from revival_manager.kit.archive import digest


def stage(tag: str, template: Path, assets: Path, destination: Path, repository: Path):
    config = json.loads(template.read_text(encoding="utf-8"))
    if config["contract"] != 1 or config["mode"] != "standard":
        raise ValueError("Expected standard kit contract 1")
    for value in (tag, config["source"], config["kit"]):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", value):
            raise ValueError("Invalid name")
    if len({"kit.json", config["source"].lower(), config["kit"].lower()}) != 3:
        raise ValueError("Duplicate output")
    git = ["git", "-C", str(repository)]
    commit = subprocess.check_output(
        [*git, "rev-parse", "--verify", "refs/tags/" + tag + "^{commit}"], text=True
    ).strip()
    if commit != config["commit"]:
        raise ValueError("Tag does not match the template commit")
    kit = assets / config["kit"]
    if not kit.is_file() or kit.is_symlink():
        raise ValueError("Missing local kit")
    destination.mkdir(mode=0o700)
    try:
        source = destination / config["source"]
        with source.open("xb") as output:
            subprocess.run([*git, "archive", "--format=tar", commit], stdout=output, check=True)
        if digest(source) != config["source_sha256"]:
            raise ValueError("Source archive differs from the template")
        staged = destination / config["kit"]
        with kit.open("rb") as stream, staged.open("xb") as output:
            shutil.copyfileobj(stream, output)
        if digest(staged) != config["kit_sha256"]:
            raise ValueError("Kit differs from the template")
        with (destination / "kit.json").open("x", encoding="utf-8") as output:
            json.dump(config, output, indent=2)
    except BaseException:
        shutil.rmtree(destination)
        raise
    return {"origin": "local-developer", "tag": tag, "commit": commit,
            "source_sha256": config["source_sha256"], "kit_sha256": config["kit_sha256"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("template", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--repository", type=Path, default=Path.cwd())
    try:
        print(json.dumps(stage(**vars(parser.parse_args()))))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
