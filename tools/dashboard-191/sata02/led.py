# SPDX-License-Identifier: GPL-3.0-or-later
"""PC only. Validate SATA-02 evidence, never issue I/O or authorize a run."""
import json
import re
import sys

# Same units and separate counter sets as SATA-02 wake.interval (83771aa).
FIELDS = ("reads", "read_sectors", "writes", "write_sectors", "discards",
          "discard_sectors", "flushes")
DEVICES = ("md", "part0", "whole0", "part1", "whole1")
# Port 0 denotes silence. Roles are resolved independently of port order.
STEPS = (0, 1, 0, 2, 0, 2, 0)
CHECKS = ("exclusive", "guardian", "thermal", "services", "protection_current",
          "no_clients", "no_maintenance", "no_errors", "no_pending", "raid1_uu_idle")
READS = 8


def require(ok, label):
    if not ok:
        raise ValueError(label)


def number(n):
    return type(n) is int and n >= 0


def snapshot(s):
    begin, end = s["uptime_cs"]
    require(number(begin) and number(end) and 0 <= end - begin <= 25, "bordo temporale")
    require(all(s["checks"][k] is True for k in CHECKS), "controlli di sicurezza")
    require(number(s["generation"]) and s["generation"] > 0, "generazione")
    for key in ("run", "boot", "build", "raid"):
        require(re.fullmatch("[0-9a-f]{64}", s[key]), "impronta mancante")
    members = s["members"]
    require(len(members) == 2, "numero membri")
    for m in members:
        require(m["power"] == "spinning" and number(m["probe_cs"])
                and 0 <= begin - m["probe_cs"] and end - m["probe_cs"] < 1500,
                "rotazione non confermata di recente")
        require(number(m["diskseq"]) and m["diskseq"] > 0 and
                number(m["port_no"]) and re.fullmatch("ata[1-9][0-9]*", m["ata"])
                and re.fullmatch("[0-9a-f]{64}", m["identity"]), "identità membro")
        require(m["pci_id"] == "11ab:7042" and re.fullmatch(
            "[0-9a-f]{4}:[0-9a-f]{2}:[01][0-9a-f]\\.[0-7]", m["bdf"]), "controller")
    require(members[0]["bdf"] == members[1]["bdf"] and
            {m["port_no"] for m in members} == {1, 2}, "porte controller")
    for key in ("identity", "diskseq", "ata"):
        require(members[0][key] != members[1][key], "membro ambiguo")
    for key in DEVICES:
        row = s["stat"][key]
        require(all(number(row[k]) for k in FIELDS + ("in_flight",))
                and row["in_flight"] == 0, "contatori incompleti o coda occupata")


def interval(a, b, port, index):
    # The generation may advance, but receipt and policy must remain current.
    require(all(a[k] == b[k] for k in ("run", "boot", "build", "raid"))
            and b["generation"] >= a["generation"], "cambio sessione o RAID")
    targets = set()
    for role, (x, y) in enumerate(zip(a["members"], b["members"])):
        require(all(x[k] == y[k] for k in ("bdf", "ata", "port_no", "identity", "diskseq"))
                and y["probe_cs"] >= x["probe_cs"], "cambio membro o sonda")
        if x["port_no"] == port:
            targets = {"part" + str(role), "whole" + str(role)}
    start, stop = a["uptime_cs"][1], b["uptime_cs"][0]
    if port:
        times = b["reads_cs"]
        require(b["direct_ro"] is True and len(times) == READS
                and all(number(t) for t in times)
                and start <= times[0] <= start + 20 and times[-1] <= stop <= times[-1] + 20
                and all(8 <= y-x <= 13 for x, y in zip(times, times[1:])), "ritmo letture")
    else:
        pause = 400 if index == 3 else 200
        require(b["reads_cs"] == [] and b.get("direct_ro", False) is False
                and pause - 20 <= stop-start <= pause + 50, "pausa")
    for key in DEVICES:
        d = tuple(b["stat"][key][k] - a["stat"][key][k] for k in FIELDS)
        n = READS if key in targets else 0
        require(d == (n, n * 8, 0, 0, 0, 0, 0), "delta inatteso su " + key)


def review(rows):
    a = next(rows)
    snapshot(a)
    require(a["reads_cs"] == [] and a["edge"] == "start" and a.get("direct_ro", False) is False, "inizio")
    leds = {}
    pulses = []
    for i, port in enumerate(STEPS, 1):
        b = next(rows)
        snapshot(b)
        require(b["edge"] == str(i), "ordine")
        interval(a, b, port, i)
        led = b["green"]
        require(number(led), "osservazione assente")
        if port:
            pulses.append([b["reads_cs"][0], b["reads_cs"][-1]])
            require(led in (1, 2, 3, 4) and leds.setdefault(port, led) == led
                    and len(set(leds.values())) == len(leds), "LED ambiguo")
        else:
            require(led == 0, "attività durante il silenzio")
        a = b
    require(not any(True for _ in rows), "righe supplementari")
    return {"scope": "green_activity_only", "run": a["run"], "port_to_green": leds,
            "pulses_cs": pulses,
            "identities": {str(m["port_no"]): m["identity"] for m in a["members"]},
            "read_bytes": READS * 4096 * 3, "nominal_order": leds == {1: 1, 2: 2}}


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "chiave ripetuta")
    return dict(pairs)


def main():
    try:
        rows = (json.loads(s, object_pairs_hook=unique) for s in sys.stdin)
        result = review(rows)
    except (ValueError, KeyError, TypeError, IndexError, StopIteration, RecursionError):
        print("STOP · prova incompleta, incoerente o disturbata", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
