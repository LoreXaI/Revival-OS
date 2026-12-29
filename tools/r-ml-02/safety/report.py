"""Public replay with only stdlib. Collection alone needs the private consoles."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
TAGS = ("REF", "C4", "LDMIA")
MODES = ("functional", "fault0", "fault1")
FULL = ("multi-check multi-repair cancelled restart native surplus pressure "
        "eight emergency partial restored tail-check tail-repair final recovery rebuilt").split()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def extract(folder):
    light = folder.parent.name == "light"
    end = json.loads((folder / "end.json").read_bytes())
    need(end == {k:digest(folder/k) for k in ("console","start.json")}, "receipt")
    meta = json.loads((folder / "start.json").read_bytes())
    lines = (folder / "console").read_text().splitlines()
    tag, mode = meta["tag"], meta["mode"]
    checks = ["NEGATIVE-ABI","NEGATIVE-SHA","IDENTITY "+tag,"FINISH rc=0",
              f"VERIFIED {tag} {mode} raid1 2 1.0"]
    if mode == "functional":
        checks.extend(["FUNCTIONAL-PASS","CANCEL-RESUMED","RECOVERY-VERIFIED",
                       "MISMATCH check 512","MISMATCH repair 512"])
        if not light:
            checks.append("STRIPED-OK 20480")
    else:
        checks.extend(["FAULT-EIO","FAULT-CLEAN "+("sdb" if mode == "fault0" else "sdc")])
    for marker in checks:
        need(lines.count(marker) == 1, marker)
    need(any("System halted instead" in x or "Power down" in x for x in lines), "halt")
    for item in meta["kit"]:
        need(item + ": OK" in lines, item)
    selected = [x for x in lines if x.startswith(("LEDGER ", "MEMORY ", "BUDDY ", "LIGHT "))]
    io = sorted(set((m[1],int(m[2]),int(m[3])) for line in lines if
        (m:=re.search(r"I/O error, dev (sd[bc]), sector (\d+) .*\(READ\).*phys_seg (\d+)", line))))
    return dict(session=folder.parent.name+"/"+folder.name, receipt=end, inputs=meta,
                markers=checks, payload_ok=lines.count("payload: OK"),
                filesystem_checks=sum(x.startswith("Pass 5:") for x in lines),
                read_errors=[list(x) for x in io], records=selected)


def item(line, mode):
    _, name, op, mismatch, pool, inject, ac, aud = line.split()
    mismatch, pool, inject = int(mismatch), int(pool), int(inject)
    check = op == "check"
    (attempt, pages, put, attempts, created, destroyed, returned, close, resize_error,
     initial, asked, hit, native_draw, peak) = map(int, ac.split(","))
    (first, reused, live, high, active, top, bad, floor, low, injected, compares,
     diffs, probes, target, w0,w1,h0,h1,b0,b1) = map(int, aud.split(","))
    ns, held, busy = w0+(w1<<32), h0+(h1<<32), b0+(b1<<32)
    need(all(0 <= int(v) < 2**32 for v in (ac+","+aud).split(",")), "unsigned counters")
    need(not (live or active or bad or resize_error), name+" lifecycle")
    need(0 < busy <= held <= high*ns and top == peak and 0 < top <= high <= 128, name+" time")
    need(initial <= high <= created and top <= first and low <= initial and
         0 <= hit <= asked and 0 <= floor <= asked, name+" bounds")
    need(asked == returned == first+reused == created-initial+hit+native_draw, name+" loans")
    need(attempts == created + injected and created == destroyed, name+" objects")
    need(0 < first <= created and reused <= hit+native_draw and low >= 32-native_draw,
         name+" reserve")
    expected_op = "recover" if name == "recovery" else "repair" if name.endswith("repair") else "check"
    need(op == expected_op and probes == 32*check, name+" action")
    need(pool == (0 if name == "native" else 3 if name in ("eight","emergency") else 2), name+" pool")
    need(inject == {"partial":37,"emergency":41}.get(name,0) and injected == int(bool(inject)), name+" failure")
    need(native_draw == int(name == "emergency"), name+" emergency")
    need(target == (32 if not check or not pool else 40 if pool == 3 else 64), name+" capacity")
    need(initial == (36 if name == "partial" else target) and 32 <= close <= target,
         name+" initial")
    if name != "partial":
        need(close == target, name+" refill")
    if check and pool:
        need(hit + floor == asked, name+" floor")
    else:
        need(not hit and not reused and floor == asked, name+" native")
    if name in ("eight","partial","emergency"):
        need(0 < floor < asked and low == 32-native_draw, name+" exhaustion")
    npage = 16 if op == "recover" else 64
    need(pages == attempt == npage*created+5*injected, name+" allocations")
    need(put == created*64+5*injected, name+" references")
    if name == "cancelled":
        need(0 < asked < 1023, "cancel after start")
    else:
        need(asked == (1 if name.startswith("tail-") or (name=="error" and mode=="fault1") else 1023),
             name+" slots")
    expected = 0
    if name.startswith("multi-"):
        expected = 512
    if name.startswith("tail-"):
        expected = 8
    if name == "error":
        expected = 768 if mode == "fault0" else 128
    need(mismatch == expected and diffs == (0 if name == "error" else 4 if expected == 512
                                            else 1 if expected == 8 else 0), name+" mismatch")
    expected_pages = 16*asked
    if name == "error":
        expected_pages -= mismatch//8
    if name.startswith("tail-"):
        expected_pages = 1
    if name.startswith("multi-"):
        expected_pages -= 15
    if op == "recover":
        expected_pages = 0
    need(compares == expected_pages, name+" decision count")
    return dict(name=name, action=op, mismatch_sectors=mismatch, differing_pages=diffs,
                comparisons=compares, tail_selftests=probes, initial=initial, target=target,
                close=close, low_after_take=low, objects=created, destroyed=destroyed,
                checked_out=asked, returned=returned, first_uses=first, actual_reuses=reused,
                surplus_draws=hit, at_floor=floor, native_reserve_draws=native_draw,
                hot_constructions=created-initial, injected_constructor=inject,
                alloc_page=pages, put_page=put, peak_active=top, peak_live=high,
                window_ns=ns, live_element_ns=held, active_element_ns=busy,
                peak_payload_KiB=high*npage*4,
                mean_payload_KiB=round(held*npage*4/ns,3),
                mean_idle_payload_KiB=round((held-busy)*npage*4/ns,3))


def report(boots):
    pins = {k:v for v,k in (x.split() for x in (HERE/"pins.sha256").read_text().splitlines())}
    light_pins = {k:v for v,k in (x.split() for x in (HERE.parent/"transfer.sha256").read_text().splitlines())}
    groups = {}
    for boot in boots:
        meta = boot["inputs"]
        tag, mode = meta["tag"], meta["mode"]
        light = boot["session"].startswith("light/")
        key = ("light-" if light else "")+tag+"-"+mode
        module = light_pins if light else pins
        need(key not in groups and meta["case"] == ["raid1",2,"1.0"], "profile")
        need(meta["kit"]["raid1.ko"] == module[tag+".ko"] and meta["kit"]["note"] == module[tag+".note"]
             and meta["boot"]["kernel"] == pins["arch/arm/boot/zImage"], "image")
        functional = mode == "functional"
        markers = ["NEGATIVE-ABI","NEGATIVE-SHA","IDENTITY "+tag,"FINISH rc=0",
                   f"VERIFIED {tag} {mode} raid1 2 1.0"]
        if functional:
            markers.extend(["FUNCTIONAL-PASS","CANCEL-RESUMED","RECOVERY-VERIFIED",
                            "MISMATCH check 512","MISMATCH repair 512"])
            if not light:
                markers.append("STRIPED-OK 20480")
        else:
            markers.extend(["FAULT-EIO","FAULT-CLEAN "+("sdb" if mode == "fault0" else "sdc")])
        need(boot["markers"] == markers and boot["session"].endswith("/"+tag+"-"+mode),
             key+" identity or guest markers")
        need(boot["payload_ok"] == (6 if functional else 4) and
             boot["filesystem_checks"] == (2 if functional else 1), key+" filesystem")
        need(boot["read_errors"] == {"functional":[], "fault0":[["sdb",34816,96]],
                                     "fault1":[["sdc",132864,16]]}[mode], key+" io")
        records = boot["records"]
        if light:
            groups[key] = dict(phases=light_phases(records))
            continue
        rows = [item(x, mode) for x in records if x.startswith("LEDGER ")]
        need([r["name"] for r in rows] == (FULL if functional else ["error","retry"]), key+" order")
        entry = dict(phases=rows)
        if functional:
            mem = {x.split()[1]:int(x.split()[2]) for x in records if x.startswith("MEMORY ")}
            buddy = {x.split()[1]:list(map(int,x.split()[3:])) for x in records if x.startswith("BUDDY ")}
            need(mem["before"] > mem["held"] < mem["after"] and
                 buddy["held"][0] > buddy["before"][0] and buddy["held"][-1] < buddy["before"][-1],
                 "memory perturbation")
            by_name = {r["name"]:r for r in rows}
            rates = {k:(by_name[k]["alloc_page"]-64*by_name[k]["initial"])*2048/130944
                     for k in ("native","surplus","pressure")}
            entry.update(available_KiB=mem, normal_free_blocks_by_order=buddy, hot_pages_per_MiB=rates,
                         mechanism=rates["native"] == 1024 and max(rates["surplus"],rates["pressure"]) <= 102.4)
        groups[key] = entry
    need(set(groups) == {t+"-"+m for t in TAGS for m in MODES} | {"light-C4-functional","light-LDMIA-functional"}, "complete matrix")
    return groups


def dump(data):
    return json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n"


def light_phases(records):
    rows = []
    names = FULL[:4] + FULL[-5:]
    for name, line in zip(names, records, strict=True):
        marker, sample, action, mismatch, values = line.split()
        counters = list(map(int, values.split(",")))
        (attempt, pages, put, attempts, created, destroyed, returned, close, resize_error,
         initial, asked, hit, native_draw, peak, tries, large, small, release, forced, floor) = counters
        need(marker == "LIGHT" and name == sample, name)
        expected = "recover" if name == "recovery" else "repair" if name.endswith("repair") else "check"
        need(action == expected and int(mismatch) == (512 if name.startswith("multi") else
                                                     8 if name.startswith("tail") else 0), name+" operation")
        need(not any((attempt,pages,put,native_draw,resize_error,tries,large,small,release,forced)), name+" profile")
        need(attempts == created == destroyed and asked == returned == hit + created - initial,
             name+" allocation balance")
        need(0 < asked < 1023 if name == "cancelled" else asked == (1 if name.startswith("tail") else 1023),
             name+" count")
        need(initial == close == (64 if action == "check" else 32) and 0 < peak <= 31 and
             hit == (asked if action == "check" else 0) and floor == asked-hit, name+" source")
        rows.append(dict(name=name,action=action,mismatch_sectors=int(mismatch),checked_out=asked,
                         returned=returned,surplus_draws=hit,peak_active=peak))
    return rows


if __name__ == "__main__":
    if len(sys.argv)>2 and sys.argv[1]=="collect":
        data = [extract(Path(p)) for p in sys.argv[2:]]
        report(data)
        print(dump(data),end="")
    elif len(sys.argv)==2:
        print(dump(report(json.loads((Path(sys.argv[1])/"safety-samples.json").read_text()))),end="")
    else:
        sys.exit("report.py DIR | report.py collect SESSION ...")
