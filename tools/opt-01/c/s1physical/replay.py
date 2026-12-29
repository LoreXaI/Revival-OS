"""Reproduce the registered comparison from the two anonymous physical records."""
import hashlib
import json
from pathlib import Path
from reduce import compare, need, parse

here = Path(__file__).resolve().parent


def replay():
    for line in (here/"SHA256SUMS").read_text().splitlines():
        want, name = line.split("  ", 1)
        need(hashlib.sha256((here/name).read_bytes()).hexdigest()==want, name)
    sample=here/"samples"
    proof=json.loads((sample/"proof.json").read_bytes())
    ram=parse((sample/"ram.txt").read_bytes(),"ram")
    tx=parse((sample/"tx.txt").read_bytes(),"tx")
    for mode,record in [("ram",ram),("tx",tx)]:
        need(record["sha256"]==proof[mode]["stream_sha256"],mode)
    need(hashlib.sha256((here/"PINS").read_bytes()).hexdigest()==proof["pins_sha256"], "freeze")
    need(proof["tx"]["irq38"]==[0,7056] and proof["ram"]["irq38"]==[0,0],"IRQ")
    results=compare(ram,tx)
    need(results["numeric_assembly_shortlist"]=="U8" and not results["review_ctr"],"selection")
    print(json.dumps(dict(ram=ram,tx=tx,units="ms/MiB, MiB/s, tails ms, differences fractional, ticks 100Hz",
                     scope="conditional on B admission, ELF, provider, IRQ and return", **results),indent=2))


if __name__=="__main__":
    replay()
