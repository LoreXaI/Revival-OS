"""Cross-check the small public evidence set. Does not access devices."""
import json
from pathlib import Path
import sys
from compose import FILES, H3, INPUT
from g13 import require, sha, KERNEL


def check(folder):
    def load(name):
        return json.loads((folder/(name+".json")).read_text())

    report, first, last = load("summary"), load("matrix"), load("g13")
    hardware = load("legacy")
    require(hardware["classification"]=="assente" and len(hardware["members"])==2 and
            all(m["clean"] and not m["entries_capacity"] and m["feature"]==0 and
                m["classification"]=="assente" for m in hardware["members"]), "legacy")
    require(report["source"]==INPUT and report["h3"]==H3 and
            sorted(report["changed_files"])==FILES and not report["signed_for_device"],"p1")
    require(last["kernel"]==KERNEL and last["p1"]==report["p1"] and
            last["health"]==report["files"]["/usr/sbin/revival-storage-health-c"],"guest")
    labels = ["baseline","latent","reassembled","reboot-ro","reboot-rw",
              "restored","reboot-ro","reboot-rw","verified"]
    require([row["state"] for row in last["observations"]]==labels,"order")
    for i, row in enumerate(last["observations"]):
        bad = 1<=i<=4
        require(row["boot"]==1+i//3 and row["sectors"]==[1920 if bad else 0,0]
                and row["flags"]==[3 if i==1 else 0,0] and row["pending"]==[0,0]
                and not row["unknown"] and not row["overlap"] and row["affected"]==int(bad)
                and row["status"]==("risk" if bad else "clear") and row["rc"]==3*bad,labels[i])
    cases = [["single",1,"-"],["raid1",2,"1.0"]]
    for level, counts in ((0,"234"),(1,"234"),(10,"4"),(5,"34"),(6,"4")):
        cases += [["raid"+str(level),int(c),"1.2"] for c in counts]
    cases += [cases[1],cases[5]]
    require([r["case"] for r in first]==cases,"cases")
    for i,row in enumerate(first):
        pair = i in (1,5,12,13)
        require(row["status"]==("clear" if pair else "unknown") and
                row["observations"]==(1 if i==0 else 2) and row["p1"]==report["matrix_p1"] and
                row["bitmap_requested"]==(i>=12),i)
        if pair:
            offset = "-8" if row["case"][2]=="1.0" else "16"
            require(row["features"]==["0x1" if i>=12 else "0x0"]*2 and
                    row["log"]==["512 entries available at offset "+offset+" sectors"]*2,i)
    require(report["matrix_delta"]==["/usr/share/revival-observer/public/observer.js"],"transfer")
    require(all(v==sha(folder/k) for k,v in load("manifest")["attachments"].items()),"digest")
    print("PASS G13 x 3, 14 profiles, legacy, H3 and p1")


if __name__=="__main__":
    check(Path(sys.argv[1]))
