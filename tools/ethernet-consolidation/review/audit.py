"""Recalculate the decisions from frozen observations only. Python >= 3.11."""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from statistics import median, mean
from subprocess import check_output

HERE = Path(__file__).resolve().parent
SOURCES = {
    "eth": ("389ded37b221669903200be7f369efce8482325c",
            "docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series"),
    "mem": ("29214f170259a58575da8ffac3a038b355db3cd1", "tools/kirkwood-sim/mem01/results"),
    "policy": ("73a727824138d6410ce479260c6f961c47977ed6", "tools/kirkwood-policy"),
}
MODES = ("middle", "optimistic", "expensive")
DIGESTS = {}


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(blob):
    return sha256(blob).hexdigest()


def source(name, leaf):
    commit, path = SOURCES[name]
    data = check_output(["git", "show", f"{commit}:{path}/{leaf}"])
    DIGESTS[f"{name}/{leaf}"] = digest(data)
    return data.decode()


def table(name, leaf):
    return list(csv.DictReader(StringIO(source(name, leaf)), delimiter="\t"))


def spread(values):
    seq = list(values)
    return [round(x, 6) for x in (min(seq), median(seq), mean(seq), max(seq))] if seq else []


def physical():
    result = {}
    for kind, n in (("native", 18), ("coalescence", 42)):
        rows = table("eth", kind+"-windows.tsv")
        require(len(rows) == n and all(r["dashboard_count"] == "20" and
                int(r["dashboard_errors"]) == int(r["c0_irq_none"]) == 0
                for r in rows), "physical coverage")
        result[kind+"_refill_failures"] = [{k:r.get(k) for k in ("series","window","rx_usecs","tx_usecs","nfs_offer","c0_rx_refill_failed","c0_rx_processed","c0_rx_refilled")} for r in rows if int(r["c0_rx_refill_failed"])]
        groups = {}
        for r in rows:
            key = r["build"] if kind == "native" else "/".join(
                r[k] for k in ("series","rx_usecs","tx_usecs"))
            groups.setdefault(key, {}).setdefault(r["nfs_offer"], []).append(r)
        metrics = ("irq_per_mib","c0_polls_per_mib","cpu_ms_mib","smb_mib_s",
                   "smb_max_pause_s","dashboard_p95_ms","dashboard_p99_ms")
        result[kind] = {}
        for key, offers in groups.items():
            require(set(offers) == {"8","0"} and all(len(w)==3 for w in offers.values()),
                    "missing offer or window")
            result[kind][key] = {
                o: {m: spread(float(r[m]) for r in w) for m in metrics}
                for o,w in offers.items()}
        if kind == "native":
            paired = {}
            for offer in ("0","8"):
                def by_window(build):
                    return {r["window"]: r for r in groups[build][offer]}
                a = by_window("c2-c0-base")
                for ref in ("r4-c0-base","c1-c0-base"):
                    b = by_window(ref)
                    require(a.keys()==b.keys() and len(a)==3, "pairing")
                    paired[offer+" vs "+ref] = {
                        k: spread(float(a[i][k])-float(b[i][k]) for i in a) for k in metrics}
            result["C2_minus_control"] = paired
    return result


def policies():
    one = {}
    for split in ("validation","test"):
        one[split] = {r["policy"]: [int(r["n"]),int(r["abstentions"]),
                                    int(r["violations"]),float(r["saved_pct"])]
                      for r in table("policy",f"results/{split}.tsv")
                      if r["group"]=="all" and r["policy"] in ("tree","oracle","static")}
    rows = [r for r in table("policy","ml02/results/comparisons.tsv") if r["mask_pct"]=="50"]
    two = {}
    for part in ("train","validation","test"):
        for method in ("tree","oracle","callback","fixed"):
            sub = [r for r in rows if r["split"]==part and r["method"]==method]
            eligible = [r for r in sub if r["eligible"]=="True"]
            two[part+" "+method] = dict(total=len(sub), eligible=len(eligible),
                saved_pct=spread(float(r["saved_vs_fixed_pct"]) for r in eligible),
                failures={r["case"]:[int(r["max_poll_ns"]),r["reasons"]]
                          for r in sub if r not in eligible})
    three = {}
    data = table("policy","ml03/results/effects.tsv")
    for vis in ("batch","early"):
        rows = [r for r in data if r["visibility"]==vis and r["family"]=="all"]
        sample = [r for r in rows if r["arm"]=="turn32"]
        require(sum(int(r["total"]) for r in sample)==500,"ML03 coverage")
        three[vis] = dict(
            longer=sum(int(r["longer_lock"]) for r in sample),
            fewer_locks=sum(int(r["locks_saved"]) for r in sample),
            max_lock_ns={arm:max(int(r["max_lock_ns"]) for r in rows if r["arm"]==arm)
                         for arm in ("c2","turn32")},
            mean_worst_pct={r["split"]:[round(float(r["cpu_ns_"+key+"_pct"]),6)
                            for key in ("mean","worst")] for r in sample})
    return dict(ml01=one,ml02=two,ml03=three)


