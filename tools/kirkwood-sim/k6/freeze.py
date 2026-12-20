"""Audit original Git blobs and forbid edits to the reference, even in unrelated trees."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

SIM = "d2e34187354970327c84348bb04cd34e37b64ccb"
SATA = "c6033672f863268b6b09c48972534d5944078812"
ETH = "5ae610359aea6580335a93343b0538ef2c437ac5"
ROOT = Path(__file__).resolve().parents[3]
BASES = {"sim": (SIM, "tools/kirkwood-sim/k6/"),
         "sata": (SATA, "docs/evidence/v1.91-rc1/sata-mv/k6/"),
         "policy": (SIM, "tools/kirkwood-policy/")}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args])


def inventory(repo, rev):
    return {entry.split(b"\t",1)[1]:entry for entry in
            git(repo,"ls-tree","-rz","--full-tree",rev).split(b"\0") if entry}


def verify(repo, role, revision="HEAD"):
    base,prefix = BASES[role]
    git(repo,"merge-base","--is-ancestor",base,revision)
    original = inventory(repo,base)
    current = inventory(repo,revision)
    extra = current.keys() - original.keys()
    forbidden = [p for p in extra if not (p.startswith(prefix.encode()) or
                 p==b"wiki/docs/testing/kirkwood-k6.md" and role=="sim")]
    changed = [p for p,v in original.items() if current.get(p)!=v]
    if changed or forbidden:
        raise ValueError(f"{role}: changed {changed[:5]}, unexpected {forbidden[:5]}")
    if revision=="HEAD":
        git(repo,"diff","--quiet",base,"--",":(top,exclude)"+prefix,
            ":(top,exclude)wiki/docs/testing/kirkwood-k6.md" if role=="sim" else ":(top,exclude)"+prefix)
    # Digest the exact, sorted tree entries including mode, object type, name and object ID.
    def digest(tree):
        return sha256(b"\0".join(tree[k] for k in sorted(original))).hexdigest()
    return dict(base=base,original_entries=len(original),before=digest(original),after=digest(current))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sim",type=Path,default=ROOT)
    cli.add_argument("--sata",type=Path,required=True)
    cli.add_argument("--policy",type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps({r:verify(getattr(args,r),r) for r in BASES},sort_keys=True,indent=2))
