# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 F1: fixed TCP write cadence and hypothetical H3 TX segmentation.

Run from qk01 with python3 -B -m eth06.segmentation [--config].
The write size is neither a GSO skb size nor a frame size. This is a
sensitivity contrast, not an observation that skb_is_gso ever fires.
"""
import argparse
from pathlib import Path
from dataclasses import asdict, replace

from . import ports

BURST = 65536
MAX_TSO_SEGS = 100
MAX_SKB_FRAGS = 17
BASE = ports.Profile(burst_B=BURST, jitter_ns=0)
STOP = BASE.tx_ring - (2 * MAX_TSO_SEGS + MAX_SKB_FRAGS)
RATES = (4, 8)
HORIZONS = (62_500_000, 125_000_000)
# Extra CPU absent from the model. Positive means stack costs more.
NET_EXTRA_NS = (-8000, -4000, 0, 4000, 8000)


def configuration():
    return dict(schema="eth06-segmentation-v1", source_kind="simulated",
                fit_allowed=False, mode="autonomous", port="GE0", direction="tx",
                model_config_sha256=ports.digest(ports.canonical(ports.configuration()) + b"\n"),
                ports_sha256=ports.digest(Path(__file__).with_name("ports.py").read_bytes()),
                h3_source_sha256="1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd",
                h3_config_sha256="e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06",
                base=asdict(BASE), seed=17, jitter="none, first write at zero",
                rates_MiB_s=RATES, horizon_ns=HORIZONS,
                max_tso_segments=MAX_TSO_SEGS, max_skb_frags=MAX_SKB_FRAGS,
                stop_ge_desc=STOP, wake_le_desc=STOP//2,
                geometries=dict(driver32=32, driver8=8, stack=1),
                paths=dict(A="native: driver32 or driver8 if GSO at xmit, stack otherwise",
                           B="TSO off GSO on: stack", C="TSO off GSO off: stack"),
                assumptions=[
                    "H3 txq_submit_tso builds headers in software, one payload fragment per segment",
                    "sk_setup_caps forces NETIF_F_GSO for TCP; interface flags do not identify upstream GSO",
                    "Stack presents one linear skb per segment to txq_submit_skb",
                    "TX completion signal on final descriptor of each skb",
                    "One synthetic map per payload segment, preallocated TSO headers",
                    "No additional fragments, mapping failures or linearization",
                    "Check peak against H3 STOP before interpreting ports ring model",
                    "No TCP feedback or measured upstream cost; B versus C not identifiable",
                    "Sensitivity only adds CPU accounting after drain, no IRQ or timing feedback"],
                net_extra_ns_per_segment=NET_EXTRA_NS,
                net_extra="unmodelled stack minus driver CPU, per data segment")


def path(rate, horizon, segments):
    ports.require(1 <= segments <= MAX_TSO_SEGS, "TSO segment limit")
    p = replace(BASE, skb_segments=segments)
    row = ports.simulate((("tx", rate), ("idle", 0)), 17, p, horizon)
    end = row["ports"]["GE0"]["drained"]
    ports.require(end["tx_peak_desc"] < STOP and not end["stops"], "H3 STOP reached")
    ports.require(not row["drain_ns"] and not end["rx_drops"] and
                  end["delivered_B"] == row["ports"]["GE0"]["offered_B"], "incomplete window")
    # Synthetic charges already included in task CPU. Neither maps nor
    # txq_submit_tso header construction have an independently known price.
    return dict(end, geometry=dict(
                    driver_tso=segments > 1, segments_per_skb_limit=segments,
                    data_frames=end["tx_frames"], mac_B_including_fcs=end["tx_mac_B"],
                    descriptors_per_frame=end["tx_desc"]/end["tx_frames"],
                    header_descriptors=end["tso_segments"], data_maps=end["segments"],
                    model_dma_B_both_directions=row["dma_B"], linearizations=0,
                    tx_peak_fraction=end["tx_peak_desc"]/p.tx_ring),
                synthetic_task_ns=dict(production=end["delivered_B"] * p.app_ns_B,
                                       per_skb=end["tx_skb"] * p.socket_ns_skb,
                                       per_descriptor=end["tx_desc"] * p.submit_ns_desc),
                unmeasured=dict(txq_submit_tso_cpu_ns=None, generic_segmentation_cpu_ns=None,
                                stack_gso_skb=None, dma_map_cpu_ns=None, linearization_cpu_ns=None,
                                observed_t0=None, observed_mapping_failures=None,
                                observed_dma_maps=None, observed_linearizations=None,
                                observed_tx_peak_desc=None, observed_tx_frames=None),
                busy_ns=row["observed"]["cpu_busy_ns"],
                contexts_ns=row["observed"]["cpu_by_context_ns"],
                cpu_ns_per_MiB=row["cpu_ns_per_delivered_MiB"], drain_ns=row["drain_ns"])


def sensitivity(driver, stack):
    for k in ("segments", "delivered_B", "tx_mac_B", "rx_mac_B", "ack_delivered"):
        ports.require(driver[k] == stack[k], "unequal traffic " + k)
    n = driver["segments"]
    delta = stack["busy_ns"] - driver["busy_ns"]
    return dict(stack_minus_driver_ns=delta, break_even_net_extra_ns_per_segment=-delta/n,
                sensitivity=[dict(net_extra_ns_per_segment=u, stack_minus_driver_ns=delta+n*u)
                             for u in NET_EXTRA_NS])


def forecast():
    cfg = configuration()
    rows = []
    for rate in RATES:
        interval = BURST * ports.SECOND // (rate * ports.MIB)
        for horizon in HORIZONS:
            variants = {k:path(rate, horizon, n) for k,n in cfg["geometries"].items()}
            deltas = {k:sensitivity(v, variants["stack"]) for k,v in variants.items()}
            rows.append(dict(rate_MiB_s=rate, interval_ns=interval, horizon_ns=horizon,
                             writes=horizon//interval, variants=variants,
                             stack_minus_A_by_A_path=deltas, B_minus_C_ns=None))
    return dict(cfg, config_sha256=ports.digest(ports.canonical(cfg)+b"\n"), cases=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config", action="store_true")
    print(ports.canonical(configuration() if cli.parse_args().config else forecast()).decode())
