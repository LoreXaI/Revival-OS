"""Sensitivity only. Use one observed ARM926 marker train, no assumed HDD trace."""
import json
from pathlib import Path
import tempfile
import sys
from .replay import selector, run


def bounded(build, markers):
    row = markers["bridge3"]
    assert row["console"] == "8cf195311d1049060823ec4a902a4add9c483032d267c99b64cb3e515e311211"
    ((page, grants),) = row["grant_runs_page_count"]
    assert page == 262144+row["first_relative_page"] and grants == row["grants"] == 202
    start = (page-262144+32)*4
    stop = start+grants*512
    assert start % 64 == 0 and stop < 264*1024
    cases = {}
    with tempfile.TemporaryDirectory() as d:
        native = selector(build/"native/raid1.c",d,True)
        changed = selector(build/"next/raid1.c",d,False)
        for rate in (80,40):
            for jump in (2,10):
                for batch in (128,512):
                    k = f"{rate}-{jump}-{batch}"
                    cases[k] = {}
                    for variant in ("native","next","rr","inter"):
                        for threshold in ((256,512,4096) if variant in ("next","rr") else (4096,)):
                            label = variant+str(threshold) if variant in ("next","rr") else variant
                            cases[k][label] = run(changed if variant=="next" else native, variant,
                                512,jump,(80,rate),threshold,start=start,stop=stop,cmd=batch)
    return dict(marker_console=row["console"], start_KiB=start, stop_KiB=stop,
                key="rd1_MiB_s-jump_ms-max_bio_KiB",columns="next.json", cases=cases)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("use checks")
    print(json.dumps(bounded(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_bytes())),indent=2,sort_keys=True))
