"""Reduce private synthetic console logs. Print no UUID or exported content."""
import json
from pathlib import Path
import re
import sys
from archive import verify, require, sha


def run(folder, case):
    start = json.loads((folder/"start.json").read_text())
    raw = (folder/"console").read_bytes()
    end = json.loads((folder/"end.json").read_text())
    require(end == {"console": sha(raw), "start.json":sha((folder/"start.json").read_bytes())}, "seal")
    text = raw.decode().replace("\r", "")
    require("FINISH rc=0" in text and "FINISH rc=1" not in text and
            text.count("payload: OK") == 3 and "Oops:" not in text and
            start["kit"]["scenario"] == sha((case+"\n").encode()), case)
    row = {"case":case, "console":sha(raw), "inputs":end["start.json"],
           "kernel":start["boot"]["kernel"], "binaries":{k:start["kit"][k]
           for k in ("managed","layout","storage-bbl-meta")}}
    export = [json.loads(l[7:]) for l in text.splitlines() if l.startswith("EXPORT ")]
    if case == "busy":
        require(not export and "legacy " in text and '"failed_stage":"unmounting"' in text, case)
        return row
    require(export and all(r["part"]==i and r["parts"]==len(export) and r["id"]==export[0]["id"]
                           for i, r in enumerate(export)), case)
    row["archive"] = verify(dict(schema=1,id=export[0]["id"],base64=[r["data"] for r in export]))
    require('"bbl":"'+("mixed" if case.startswith("sb") else "ready")+'"' in text, "post")
    normal = case in ("clean","sysro","rw","idle")
    if normal:
        require('"phase":"prepared"' in text, "completion")
        stop = float(re.search(r"^stop ([.0-9]+)$",text,re.M)[1])
        resumes = [float(t) for t in re.findall(r"^resume ([.0-9]+)$", text,re.M)]
        require(resumes[0]<stop<resumes[1], "order")
        row["md_stop_to_ro_ms"] = round((resumes[1]-stop)*1000)
    else:
        require('"phase":"partial"' in text, "interrupted")
    if case.startswith("sb") or case=="kill":
        if case.startswith("sb"):
            disk = "sdb" if case == "sb0" else "sdc"
            require(f"I/O error, dev {disk}, sector 133104" in text and "\nmixed\n" in text,"fault delivery")
        require("Archivio incompleto" in text and "bbl-reconcile" in text,"recovery")
    return row


if __name__=="__main__":
    prefix=Path(sys.argv[1])
    cases=sys.argv[2:] or "clean kill busy silent idle resume rw sysro sb0 sb1".split()
    results=[run(prefix.with_name(prefix.name+"-"+c),c) for c in cases]
    require(all(r["binaries"]==results[0]["binaries"] for r in results), "mixed builds")
    print(json.dumps(results,indent=2,sort_keys=True))
