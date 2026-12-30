"""Re-read private GROW512 logs and emit selected counters and pins without host paths."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
RA = HERE.parents[1] / "ra"
PINS = runpy.run_path(str(RA/"closure/verify_ra_inputs.py"))["PINS"]
PINS["zImage"] = "f1c18d77efa6f5fc7b84c5f4b0fc6a5d2a8ec5e842f46bb3bf93e140e1879a69"
extract = runpy.run_path(str(RA / "extract.py"))["reduce"]
EXPECTED = {"local":["guard","grow","stop16","jump","return","eof"],
            "boundary":["equal","short"], "nfs":["nfs"]}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(root, kind):
    path = root / kind
    obs = extract(path)
    if any(obs["pins"][k] != v for k,v in PINS.items()):
        raise ValueError("input drift")
    lines = (path/"console").read_text(errors="replace").splitlines()
    if any(re.match(r"^(BUG:|WARNING:|Oops:|Kernel panic|FAIL line |Internal error:)", l) for l in lines):
        raise ValueError("guest fault")
    markers = [l[3:] for l in lines if re.fullmatch("OK [a-z0-9]+", l)]
    if markers != EXPECTED[kind] or "RA-RESTORED 128" not in lines or "PASS-RA" not in lines:
        raise ValueError("test sequence or restoration")
    obs["kit_sha256"] = {p:digest(path/"kit"/p) for p in ("fixture.c","guest.sh","guest.py")}
    obs["lines"] = [s for s in lines if s in obs["lines"] or
                    re.fullmatch(r"OK [a-z0-9]+|RA-RESTORED \d+|RESTORED \d+|BOUNDARY marker=\d+ remaining=\d+ grants=\d+",s)]
    if kind == "local":
        steps = [(int(m[1]), int(m[2])) for l in lines if
                 (m:=re.fullmatch(r"GRANT number=(\d+) consumed_page=(\d+)",l))]
        if steps != list(enumerate(range(4128,10240-160+1,128),1)):
            raise ValueError("grant sequence")
        obs["grant_read_start_pages"] = [p for _,p in steps]
    elif kind == "boundary":
        for tail, count in [(160,47),(159,46)]:
            if f"BOUNDARY marker=10016 remaining={tail} grants={count}" not in lines:
                raise ValueError("EOF margin")
    else:
        if not any(re.fullmatch(r"RESTORED \d+",l) for l in lines):
            raise ValueError("max_block_size")
        count, tx, timeouts = obs["mountstats_read"][:3]
        if count <= 0 or count != tx or timeouts or obs["filecache"]["allocations"] != [0,1] or obs["filecache"]["releases"] != [0,0]:
            raise ValueError("loopback RPC continuity")
        # No client-side advice. A 16 MiB stop locally is a separate control.
        states = [int(m[1]) for s in obs["lines"] if
                  (m:=re.match(r"RA mode=3 hits=\d+ grant=(\d+)",s))]
        if len(states)!=3 or not states[1] or states[2]:
            raise ValueError("grant and rearm")
    return obs


def reduce(root):
    data = {k: read(root,k) for k in EXPECTED}
    return dict(page_bytes=4096, read_bytes=65536, ram_mib=128, md_bdi_kib=128,
                metadata="1.0", kernel="6.12.119", nic="none",
                guest=data, scripts_sha256={p:digest(HERE/p) for p in
                    ("cases.inc","boundary.inc","prepare.py","run.sh","reduce.py")})


if __name__ == "__main__":
    print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
