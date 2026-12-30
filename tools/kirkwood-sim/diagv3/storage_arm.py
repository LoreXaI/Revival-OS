"""Condensed ARM listings for the offline differences on the storage path."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
import sys


def main(root):
    cross = os.environ["CROSS_COMPILE"]
    result = {}
    for kind, file, names in [
        ("target","drivers/md/raid1.o",["raid1_read_request"]),
        ("trr","drivers/md/raid1.o",["raid1_read_request","read_region_kb"]),
        ("target","mm/readahead.o",["page_cache_sync_ra","page_cache_async_ra"]),
        ("tra","mm/readahead.o",["page_cache_sync_ra","page_cache_async_ra",
                               "v3_mode","v3_select","ractl_max_pages"])
    ]:
        path = root/kind/"obj"/file
        syms = sp.check_output([cross+"nm","-S",path], text=True)
        asm = sp.check_output([cross+"objdump","-dr",path], text=True).splitlines()
        sizes = {}
        for name in names:
            row, = [l.split() for l in syms.splitlines() if l.endswith(" "+name)]
            sizes[name] = dict(bytes=int(row[1],16), section=row[2])
        record = dict(sha256=sha256(path.read_bytes()).hexdigest(), symbols=sizes)
        if kind == "trr":
            i, = [n for n,s in enumerate(asm) if "@ 262c <raid1_read_request+" in s]
            if not any("262c:" in s and ".bss" in s for s in asm):
                raise ValueError("selector relocation")
            record["off_branch"] = [" ".join(s.split()) for s in asm[i:i+9]]
        if kind == "tra":
            record["calls"] = [" ".join(s.split()) for s in asm
                               if "bl" in s and any("<"+fn+">" in s for fn in
                                  ("v3_select","ractl_max_pages","do_page_cache_ra"))]
            if len([s for s in record["calls"] if "<v3_select>" in s]) != 2:
                raise ValueError("readahead hooks")
        result[kind+"/"+file] = record
    return result


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), indent=2, sort_keys=True))
