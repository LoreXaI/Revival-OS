# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02 direct DMAengine at QD1. Offline plan and xor-lab-v1 intake only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from ram.study import MIB, check, unique

SIZES = (128,512,1024,2048,4096,16384,65536,131072,262144)
MODES = ("cpu", "dma0", "dma1")
OPS = ("copy", "xor3")
PROVIDERS = {"cpu": ("none","none"), "dma0": ("dma0chan0","f1060800.xor"),
             "dma1": ("dma1chan0","f1060900.xor")}
PROBE = "43dee8cce2287f4200680490a79016be1264a5aa1f30f940837e0e202266eb19"
NOTES = {"X0D":"f659ea9067a57b03a869ab7f1c98c7e341936a2c6c59e3cc15b2629dd38d1324",
         "X1D":"afd68438ccf713132fcea97c9066104a18c06760dcb51c42c1459d5767ca7986"}
PHASES = ("map_ns", "prep_ns", "submit_to_cb_ns", "unmap_ns")
COUNTS = ("seq error size_B reps logical_B issued callbacks completed maps unmaps "
          "checked start_ns end_ns writer_ns nvcsw nivcsw").split() + list(PHASES)
FIELDS = set(COUNTS + "schema mode op channel owner held sealed verified".split())


def digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",",":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def command(text):
    check(type(text) is str and len(text)<48 and
          re.fullmatch(r"(cpu|dma[01]) (copy|xor3) [1-9][0-9]* [1-9][0-9]*",text),
          "noncanonical command")
    mode, op, size, reps = text.split()
    size, reps = int(size), int(reps)
    check(128<=size<=262144 and size & (size-1)==0 and
          reps<=4096 and reps*size<=64*MIB, "module bounds")
    return mode, op, size, reps