def m1(root):
    score = json.loads(source("mem","score.json"))
    if not root:
        return score["test"]
    blocks = []
    for line in source("mem","FILES.sha256").splitlines():
        pin,name = line.split()
        if name.startswith("run/") and name.endswith(".jsonl") and name!="run/pilot.jsonl":
            content = (root/name).read_bytes()
            require(digest(content)==pin,name)
            blocks.extend(json.loads(row) for row in content.splitlines())
    require(len(blocks)==360 and all(len(r["arms"])==29 for r in blocks), "M1 coverage")
    for mode,official in score["test"].items():
        rows = [r["arms"] for r in blocks if r["partition"]=="test"]
        fixed, ideal, extra = [],[],[]
        for arms in rows:
            if arms[0]["exclude"][mode]:
                continue
            require(arms[1]["series"]=="R1" and not arms[1]["exclude"][mode],"R1 in test")
            a,b = (x[mode]["cpu"] for x in arms[:2])
            c = min(x[mode]["cpu"] for x in arms if not x["exclude"][mode])
            fixed.append(100*(1-b/a))
            ideal.append(100*(1-c/a))
            extra.append(100*(1-c/b))
        stats = dict(n=len(rows),reference_ok=len(fixed),fixed_ok=len(fixed),
                     fixed_pct=mean(fixed),ideal_pct=mean(ideal),extra_pct=mean(extra),
                     worst_pct=min(fixed))
        require(all(abs(v-official[k])<1e-8 for k,v in stats.items()),"M1 score")
    return score["test"]


def project(root, manifest):
    hashes = {line.split()[1]:line.split()[0] for line in
              source("mem","FILES.sha256").splitlines()}
    result = []
    for name,expected in zip(manifest["profiles"],manifest["sha256"],strict=True):
        filename = "hybrid/"+name+".json"
        data = (root/filename).read_bytes()
        require(digest(data)==hashes[filename],filename)
        payload = json.loads(data)
        encoded = json.dumps(payload["rows"],sort_keys=True,separators=(",",":")).encode()
        require(digest(encoded)==expected==payload["hash"] and payload["code"]==manifest["code"],
                "archived rows or code identity")
        for r in payload["rows"]:
            for mode in MODES:
                cells = []
                for a in r["arms"]:
                    # Positive CPU for valid arms. Negative for a complete but excluded
                    # observation. Zero if service failed (work may differ).
                    cost = a[mode]["cpu"]
                    require(type(cost) is int and cost>0,"CPU type")
                    reasons = set(a["errors"])
                    if a["packets"]!=r["arms"][0]["packets"] or a["bytes"]!=r["arms"][0]["bytes"]:
                        reasons.add("work")
                    for k,lim in (("peak_bytes",512),("rest_bytes",384)):
                        if a[k]>r["arms"][0][k]+lim*1024:
                            reasons.add(k)
                    for k in ("p95","p99","maximum","rx"):
                        ref = r["arms"][0][mode][k]
                        if a[mode][k]*10>max(11*ref,10*(ref+10000)):
                            reasons.add(k)
                    if a[mode]["overload"]:
                        reasons.add("time")
                    require(reasons==set(a["exclude"][mode]),"qualification disagreement")
                    cells.append(0 if reasons & {"service","work"} else -cost if reasons else cost)
                result.append(f"{r['seed']}\t{mode}\t"+",".join(map(str,cells))+"\n")
    return "".join(result)


