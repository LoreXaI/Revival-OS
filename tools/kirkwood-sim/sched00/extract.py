"""Private boot receipts to anonymous guest measurements and paired controls."""
import json
from pathlib import Path
import subprocess
import sys
from .guest import cases, PARENT
from .identity.verify import CAND, digest, require

ORDERS = ("forward", "reverse", "phase2", "phase3")
INPUT = {"perf": "39e1ce85f39181eec455f1fe7bf653476a481a0dea69a220cca733dea01f73cb",
         "smb": "00d6f2395e8416f03aff78a3b13a4a77f684efd6ef4254e7ba2b25cb8fce568f",
         "phases": "4a634eab291a03b31c614b30b71ff72141657eb6c463c02f3130ca05d503a85d"}


def baseline(boot):
    data = subprocess.check_output(["git", "show",
             PARENT+":wiki/docs/testing/evidence/raid1-opt-02/v2/samples.json"])
    require(digest(data)==INPUT["perf"], "old perf")
    old=[]
    for r in json.loads(data)["groups"]["perf"]:
        if r["tag"] == "LDMIA-U":
            require(r["boot"]==boot and r["trace"][0]=="BEGIN check 130944","old guest")
            old.append(130944/2048*1e9/int(r["trace"][7].split()[1]))
    require(len(old)==2, "old controls")
    return old


def controls():
    def read(name):
        src = CAND + ":wiki/docs/testing/evidence/opt-01/v1/" + name + ".json"
        data = subprocess.check_output(["git","show",src])
        require(digest(data)==INPUT[name], name)
        return json.loads(data)
    result = []
    for sample, phase in zip(read("smb")["samples"],read("phases"),strict=True):
        if sample["v"] == "CTR":
            require(sample["seal"] == phase["seal"] and sample["depth"] == 1, "QD1")
            result.append(dict(worker_ticks=sample["worker_ticks"], app_ns=sample["app_ns"],
                               deliveries_ns=[x["total"] for x in sample["delays_ns"]],
                               retrans=phase["tcp_delta_us_except_retrans"]["total_retrans"]))
    return result


def filtered(boot, order):
    receipt = json.loads((boot/"end.json").read_bytes())
    for name in ("console","start.json"):
        require(digest((boot/name).read_bytes()) == receipt[name], "receipt")
    start = json.loads((boot/"start.json").read_bytes())
    text = (boot/"console").read_text()
    require(text.count("VERIFIED LDMIA-U perf raid1 2 1.0")==1 and
            text.count("payload: OK")==4 and "FINISH rc=0" in text and
            "System halted instead" in text and "Pass 5: Checking" in text, "return")
    require(start["tag"] == "LDMIA-U" and start["case"] == ["raid1",2,"1.0"], "guest")
    rows = []
    for part in text.split("\nBEGIN ")[1:]:
        lines = [line.split() for line in part.splitlines() if line.strip()]
        cap, phase, sectors = map(int,lines[0])
        def numbers(i, key):
            require(lines[i][0]==key,key)
            return list(map(int,(v for v in lines[i][1:] if v!="cpu")))
        def edge(i):
            return [numbers(i,"EDGE"),numbers(i+1,"B"),numbers(i+2,"C")]
        row = dict(cap=cap, phase=phase, sectors=sectors, start=edge(1), stop=edge(4),
                   result=numbers(7,"RESULT"))
        if phase >= 0:
            row.update(span=numbers(8,"RANGE"), reader=numbers(9,"READER"))
        rows.append(row)
    require([(r["cap"],r["phase"]) for r in rows] == cases(order), "order")
    return dict(receipt=receipt, inputs=start, rows=rows)


if __name__=="__main__":
    src=Path(sys.argv[1])
    boots=[filtered(src/name/"boot", i) for i,name in enumerate(ORDERS)]
    print(json.dumps(dict(ctr=controls(), pins=INPUT, boots=boots, old=baseline(boots[0]["inputs"]["boot"])), sort_keys=True))
