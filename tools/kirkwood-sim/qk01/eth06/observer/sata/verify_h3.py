#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only SATA-02 audit of archived H3. Output has no addresses or local paths."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess as sp

H3SUM = "25c6c51f764bbdff462937d08a42f11d090138c166557117980a39ad8a4dc340"
INVENTORY = "737b213f11f275224111591807ffe6491ca4476ccbb8133153bc2b3d99749656"
RELINK = "6a318cfa14265388d185ee0776454e7c0229891c2f0a5d0d7e81512a27271702"
EVENTS = ("block_rq_issue","block_rq_complete","block_bio_queue")
OPTIONS = """ARM CPU_FEROCEON BLOCK MODULES MODULE_UNLOAD MODULE_SIG MODULE_FORCE_LOAD MODVERSIONS
KALLSYMS KALLSYMS_ALL TRIM_UNUSED_KSYMS TRACING_SUPPORT FTRACE TRACEPOINTS TRACING EVENT_TRACING
BLK_DEV_IO_TRACE PERF_EVENTS KPROBES FUNCTION_TRACER BPF_SYSCALL DEBUG_FS SCSI BLK_DEV_SD ATA SATA_MV
MD BLK_DEV_MD MD_RAID1 USB USB_STORAGE USB_EHCI_HCD USB_EHCI_HCD_ORION USB_MON""".split()
WANTED = {
    "vmlinux":"__symbol_get register_module_notifier submit_bio submit_bio_noacct bio_endio "
              "blk_mq_submit_bio blk_mq_start_request blk_mq_complete_request blk_mq_end_request",
    "scsi_mod":"scsi_queue_rq scsi_done",
    "libata":"ata_scsi_queuecmd ata_qc_issue ata_qc_complete ata_qc_complete_multiple",
    "sata_mv":"mv_qc_issue mv_qc_prep mv_process_crpb_entries mv_interrupt",
    "md-mod":"md_submit_bio",
    "raid1":"raid1_make_request raid1_end_read_request raid1_end_write_request",
    "usb-storage":"queuecommand usb_stor_Bulk_transport usb_stor_control_thread",
    "usbcore":"usb_submit_urb usb_hcd_submit_urb usb_hcd_giveback_urb",
    "ehci-hcd":"ehci_irq ehci_urb_enqueue ehci_urb_done"
}
LOOKUP = """for_each_kernel_tracepoint for_each_module_tracepoint register_tracepoint_module_notifier
tracepoint_probe_register tracepoint_probe_unregister tracepoint_probe_register_prio
kallsyms_lookup_name kallsyms_on_each_symbol register_kprobe usb_mon_register""".split()
SOURCES = {
    "kernel/Makefile": ["obj-$(CONFIG_TRACEPOINTS) += tracepoint.o"],
    "kernel/tracepoint.c": ["EXPORT_SYMBOL_GPL("+name+");" for name in
                            ("for_each_kernel_tracepoint","tracepoint_probe_register","tracepoint_probe_unregister")],
    "kernel/module/main.c":["if (fsa.license != GPL_ONLY)"],
    "include/linux/tracepoint.h":["#else /* !TRACEPOINTS_ENABLED */","return -ENOSYS;"],
    "include/trace/events/block.h":[", "+name+"," for name in EVENTS],
    "block/blk-core.c":["trace_block_bio_queue("],
    "block/blk-mq.c":["trace_block_rq_issue(","trace_block_rq_complete("],
    "drivers/ata/libata-core.c":["trace_ata_qc_issue(","trace_ata_qc_complete_done("],
    "drivers/ata/sata_mv.c":["mv_qc_issue(","mv_interrupt(","mv_process_crpb_entries("],
    "drivers/scsi/scsi_lib.c":["trace_scsi_dispatch_cmd_start(","trace_scsi_dispatch_cmd_done("],
    "drivers/usb/core/hcd.c":["#if IS_ENABLED(CONFIG_USB_MON)","usbmon_urb_submit(","usbmon_urb_complete("],
}

def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for buf in iter(lambda:f.read(65536), b""):
            h.update(buf)
    return h.hexdigest()


def sections(path):
    data = path.read_bytes()
    check(data[:6]==b"\x7fELF\x01\x01" and struct.unpack_from("<H",data,18)[0]==40,"ARM ELF32 LE")
    base, = struct.unpack_from("<I",data,32)
    width,count,slot = struct.unpack_from("<HHH",data,46)
    entries = [struct.unpack_from("<10I",data,base+i*width) for i in range(count)]
    names = entries[slot][4]
    return {data[names+row[0]:data.index(b"\0",names+row[0])].decode("ascii"):data[row[4]:row[4]+row[5]]
            for row in entries if row[1]!=8}


def symbols(path):
    # Discard values. Local and global binding do not imply module visibility.
    rows = sp.check_output(["nm","-P","--defined-only",path],text=True).splitlines()
    return {cols[0]:cols[1] for cols in map(str.split,rows) if len(cols)>=2}