def hybrid(root, write):
    manifest = json.loads(source("mem","hybrid/manifest.json"))
    source("mem","FILES.sha256")
    arms = manifest["arms"]
    file = HERE/"costs.tsv"
    if root:
        projected = project(root, manifest)
        if write:
            file.write_text(projected)
        require(projected==file.read_text(),"source projection mismatch")
    DIGESTS[file.name] = digest(file.read_bytes())
    summary = table("mem","hybrid/joint.tsv")
    joint = {(int(r["seed"]),r["scale"]):r for r in summary}
    cases = {}
    for line in file.read_text().splitlines():
        seed,mode,text = line.split("\t")
        key = int(seed),mode
        require(key in joint and key not in cases,"duplicate or unexpected seed")
        seq = list(map(int,text.split(",")))
        require(len(seq)==len(arms)==146,"arms")
        require((min(seq[:2])>0)==(joint[key]["valid"]=="True"),"eligibility")
        cases[key] = seq
    require(len(cases)==len(summary)==225,"missing cases")
    results = {}
    for mode in MODES:
        all_rows = {seed:r for (seed,k),r in cases.items() if k==mode}
        rows = {seed:r for seed,r in all_rows.items() if min(r[:2])>0}
        def gain(r,i):
            return 100*(1-abs(r[i])/r[1])
        def coverage(i):
            return sum(r[i]>0 for r in rows.values())
        winner,losses,ties = Counter(),[],0
        for seed,r in rows.items():
            valid = [i for i in range(len(arms)) if r[i]>0]
            idx = min(valid,key=r.__getitem__)
            j = joint[seed,mode]
            require(arms[idx]==[j["series"],int(j["capacity"]),int(j["cut"])] and
                    abs(float(j["gain"])-gain(r,idx))<1e-6,"joint oracle disagreement")
            require(sum(r[i]==r[idx] for i in valid)==int(j["ties"]),"tie disagreement")
            ties += int(j["ties"])>1
            g,_,cut = arms[idx]
            winner[{"full":"R3" if cut else "R2","half":"R4C" if cut else "R4-frag"}.get(g,g)] += 1
            losses.append((gain(r,idx),seed,100*(r[1]/r[idx]-1)))
        fixed = {}
        for conf in (["full",64,0],["full",64,96],["half",64,0],["half",64,96]):
            idx = arms.index(conf)
            complete = [r for r in rows.values() if r[idx]]
            valid = [r for r in complete if r[idx]>0]
            fixed["/".join(map(str,conf))] = dict(
                complete=len(complete), eligible=len(valid),
                immediate=sum(r[idx]>0 and joint[seed,mode]["life"]=="now" for seed,r in rows.items()),
                gain_before_guards_pct=spread(gain(r,idx) for r in complete),
                gain_pct=spread(gain(r,idx) for r in valid),
                regressions=sum(r[idx]>r[1] for r in valid),
                immediate_pct=spread(gain(r,idx) for seed,r in rows.items()
                                    if r[idx]>0 and joint[seed,mode]["life"]=="now"))
        results[mode] = dict(eligible=len(rows), excluded=sorted(set(all_rows)-set(rows)),
            victories=winner,ties=ties,
            R1_vs_R0_pct=spread(100*(1-r[1]/r[0]) for r in rows.values()),
            universal=[arms[i] for i in range(len(arms)) if coverage(i)==len(rows)],
            best_pool_coverage=max(coverage(i) for i in range(2,len(arms))),
            oracle_pct=spread(x[0] for x in losses),
            oracle_positive_pct=spread(x[0] for x in losses if x[0]>0),
            worst_seed=max(losses)[1],R1_over_oracle_pct=spread(x[2] for x in losses),
            fixed=fixed)
    return results


def main():
    parser = ArgumentParser()
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--write",action="store_true")
    args = parser.parse_args()
    require(not args.write or args.archive,"--write requires --archive")
    result = dict(commits=SOURCES, measured=physical(), simulated=policies(),
                  hybrid=hybrid(args.archive,args.write), m1=m1(args.archive),
                  long_R2=[r for r in table("mem","long.tsv") if r["turns"]=="256"
                           and r["group"]==r["cap"]=="64"],
                  paths=table("mem","paths.tsv"), sha256=DIGESTS)
    text = json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n"
    target = HERE/"score.json"
    if args.write:
        target.write_text(text)
    require(target.read_text()==text,"review output mismatch")
    print("OK 18 + 42 windows, ML01-03, 75 x 146 x 3 scores")


if __name__=="__main__":
    main()
