# SPDX-License-Identifier: GPL-3.0-or-later
"""Check reproducible products of RESULTS.md, including the independent freeze."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from ram.study import check


def idle(path):
    # Small control excerpt. No application probe was released.
    keep = "policy N cpu_s_GiB_med retired_med irqs_med callbacks_med wakes_med peak_q_max peak_batch_max"
    rows = csv.DictReader(path.read_text().splitlines(), delimiter="\t")
    return ("\n".join([keep.replace(" ","\t")] +
                      ["\t".join(r[k] for k in keep.split()) for r in rows])+"\n").encode()


def products(folder):
    yield "freeze.json", (folder/"development/freeze.json").read_bytes()
    yield "irq-phase.tsv", (folder/"irq-phase.tsv").read_bytes()
    for part in ("development","reserve"):
        for stem in ("policies","idle","limits","extremes","front","split"):
            path = folder/(part+"-"+stem+".tsv") if stem in ("front","split") else folder/part/(stem+".tsv")
            yield part+"-"+stem+".tsv", idle(path) if stem=="idle" else path.read_bytes()


def verify(folder, published):
    manifest = json.loads((published/"manifest.json").read_bytes())
    for name, data in products(folder):
        check((published/name).read_bytes() == data and
              hashlib.sha256(data).hexdigest()==manifest["attachments"][name], name)
    for part in ("development","reserve"):
        with gzip.open(folder/(part+".gz"),"rb") as f:
            check(hashlib.file_digest(f,"sha256").hexdigest()==manifest["streams"][part]["jsonl"], part)
    print("PASS 14 synthetic attachments, development and reserve streams")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("published",type=Path)
    args = cli.parse_args()
    verify(args.folder,args.published)
