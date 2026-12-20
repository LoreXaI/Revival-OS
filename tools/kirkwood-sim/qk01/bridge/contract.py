"""QK-v1 package. K6 JSON canonicalization, duplicate detection at decode, no writes."""
from collections import Counter
from pathlib import Path
import re

from k6.common import canonical, decode, digest, require
from io_fixture import digest_for
from receipts import receipts
from services import fixture as service_fixture

SCHEMA = Path(__file__).with_name("schema.json").read_bytes()
FIELDS = decode(SCHEMA)
SCHEMA_DIGEST = digest(canonical(FIELDS) + b"\n")
MEMBERS = {"single":1, "raid1":2, "raid0":2, "raid5":3}
UNITS = dict(sector_B=512, MiB=1048576, service="useful bytes per direction",
             host="ns", guest="centisecond", virtual="ns")
VERSION = "qk-v1"


def fingerprint(packet):
    return digest(canonical({k:v for k,v in packet.items() if k != "digest"}))


def uint(n, minimum=0, maximum=2**63-1):
    require(type(n) is int and minimum <= n <= maximum, "integer out of bounds")
    return n


def text(s):
    require(isinstance(s, str) and s.strip(), "empty identifier")
    return s


def centiseconds(s):
    require(re.fullmatch(r"\d+\.\d{2}", text(s)), "guest uptime")
    return uint(int(s.replace(".", "")))


def sha(s, n=64):
    require(re.fullmatch(f"[0-9a-f]{{{n}}}", text(s)), "invalid digest")
    return s


def identity(run, guest):
    for k in ("id", "campaign", "family", "profile", "config_id"):
        text(run[k])
    uint(run["replica"], 1)
    require(run["source_kind"] in ("emulated", "synthetic") and run["reserve"] == "development"
            and run.get("fit_allowed", False) is False,
            "no physical, fit or holdout input")
    sha(run["acquisition_sha"], 40)
    require(run["machine"] == guest["machine"] == "versatilepb" and
            run["cpu"] == guest["cpu"] == "arm926" and guest["driver"] == "8139cp" and
            uint(guest["cpus"]) == 1 and uint(run["ram_MiB"]) == uint(guest["ram_mib"]) == 256,
            "guest profile")
    uint(guest["guest_memtotal_kib"], 1, 256*1024)
    require(isinstance(guest["versions"], dict) and type(guest["tracefs"]) is bool, "guest metadata")
    text(guest["kernel_release"])
    require(guest["closed"] is True and guest["inputs_unchanged"] is True, "guest not clean")
    hashes = guest["sha256"]
    for k in ("kernel", "root", "dtb", "qemu"):
        sha(hashes[k])
    require(hashes["kernel"] == run["build_sha"] and hashes["dtb"] == run["dtb_sha"], "build identity")


def attest(run, plan, obs):
    """Verify internal consistency against the checked-in lab inventory, offline."""
    lab = decode((Path(__file__).resolve().parents[1] / "inputs.json").read_bytes())
    require(run["config_id"] == digest(canonical(lab)), "unknown lab inventory")
    require(run["fit_allowed"] is False, "fit forbidden for this dataset")
    require(run["profile"] == plan["id"] and run["scenario_sha256"] == digest(canonical(plan)),
            "scenario identity")
    sha(run["code_sha256"])
    sha(run["simulator_sha"], 40)
    hw = obs["guest"]
    sha(hw["seeded_dtb_sha256"])
    geometry = plan["storage"]["geometry"]
    for key in ("kernel", "root", "dtb", "qemu", "dtc"):
        local = "root_md" if key == "root" and geometry in ("raid0", "raid5") else key
        require(hw["sha256"][key] == lab["sha256"][local], "unmatched artifact: "+local)
    require(hw["kernel_release"] == "6.12.119-arm926-md-lab", "unexpected guest kernel")
    for m in hw["mem_samples_kib"]:
        uint(m, 0, hw["guest_memtotal_kib"])
    require(len(hw["mem_samples_kib"]) >= 2, "missing memory endpoints")
    versions = hw["versions"]
    text(versions["samba"])
    for name in ("/usr/sbin/smbd", "/usr/lib/libgnutls.so.30.42.0",
                 "/usr/sbin/revival-storage-maintenance", "/usr/libexec/revival/storage-maintenance-md"):
        sha(versions[name])
    for service in obs["services"]:
        if service["smb_read_B"] is not None:
            loaded = service["observations"]["guest_sha256"]
            require(loaded["smbd"] == versions["/usr/sbin/smbd"] and
                    loaded["gnutls"] == versions["/usr/lib/libgnutls.so.30.42.0"],
                    "service binary identity")
            sha(loaded["effective_config"])
    require(receipts(obs["events"]) == obs["storage"]["receipts"], "NBD command receipt")


