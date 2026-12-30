# DIAG-V3-RX · replica isolata

La [seconda composizione RX2-BBL](rx2/README.md) è indipendente.
La procedura seguente rimane quella di RX1, con i controlli originari.

La [decisione e le prove](../../wiki/docs/testing/diag-v3-rx.md) riguardano il solo ramo
experimental/diag-v3-rx. Usare [criteri congelati](PLAN.md) e [perimetro del kit](pack/REVIEW.md).
Prima di qualsiasi prova consultare il metodo della versione e il registro locale di compilazione.
Privati H3, toolchain, fixture, immagini e console. Nessuno script installa sul NAS.

## Replica locale con gli ingressi attestati

Da questa directory in Bash a priorità nice 19 con R radice del progetto,
K worktree del simulatore ed esportazioni R, K, L (out/lab-results),
J (tmpfs eseguibile appena creato), P (nuovo deposito privato).
Il simulatore ed5657d conserva le patch di 4375b82. Usare configurazione
e archivi di quella macchina. Nessuna scrittura negli ingressi.

```bash
set -eu
umask 077
for b in target replica; do
    bash stage.sh "$L/hr-softirq-01/a/base" "$K" "$J/$b"
    python3 -B apply.py "$J/$b/src"
    bash build.sh "$J/$b" target
done
bash inspect.sh "$P/inspect"
(. ./env.sh; bash guest-stage.sh "$K" "$J/guest")
python3 -B apply.py "$J/guest/src"
bash build.sh "$J/guest" guest
for pair in g1:pair short:short mixed:mixed errors:errors live:extra drain:drain; do
    bash guest/run.sh "$P/${pair%:*}" "${pair#*:}"
done
bash guest/count.sh "$J/count"
RX_KERNEL="$J/count" bash guest/run.sh "$P/count" pair
RX_KERNEL="$J/count" bash guest/run.sh "$P/count-short" short
python3 -B guest/reduce.py "$P"
python3 -B "$K/tools/kirkwood-sim/asym01/rxcopy/guest/test_split.py" "$K/tools/kirkwood-sim/asym01/rxcopy/guest/RX-ALIGN.patch" --sanitize
python3 -B exposure.py
```

Per le copie della p1, le due repliche e il ritorno seguire [pack](pack/REVIEW.md).
Il filtro host ricava il codice dalla patch storica. Il gate effettivo si verifica
nei guest. I tempi, la collocazione della morte del controllore e le impronte delle
console cambiano a ogni avvio. Il riduttore richiede una morte interna al trasferimento.
Il riferimento è l'ordine del piano. Le controprove separate misurano il cambio
di prefisso, i buchi, il recupero e il disarmo. Nessun uso del timestamp guest
come previsione. Il percorso modificato richiede le esatte opzioni H3, non si
distribuisce come patch Linux generale.

## Prove distinte

[Proprietà tmpfs ed ext4](ownership/ext4.md) e [DMA](ownership/dma.md).
I prototipi sotto ext4 e dma non sono inclusi nella composizione. Eseguire i
riduttori indipendenti dai rispettivi percorsi. Conservare il rigetto delle
vecchie modalità 24 e 25 nel controllore. Il protocollo di B usa il riduttore
[exposure.py](exposure.py) solo su finestre complete e validate dal custode.

## Perdita della risposta e reintegro parziale

Solo guest, dopo la replica precedente. Scegliere una directory temporanea
privata nuova F con quota e memoria sufficienti, anche separata da J.
Le due compilazioni verificano che la zImage resti identica. Solo i moduli
della fixture ricevono i punti di interruzione, mai le copie per il NAS.

```bash
bash guest/refill.sh "$F/refill"
RX_KERNEL="$F/refill" bash guest/run.sh "$P/refill2" refill
bash guest/retry.sh "$F/retry"
RX_KERNEL="$F/retry" bash guest/run.sh "$P/retry" retry
python3 -B guest/faults.py "$P"
```

Il primo guest limita una chiamata bulk dopo 64 cessioni, restituisce
un avanzamento nullo al giro successivo e lascia al kernel il percorso
di attesa e ripresa. Il secondo chiude il flusso dopo salvataggio del
record incompleto, poi forza il percorso EPIPE su una risposta con slot
ceduto. Distinguere il reinvio osservato da un effettivo hit nella cache
delle risposte. Il client è quello NFS del kernel su loopback. Non usare
i tempi di queste esposizioni come misure di rendimento.
