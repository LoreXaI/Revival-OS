"""Structural TX ledger and historical ratios. The ledger contains no measured allocation or DMA bytes."""
import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[3] / "docs/evidence/v1.91-rc1/smb-server-data/k5-cesa"
MIB = 1 << 20


def ledger(cap, size, gets, cesa):
    if any(type(n) is not int or n <= 0 for n in (cap, size, gets)) or cap > 8 * MIB:
        raise ValueError("invalid geometry")
    full, residue = divmod(size, cap)
    parts = [(cap + 80, full*gets)] if full else []
    if residue:
        parts.append((residue+80, gets))
    if cesa and any(n > 131072 for n, _ in parts):
        raise ValueError("not a supported all-CESA geometry")
    count = sum(k for _, k in parts)
    total = sum(n*k for n, k in parts)
    padded = sum(((n+15)//16)*16*k for n, k in parts)
    return dict(gets=gets, cap=cap, file_bytes=size*gets, all_cesa_assumed=cesa,
                calls=count, message_lengths=dict(parts), gather_bytes=total, scatter_bytes=total,
                aad_copy_bytes=count*32, tag_copy_bytes=count*16, samba_tag_copy_bytes=count*16,
                realloc_requests=3*count, realloc_requested_bytes=total*2+count*48,
                peak_logical_vector_bytes_per_call=max(n for n, _ in parts)+48,
                cbc_message_copy_bytes=total if cesa else 0,
                tx_message_xor_bytes=total if cesa else 0,
                cbc_send_and_same_recv_each_bytes=padded+64*count if cesa else 0,
                ecb_send_and_same_recv_each_bytes=padded+16*count if cesa else 0,
                clear_static_buffers_bytes=2*padded+80*count if cesa else 0)


def historical():
    with (DATA / "matched-01.tsv").open() as stream:
        for record in csv.DictReader(stream, delimiter="\t"):
            amount = int(record["smb_useful_bytes"])
            gets = int(record["get_slots"])
            minor = int(record["worker_minor_faults"])
            if amount != 48*MIB or gets != 3:
                raise ValueError("unexpected historical cohort")
            yield dict(sequence=int(record["sequence"]), arm=record["arm"], minflt=minor,
                       minor_per_mib=minor/48, minor_per_get=minor/3, minor_per_4096=minor/12288,
                       major=int(record["worker_major_faults"]),
                       worker_cpu_ms_per_mib=float(record["worker_cpu_ms"])/48)


if __name__ == "__main__":
    print(json.dumps(dict(historical=list(historical()), structural=[
        ledger(120*1024, size*MIB, gets, True) for size, gets in ((48, 1), (16, 3), (4, 12))
    ] + [ledger(8*MIB, 8*MIB, 1, False)]), indent=2))