def jobs(scenario, observed, windows):
    planned = scenario["services"]
    require(type(planned) is list and type(observed) is list and len(planned) == len(observed),
            "missing or surplus service")
    totals = {}
    phase = -1
    last_host = 0
    for intent, result in zip(planned, observed):
        label = text(intent["id"])
        require(label not in totals, "duplicate service")
        order = ("before", "after", "done").index(intent["phase"])
        require(phase <= order, "phase regression")
        phase = order
        require(scenario["storage"]["check"] or phase == 2, "phase requires MD check")
        for key in FIELDS["$defs"]["job"]["required"]:
            require(intent[key] == result[key], "service disagreement: " + key)
        sha(intent["sha256"])
        if windows:
            size = uint(intent["bytes"], 16, 16*1024**2)
            require((size-16) % 65536 == 0 and
                    intent["sha256"] == digest(service_fixture(scenario["seed"], size)),
                    "service fixture input")
        cap, nfs = intent["smb_read_B"], intent["nfs"]
        require((cap is None or uint(cap) in (122880, 8388608))
                and nfs in ("off","limited","free"), "service protocol")
        channels = int(cap is not None) + int(nfs != "off")
        volume = uint(intent["bytes"], 1)*channels
        require(channels and result["verified"] is True, "unverified service")
        require(uint(result["read_B"]) == uint(result["write_B"]) == volume, "service ledger")
        if cap:
            require(uint(result["negotiated_B"], 1) == cap, "unexpected SMB negotiation")
        else:
            require(result.get("negotiated_B") is None, "no SMB negotiation expected")
        obs = result["observations"]
        require(type(obs) is dict, "service observation")
        require(obs["clock"] == "host_monotonic_ns", "host clock")
        begins, ends = [], []
        if cap:
            require(obs["provider"] == "software", "provider not observed in this profile")
            require(uint(obs["smb_submit_ns"]) <= uint(obs["smb_complete_ns"]), "SMB clock")
            begins.append(obs["smb_submit_ns"])
            ends.append(obs["smb_complete_ns"])
            if windows:
                require(obs["SMB"] == "3.1.1 encrypted, host loopback -> restricted usernet -> 8139cp",
                        "SMB path")
                get = obs["get"]
                full, tail = divmod(intent["bytes"]-16, cap)
                requests = [cap]*full + ([tail] if tail else [])
                require(get["limit_B"] == cap and get["short_request_B"] == 4096
                        and get["short_response_B"] == 16 and
                        get["requests_B"] == get["chunks_B"] == requests,
                        "SMB read extent or tail")
                require(obs["smb_submit_ns"] <= uint(get["start_ns"]) <= uint(get["end_ns"])
                        <= obs["smb_complete_ns"], "SMB GET chronology")
        if nfs != "off" and scenario.get("network") == "host":
            from .network import host_job
            host_job(intent, obs)
            begins.append(obs["nfs_submit_ns"])
            ends.append(obs["nfs_join_ns"])
        elif nfs != "off":
            require(obs["nfs_clock"] == "guest_uptime_10ms" and
                    uint(obs["nfs_submit_ns"]) <= uint(obs["nfs_join_ns"]), "NFS clock")
            uint(obs["nfs_generator_ticks"])
            begins.append(obs["nfs_submit_ns"])
            ends.append(obs["nfs_join_ns"])
            if windows:
                start = centiseconds(obs["nfs_start_s"])
                end = centiseconds(obs["nfs_end_s"])
                require(start <= end and obs["nfs_protocol"] == "NFSv3 TCP guest lo" and
                        uint(obs["nfs_pause_ms"]) == (125 if nfs == "limited" else 0), "NFS path")
                require(len(obs["loopback_delta_B"]) == 2 and
                        all(uint(b, 1) for b in obs["loopback_delta_B"]), "NFS loopback activity")
                if cap:
                    p = obs["mixed_sample"]
                    simultaneous = (get["start_ns"] <= uint(p["lo_ns"]) <= uint(p["hi_ns"]) <= get["end_ns"]
                                    and start < centiseconds(p["at_guest_s"]) < end)
                    require(obs["overlap_observed"] is simultaneous and simultaneous,
                            "no verified client overlap")
                    require(obs["nfs_started_with_open_smb"] is True and
                            obs["smb_submit_ns"] <= obs["nfs_submit_ns"] <= get["start_ns"] and
                            obs["smb_complete_ns"] <= obs["nfs_join_ns"], "mixed service clocks")
        require(last_host <= min(begins), "serial service ordering")
        last_host = max(ends)
        if windows:
            opening, closing = windows[intent["phase"]]
            require(opening <= min(begins) and last_host <= closing, "outside service phase")
        totals[label] = dict(offered_B=volume*2, accepted_B=volume*2, completed_B=volume*2,
                             read_B=volume, write_B=volume, pending_B=0, dropped_B=0,
                             sha256=intent["sha256"], phase=intent["phase"],
                             negotiated_B=result.get("negotiated_B"))
    return totals


