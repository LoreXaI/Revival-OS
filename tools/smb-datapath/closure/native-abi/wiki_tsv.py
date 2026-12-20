#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regenerate the offline H extract from both verified SIM-06 blocks."""
import argparse
from collections import Counter
import csv
import json
from io import StringIO
import sys
import export_h as h
import report


def render(root):
    output = StringIO()
    writer = csv.writer(output,delimiter="\t",lineterminator="\n")
    writer.writerow(["session_id","run_id","arm","status","unstarted_in_session","integrity","negotiated_read_B","batch_KiB",
                     "nfs_offer_MiB_s","useful_ns","smb_B","nfs_B","smb_MiB_s","nfs_MiB_s","total_MiB_s",
                     "smb_first_progress_ns","smb_max_pause_ns","dashboard_p95_ns","dashboard_count",
                     "dashboard_errors","counter_span_ns","counter_busy_ns","idle_ns","manifest_sha256"])
    for name in h.SCREENS:
        folder=root/name
        digest=h.sha((folder/"manifest.json").read_bytes())
        rows=h.load(folder)
        screen=report.screen(rows)
        for row,obs in zip(rows,screen["observations"],strict=True):
            p=row["closure"]["plan"]
            h.require(row["provider"] is None and not p["observed"] and p["offer"]==8, "timed profile")
            rates=[format(obs["metrics"][k+"_mib_s"],".6f") for k in ("smb","nfs","total")] if "metrics" in obs else [""]*3
            duration=None
            if row["counter_start_ns"] is not None and row["counter_end_ns"] is not None:
                duration=row["counter_end_ns"]-row["counter_start_ns"]
            writer.writerow([name,row["run_id"],p["arm"],row["status"],screen["unstarted"],row["integrity"],row["negotiated_read_bytes"],
                             p["kib"] or None,p["offer"],row["useful_ns"],row["smb_bytes"],row.get("nfs_bytes"),*rates,
                             row.get("smb_first_progress_ns"),row["smb_max_pause_ns"],row["dashboard_p95_ns"],
                             row["dashboard_count"],row["dashboard_errors"],duration,row.get("counter_busy_ns"),row["idle_ns"],
                             digest])
    return output.getvalue().encode("ascii")


def provenance(root, data):
    sessions = []
    results = {}
    for name in h.SCREENS:
        folder=root/name
        m=h.read(folder/"manifest.json")
        rows=h.load(folder)
        results[name] = [dict(arm=v["closure"]["plan"]["arm"],smb_MiB=v["smb_bytes"]/2**20)
                         for v in rows if v["status"]=="success" and v["integrity"] is True]
        sessions.append(dict(
            session_id=name, manifest_sha256=h.sha((folder/"manifest.json").read_bytes()),
            plan_sha256=m["source_sha256"]["run.json"], canonical_files=m["file_hashes"],
            records=len(rows),unstarted=m["planned_windows"]-len(rows),
            outcomes=dict(Counter(r["status"] for r in rows)), probes=m["probes"],
            runner_sha256=m["source_sha256"]["artifact-closure_h.py"]))
    target="wiki/docs/testing/evidence/smb-cesa/r4"
    source="tools/smb-datapath/closure"
    return dict(
        schema="revival-wiki-extract-v1", campaign_id="smb-8m", artifact="smb-h-r4.tsv",
        sha256=h.sha(data), status="Sperimentale, listener isolato su r4", source_kind="physical",
        branch="experimental/smb-datapath", source_base=h.plan.BASE, kernel_notes_sha256=h.x.KERNEL,
        bridge_commit="6e00e04ab4e466d5a040bbd79a45fc11e305726d",
        bridge_sha256=h.BUILD["tx-native.arm.so"], generator_sha256=h.sha(h.HERE.joinpath("wiki_tsv.py").read_bytes()),
        conditions=["TS-419P+, RAID1 inattivo, C2+C0, RX/TX 250/0 µs",
                    "SMB 3.1.1 firmato, AES-128-CCM, GET, massimo READ 8 MiB, NFS offerto a 8 MiB/s",
                    "O stock, H32 e H120 prototipo con tetti interni da 32 e 120 KiB"],
        sessions=sessions,
        verified_results=results,
        attribution="Percorso Marvell osservato nei due GET diagnostici separati con sonde accese.",
        diagnostics={f"H{k}":h.sha((root/(h.PROOF+str(k))/"manifest.json").read_bytes()) for k in h.SIZES},
        restored_client=dict(sha256=h.CLIENT,overlay_packages=6,objects_per_check=82,
                             observed="Login e GET del solo blocco di conferma successivo al ripristino."),
        units=dict(B="byte",KiB="1024 B",MiB_s="1048576 B/s",ns="nanosecondi",count="campioni"),
        transformation="Una riga per posizione tentata. Prefissi integri entro 60 s divisi per durata e MiB. "
                       "Senza arrotondamento dei byte. Celle vuote per metriche assenti o non applicabili.",
        limits=["Solo carico NFS limitato. Nessuna stima per il servizio distribuito.",
                "Provider per risposta ignoto nelle finestre temporali. Sonde TX spente.",
                "Campioni del file ogni 100 ms circa. Contatori adiacenti da tick di 10 ms.",
                "Interruzione al primo login stock della serie inversa prima dei GET. "
                "Tre posizioni successive non avviate. Il nuovo tentativo resta separato."],
        canonical_path=source+"/sim06/<session_id>/manifest.json",
        archive="I manifest SIM-06 elencano gli hash delle sorgenti. La ricostruzione delle finestre prima "
                "della proiezione anonima richiede l'archivio privato e le ricevute originali.",
        verify=[f"python3 -B {source}/native-abi/wiki_tsv.py | cmp - {target}/smb-h-r4.tsv",
                f"python3 -B {source}/native-abi/wiki_tsv.py --manifest | cmp - {target}/manifest.json"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",action="store_true")
    args=parser.parse_args()
    root=h.HERE.parent/"sim06"
    data=render(root)
    if args.manifest:
        print(json.dumps(provenance(root,data),sort_keys=True,ensure_ascii=False,indent=2))
    else:
        sys.stdout.buffer.write(data)
