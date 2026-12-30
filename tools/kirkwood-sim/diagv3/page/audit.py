# SPDX-License-Identifier: GPL-3.0-or-later
"""DIAG-V3 RX-PAGE, offline only. Never load a module or run guest scripts."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
SIM = Path(os.environ.get("SIM_ROOT", HERE.parents[3]))
CAND = "9a8e73e16184e16a1b5879b95654eea0cff85bab"
BASE = "wiki/docs/testing/evidence/asym-01-phy/"
MOD = ("fs/nfsd/nfsd.ko", "net/sunrpc/sunrpc.ko", "fs/ext4/ext4.ko")
HOOKS = ("shmem_rx_register", "shmem_rx_withdraw", "rxext_get_folio")
KERNEL = "77418b0b9bb906767dde2c2ad07c23cb4483297d92efb7d070748aa2372154ca"


def need(value, msg):
    if not value:
        raise ValueError(msg)


def show(name):
    return subprocess.check_output(["git", "-C", str(SIM), "show", CAND+":"+name])


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def inspect(root, hooks):
    table = {x[1]:x[2:4] for x in map(str.split,(root/"Module.symvers").read_text().splitlines())}
    need({k for k in HOOKS if k in table} == set(hooks), "hook set")
    vmlinux = subprocess.check_output(["readelf","-Ws",root/"vmlinux"], text=True)
    for symbol in hooks:
        need(table[symbol] == ["vmlinux","EXPORT_SYMBOL_GPL"], symbol)
        for name in (symbol,"__ksymtab_"+symbol):
            need(any(len(x)>=8 and x[6]!="UND" and x[7]==name
                     for x in map(str.split,vmlinux.splitlines())), name)
    records = {}
    for module in MOD:
        path = root/module
        text = subprocess.check_output(["readelf","-Ws",path], text=True)
        imports = {x[7] for x in map(str.split,text.splitlines())
                   if len(x)>=8 and x[6]=="UND" and x[4]=="GLOBAL"}
        need(imports and not imports-table.keys(), str(imports-table.keys()))
        mi = subprocess.check_output(["readelf","-p",".modinfo",path], text=True)
        need("license=GPL" in mi and "ARMv5 p2v8" in mi, module)
        dep = sorted(mi.split("depends=")[1].splitlines()[0].split(","))
        need(set(dep)-{""} == {Path(table[s][0]).name for s in imports
                               if table[s][0]!="vmlinux"}, "provider")
        wanted = hooks[:2] if module==MOD[0] else hooks[2:] if module==MOD[2] else ()
        need(imports.intersection(HOOKS)==set(wanted), module)
        records[module] = dict(sha256=digest(path), required=len(imports),
                               hooks=sorted(wanted), depends=[d for d in dep if d],
                               vermagic=mi.split("vermagic=")[1].splitlines()[0].strip())
    return dict(vmlinux=digest(root/"vmlinux"), modules=records)


def check_private(lab, ref, verifier):
    hr = lab/"hr-softirq-01/a"
    tmp = lab/"asym-01-phy/a/tmpfs/h3only"
    ext = lab/"asym-01/c/converge/h3-artifacts"
    diag = hr/"target/obj"
    roots = [diag, tmp/"trial/obj", ext]
    verifier["check_objects"](ref, [*roots,tmp/"stripped"/MOD[0],ext/MOD[0],ext/MOD[2]])
    kit = json.loads((hr/"kit2/diag.json").read_bytes())
    need(kit["artifacts"]["obj/vmlinux"]==digest(diag/"vmlinux")==KERNEL
         and kit["symvers"]==digest(diag/"Module.symvers")
         and MOD[2] in kit["cpio"]["usb_root"], "kit2")
    cfg = lab/"asym-01/c/converge/module.config"
    need(digest(cfg)==json.loads((SIM/"wiki/docs/testing/evidence/asym01-selezione/v1/observations.json").read_bytes())["guest_config"], "guest config")
    need(all(k in cfg.read_text().splitlines() for k in
             ("CONFIG_NFSD=m","CONFIG_SUNRPC=m","CONFIG_EXT4_FS=y")), "ARM926")
    builds = [inspect(r,HOOKS[:n]) for r,n in zip(roots,(0,2,3))]
    need(len({mod["vermagic"] for b in builds for mod in b["modules"].values()})==1, "vermagic")
    return dict(zip(("kit2","tmpfs","combined"), builds))


def faults(tmp, ext):
    need(tmp["write_errno"]==28 and tmp["local_prefix_B"]==131072
         and tmp["first_byte_after_sync"]==0 and tmp["return_verified"]
         and tmp["remote_reset_same_inode"] and tmp["integral_checks"]==3, "ENOSPC")
    need([v["page_deltas"]["ok"] for v in tmp["phases"]]==[32,0,64], "resume")
    events=ext["fault2-03"]["events"]
    markers=["RXTEST zero=1 restored=1 private=1","RXTEST retry=1",
             "STATS 4096 3902 0 1 0","DONE 25","VETO-BUSY","EXT4-REMOUNTED","FINISH rc=0"]
    pos=[events.index(k) for k in markers]
    need(pos==sorted(pos) and events.count("PROBE verify 16777253 OK")==4
         and events.count("RESET 0 0 32768")==2,"recovery")
    return dict(tmpfs_adopted=[32,0,64],tmpfs_visible_prefix_B=tmp["local_prefix_B"],
                ext4_fault_adopted=3902,ext4_private_recovery_B=4096,
                journal_crash=False)


def report(lab=None):
    files={f:show(BASE+f) for f in ("v6/availability.json","v1/tmpfs.json","v1/ext4.json")}
    src=show("tools/asym-01-phy/availability.py")
    need(sha256(src).hexdigest()=="22bd7d1596ba0459fe149b73e4f1c82c17e8edf07a8cd14928de4f83212e7bf1","verifier")
    verifier={"__name__":"availability"}
    exec(compile(src,"availability.py","exec"),verifier)
    ref,tmp,ext=map(json.loads,files.values())
    verifier["verify"](ref)
    verifier["check_sim"](ref,SIM)
    data=SIM/"wiki/docs/testing/evidence/asym01-selezione/v1"
    reduce=SIM/"tools/kirkwood-sim/asym01/convergence/reduce.py"
    actual=subprocess.check_output([os.sys.executable,"-B",reduce,data/"observations.json"])
    need(actual==(data/"results.json").read_bytes(),"convergence")
    rows=json.loads(actual)["rows"]
    phases={}
    for key in ("base1","pair1","mixed1","guard1"):
        items=[]
        for r in rows[key]:
            if r["mode"] not in (0,20,23,24,25):
                continue
            entry={"mode":r["mode"]}
            for name in ("first","rewrite"):
                z=r[name]
                if key=="base1":
                    z=dict(z,moved=0,eligible=0)
                saved=4096*z["moved"]
                need(saved+z["ordinary_copy_B"]==16777253,"payload")
                entry[name]=dict(eligible=z["eligible"],adopted=z["moved"],
                                 unadopted=z["eligible"]-z["moved"],saved_B=saved,
                                 gross_us_at_3_1=round(z["moved"]*3.1,1),
                                 guest_global_ms_MiB=z["global_ms_MiB"],refilled=None)
            items.append(entry)
        phases[key]=items
    need([e["first"]["adopted"] for e in phases["mixed1"]]==[4032,0],"mixed")
    if lab:
        return check_private(lab,ref,verifier)
    return dict(candidate=CAND, input_sha256={k:sha256(v).hexdigest() for k,v in files.items()},
                hooks={k:ref[k]["exports"] for k in ("diag","tmpfs","ext4")},
                guest=phases, faults=faults(tmp,ext), physical_profiles=[])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--lab",type=Path)
    print(json.dumps(report(cli.parse_args().lab),sort_keys=True,indent=2))