def snapshots(stats, members, checked, expected):
    devices = members if len(members) == 1 else members + ["md0"]
    result = {}
    previous = None
    pairs = ["buffered", "direct"] + (["check"] if checked else [])
    require(set(stats) == {pair+"_"+suffix for pair in pairs for suffix in ("before", "after")},
            "unexpected snapshot set")
    for pair in pairs:
        before, after = stats[pair+"_before"], stats[pair+"_after"]
        require(set(before) == set(after) == set(devices), "counter members")
        result[pair] = {}
        for dev in devices:
            row = result[pair][dev] = {}
            for key in ("read_sectors", "write_sectors"):
                if previous is not None:
                    require(previous[dev][key] <= before[dev][key], "counter reset between phases")
                row[key] = uint(uint(after[dev][key])-uint(before[dev][key]))
        previous = after
    for key in ("read_sectors", "write_sectors"):
        require(sum(result["direct"][m][key] for m in members) >= expected, "direct lower bound")
    return result


def windows_for(obs):
    """Host brackets only. Attribute no sector to any particular service."""
    windows = obs["guest"]["phase_windows"]
    stages = ["boot", "provision", "buffered", "direct"]
    checked = obs["storage"]["check"]["requested"]
    if checked:
        stages += ["before", "check"]
        a, b = windows["after"]
        require(windows["check"][0] <= uint(a) <= uint(b) <= windows["check"][1],
                "after client outside check")
    stages += ["done", "release"]
    require(set(windows) == set(stages + (["after"] if checked else [])), "phase set")
    last = 0
    for label in stages:
        a, b = windows[label]
        require(last <= uint(a) <= uint(b), "phase overlap or reversal")
        last = b
    require(all(windows["boot"][0] <= uint(r["submit"]) and uint(r["complete"]) <= last
                for r in obs["events"]), "member outside guest lifetime")
    return windows


def storage(plan, obs):
    cfg = plan["storage"]
    hw = obs["guest"]
    st = obs["storage"]
    level = st["geometry"]
    require(level == cfg["geometry"] and level in MEMBERS, "unknown geometry")
    members = st["members"]
    require(members == ["sdb", "sdc", "sdd"][:MEMBERS[level]], "member order")
    require((level == "single" and st["metadata"] is None) or
            (level != "single" and st["metadata"] in ("1.0", "1.2")), "MD metadata")
    sectors = uint(cfg["member_mib"], 32, 1024) * 2048
    uint(cfg["member_mib_s"], 1, 256)
    require(set(st["offset_sectors"]) == set(members), "offsets")
    for member in members:
        uint(st["offset_sectors"][member], 0, sectors-1)
    length = uint(cfg["direct_mib"], 1, 8)
    for mode in ("buffered", "direct"):
        require(st[mode+"_sha256"] == digest_for(plan, mode), mode+" integrity")
    require(st["released"] is True and uint(st["losses"]) == 0, "release or trace loss")
    check = st["check"]
    require(type(cfg["check"]) is bool and cfg["check"] is check["requested"], "check state")
    if cfg["check"]:
        require(level == "raid1" and check["admission"] == "overdue" and check["start"] == "check"
                and check["end"] == "idle" and check["last"] == "check" and
                uint(check["mismatch"]) == uint(check["degraded"]) == 0 and
                check["observer"] in ("passed","unverified"), "maintenance outcome")
        uint(check["position"], 1, uint(check["total"], 1))
        require(uint(hw["check_begin_cs"]) <= uint(hw["check_end_cs"]), "guest check clock")
    else:
        require(check == {"requested": False} and hw["check_begin_cs"] is hw["check_end_cs"] is None,
                "unexpected check data")
    deltas = snapshots(st["stats"], members, cfg["check"], length*2048)
    require(type(cfg["probe"]) is bool, "probe state")
    ledger = events(obs["events"], st["counts"], members, cfg["probe"], sectors)
    return dict(geometry=level, members=members, direct_B=length*1024**2, integrity=True,
                released=True, maintenance=check, counter_deltas=deltas, member_io=ledger)


