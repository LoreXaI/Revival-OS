"""The TUF target is data only. Validation never resolves remote references."""

import json
from datetime import datetime
from graphlib import TopologicalSorter
from pathlib import Path
from ..device import PROFILE

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from packaging.version import Version

HERE = Path(__file__).parent
_SCHEMA = Draft202012Validator(json.loads((HERE / "release-v1.schema.json").read_bytes()))
MAX_CATALOG = 4 * 1024 * 1024


class CatalogError(Exception):
    """Stable error code, safe for presentation without transport details."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise CatalogError("duplicate-field")
    return result


def _check_release(release: dict):
    version = Version(release["version"])
    if release["channel"] == "stable" and version.is_prerelease:
        raise CatalogError("channel-mismatch")
    datetime.strptime(release["published_at"], "%Y-%m-%dT%H:%M:%SZ")
    contract = release["manager_contract"]
    if contract["min"] > contract["max"]:
        raise CatalogError("invalid-contract")
    assets = release["artifacts"]
    roles = {a["id"]: a["role"] for a in assets}
    if len(roles) != len(assets) or len({a["name"] for a in assets}) != len(assets):
        raise CatalogError("duplicate-asset")
    if roles.get(release["source_archive"]) != "source":
        raise CatalogError("missing-source")
    graph = TopologicalSorter()
    for asset in assets:
        if any(asset[key] != release[key] for key in ("source_commit", "release_id")):
            raise CatalogError("asset-origin")
        if not roles.keys() >= set(asset["dependencies"]):
            raise CatalogError("missing-dependency")
        graph.add(asset["id"], *asset["dependencies"])
    graph.prepare()  # rejects cyclic dependencies
    for package in release["packages"]:
        if roles.get(package["artifact"]) != "package":
            raise CatalogError("missing-package")
    for record in release["qualification"]:
        if not roles.keys() >= set(record["requires"]):
            raise CatalogError("missing-asset")
    if not {q["operation"] for q in release["qualification"]} >= set(release["supported_operations"]):
        raise CatalogError("missing-evidence")


def parse_catalog(raw: bytes) -> dict:
    if len(raw) > MAX_CATALOG:
        raise CatalogError("catalog-size")
    try:
        # This contract has integers only. Reject non-finite numbers as well.
        def invalid_number(_):
            raise ValueError

        catalog = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                             parse_constant=invalid_number, parse_float=invalid_number)
        _SCHEMA.validate(catalog)
        ids = set(catalog.get('legacy_tags', []))
        for release in catalog["releases"]:
            if release["release_id"] in ids:
                raise CatalogError("duplicate-release")
            ids.add(release["release_id"])
            _check_release(release)
        return catalog
    except (ValidationError, ValueError, RecursionError, OverflowError) as error:
        raise CatalogError("invalid-manifest") from error


def compatible(release: dict, operation: str, channel: str, model: str, profile: str,
               current: str | None, demo: bool, role: str | None) -> bool:
    contract = release["manager_contract"]
    if (release["withdrawn"] or release["kind"] != "firmware" or release["channel"] != channel
            or not contract["min"] <= 1 <= contract["max"]
            or operation not in release["supported_operations"]):
        return False
    target = {"model": model, "profile": profile, "architecture": PROFILE["abi"]}
    if (model, profile) != (PROFILE["model"],PROFILE["id"]) or target not in release["supported_profiles"]:
        return False
    if operation != "build" and current not in release["compatibility"][operation + "_from"]:
        return False
    if operation == "package" and not any(current in p["compatible_with"] for p in release["packages"]):
        return False
    if operation == "update":
        try:
            if Version(release["version"]) <= Version(current):
                return False
        except ValueError:
            return False
    scopes = {"physical"}
    if operation == "build":
        scopes.add("host")
        if demo:
            scopes.add("fixture")
    assets = {a["id"]: a["role"] for a in release["artifacts"]}
    return any(q["operation"] == operation and q["scope"] in scopes
               and (role is None or any(assets[i] == role for i in q["requires"]))
               for q in release["qualification"])
