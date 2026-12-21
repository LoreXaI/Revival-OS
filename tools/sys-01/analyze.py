# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 offline reduction for SYS-01. Exact marker checks and matched loop work."""
from collections import Counter
import json
from pathlib import Path
import re
import struct
import sys
from statistics import median

from trial import ARMS, CASES, FILES, ROOT, digest
from eth06.observer.idle import reduce


def web_cycles(folder):
    """Match one complete pass ending in sleep. Exclude both cut cycles."""
    log = (folder/"console").read_text()
    root = int(re.search(r"^ROOT web (\d+)$", log, re.M)[1])
    start, stop = (int(re.search(r"^MARK "+key+r" (\d+) ", log, re.M)[1])
                   for key in ("open", "close"))
    descendants = {root}
    born = {}
    images = {}
    exits = {}
    sleeps = []
    for t, val, pid, code, name in struct.iter_unpack("<QQII24s", (folder/"events").read_bytes()):
        if chr(code) in "FT" and val in descendants:
            descendants.add(pid)
            born[pid] = t
        if pid not in descendants:
            continue
        if code == ord("E"):
            cmd = name.partition(b"\0")[0].decode("ascii")
            images.setdefault(pid, []).append(cmd)
            if cmd == "sleep":
                sleeps.append(pid)
        if code == ord("X"):
            exits[pid] = (t, val)
    periods = []
    work = []
    for a,b in zip(sleeps,sleeps[1:]):
        if b not in exits or exits[a][0] <= start or exits[b][0] > stop:
            continue
        lo, hi = exits[a][0], exits[b][0]
        members = [p for p,t in born.items() if lo < t <= hi]
        calls = Counter(cmd for p in members for cmd in images.get(p, ()))
        for key in ("sleep","revival-web-tls","network-native"):
            reduce.require(calls[key] == 1, "incomplete observer cycle")
            pid, = [p for p in members if key in images.get(p, ())]
            reduce.require(exits[pid][1] == 0 and exits[pid][0] <= hi, "worker status")
        periods.append(hi-lo)
        work.append((len(members), calls["awk"], calls["sha256sum"], calls["stat"]))
    reduce.require(len(work) > 60, "too few complete cycles")
    return {"period_ns":median(periods),"cycles":len(work),
            "patterns":[list(row)+[n] for row,n in sorted(Counter(work).items())]}


def subtrees(folder, c):
    """Separate exits before lock acquisition from calls into storage-protection."""
    text = (folder/"console").read_text()
    marks = {s:int(t) for s,t in re.findall(r"^MARK (\w+) (\d+) \d+$", text, re.M)}
    lo, hi = marks["open"], marks["close"]
    role = {int(p):g for g,p in re.findall(r"^ROOT (\w+) (\d+)$", text, re.M)}
    born, parent, images, end = {}, {}, {}, {}
    for t,val,p,code,raw in struct.iter_unpack("<QQII24s", (folder/"events").read_bytes()):
        if chr(code) in "FT":
            born[p],parent[p],images[p]=t,val,[]
        if chr(code)=="E" and p in born:
            images[p].append(raw.partition(b"\0")[0].decode("ascii"))
        if chr(code)=="X":
            end[p]=(t,val)
    families, groups = {}, {}
    for p,t in born.items():
        prev=parent[p]
        role.setdefault(p,role.get(prev))
        names=images[p]
        if "revival-storage-health" in names:
            g="cron_health" if role[prev]=="cron" else "storage"
        elif "revival-storage-events" in names:
            g="events"
        elif "revival-discovery" in names:
            g="discovery"
        else:
            g=None
        if g:
            families[p]=p
            groups[p]=dict(group=g,start_ns=t-lo,created=0,locks=[],protection=[],moves=[],readlink=0,
                           complete=lo<t and p in end and end[p][0]<=hi)
        else:
            families[p]=families.get(prev)
        if families[p] and lo<t<=hi:
            row=groups[families[p]]
            row["created"]+=1
            row["readlink"]+=names.count("readlink")
            if "mv" in names and p in end and end[p][0]<=hi and end[p][1]==0:
                row["moves"].append(end[p][0]-lo)
            for cmd,key in [("flock","locks"),("storage-protection","protection")]:
                if cmd in names:
                    row[key].append(end[p][1] if p in end and end[p][0]<=hi else None)
    kept=[r for r in groups.values() if r["created"]]
    for g in ("discovery","storage","cron_health","events"):
        expected=sum(c["windows"]["300"].get(g,[0,0])[:2])
        reduce.require(sum(r["created"] for r in kept if r["group"]==g)==expected,"subtree")
    return kept


def inspect(folder, label):
    arm,mask,temp,shift = CASES[label]
    c = reduce.analyze(folder,mask,True,fan_reads="fan" in ARMS[arm])
    log = (folder/"console").read_text()
    reduce.require(all(key.endswith("/0") for key in c["exit_codes"]), "worker failure")
    if mask & 32:
        reduce.require("QK_AUTO_READY" in log and log.count("/usr/sbin/lighttpd -D -f /run/")==2,
                       "autonomous listener")
        c["web_cycles"] = web_cycles(folder)
    if mask & 1:
        reduce.require(f"sensor=ok mC={temp} " in log and "pic" in c["windows"]["300"],"sensor")
    if mask==2047:
        reduce.require(log.count("[nfsd]")==2 and "/samba-s1/smbd -F" in log
                       and "rtorrent main" in log, "services")
    c["subtrees"]=subtrees(folder,c)
    return dict(arm=arm,mask=mask,mc=temp,shift=shift,**c)


def export(work):
    pins = json.loads((work/"pins.json").read_bytes())
    for arm,changes in ARMS.items():
        for key,(path,_,original) in FILES.items():
            value = digest((ROOT/"buildroot"/path).read_bytes()) if key in changes else original
            reduce.require(pins[arm][key]==value, "identity")
    return dict(schema="sys-01-guest-v1",physical=False,fit_allowed=False,
                fields=reduce.FIELDS,pins=pins,
                cases={name:inspect(work/name,name) for name in CASES})


if __name__=="__main__":
    print(json.dumps(export(Path(sys.argv[1])),sort_keys=True,separators=(",",":")))
