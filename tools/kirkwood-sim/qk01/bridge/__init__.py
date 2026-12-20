"""Additive QK v1 adapter. No QEMU, guest access or data collection on import."""
from pathlib import Path
import sys

# Support launching from qk01 as well as importing via qk01.bridge.
ROOT = Path(__file__).resolve().parents[1]
for root in (ROOT.parent, ROOT):
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

from k6.common import canonical, digest, require
from .contract import pack, validate, fingerprint
from .example import fixture
from .model import Storage, feedback, parameters


def replay(packet, costs=None):
    """Functional replay always; timing only for captured per-member input."""
    functional = validate(packet)
    params = parameters(costs)
    recorded = packet["guest"]
    timeline = None
    retired = {} if "network" in packet["scenario"] else None
    if recorded["events"]:
        timeline = Storage(functional["members"], params, retired).simulate(recorded["events"])
        for name, row in functional["member_io"].items():
            modeled = timeline["by_member"][name]
            require(modeled["requests"] == recorded["storage"]["counts"][name] and
                    modeled["bytes"] == row["read_B"] + row["write_B"] and
                    modeled["flushes"] == row["flushes"] and modeled["fua"] == row["fua"],
                    "import balance by member")
    result = dict(input_sha256=packet["digest"], functional=functional,
                quality=packet["quality"].copy(), costs=params, cost_origin="synthetic_unfitted",
                storage=timeline, feedback=feedback(), nas_prediction_error=None)
    if retired is not None:
        from .network import correlate
        from net_replay import replay as replay_mac
        result["network"] = replay_mac(recorded["guest"]["network"]["frames"])
        result["correlation"] = correlate(recorded, retired)
    return result


def invariants(packet, result):
    run, guest = packet["run"], packet["guest"]
    keys = ("campaign", "family", "profile", "config_id", "source_kind", "build_sha",
            "dtb_sha", "machine", "cpu", "ram_MiB", "reserve")
    stable = {k:run[k] for k in keys}
    for k in ("code_sha256", "simulator_sha"):
        stable[k] = run.get(k)
    stable["scenario"] = packet["scenario"]
    stable["software"] = guest["guest"]["versions"]
    stable["sha256"] = guest["guest"]["sha256"]
    stable["services"] = result["services"]
    stable["service_binary"] = [s["observations"].get("guest_sha256")
                                for s in guest["services"]]
    if packet["scenario"].get("network") == "host":
        stable["nfs_client"] = [s["observations"]["nfs_host"]["library_sha256"]
                                for s in guest["services"] if s["nfs"] != "off"]
    stable["offsets"] = guest["storage"]["offset_sectors"]
    stable["metadata"] = guest["storage"]["metadata"]
    stable["maintenance"] = {k:v for k,v in result["maintenance"].items()
                             if k not in ("position", "observer")}
    return stable


def compare(left, right, paired=True):
    """Revalidate both packets. Do not compare raw clock origins across runs."""
    a, b = validate(left), validate(right)
    lhs, rhs = invariants(left, a), invariants(right, b)
    diff = [k for k in lhs if canonical(lhs[k]) != canonical(rhs[k])]
    if paired:
        require(left["run"]["id"] != right["run"]["id"] and
                left["run"]["replica"] != right["run"]["replica"], "same run or replica")
        require(not diff, "unmatched replicas: " + ",".join(diff))
    return dict(paired=paired, input_sha256=[left["digest"], right["digest"]],
                differences=diff, equal_invariants=not diff,
                checks=[a["maintenance"], b["maintenance"]],
                member_ledgers=[a["member_io"], b["member_io"]],
                counter_deltas=[a["counter_deltas"], b["counter_deltas"]],
                temporal_validation=False)
