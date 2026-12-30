"""Separate guest transport diagnostics from functional RAID1 results."""
import hashlib
import json
from pathlib import Path
import re
import sys

# Direct I/O on sdb, body of g2. Order records actual guest starts.
# Historical labels in start.json describe a harness, not a built-in module.
CASES = (
    ("rr_on2","RR","rr-on","lsi","fault"),
    ("rr_off","RR","rr-off","lsi","fault"),
    ("ldmia","TX","native","lsi","fault"),
    ("vanilla","original","native","lsi","fault"),
    ("virtio","dual","rr-on","virtio","fault"),
    ("deferred","RR","rr-on","lsi","deferred"),
    ("orig_deferred","original","native","lsi","deferred"),
    ("noerror","RR","rr-on","lsi","ordinary"),
    ("same_lsi","dual","rr-on","lsi","fault"),
    ("rr_ra","RA+RR","rr-on","lsi","fault"),
    ("mod","module","module","lsi","fault"),
    ("untagged","RR","rr-on","lsi","untagged"),
    ("same_lsi2","dual","rr-on","lsi","fault"),
    ("virtio2","dual","rr-on","virtio","fault"),
    ("rr_on3","RR","rr-on","lsi","fault"),
    ("pinned_lsi","dual","rr-on","lsi","fault"),
    ("pinned_virtio","dual","rr-on","virtio","fault"),
    ("pinned_native","original","native","lsi","fault"),
    ("pinned_ref","dual","rr-off","virtio","fault"),
)
BLOCK = "470d1b89fc75293c6793ec18ae42d29a06e47c26fde262729975d35de66bc5b1"
KERNELS = dict(original="4159274c674f34bd4b7a166fddef3b457edf2849148cdd403b8ebe068726d7df",
               module="c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e",
               dual="ca9f5acb711ad4a3d2116ba0e0125985f76e6ecb0e3d199562d16c6230b0b193")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def classify(text, injected):
    check(not re.search(r"BUG:|WARNING: CPU:|Oops:|panic -|Call trace:|cut here",text), "crash")
    events = ["[2/2] [UU]", "RETRY-BEGIN sdb 32768"]
    if injected:
        events.extend(["I/O error, dev sdb, sector 34816 op 0x0:(READ)",
                       "sdb3: rescheduling sector 32768",
                       "redirecting sector 32768 to other mirror: sdc3","REDIRECT-OK"])
    else:
        events.append("CLEAN-OK")
        check("I/O error, dev" not in text, "unexpected error")
    events.extend(["DEGRADED-OK","RECOVER-READ","RR-RETURN","Pass 5:",
                   "FINISH rc=0","System halted instead"])
    cursor=0
    for event in events:
        pos=text.find(event,cursor)
        check(pos>=0,event)
        cursor=pos+len(event)
    blocks=re.findall(r"^([a-f0-9]{64})  /tmp/got$",text,re.M)
    check(blocks==[BLOCK]*5, "content")
    status=re.findall(r"Result: hostbyte=(0x\w+).*cmd_age=(\d+)s",text)
    check(len(status)==int(injected),"status")
    return dict(blocks=len(blocks),bad_dsa="bad DSA" in text,
                aborted="ABORT operation complete" in text,
                hostbyte=status[0][0] if status else None,
                age_s=int(status[0][1]) if status else None,
                sense_key_b="Sense Key : 0xb" in text,
                depth=re.findall(r"^QD (\d+)$",text,re.M))


def replay(archive, ev):
    variants=json.loads((ev/"variants.json").read_bytes())
    kernels={**KERNELS,**variants["guests"]}
    seed=json.loads((archive/"original/fault0/start.json").read_bytes())
    rows=[]
    for case, kernel, profile, bus, inject in CASES:
        root=archive/case
        run=root/"fault0"
        start=json.loads((run/"start.json").read_bytes())
        pins={k:sha(run/k) for k in ("console","start.json")}
        check(pins==json.loads((run/"end.json").read_bytes()),"closure "+case)
        check(start["boot"]==dict(seed["boot"],kernel=kernels[kernel]),"boot "+case)
        check(start["case"]==seed["case"] and start["runner"]==seed["runner"],"fixture")
        if case in ("rr_on2","rr_on3"):
            check(start==seed,"g2 start")
        if kernel=="module":
            check(start["kit"]["raid1.ko"]=="80152a2a11efe3d8533e129d53fa7cc530615572b16331b442b06cfe0fab04f8","REF")
        options=None
        if case.startswith("pinned_"):
            options=json.loads((root/"options.json").read_bytes())
            adapter="virtio-scsi-pci" if bus=="virtio" else "lsi53c895a"
            check(options["controller"]==adapter+",id=fixture" and
                  options["nic"]=="none" and options["bus_disks"]==5 and
                  options["kernel"]==kernels[kernel] and options["profile"]==profile and
                  options["inject"]==inject and 'sector = "34816"' in options["rule"], "adapter")
        record=classify((run/"console").read_text(),inject!="ordinary")
        rows.append(dict(case=case, kernel=kernel, profile=profile, bus=bus, injection=inject,
                         options=options, pins=pins, shell=start["kit"]["fault.sh"], **record))
    a,b=rows[-4:-2]
    check(a["pins"]["start.json"]==b["pins"]["start.json"] and
          {**a["options"],"controller":b["options"]["controller"]}==b["options"], "paired controls")
    return dict(qemu=seed["boot"]["qemu"], images=kernels, g2_included=False,
                calibration=False, results=rows)


if __name__=="__main__":
    print(json.dumps(replay(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
