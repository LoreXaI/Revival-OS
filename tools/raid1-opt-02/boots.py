#!/usr/bin/env python3
"""Check a private sequence of signed p1 transitions. Export no boot IDs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

P1 = {
    "C4": "65e2d0f07fb3b0f8560f21b1b0842da5d895d708583167ad10b80ff650b4f9a5",
    "LDMIA": "fa8d7e5148ceb31fcec34e20c157c1d6e6c2cad0d6dd247e17d225fbacf319b8",
    "LDMIA-R": "69e8c7e7f061c85581cc240376818e4b901191e7fd55ee8e6d272f8d010d30f4",
    "LDMIA-R-U": "079beea46553f352eeb7762785176b54319a2ffaeef9662fa5b6542c8990e23e",
    "LDMIA-U": "2e6dee83c928385d2c5b20ad8fc68f05c1939c34c97551b95ae28e7bae9a7719",
    "REF": "b4a5403abf2528fe82fd61ae058fe2ba23d5756993fce432f3ccea2c14aa54c2"
}
MODULES = "3112661cca12219b13db9f27f56234dd217567a2e3b046196a86ab9a5371ddb8"


def need(ok, what):
    if not ok:
        raise ValueError(what)


def identity(record, variants):
    physical = record["identity"]
    tag, = [name for name, pin in P1.items() if physical["p1_sha256"] == pin]
    need(record["live_notes"] == {key: obj["note_sha256"] for key, obj in variants[tag].items()},
         "loaded modules")
    health = record["protection"]
    need(physical["boot_id_sha256"] == health["boot_id_sha256"] and
         health["mode"] == "normal" and health["current"] is True and
         health["policy_match"] is True and health["thermal_sensor"] == "ok" and
         not any(health[k] for k in ("pending","overflow","expired")), "boot and protection")
    return tag


def sequence(modules, paths):
    raw = modules.read_bytes()
    need(sha256(raw).hexdigest() == MODULES, "module manifest")
    variants = json.loads(raw)["variants"]
    last = None
    boots = set()
    rows = []
    for path in paths:
        raw = [(path/(name+".json")).read_bytes() for name in ("before","arm-accepted","complete")]
        a, armed, b = map(json.loads,raw)
        need(armed["phase"] == "armed", "writer not armed")
        source,target = identity(a,variants), identity(b,variants)
        need(source != target and (not last or last == a["identity"]), "transition gap")
        if not boots:
            need(source == "REF", "initial profile")
            boots.add(a["identity"]["boot_id_sha256"])
        x,y = a["identity"],b["identity"]
        need(y["boot_id_sha256"] not in boots and
             all(x[k] == y[k] for k in ("fdt_sha256","kernel_notes_sha256","gpt_sha256")), "boot invariants")
        boots.add(y["boot_id_sha256"])
        need(b["phase"] == "installed" and b["p2_mounted"] is True, "install")
        apps = a["apps"]
        need(b["apps"] == {"amule":apps["amule"],"media":apps["media"]["running"]}
             and b["torrent"] == a["torrent"], "application state")
        service = b["services"]
        need(service["network"]["ge0"] == "gigabit" and service["h3_same_boot"] is True and
             service["web"]["state"] == "running" and service["samba"] == "s1", "services")
        last = y
        rows.append(dict(source=source, target=target, loaded=b["live_notes"], p1=P1[target],
                         writer=b["writer_phase"], final=b["phase"], different_boot=True,
                         p2_mounted=True, protection_current=True, apps_restored=True,
                         receipt_hashes=[sha256(r).hexdigest() for r in raw]))
    return dict(modules_sha256=MODULES, transitions=rows, returned_to_ref=rows[-1]["target"]=="REF")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules",type=Path)
    parser.add_argument("paths",type=Path,nargs="+")
    args = parser.parse_args()
    print(json.dumps(sequence(args.modules,args.paths),indent=2))
