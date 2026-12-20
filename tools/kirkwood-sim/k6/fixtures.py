"""Generate wholly synthetic records, including negative test cases. No NAS observations."""
import argparse
from pathlib import Path
from .common import stream,write
from .telemetry import UNITS


def row(sample,**values):
    return dict(session="synthetic",run="demo",sample=str(sample),**values,
                missing_reason={k:"not_observed" for k,v in values.items() if v is None})


def cases(family):
    if family=="cesa":
        pdu=dict(provider="nettle",payload_bytes=122880,ccm_bytes=122960,count=2)
        base=dict(demand="equal_work",requested="software",software_verified=True,
                  fallback=0,fallback_reason=None,worker_user_ns=200,worker_system_ns=70,
                  system_busy_ns=600,irq_cesa=17,smb_bytes=245760,nfs_bytes=0,max_pause_ns=200,
                  initial_ns=20,last_ns=820,cpu_start_ns=20,cpu_end_ns=820,digest_ok=True,
                  data_pdus=[pdu],control_pdus=4,socket_continuous=True,tcp_bytes=250000)
        yield row(1,**base)
        yield row(2,**dict(base,data_pdus=None,initial_ns=None,software_verified=False,
                           requested="afalg",socket_continuous=False,tcp_bytes=None))
        yield row(3,**dict(base,data_pdus=[dict(pdu,provider="cesa",count=1),dict(pdu,count=1)],
                           fallback=1,fallback_reason="synthetic",requested="afalg",software_verified=False))
        yield row(4,**dict(base,requested="afalg",software_verified=False,
                           data_pdus=[dict(pdu,provider="cesa")],demand="free"))
        yield row(1,**base)
        yield row(5,**dict(base,socket_continuous=False))
    else:
        base=dict(clock="synthetic",entry_ns=10,last_main_ns=80,complete_ns=85,completed=True,
                  rearm_ns=90,exit_ns=100,tx_desc=4,rx_processed=3,refill_attempts=3,
                  refill_success=3,irq_overlap_ns=5,mmio_visible_ns=None,line_ns=None,lost=0,
                  clock_cost_ns=3,off_ns=87,on_ns=90)
        yield row(1,**base)
        yield row(2,**dict(base,rearm_ns=None,complete_ns=None,completed=None))
        yield row(3,**dict(base,entry_ns=None,lost=1,irq_overlap_ns=None))
        yield row(4,**dict(base,last_main_ns=95))


def generate(dest):
    for family in ("eth-t0","cesa"):
        path=dest/family
        path.mkdir(parents=True,exist_ok=False)
        data=stream(path/"records.jsonl",cases(family))
        meta=dict(schema="k6-telemetry-v1",kind="simulated",family=family,units=UNITS,
                  data_sha256=data["sha256"],build_sha256="a"*64)
        if family=="cesa":
            meta.update(library_sha256="b"*64)
        write(path/"manifest.json",meta)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest",type=Path)
    generate(cli.parse_args().dest)
