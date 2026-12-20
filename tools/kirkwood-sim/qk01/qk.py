#!/usr/bin/env python3
"""QK-01 offline ARM926 capture, QK v1 conversion and deterministic replay."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from k6.common import canonical, decode, digest, require
from inputs import check, inventory, sha
from services import Services, fixture

SIM = "ee95a8b1243a0d8f0f71a6054ba265b4a4733552"


def save(path, data):
    raw = canonical(data) + b"\n"
    tmp = path.with_suffix(".pending")
    tmp.write_bytes(raw)
    tmp.replace(path)
    path.with_suffix(".sha256").write_text(digest(raw) + "  " + path.name + "\n")


def read(path):
    raw = path.read_bytes()
    require(path.with_suffix(".sha256").read_text() == digest(raw) + "  " + path.name + "\n", "checkpoint digest")
    return decode(raw)


def plan(name, network=None, recheck=False):
    config = decode((HERE / "scenario.json").read_bytes())
    variants = config.pop("profiles")
    options, ids = variants[name]
    cases = config.pop("cases")
    config["storage"].update(options)
    jobs = []
    for key in ids:
        phase, cap, nfs, size = cases[key]
        payload = fixture(config["seed"], size)
        jobs.append(dict(id=key, phase=phase, smb_read_B=cap, nfs=nfs, bytes=size, sha256=digest(payload)))
    if network:
        require(options["geometry"] == "raid1" and jobs, "NIC probe requires RAID1 services")
        config["network"] = network
        if recheck:
            require(network == "host" and name == "raid1-fast", "recheck needs RAID1 fast and host NFS")
            config["recheck"] = "rtorrent-v1"
        if network == "host":
            from net_guest import HOST_CLIENT
            config["clients"]["nfs"] = HOST_CLIENT
    return dict(config, id=name, services=jobs)


def revision():
    return subprocess.check_output(["git", "-C", HERE, "rev-parse", "HEAD"], text=True).strip()


def code_digest():
    files = [p for p in HERE.rglob("*.py")
             if not set(p.relative_to(HERE).parts).intersection({"audit","evidence","calibration"})]
    for subdir in ("core", "devices"):
        files.extend((HERE.parent/subdir).glob("*.py"))
    files.extend([HERE.parent/"profiles/costs.json", HERE.parent/"k6/common.py"])
    files.extend([HERE.parents[2]/"buildroot/full-system/test-rtorrent-hash.py",
                  HERE.parents[2]/"cesa/src/fixture.py"])
    return digest(canonical({str(p.relative_to(HERE.parents[2])):sha(p) for p in files}))


def stamp(plan, num, lab):
    return dict(id=str(uuid.uuid4()), campaign="QK-01", family="r4.virtual-md-v1",
                replica=num, source_kind="emulated", acquisition_sha=revision(),
                simulator_sha=SIM, code_sha256=code_digest(), build_sha=lab["sha256"]["kernel"],
                dtb_sha=lab["sha256"]["dtb"], config_id=digest(canonical(lab)),
                profile=plan["id"], scenario_sha256=digest(canonical(plan)),
                machine="versatilepb", cpu="arm926", ram_MiB=256,
                reserve="development", fit_allowed=False)


def capture(folder, base, scenario, num):
    import guest
    paths, lab = check(base)
    run = stamp(scenario, num, lab)
    version = inventory(paths)
    start = time.monotonic_ns()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            sample = guest.acquire(paths, scenario, Services(scenario))
        require(check(base)[1] == lab, "input changed")
    except Exception as exc:
        save(folder/"failure.json", dict(run=run, phase=getattr(exc,"qk_stage","guest"), error=type(exc).__name__,
                                          elapsed_ns=time.monotonic_ns()-start))
        raise
    metrics = dict(elapsed_ns=time.monotonic_ns()-start, clock="host_monotonic",
                   children_peak_rss_KiB=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                   runner_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                   parallel_guests=1, host=version, capture_bytes=len(canonical(sample)))
    save(folder/"capture.json", dict(run=run, scenario=scenario, guest=sample))
    save(folder/"resources.json", metrics)
    save(folder/"inputs.json", lab)


def run_one(folder, base, scenario, num, resume):
    import bridge
    folder.mkdir(exist_ok=resume)
    if not resume or not (folder/"capture.json").exists():
        capture(folder, base, scenario, num)
    raw = read(folder/"capture.json")
    require(raw["scenario"] == scenario and raw["run"]["replica"] == num, "checkpoint scenario")
    require(raw["run"]["code_sha256"] == code_digest(), "checkpoint source drift")
    require(check(base)[1] == read(folder/"inputs.json"), "checkpoint inputs")
    packet = bridge.pack(**raw)
    save(folder/"schema.json", decode((HERE/"bridge/schema.json").read_bytes()))
    save(folder/"packet.json", packet)
    prediction = bridge.replay(packet)
    require(canonical(prediction) == canonical(bridge.replay(read(folder/"packet.json"))), "nonrepeatable replay")
    save(folder/"prediction.json", prediction)
    return packet


def pipeline(args, scenario):
    import bridge
    packets = []
    for seq in (1, 2):
        print(f"QK-01 {scenario['id']} replica {seq}", file=sys.stderr, flush=True)
        packet = run_one(args.out / f"r{seq}", args.lab, scenario, seq, args.resume)
        packets.append(packet)
    comparison = bridge.compare(*packets)
    save(args.out/"comparison.json", comparison)
    print("OK", args.out / "comparison.json")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["capture","pack","validate","replay","compare","pipeline","once","probe","faults"])
    cli.add_argument("files", nargs="*", type=Path)
    cli.add_argument("--lab", type=Path, help="trusted private out/ directory")
    cli.add_argument("--out", type=Path)
    cli.add_argument("--scenario", choices=decode((HERE/"scenario.json").read_bytes())["profiles"],
                     default="raid1-fast")
    cli.add_argument("--replica", type=int, default=1)
    cli.add_argument("--network", choices=("local","host"), help="capture NIC, choose NFS path")
    cli.add_argument("--recheck", action="store_true", help="run a guest rTorrent recheck with both host readers")
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--costs", type=Path)
    cli.add_argument("--unpaired", action="store_true")
    a = cli.parse_args()
    if a.mode in ("capture","pipeline","once","probe","faults") and not a.lab:
        cli.error("--lab required")
    if len(a.files) != {"pack":1,"validate":1,"replay":1,"compare":2}.get(a.mode,0):
        cli.error("wrong input count")
    if a.resume and a.mode != "pipeline":
        cli.error("--resume is for pipeline checkpoints")
    if a.recheck and not a.network:
        cli.error("--recheck requires --network")
    if a.network and a.mode not in ("capture","once","pipeline"):
        cli.error("--network requires acquisition")
    if a.mode == "once":
        if not a.out:
            cli.error("--out required")
        a.out.parent.mkdir(parents=True, exist_ok=True)
        run_one(a.out, a.lab, plan(a.scenario, a.network, a.recheck), a.replica, False)
        return
    if a.mode != "validate":
        if not a.out:
            cli.error("--out required")
        a.out.mkdir(parents=True, exist_ok=a.resume)
    spec = plan(a.scenario, a.network, a.recheck)
    if a.mode == "capture":
        capture(a.out, a.lab, spec, a.replica)
        return
    if a.mode in ("probe","faults"):
        paths, lab = check(a.lab)
        if a.mode == "faults":
            import guest
            save(a.out/"faults.json",guest.faults(paths,plan("single")))
        else:
            save(a.out/"probe.json",dict(environment=inventory(paths), lab=lab))
        return
    import bridge
    if a.mode == "pipeline":
        pipeline(a, spec)
        return
    value = read(a.files[0])
    if a.mode == "pack":
        save(a.out/"packet.json", bridge.pack(**value))
        save(a.out/"schema.json", decode((HERE/"bridge/schema.json").read_bytes()))
    elif a.mode == "validate":
        bridge.validate(value)
        print("OK", value["digest"])
    elif a.mode == "compare":
        save(a.out/"comparison.json", bridge.compare(value,read(a.files[1]),paired=not a.unpaired))
    else:
        costs = decode(a.costs.read_bytes()) if a.costs else None
        save(a.out/"prediction.json", bridge.replay(value, costs=costs))


if __name__ == "__main__":
    os.umask(0o077)
    main()