def audit(h3,tree,inventory,relink,p1):
    check(digest(h3/"SHA256SUMS")==H3SUM, "H3 archive index")
    pins = dict(reversed(s.split(maxsplit=1)) for s in (h3/"SHA256SUMS").read_text().splitlines())
    used = ["receipt.json",".config","Module.symvers","System.map","notes","zImage","vmlinux"]
    modules = sorted(k for k in pins if k.endswith(".ko"))
    check(len(modules)==49 and all(k.startswith("modroot/") for k in modules),"module index")
    for item in used+modules:
        check(digest(h3/item)==pins[item], "H3 archive member")
    check(digest(inventory)==INVENTORY and digest(relink)==RELINK, "history pins")
    att = json.loads(inventory.read_text())
    rebuilt = json.loads(relink.read_text())["H3"]
    rec = json.loads((h3/"receipt.json").read_text())
    check(rec["profile"]=="H3" and rec["config"]==pins[".config"] and
          rec["exports"]==pins["Module.symvers"] and rec["zimage"]==pins["zImage"] and
          rec["notes"]==pins["notes"]==att["kernel_notes_sha256"] and
          all(rebuilt[k]==pins[k] for k in ("vmlinux","System.map","notes","zImage")), "H3 identity")
    check(digest(p1)==att["archived_root_receipt"], "historical p1")
    conf = (h3/".config").read_text().splitlines()
    opts = {}
    for key in OPTIONS:
        prefix = "CONFIG_"+key
        opts[key]=next((v.split("=")[1] for v in conf if v.startswith(prefix+"=")),
                       "n" if "# "+prefix+" is not set" in conf else "absent")
    check(all(opts[x]=="absent" for x in ("TRACEPOINTS","TRACING","EVENT_TRACING")) and
          all(opts[x]=="n" for x in ("BLK_DEV_IO_TRACE","MODULE_UNLOAD")),"H3 controls")
    system = {name:(kind,value) for value,kind,name in map(str.split,(h3/"System.map").read_text().splitlines())}
    check(system["__start___tracepoints_ptrs"]==system["__stop___tracepoints_ptrs"],"tracepoint table")
    exports = {}
    for s in (h3/"Module.symvers").read_text().splitlines():
        _,name,unit,kind,namespace = s.split("\t")
        exports[name]=(unit.rsplit("/",1)[-1],kind,namespace)
    all_names=set(system)|set(exports)
    native={}
    mpins={}
    found=set()
    for item in ["vmlinux"]+modules:
        path=h3/item
        label=path.stem
        sec=sections(path)
        check(not any("tracepoint" in k for k in sec), "tracepoint section")
        syms=symbols(path)
        all_names.update(syms)
        if item=="vmlinux":
            check(sec[".notes"]==(h3/"notes").read_bytes(),"physical notes")
        if item.startswith("modroot/") and re.search(r"/drivers/(ata|scsi|usb|md)/",item):
            check(b"vermagic="+rec["release"].encode()+b" " in sec[".modinfo"], "module release")
            relative=item.removeprefix("modroot")
            archived = sp.check_output(["debugfs","-R","cat "+relative,p1],stderr=sp.DEVNULL)
            check(sha256(archived).hexdigest()==pins[item],"module differs in p1")
            mpins[label]=pins[item]
        if label not in WANTED:
            continue
        found.add(label)
        for name in WANTED[label].split():
            check(syms.get(name) in ("t","T"), "function absent "+name)
            owner,kind,namespace=exports.get(name,(None,None,None))
            check((owner is None or owner==label) and
                  (kind is not None)==("__ksymtab_"+name in syms),"export mismatch "+name)
            native[name]=dict(unit=label,binding="local" if syms[name]=="t" else "global",
                              export=kind,namespace=namespace or None)
    check(found==set(WANTED), "missing units")
    check(not any(s.startswith(("__tracepoint_","__traceiter_")) for s in all_names),"tracepoint symbols")
    lookup={s:{"present":s in all_names,"export":exports.get(s,(None,None))[1]} for s in LOOKUP}
    check(not any(i["export"] for i in lookup.values()),"unexpected lookup")
    sources={}
    for path,needles in SOURCES.items():
        lines=(tree/path).read_text().splitlines()
        hits={k:[i for i,line in enumerate(lines,1) if k in line] for k in needles}
        check(all(hits.values()),"unexpected source "+path)
        sources[path]={"sha256":digest(tree/path),"lines":hits}
    return dict(schema="sata02-h3-static-v1",profile="H3",release=rec["release"],fit_allowed=False,
                scope="archived H3 only",config=opts,archive_sha256=H3SUM,
                inputs={k:pins[k] for k in used},inventory_sha256=INVENTORY,relink_sha256=RELINK,
                p1_sha256=att["archived_root_receipt"],modules_compared_p1=mpins,modules_examined=len(modules),
                tracepoint_pointer_table_empty=True,tracepoints={name:False for name in EVENTS},
                lookup=lookup,native=native,sources=sources)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("h3","tree","inventory","relink","p1"):
        parser.add_argument(name,type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())),sort_keys=True,indent=2))
