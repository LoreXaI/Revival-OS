"""Validate supplied git packages offline. Physical observations are never training data."""
from history import blob, sha, P0
import json

B1="9bfd8d293dc65e344dc0e92cfd3c6c4899386685"
SOURCES={
 "pace-2s-sites-1pair-01":("f5d0fb125865539cc2de4867d8305f29dbcf39e2","701d88802c3d56fb0541a27e7d740dae6ebfeb881b59ab67cbfae660b21278ee"),
 "p2-diagnostic-01":("f5d0fb125865539cc2de4867d8305f29dbcf39e2","a44dbd0a1f9d8d053cb269a25b21ef7fbd2b1ce8d73478e7fdcc1477f52746d7"),
 "p2-copy-observed-01":("f5d0fb125865539cc2de4867d8305f29dbcf39e2","1baa63434615cd3299ef609c959ed078923144ea087774cb6cd871e9a8d5b1c2"),
 "p2-copy-limit-01":("f5d0fb125865539cc2de4867d8305f29dbcf39e2","d39aea545889fcb84ff38a24128defe9ce8d57c045106f0e8189020a4f20fbc4"),
 "b1-sites-02":("f5d0fb125865539cc2de4867d8305f29dbcf39e2","27a7250f5a85abc113818c11450e8e9c0451f5f21dd8fd4a14bdba05f91d8caf"),
 "b1-sites-01":("f5d0fb125865539cc2de4867d8305f29dbcf39e2","2688beebcf4159e91bb934fae2d1295419ac3db92ad510201254633d155972d6"),
 "pace-2s-basic-1pair-01":("2c78ec4a31a9494e2a6c91a8caf764a4255ea3e2","c9988b578d7945c1b987d044cc481ad7a32e2d77ea3b985783ad589be2242128"),
 "b1-geometry-01":("e8ed1a3a8896349d12edd4cb56d42b1943b94350","f082d39bf4f050fecf0d43f9093ffb8ec6b41be2925bd15ea89d8d6adfe32f1b"),
 "p0-diagnostic-01":(P0,"a77e031ef1bc1accee95698b194a41690b3ee4c78cfe9a163b02a7aeb6c9cce3"),
 "p0-reference-01":(P0,"cce30f819e482d2a605a544dcd30dbaaf3164dce38601fd1b057fef023bd14e8"),
 "b1-pilot-01":("03d7aa3ea513e3bc6773784df605625cadc1a806","3d751b0531fffff38f660282767b03d714a9d65ce08043f7008295a94ec15377"),
 "b1-probe-01":(B1,"3e4a739e303895102243bb2eb2322954140fe50d0e69618934e3b39963b11bc5"),
}
BUILD="7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9"

def extract():
    seen=set()
    out=[]
    for batch,(commit,pin) in SOURCES.items():
        path="tools/smb-datapath/qualification-8m/sim06/"+batch+"/"
        raw=blob(commit,path+"manifest.json")
        if sha(raw)!=pin:
            raise ValueError(f"{batch} pin")
        meta=json.loads(raw)
        if (meta["batch_id"]!=batch or meta["build_sha"]!=BUILD or meta["fit_allowed"] is not False
            or meta["source_kind"]!="physical" or meta["config"]["rx_usec"]!=250
            or meta["config"]["tx_usec"]!=0 or meta["config"]["mmio_snapshots"]):
            raise ValueError("configuration")
        for file in ("windows.jsonl","tcp.jsonl"):
            if sha(blob(commit,path+file))!=meta["file_hashes"][file]:
                raise ValueError("content")
        rows=list(map(json.loads,blob(commit,path+"windows.jsonl").splitlines()))
        if len(rows)!=meta["records"]:
            raise ValueError("record count")
        for i,row in enumerate(rows,1):
            identity=(batch,row["run_id"],row["session_id"],row["window_id"])
            if identity in seen:
                raise ValueError("duplicate")
            seen.add(identity)
            keys="""session_id window_id run_id pair_id status integrity start_ns end_ns
            coverage_ns provider_requested provider provider_evidence read_actual_bytes
            read_max_bytes tx_message_bytes_histogram smb_bytes smb_verified_bytes
            nfs_bytes nfs_offer_Bps counter_start_ns counter_end_ns gnutls_thread_cpu_ns worker_cpu_ns cpu_ns irq polls smb_max_pause_ns""".split()
            rec={k:row.get(k) for k in keys}
            rec["mem_available_kib"]=[(row.get(side) or {}).get("mem_available_kib") for side in ("before","after")]
            w=row.get("worker") or {}
            runs=w.get("segments") or []
            rec["worker_minflt"]=sum(r["minflt"] for r in runs) if runs and w.get("worker_continuous") else None
            samples=next((v for v in w.values() if isinstance(v,list) and v and
                          isinstance(v[0],dict) and "rss_kib" in v[0]),[])
            rec["worker_rss_kib"]=[v["rss_kib"] for v in samples] or None
            rec["missing"]={k:row.get("missing_reason",{}).get(k,"no comparable observation")
                            for k,v in rec.items() if v is None or v==[None,None]}
            out.append(dict(batch=batch,record=i,clock=meta["clock"],**rec))
    return dict(observed_only=True,fit_allowed=False,build=BUILD,source=SOURCES,records=out)

if __name__=="__main__":
    print(json.dumps(extract(),sort_keys=True,indent=2))
