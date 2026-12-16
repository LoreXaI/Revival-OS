"""Convert authenticated data into a fixed local export recipe."""

from pathlib import PureWindowsPath

from ..device import PROFILE
from .manifest import compatible


def distribution(release: dict) -> dict | None:
    """Return no export for incompatible, withdrawn or unsupported releases."""
    contract = release["manager_contract"]
    if release["withdrawn"] or not contract["min"] <= 1 <= contract["max"]:
        return None
    assets = release["artifacts"]
    names = {a["name"].casefold() for a in assets}
    if (
        len(names) != len(assets)
        or "kit.json" in names
        or any(
            PureWindowsPath(name).is_reserved() or name.endswith(".") for name in names
        )
    ):
        return None
    source = next(a for a in assets if a["id"] == release["source_archive"])
    if source["name"] != "source.tar":
        return None
    result = {"commit": release["source_commit"], "assets": assets}
    if release["kind"] == "manager":
        return result
    env = release["build_environment"]
    if env["recipe"] != PROFILE["recipe"] or not compatible(
        release,
        "build",
        release["channel"],
        PROFILE["model"],
        PROFILE["id"],
        None,
        False,
        None,
    ):
        return None
    required = {source["id"]}
    recipe = {
        "contract": 1,
        "output": "assembly",
        "source": source["name"],
        "source_sha256": source["sha256"],
        "commit": release["source_commit"],
    }
    kits = [a for a in assets if a["role"] == "kit"]
    if env["compile"]:
        recipe["mode"] = "developer"
    elif len(kits) == 1 and env.get("kernel_release"):
        kit = kits[0]
        required.add(kit["id"])
        recipe.update(
            mode="standard",
            kit=kit["name"],
            kit_sha256=kit["sha256"],
            kernel_release=env["kernel_release"],
        )
    else:
        return None
    if not any(
        q["operation"] == "build"
        and q["scope"] in ("host", "physical")
        and required <= set(q["requires"])
        for q in release["qualification"]
    ):
        return None
    result["recipe"] = recipe
    return result