def plan():
    rows = []
    for r in range(3):
        for size in SIZES[3*r:]+SIZES[:3*r]:
            for j,op in enumerate(OPS):
                k = (r+SIZES.index(size)+j)%3
                for mode in MODES[k:]+MODES[:k]:
                    n = min(4096,64*MIB//size)
                    rows.append(dict(id=f"r{r+1}-{len(rows)%54+1:02d}", rotation=r+1,
                                     command=f"{mode} {op} {size} {n}"))
    return dict(schema="mem02-dma-plan-v1", purpose="matrix", steps=rows)


def check_plan(p):
    check(type(p) is dict and set(p)=={"schema","purpose","steps"}
          and p["schema"]=="mem02-dma-plan-v1" and p["purpose"] in ("pilot","matrix")
          and type(p["steps"]) is list and p["steps"], "plan schema")
    seen, cells, counts = set(), set(), {}
    for step in p["steps"]:
        check(type(step) is dict and set(step)=={"id","rotation","command"}, "step")
        ident, r = step["id"], step["rotation"]
        check(type(ident) is str and re.fullmatch(r"[a-z0-9-]{1,48}",ident)
              and ident not in seen, "step ID")
        seen.add(ident)
        mode, op, size, n = command(step["command"])
        if p["purpose"]=="pilot":
            check(r is None, "pilot rotation")
            continue
        check(type(r) is int and r in (1,2,3) and size in SIZES, "grid")
        check(counts.setdefault((op,size),n)==n, "unequal work")
        key = (r,op,size,mode)
        check(key not in cells, "duplicate cell")
        cells.add(key)
    if p["purpose"]=="matrix":
        check(len(cells)==3*len(OPS)*len(MODES)*len(SIZES), "incomplete matrix")
    return digest(p)


def validate_row(row, text, seq, previous_end_ns):
    """Match one exact, successful, pre-seal result. No time extrapolation."""
    mode, op, length, n = command(text)
    check(type(row) is dict and set(row)==FIELDS and row["schema"]=="xor-lab-v1", "row schema")
    check(row["sealed"] is False and row["held"] is False and row["verified"] is True,
          "failed, held or sealed")
    check(all(type(row[k]) is int and 0<=row[k]<2**64 for k in COUNTS), "counter")
    check(row["error"]==0 and row["seq"]==seq and 0<seq<2**32, "sequence or error")
    check((row["mode"], row["op"], row["size_B"], row["reps"])==(mode,op,length,n)
          and (row["channel"],row["owner"])==PROVIDERS[mode], "request or provider")
    check(row["completed"]==row["checked"]==n and row["logical_B"]==n*length, "work")
    hw = n if mode!="cpu" else 0
    vectors = 2 if op=="copy" else 4
    check(row["issued"]==row["callbacks"]==hw and
          row["maps"]==row["unmaps"]==vectors*hw, "transaction counts")
    wall = row["end_ns"]-row["start_ns"]
    check(row["start_ns"]>previous_end_ns and 0<wall<10**10, "clock order or deadline")
    residual = wall - sum(row[k] for k in PHASES)
    check(residual>=0 and (row["submit_to_cb_ns"]>0 if hw else residual==wall),
          "phase accounting")
    return dict(seq=seq, mode=mode, op=op, size_B=length, reps=n, logical_B=n*length,
                channel=row["channel"], owner=row["owner"], checked=row["checked"],
                issued=row["issued"], callbacks=row["callbacks"],
                maps=row["maps"], unmaps=row["unmaps"],
                logical_inputs_B=(vectors-1)*n*length, wall_ns=wall,
                writer_ns=row["writer_ns"], nvcsw=row["nvcsw"], nivcsw=row["nivcsw"],
                dma_phases_ns={k:row[k] for k in PHASES} if hw else None,
                dma_residual_ns=residual if hw else None)


def validate(batch, p):
    """One external receipt per profile, boot and purpose. No direct I/O."""
    fields = ("schema purpose plan_sha256 source_kind profile kernel_notes_sha256 "
              "probe_source_sha256 module_sha256 evidence_sha256 fit_allowed "
              "previous_seq previous_end_ns rows").split()
    check(type(batch) is dict and set(batch)==set(fields)
          and batch["schema"]=="mem02-dma-batch-v1" and batch["fit_allowed"] is False,
          "batch schema")
    check(batch["plan_sha256"]==check_plan(p) and batch["purpose"]==p["purpose"], "plan pin")
    kind, profile = batch["source_kind"], batch["profile"]
    check(kind in ("physical","synthetic") and profile in ("X0D","X1D")
          and batch["probe_source_sha256"]==PROBE, "origin")
    if kind=="physical":
        check(batch["kernel_notes_sha256"]==NOTES[profile], "kernel notes")
        for field in ("module_sha256","evidence_sha256"):
            check(type(batch[field]) is str and re.fullmatch("[a-f0-9]{64}",batch[field]),field)
    else:
        check(all(batch[k] is None for k in ("kernel_notes_sha256","module_sha256","evidence_sha256")),
              "synthetic with physical receipts")
    start, prev = batch["previous_seq"], batch["previous_end_ns"]
    check(type(start) is int and type(prev) is int and min(start,prev)>=0
          and (start==0)==(prev==0), "previous state")
    check(type(batch["rows"]) is list and len(batch["rows"])==len(p["steps"]), "batch length")
    points = []
    for i,(step,row) in enumerate(zip(p["steps"],batch["rows"],strict=True),1):
        point = validate_row(row,step["command"],start+i,prev)
        points.append(dict(id=step["id"], rotation=step["rotation"], **point))
        prev = row["end_ns"]
    return dict(schema="mem02-dma-validated-v1", fit_allowed=False,
                batch_sha256=digest(batch), plan_sha256=batch["plan_sha256"],
                evidence_sha256=batch["evidence_sha256"], source_kind=kind,
                profile=profile, purpose=p["purpose"], samples=points,
                contract=dict(queue_depth=1, buffers="reused_per_command",
                              src_offset_from_base_B=64, dst_offset_from_base_B=64,
                              operand_virtual_mod128_B=64, dma_address_mod128_B=None,
                              cache_state=None, dma_input_direction="DMA_TO_DEVICE",
                              dma_output_direction="DMA_FROM_DEVICE", wall_clock="ktime_get_ns",
                              writer_clock="task_cputime_adjusted", tick_hz=100,
                              cpu_copy="kernel_memcpy", cpu_xor3="kernel_scalar_u32",
                              writer_error_ns=None, system_cpu_ns=None, autonomous_dma_ns=None))


def load(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("plan","pin","validate"))
    cli.add_argument("--plan", type=Path)
    cli.add_argument("--batch", type=Path)
    args = cli.parse_args()
    if (args.batch is not None)!=(args.action=="validate"):
        cli.error("--batch is required only with validate")
    p = load(args.plan) if args.plan else plan()
    pin = check_plan(p)
    result = {"plan":p,"pin":pin}.get(args.action)
    if args.action=="validate":
        result = validate(load(args.batch),p)
    print(result if args.action=="pin" else json.dumps(result,indent=2,allow_nan=False))
