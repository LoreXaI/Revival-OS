"""Event location in admitted MD work, plus non-interventional mask replay."""
from itertools import combinations
from pathlib import Path
import json
import sys
import learn
from score import panels, LABEL, contrast


def compare(boots):
    rows = panels(boots)
    detail = {}
    equal = []
    for row in rows:
        key = (row["fold"], row["case"], row["order"])
        detail.setdefault(key, {})[row["mask"]] = row
    for (fold,case,order),group in detail.items():
        for i,j in combinations([m for m in learn.MANUAL if m in group],2):
            a,b = group[i],group[j]
            n = len(a["positions"])
            if not n or n!=len(b["positions"]):
                continue
            between = [abs(x-y) for x,y in zip(a["positions"],b["positions"])]
            equal.append(dict(fold=fold,case=case,order=order,
                              policies=[LABEL[i],LABEL[j]],n=n,
                              drains=[a["drains"],b["drains"]],
                              slots=[a["positions"],b["positions"]],
                              mean_abs_distance_KiB=sum(between)*64/n,
                              contrast_second_vs_first=contrast(b,a)))
    fixed = {}
    for row in rows:
        if row["mask"]!=learn.R:
            continue
        key = row["case"]+"/"+row["order"]
        fixed[key]=dict(drains=row["drains"],actual=row["fixed"]["R"],
                       zero=row["fixed"]["ZERO"],read=row["fixed"]["READ"],
                       zero_with_read=row["hist"].get(8,0),
                       zero_without_read=row["hist"].get(0,0))
    return dict(same_count=equal,R_fixed=fixed)


if __name__=="__main__":
    print(json.dumps(compare(json.loads(Path(sys.argv[1]).read_text())),sort_keys=True,indent=2))
