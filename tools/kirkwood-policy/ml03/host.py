"""Disposable C2 host probes. Match TX calls and ring outcomes, not elapsed time."""
import argparse
from pathlib import Path
import subprocess
import tempfile
from itertools import product

from ml02.reference.host import ref, once, execute
from ml02.engine import bind, timed_mac
from ml02.scan import save
from .campaign import TURN32


def predicted(jobs, steps):
    calls = []

    class TurnMac(ref.Mac):
        def poll(self,budget=64,**kwargs):
            generator = steps(self,budget,**kwargs)
            while True:
                try:
                    next(generator)
                except StopIteration as result:
                    calls.append(result.value["tx_calls"])
                    return result.value

    model = bind(ref.model,"Mac",TurnMac)
    rows = list(model("c2",64,jobs))
    return ref.encode((n,*row) for n,row in zip(calls,rows,strict=True))


def fixtures():
    yield from ref.workloads("c2",64)
    for budget,tx,rx,fail in product((1,31,32,33,63,64), (15,16,17,31,32,33,63,64,65,127,128,129),
                                     (1,31,32,33,64,65), (0,1,31,32,33)):
        yield budget,tx,rx,32,0,0,0,0,fail


def run(tree):
    jobs = list(fixtures())
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        eth = ref.materialize(tmp,Path(__file__).resolve().parent,tree)
        api,sources = ref.extract(eth,tree,tmp)
        driver = sources["c2"]
        candidate = driver
        for anchor in ("TX_QUANTUM = 16","REFILL_QUANTUM = 16","work_tbd > 16","work_tbd = 16"):
            candidate = once(candidate,anchor,anchor[:-2]+"32")
        probe = tmp/"calls.c"
        probe.write_text(once((ref.HERE/"eth_probe.c").read_text(),"check_ring(0);",
                              'check_ring(0); printf("%u ", k6_calls); k6_calls = 0;'))
        runs = {}
        outcomes = []
        for label,source,steps,limit in (("c2",driver,timed_mac.poll_steps,16),("turn32",candidate,TURN32,32)):
            api["prepare_headers"](source,tmp)
            stub = tmp/"host.h"
            text = once(stub.read_text(),"static int observed(", "static unsigned k6_calls;\nstatic int observed(")
            text = once(text,"int n = txq_reclaim(q, credit, force);",
                        "if (!force) ++k6_calls;\n    int n = txq_reclaim(q, credit, force);")
            # Update only the per-turn assertion in the disposable host observer.
            stub.write_text(once(text,"force || credit <= 16",f"force || credit <= {limit}"))
            binary = tmp/label
            subprocess.run([*api["CC"],"-I",tmp,"-I",eth/"c2",probe,"-o",binary],check=True)
            data = execute(binary,jobs,legacy=True)
            if data!=predicted(jobs,steps):
                raise ValueError(f"{label} diverged from host")
            lines = [line.split(maxsplit=1) for line in data.splitlines()]
            outcomes.append([fields for count,fields in lines])
            runs[label] = dict(driver_sha256=ref.fingerprint(source.encode()),
                               calls=sum(int(count) for count,fields in lines),**ref.summary(data))
        return dict(kind="host_extract",base=ref.BASE,cases=len(jobs),fields=18,
                    input_sha256=ref.fingerprint(ref.encode(jobs)),runs=runs,
                    same_noncount_fields=outcomes[0]==outcomes[1])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    save(args.output,run(args.tree.resolve()))
