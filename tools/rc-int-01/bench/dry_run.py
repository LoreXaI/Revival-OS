"""Run pinned historical guard against local pipes, QK catalog in memory only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import matrix as m
import offline
import exchange
from test_bench import closed


def show(commit, path):
    return subprocess.check_output(["git","show",commit+":"+path],cwd=m.HERE)


def main():
    source = m.P["original"]
    for name in ("plan.py","decision.json"):
        m.need(show(source["commit"],"tools/ethernet-consolidation/bench/"+name)
               ==(m.HERE/name).read_bytes(), "upstream drift")
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        for name,digest in (("ethernet_guard.py",m.P["guard"]["ethernet_guard.py"]),
                            ("test_guard.py","43c7f78c844e6ff11fdeaf6d1194c4e88bbe84f5666c6e836de831f9793c1cd9")):
            data = show(m.P["guard"]["commit"],"docs/evidence/v1.91-rc1/tools/ethernet/guard/"+name)
            m.need(m.sha(data)==digest, "guard drift")
            (d/name).write_bytes(data)
        subprocess.run([sys.executable,"-B",str(d/"test_guard.py")],timeout=30,check=True)
        sys.path.insert(0,str(d))
        import ethernet_guard as g
        m.need(g.IRQ_LIMIT==m.P["guard"]["irq_per_s_max"] and
               {k:list(v) for k,v in g.TIMINGS.items()}==m.P["guard"]["period_silence_startup_s"],
               "guard thresholds")
        first = g.Sample.parse("10.00,10,0,0,0","irq")
        irq = [first.compare(None,first),g.Sample.parse("11.00,5510,0,0,0","irq").compare(first,first)]
        health = [g.Sample.parse("11.00,-,0,0,0","health").compare(None,first)]
        m.need(not offline.guard_causes(("irq",irq,0),("health",health,0)), "valid boundary")
        irq[-1] = g.Sample.parse("11.00,5511,0,0,0","irq").compare(first,first)
        causes = offline.guard_causes(("irq",irq,0),("health",health+[dict(failure="heartbeat-expired")],0))
        m.need(causes==[("irq","irq","irq-rate-limit"),("health","telemetry","heartbeat-expired")],
               "observer attribution")
        print("guard",causes)
        qk = "174b2cfd0d7ae93f27d7656d7f0de9072908ad67"
        for path in ("qk01/calibration/__init__.py","k6/common.py","k6/freeze.py"):
            target = d/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(show(qk,"tools/kirkwood-sim/"+path))
        from qk01.calibration import Registry
        files,event = exchange.build(closed(d))
        book = Registry("synthetic")
        result = book.apply(event)
        m.need(not result["fit_allowed"] and result["archived"]==m.sha(files["manifest.json"]), "QK index")
        print("QK synthetic index",json.dumps(result,sort_keys=True))
    for suite in ("test_bench.py","test_pairs.py"):
        subprocess.run([sys.executable,"-B",str(m.HERE/suite)],check=True)
    subprocess.run([sys.executable,"-B",str(m.HERE.parents[2]/"docs/evidence/v1.91-rc1/tools/test_monitor_smb.py")],
                   check=True)


if __name__=="__main__":
    main()
