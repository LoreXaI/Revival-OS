"""Generate the private-to-public reduction. Input paths are owned by the operator."""
import json
import re
from pathlib import Path
import sys
from replay import run
from archive import require, sha


def read(p):
    return json.loads(p.read_bytes())


def write(name,obj):
    (dest/(name+".json")).write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")


def evidence(folder, markers):
    end=read(folder/"end.json")
    for f in ("start.json","console"):
        require(sha((folder/f).read_bytes())==end[f],f)
    text=(folder/"console").read_text().replace("\r","")
    for marker in ["FINISH rc=0",*markers]:
        require(marker in text and "Oops:" not in text,marker)
    return end


root,dest=map(Path,sys.argv[1:3])
dest.mkdir(parents=True)
for path in ("candidate.ext4","p1.json"):
    require((root/"final"/path).read_bytes()==(root/"replica"/path).read_bytes(),path)
p1=read(root/"final/p1.json")
require(p1["p1"]==sha((root/"final/candidate.ext4").read_bytes()),"p1 digest")
write("build",{k:p1[k] for k in ("variant","changed_blocks","changed_files","entries","kernel",
                                 "fdt","h3","source","rollback","p1","signed_for_device","modules") } |
      {"files":{k:p1["files"][k] for k in p1["changed_files"]},
       "p1_modules":{key:value for key,value in p1["files"].items() if key.endswith(".ko")},
       "p1_manifest":sha((root/"final/p1.json").read_bytes())})
write("jobs",[run(root/("j9-"+case),case)
              for case in "clean kill busy silent idle resume rw sysro sb0 sb1".split()])
require(read(root/"meta/arm3.json")==read(root/"meta/host3.json")==read(root/"meta/san3.json"),"parity")
for label,name in {"validator":"meta/arm3.json","boundary":"meta/gap.json","md":"md/report-v1.json",
                   "g13":"g13.json","ui":"suite/cost.json"}.items():
    write(label,read(root/name))
rows=[]
for i in range(14):
    folder=root/"matrix"/str(i)
    row=read(folder/"result.json")
    require(row["console"]==evidence(folder,["payload: OK"])["console"],"matrix")
    rows.append(row)
write("matrix",rows)
cold=[evidence(root/"cold"/str(i), [marker]) for i,marker in enumerate(("COLD-HOLD","COLD-RECOVERED"))]
service=root/sys.argv[3]
markers=[f"DELIVERY {name} {phase}" for name in ("SMB311","NFS3") for phase in ("before","after")]
flows=evidence(service,markers)
def lines(folder):
    return (folder/"console").read_text().replace("\r","")


def timing(folder):
    events = re.findall(r"^(AVAILABLE|QUIESCE) revival-(smb|nfs)-read-only ([0-9.]+)$", lines(folder), re.M)
    periods = {}
    for svc in ("smb","nfs"):
        stamps = sorted(set((round(float(t)*1000),phase) for phase,service,t in events if service==svc))
        require([p for t,p in stamps]==["AVAILABLE","QUIESCE","AVAILABLE"],svc)
        periods[svc]=[stamps[1][0],stamps[2][0]]
    return periods


other=root/sys.argv[4]
stream=evidence(other,markers+["CONCURRENT-REFUSED"])
active={}
for svc in ("smb","nfs"):
    start,=re.findall(r"^INFLIGHT "+svc+r" (\d+)$",lines(other),re.M)
    (received,rc),=re.findall(r"^PREFIX "+svc+r" (\d+) (\d+)$",lines(other),re.M)
    require(0<int(start)<=int(received)<=8388608 and int(start)<8388608 and
            (int(received)==8388608 or int(rc)!=0),svc)
    active[svc]=dict(start_bytes=int(start),matched_bytes=int(received),exit=int(rc))
for src in (service,other):
    require('"phase":"prepared"' in lines(src) and '"bbl":"ready"' in lines(src),"completion")
    kit=read(src/"start.json")["kit"]
    require(all(kit[name]==p1["files"]["/usr/libexec/revival/"+base]
            for name,base in (("managed","storage-layout-managed"),("storage-bbl-meta","storage-bbl-meta"))),"service binaries")
write("checks",{"active_stop_start_uptime_ms":timing(other),"repeat_during_job":"refused","during":active,"active":stream,"stop_start_uptime_ms":timing(service),"cold":cold,"service":flows,"loopback":markers,
                "suite":{p.name:sha(p.read_bytes()) for p in (root/"suite").glob("*.log")
                         if p.name not in ("test-scheduler.py.log","libs.log")},
                "archive":(root/"meta/export.txt").read_text().strip()})
