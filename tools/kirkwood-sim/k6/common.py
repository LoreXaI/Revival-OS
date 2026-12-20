"""Common deterministic I/O for K6. Paths in external manifests never drive Git or filesystem access."""
from hashlib import sha256
import json
from pathlib import Path
import re
from .freeze import git, ROOT

def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def unique(pairs):
    row={}
    for k,v in pairs:
        require(k not in row,"repeated JSON key")
        row[k]=v
    return row


def decode(raw):
    obj=json.loads(raw,object_pairs_hook=unique)
    canonical(obj)  # Reject non-finite quantities, including in extension fields.
    return obj


def canonical(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,ensure_ascii=False,separators=(",",":")).encode()


def write(path,obj):
    data=(json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode()
    with Path(path).open("xb") as f:
        f.write(data)
    return digest(data)


def code_id(*names):
    return {n:digest(Path(__file__).with_name(n).read_bytes()) for n in ("common.py",*names)}


def blob(rev,path,repo=ROOT):
    require(re.fullmatch("[0-9a-f]{40}",rev),"full Git revision required")
    require(re.fullmatch("[a-zA-Z0-9_./-]+",path) and all(x not in (".","..","") for x in path.split("/")),
            "unsafe source path")
    return git(repo,"show",rev+":"+path)


def stream(path,rows):
    count=0
    h=sha256()
    with Path(path).open("xb") as f:
        for row in rows:
            data=canonical(row)+b"\n"
            f.write(data)
            h.update(data)
            count+=1
    return {"rows":count,"sha256":h.hexdigest()}
