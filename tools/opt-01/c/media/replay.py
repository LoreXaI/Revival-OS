# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the public extract without a build, hardware or network."""
from pathlib import Path
import hashlib
import json
import dom

def require(test, name):
    if not test:
        raise ValueError(name)

def check():
    for line in Path('SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ',1)
        require(hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest,name)
    summary=dom.reduce(json.loads(Path("dom.json").read_text()))
    require(summary==json.loads(Path("summary.json").read_text()),"DOM comparison")
    require(summary["D"]["peer_worse"]==1 and summary["U"]["peer_worse"]==4,"peer sign")
    expected = [0,1,1,2,4,7,256,257,257,16,9,11,0]
    historical=[0,1,1,2,2,2,2,2,4,2,2,4,0]
    ref=[r.split() for r in Path("ref.txt").read_text().splitlines()]
    fix=[r.split() for r in Path("fix.txt").read_text().splitlines()]
    for rows,want in [(ref,historical),(fix,expected)]:
        require([int(r[1]) for r in rows]==want and [int(r[2]) for r in rows]==expected,"MC14")
    require([r[0] for r in ref]==[r[0] for r in fix],"MC14 order")
    rows=[r.split() for r in Path("stream.txt").read_text().splitlines()]
    require(len(rows)==16, "MC13 count")
    for x,y in zip(rows[:8],rows[8:]):
        require(x[0]==y[0] and x[1]=='0' and y[1]=='1' and x[2]==y[2],"MC13 pairing")
        require(x[4:]==['0','0'],"MC13 control")
        require(y[4:]==(['1','1048576'] if x[0] in ('video','stop1M') else ['0','0']),"MC13 eligibility")
        require(int(y[3])-int(x[3])==int(x[0]=='video'),"MC13 calls")
    print("PASS MC14 13 pairs, MC13 8 pairs, DOM 84 windows")
if __name__=="__main__":
    check()
