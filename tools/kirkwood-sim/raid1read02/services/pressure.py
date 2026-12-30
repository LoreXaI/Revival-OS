# SPDX-License-Identifier: GPL-2.0-only
"""Controesempi costruiti, nessuna lettura live e nessuna calibrazione."""
import json

# Intervallo ipotetico di due secondi, 512 MiB nominali, risoluzione 4 KiB.
# Dati sintetici, non soglie per il firmware. Le chiamate confrontano bordi
# dello stesso boot, finestre intere, delta monotoni e servizi già osservati.
def examine(available, dirty=0, writeback=0, reclaim=0, refault=0, direct=0,
            stolen=0, stalls=0, movable=0,
            progress=128, second_pending=False, second_progress=0, maintenance=False):
    if min(available, dirty, writeback, reclaim, refault, direct, stolen, stalls, movable) < 0:
        return "invalido"
    if maintenance:
        return "manutenzione"
    if direct or stolen or stalls or movable:
        return "reclaim_diretto"
    if 10*available < 512 and reclaim and refault:
        return "rischio_cache"
    if second_pending and second_progress == 0:
        return "attesa_secondo"
    if dirty or writeback:
        return "scrittura_presente"
    if progress and (not second_pending or second_progress):
        return "avanzamento"
    return "indeterminato"


def replay():
    cases = [
        ("saturo", dict(available=38, reclaim=1024), "avanzamento"),
        ("idle_secondo", dict(available=38, reclaim=1024, second_pending=False), "avanzamento"),
        ("contesa", dict(available=38, reclaim=1024, second_pending=True), "attesa_secondo"),
        ("dipendenza_remota", dict(available=38, reclaim=1024, second_pending=True), "attesa_secondo"),
        ("equilibrato", dict(available=38, reclaim=1024, second_pending=True, second_progress=4), "avanzamento"),
        ("solo_refault", dict(available=38, refault=320), "avanzamento"),
        ("traccia_0", dict(available=38, reclaim=1024, refault=320), "rischio_cache"),
        ("traccia_1", dict(available=23, reclaim=2048, refault=512, direct=128, stolen=96, stalls=1), "reclaim_diretto"),
        ("refault_altro_servizio", dict(available=38, reclaim=1024, refault=320), "rischio_cache"),
        ("scrittore", dict(available=65, dirty=4096, writeback=512, reclaim=512), "scrittura_presente"),
        ("stall_senza_preavviso", dict(available=115, movable=1), "reclaim_diretto"),
        ("check", dict(available=38, maintenance=True), "manutenzione"),
        ("senza_domanda", dict(available=85, progress=0), "indeterminato"),
        ("reset", dict(available=38, direct=-2), "invalido"),
    ]
    rows = []
    for name, args, expected in cases:
        got = examine(**args)
        if got != expected:
            raise ValueError(name)
        ratio = (args.get("stolen", 0)/args["direct"]) if args.get("direct", 0)>0 else None
        rows.append(dict(case=name, inputs=args, signal=got, direct_reclaim_ratio=ratio))
    return dict(synthetic=True, measured=False, cpu_pct=96, member_busy_pct=95,
                hypothetical_window_s=2, rows=rows)


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
