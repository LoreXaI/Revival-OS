"""Independent checks for B's optional cumulative endpoints. All intervals are local to a clock."""
from itertools import combinations

from adapters.k5_exchange import ref
from dataset.rules import check, unique

COUNTERS = {"polls":"c0_napi_polls", "complete_calls":"c0_napi_complete_calls",
            "tx_descriptors":"c0_tx_reclaimed", "rx_processed":"c0_rx_processed",
            "refill_success":"c0_rx_refilled", "refill_failed":"c0_rx_refill_failed",
            "mac_frames":"good_frames_sent", "rx_discard":"rx_discard", "rx_overrun":"rx_overrun"}
INTERVALS = (("start_ns","end_ns"), ("counter_start_ns","counter_end_ns"),
             ("eth_first_uptime_ns","eth_last_uptime_ns"))


def separate(rows, prior):
    """Same boot and clients, no cross-clock comparisons even for overlap checks."""
    for start,end in INTERVALS:
        spans=[(w[start],w[end]) for w in rows if None not in (w.get(start),w.get(end))]
        check(all(a < b for a,b in spans),"inverted bounds")
        check(all(b<=c or d<=a for (a,b),(c,d) in combinations(spans,2)), "concurrent windows")
        previous=[w[end] for w in prior if w.get(end) is not None]
        if previous:
            check(all(a>=max(previous) for a,b in spans),"overlap with earlier acquisition")
        for w in rows:
            if w["status"]=="success":
                check(None not in (w.get(start),w.get(end)), "missing acquisition interval")
    check(not ({w["session_id"] for w in rows} & {w["session_id"] for w in prior}),
          "session already known")


def supersession(prior,rows):
    """The enriched batch must preserve every original field, independently of row order."""
    old=unique((ref(w),w) for w in prior)
    new=unique((ref(w),w) for w in rows)
    check(old.keys()==new.keys(),"different acquisition keys")
    for key,w in old.items():
        check(all(k in new[key] and new[key][k]==v for k,v in w.items()),
              "revision changes existing observations")


def snapshot(w):
    if w["status"]!="success":
        return
    check(w["integrity"] is True, "application integrity")
    if w.get("application_protocol")=="ssh":
        check(w["direction"] in ("rx","bidir") and
              w["planned_rx_bytes"]==w["application_rx_bytes"]>0 and
              w["planned_tx_bytes"]==w["application_tx_bytes"]>=0 and
              (w["application_tx_bytes"]>0)==(w["direction"]=="bidir"),"SSH lengths")
        check(w["smb_bytes"] is None and w["nfs_bytes"] is None,"SSH attribution")
    else:
        check(all(w[k+"_bytes"]==w[k+"_verified_bytes"] and w[k+"_bytes"] is not None
                  for k in ("smb","nfs")), "verified application bytes")
    check({d["scope"] for d in w["storage"]}=={"md","member0","member1"},"storage scope")
    a,b=w["before"],w["after"]
    for bound,p in (("start",a),("end",b)):
        check(p["ethernet"]["c0_irq_snapshots"]==0,"unexpected probe")
        check(p["storage"][0]["scope"]=="md" and p["storage"][0]["state"]==w["md_state"],"MD")
        check(p["coherent"] and p["clk_tck"]==100,"clock or snapshot quality")
        check((p["uptime_ns"]+p["uptime_end_ns"])//2==w["counter_"+bound+"_ns"],"CPU bounds")
    markers=w["markers"]
    check([m["ordinal"] for m in markers]==list(range(len(markers))),"ordinal")
    for marker,key in (("begin","start_ns"),("end","end_ns")):
        check([m["client_ns"] for m in markers if m["marker"]==marker]==[w[key]],"app bounds")
    stamps=[(m["send_ns"],m["client_ns"],m["nas_ns"]) for m in markers
            if m["marker"]=="ethernet-endpoint"]
    check(stamps==[tuple(w[f"eth_{edge}_{k}_ns"] for k in ("send","reply","uptime"))
                   for edge in ("first","last")],"MAC bounds")
    check(stamps[0][0]<=stamps[0][1]<=w["start_ns"]<w["end_ns"]<=stamps[1][0]<=stamps[1][1],
          "client acquisition order")
    for block,fields,values in (("irq",{i:i for i in ("30","35","37")},w["irq"]),
                                ("ethernet",COUNTERS,w)):
        for field,key in fields.items():
            check(b[block][key]-a[block][key]==values[field]>=0,field)
    ticks=[y-x for x,y in zip(a["cpu_ticks"],b["cpu_ticks"],strict=True)]
    ns=10_000_000
    check(sum(ticks[i] for i in (0,1,2,5,6))*ns==w["counter_busy_ns"],"busy ticks")
    span=w["counter_end_ns"]-w["counter_start_ns"]
    check(w["cpu_ns"]==(w["counter_busy_ns"] if w["counter_busy_ns"]<=span else None),"CPU coverage")
    check(ticks[6]*ns==w["softirq_ns"],"softirq ticks")
    for lo,hi,d in zip(a["storage"],b["storage"],w["storage"],strict=True):
        for key in ("controller_id","scope","port"):
            check(lo[key]==hi[key]==d[key],"storage identity")
        check(hi["read_sectors"]-lo["read_sectors"]==d["read_sectors"]>=0,"sector delta")