def events(rows, counts, members, probe, capacity):
    require(isinstance(rows, list) and isinstance(counts, dict), "expected NBD records")
    if not probe:
        require(not rows and not counts, "probe off: unexpected trace")
        return None
    require(set(counts) == set(members), "trace coverage")
    require(sum(uint(n, 1, 100000) for n in counts.values()) == len(rows), "NBD request count")
    prior = dict.fromkeys(members, 0)
    seq = Counter()
    ledger = {m:dict(read_B=0, write_B=0, flushes=0, fua=0) for m in members}
    fields = set(FIELDS["$defs"]["member_io"]["required"])
    previous = 0
    for r in rows:
        require(type(r) is dict and r.keys() == fields, "expected raw member I/O only")
        m, op = r["member"], r["op"]
        require(m in members and op in ("read", "write", "flush"), "member or command")
        seq[m] += 1
        require(r["id"] == f"{m}-{seq[m]:05d}", "sequence discontinuity")
        require(r["clock"] == "host" and r["status"] == "ok", "clock domain or failed request")
        t = uint(r["submit"])
        require(previous <= t and prior[m] <= t <= uint(r["complete"]), "time or causal order")
        previous, prior[m] = t, r["complete"]
        n = uint(r["sectors"])
        require((op == "flush") == (n == 0) and n + uint(r["sector"]) <= capacity,
                "sector range or flush")
        require(type(r["fua"]) is bool and (not r["fua"] or op == "write"), "FUA")
        if op == "flush":
            ledger[m]["flushes"] += 1
        else:
            ledger[m][op+"_B"] += 512*n
        ledger[m]["fua"] += int(r["fua"])
    require(seq == counts, "lost member event")
    return ledger


def clocks(guest):
    return dict(host=dict(clock="monotonic", tick_ns=1,
                          resolution_ns=uint(guest["host_resolution_ns"], 1),
                          observation="NBD accept to local reply, before client consumption",
                          acquisition_error_ns=None),
                guest=dict(clock="uptime", tick_ns=10**7, resolution_ns=10**7,
                           generator_tick_hz=None, acquisition_error_ns=None),
                virtual=dict(clock="model", tick_ns=1, resolution_ns=1, calibration=None),
                nas=None, synchronization=None, cross_clock_subtraction=False)


def quality(guest):
    traced = bool(guest["events"])
    return dict(status="functional", losses=0, pending=0, calibrated=False, fit_allowed=False,
                storage_mode="member" if traced else "aggregates_only",
                cost_owner="H0_model" if traced else None, controller="H0" if traced else None,
                md_mapping="guest_only", md_to_member_edges="unobserved_many_to_many",
                application_attribution=None, mac=None, cesa=None, H1=None)


def pack(scenario, run, guest):
    try:
        packet = dict(schema_version=VERSION, schema_sha256=SCHEMA_DIGEST, run=run,
                      scenario=scenario, guest=guest, clock=clocks(guest["guest"]),
                      units=UNITS.copy(), quality=quality(guest))
        packet["digest"] = fingerprint(packet)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as err:
        raise ValueError(f"invalid QK fields: {err}") from err
    validate(packet)
    return packet


def validate(packet):
    try:
        require(type(packet) is dict and packet.keys() == set(FIELDS["required"]), "packet fields")
        require(packet["schema_version"] == VERSION and packet["schema_sha256"] == SCHEMA_DIGEST,
                "schema version")
        require(fingerprint(packet) == packet["digest"], "packet digest")
        obs, plan = packet["guest"], packet["scenario"]
        require(set(obs) == set(FIELDS["properties"]["guest"]["required"]), "capture fields")
        text(plan["id"])
        uint(plan["seed"], 0, 2147483647)
        uint(plan["timeout_s"], 1)
        identity(packet["run"], obs["guest"])
        for k, expected in [("units", UNITS), ("clock", clocks(obs["guest"])),
                            ("quality", quality(obs))]:
            require(canonical(packet[k]) == canonical(expected), "mismatch: "+k)
        windows = {}
        if packet["run"]["source_kind"] == "emulated":
            attest(packet["run"], plan, obs)
            windows = windows_for(obs)
        else:
            require("phase_windows" not in obs["guest"] and "scenario_sha256" not in packet["run"]
                    and "receipts" not in obs["storage"], "mislabelled guest capture")
        functional = jobs(plan, obs["services"], windows)
        require(("network" in plan) == ("network" in obs["guest"]), "NIC plan mismatch")
        if "network" in plan:
            from . import network
            network.validate(plan, obs, windows)
        else:
            require("recheck" not in plan and all("nic" not in row["observations"]
                    for row in obs["services"]), "unplanned NIC observation")
        return dict(services=functional, **storage(plan, obs))
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as err:
        raise ValueError(f"invalid QK packet: {err}") from err
