# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the three guest fragments on identical fields. No external devices."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).parent


def report(ash,probe):
    with tempfile.TemporaryDirectory() as name:
        d=Path(name)
        (d/"fd").mkdir()
        for i in range(16):
            (d/"fd"/f"{i:02}").symlink_to("pipe:[8]" if i<15 else "socket:[1234]")
        ref=["50"]+["idle"]*11
        for i,s in enumerate(ref):
            (d/f"f{i}").write_text(s+"\n")

        def sample(arm,cmd):
            argv=[*ash,HERE.resolve()/"sample.sh"] if arm=="ash" else [*probe,arm]
            p=sp.run(argv,input=cmd+"\nQ\n",text=True,capture_output=True,timeout=5,
                     cwd=d,env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
            expected="OK" if arm!="relay" else ("50," if cmd=="I" else ",".join(ref+["1"]))
            return p.returncode==0 and p.stdout==f"OBS {expected}\n"

        rows={}
        def compare(label,expected,cmd="H"):
            actual=[sample(a,cmd) for a in ("ash","local","relay")]
            if actual!=[expected]*3:
                raise ValueError((label,actual))
            rows[label]=actual
        compare("valid",True)
        compare("valid_irq",True,"I")
        for i,s in enumerate(ref):
            f=d/f"f{i}"
            f.write_text("changed\n")
            compare(f"changed_{i}",False)
            if i==0:
                compare("changed_irq",False,"I")
            f.unlink()
            compare(f"absent_{i}",False)
            f.write_text(s+"\n")
        (d/"fd"/"15").unlink()
        compare("socket_absent",False)
        return dict(schema="eth06-fragment-fault-v1",physical=False,fit_allowed=False,
                    arms=["ash","local","relay"],accepted=rows)


if __name__=="__main__":
    # Arguments are trusted executable paths from the local QK toolchain.
    sep=sys.argv.index("--")
    print(json.dumps(report(sys.argv[1:sep],sys.argv[sep+1:]),sort_keys=True,indent=2))
