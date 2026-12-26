# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only aggregate over archived ETH-06 counters. No acquisition or fitting."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from statistics import median

if not __debug__:
    raise SystemExit("use ordinary Python checks")


def summarize(root):
    sources = {}


    def read(name, expected):
        data = (root / name).read_bytes()
        assert sha256(data).hexdigest() == expected, name
        sources[name] = expected
        return json.loads(data)


    review = read("repeats-v1/review.json", "500142a30e5378ab2558c904cf9a34cd71c1057ebf98120c5083295bee130d1a")
    blocks = read("repeats-v1/blocks.json", "cfdde01607542340cacc4f2cb79e497035afc1b083230436b8dd4cf158400cac")
    pair = read("depth-h3-v1/observations.json", "3f810fd6dc4107e396b557e864caf65d5f0b4dcd4db4351467540980c1a3be95")
    contrast = read("pre-f6-v1/contrast.json", "1463571161aefeeb9e8ba950b98be0823fbc8931e0e725ef94d80d5a426746ec")
    rx = read("rx-score-v1/score.json", "98a9f3754006b2425e1e010915ee3d953e0824431d68410cf3de699413f90b3b")
    assert review["exploratory"] and not review["fit_allowed"] and not review["promotion"]
    assert not contrast["fit"] and not rx["fit_allowed"] and not rx["promotion"]
    assert rx["informative_pairs"] == contrast["rx_informative"] == 0
    assert rx["covered"] == 0 and rx["pairs"] == [None] * 3 and not contrast["rx_timing"]
    assert contrast["rank"] == "forecast_tie" and len(blocks) == 4


    def direction(side):
        # B = 2 x 16 MiB, C = 1 x 32 MiB. Count the outer bracket once.
        windows = {key: [] for key in "BC"}
        for i, block in enumerate(blocks):
            assert block["block"] == i + 1 and not block["fit_allowed"]
            for key in windows:
                row, = [w for w in block["windows"] if w["direction"] == side and w["arm"] == key]
                flows = row["flows"]
                assert len(flows) == (2 if key == "B" else 1)
                assert all(f["bytes_acked"] * len(flows) == 32 * 2**20 for f in flows)
                values = {k: sum(f[k] for f in flows)
                          for k in ("bytes_acked", "total_retrans", "bytes_retrans", "dsack_dups", "total_rto")}
                assert all(values[k] == review["rows"][side][i][key][k] for k in values)
                windows[key].append(dict(values, ge0_irq=row["ge0_irq"], busy_ms=10*row["busy_ticks"],
                                         bracket_ticks=row["all_ticks"]))

        def delta(k):
            return [b[k]-c[k] for b, c in zip(windows["B"], windows["C"])]

        irq, busy, retrans = map(delta, ("ge0_irq", "busy_ms", "total_retrans"))
        for label, obs, scale in (("irq_per_MiB", irq, 32), ("cpu_ns_per_MiB", busy, 32/1e6),
                                  ("segments_per_ack_MiB", retrans, 32)):
            assert [x/scale for x in obs] == review["paired"][side]["B-C"][label]["deltas"]
        share = [b["busy_ms"]*c["bracket_ticks"]-c["busy_ms"]*b["bracket_ticks"]
                 for b, c in zip(windows["B"], windows["C"])]
        assert all(x < 0 for x in irq)
        opposite = lambda delta: sum(i*d < 0 for i, d in zip(irq, delta))
        totals = {k: {m: sum(r[m] for r in v) for m in v[0]} for k, v in windows.items()}
        return dict(totals=totals, blocks_B_minus_C=dict(irq=irq, busy_ms=busy, retrans=retrans),
                    median_busy_ms_per_MiB=median(busy)/32, mean_busy_ms_per_MiB=sum(busy)/128,
                    opposite_irq_busy=opposite(busy), opposite_irq_busy_fraction=opposite(share),
                    busy_order_changes_with_normalization=sum(x*y<=0 for x,y in zip(share,busy)))


    def smb(row):
        nas, pc = row["tcp"]["nas"], row["tcp"]["pc"]
        for s, d in ((nas, pc), (pc, nas)):
            assert s["bytes_sent"] - s["bytes_retrans"] == d["bytes_received"] == s["bytes_acked"]
            assert s["data_segs_out"] - s["total_retrans"] == d["data_segs_in"]
            assert s["total_rto"] == s["dsack_dups"] == 0
        assert sum(row["lengths"]) == 49 * 2**20
        return dict(acked_B=nas["bytes_acked"], reverse_acked_B=pc["bytes_acked"],
                    tcp_minus_file_B=nas["bytes_acked"] - sum(row["lengths"]),
                    sent_B=nas["bytes_sent"], retrans_B=nas["bytes_retrans"],
                    retrans=nas["total_retrans"], data_segments=nas["data_segs_out"],
                    net_data_segments=pc["data_segs_in"], worker_ms=10*sum(row["worker_ticks"].values()),
                    client_ns=row["duration_ns"])


    two, one = pair["rows"]
    assert [two["window_B"], one["window_B"]] == [0, 8388608] and two["digest"] == one["digest"]
    early, late = smb(two), smb(one)
    change = {k: late[k]-early[k] for k in late}
    assert change["sent_B"] == change["retrans_B"] and change["acked_B"] == change["reverse_acked_B"] == 0
    out = dict(schema="eth06-ack-83-v1", source_sha256=sources, exploratory=True, fit_allowed=False,
               promotion=False, f1={side: direction(side) for side in ("TX", "RX")},
               smb=dict(QD2=early, QD1=late, QD1_minus_QD2=change),
               reserves=dict(rx_informative_pairs=0, rx_timing=False, tx_forecast_rank_per_MiB=contrast["rank"]))
    return out


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2, sort_keys=True))
