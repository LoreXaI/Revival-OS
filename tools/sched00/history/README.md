# SCHED-00 · Quanto aggiunge R al riuso LDMIA nel guest?

**Conservare il comportamento attuale come riferimento.** R aiuta due lettori, ma con scrittura buffered peggiora la coda dello scrittore anche fuori dal gruppo di barriera. Il beneficio a pari ritmo non si ripete. Questo replay riguarda il guest ARM926, Linux 6.12.119 UP, PREEMPT_NONE, 100 Hz, 256 MiB e due membri SCSI sintetici. Nessuna predizione temporale sul 7042.

## Riproduzione

Dalla directory di questi due file in un clone con gli oggetti archiviati, Git e Python ≥3.10, eseguire `python3 -B guest.py | cmp - guest.json`. Il programma legge con `git show` dodici fonti pubbliche ai quattro commit in `commits`, verifica le impronte delle serie e registra quelle usate in `sha256`. Non avvia guest. Gli estratti bastano per questo replay. I grezzi privati servono a ripetere l'estrazione dai seriali. Le sonde diagnostiche di pressione, i controlli C4 e i pannelli leggeri LDMIA restano separati. Ordini start e return su avvii distinti, più fasi dello stesso avvio correlate.

## Quale coppia serve?

In R-ML-02 C è il prototipo LDMIA con scorta aggiuntiva di 32 oggetti, D aggiunge la singola cessione condizionata R. Entrambi conservano i contatori comuni. D/B isolava invece il riuso *con* R. L'array verifica 63,9375 MiB logici, 1.023 blocchi da 64 KiB. La soglia 0009 di quattro blocchi regola la rivalutazione. I 32 posti interni sono distinti. I binari di laboratorio precedono la candidata.

`LDMIA.pairs` riporta 26 coppie. Per ogni fase il riduttore rilegge gli intervalli LAT, ricava il p50 e verifica p95, massimo e p99 ove pubblicato con rango arrotondato in alto. Ogni intervallo include pread diretto da 128 KiB e verifica. Le pause intenzionali dello scenario intermittente entrano nella banda, fuori dal singolo intervallo. Con 64 letture p99 assente, con 1.024 disponibile. `rate` è il ritmo complessivo del check, `overlap_rate` quello esposto tra prima richiesta e ultima consegna, sottratti i settori ordinari e diviso per le due copie. I bordi sequenziali risentono del lavoro in volo. `app_rate` misura il lettore. Bande in MiB/s, tempi in ms, tick globali di 10 ms inclusivi del servizio, CPU per MiB logico di check. `drains` conta i drenaggi, `at4` gli intervalli fra drenaggi di quattro blocchi, `calls` i tentativi di cessione, `over5ms` le letture oltre 5 ms.

| Scenario D/C | Riscontro |
|---|---|
| Libero, 8 MiB | P95 −33,39% e −52,84% poi +35,85% e −49,77%. Nel caso +35,85% il massimo va da 6,840 a 15,394 ms. |
| Nativo 16, 128 MiB | Su C 18,05–18,28 MiB/s complessivi, 21,84–23,47 durante la lettura. R riduce il secondo ritmo dell'8,74–23,02%. Nessuna delle quattro coppie è abbinabile. |
| Stessa dose, attesa iniziale 125 ms | Su C 12,26 e 12,39 MiB/s durante la lettura. Con R i drenaggi salgono da 35 a 57 e da 30 a 56. Il p50 varia di ≤0,002 ms ma il p95 passa da 1,581 a 2,284 e da 1,549 a 1,767 ms. |
| Frazionario 2/5, 128 MiB | Tutte e quattro le coppie su file sono abbinabili e in obiettivo. P95 −6,97% e −6,90%, poi +10,09% e +4,92%. In RAM −4,73% e +0,72%. La persistenza dei metadati sul disco virtuale può amplificare i massimi. |

`counts` applica una lettura retrospettiva. A 16 MiB/s nominali entrambe le variazioni di ritmo devono restare entro ±3% (`matched`). Fra queste coppie si richiede anche il ritmo *complessivo* di entrambi entro ±3% da 16 (`on_target`). Il credito 2/3 rispetta il primo criterio 4/4 ma manca il secondo 4/4, intorno a 12,5 MiB/s. `pass_R` conta il sottoinsieme con p95 migliorato almeno del 5%, velocità di check ≥95%, tempi applicativo e totale entro +5% e massimo entro +10%. Sono condizioni necessarie per singola coppia. Non sostituiscono il giudizio originale sulla dispersione e sui due ordini. In libero il confronto di velocità è lasciato nullo.

## Chi ne beneficia?

`mixed.pairs` contiene 16 coppie libere con due lavori. Ultime due colonne in ms per attore, durata, p95 e massimo. Primo attore lettore. Il codice del secondo è 1 per calcolo, 2 secondo lettore, 3/5 scrittore diretto/buffered con fsync ogni otto, 6/7 con fsync finale. Seguono le posizioni in MiB. Gruppo MD 782 alle posizioni 140/152, lavoro esterno nel gruppo 0 alle posizioni 40/52. La durata totale include il drenaggio.

- Con due lettori il p95 del primo migliora del 23,98% e 33,43%. Con scrittore buffered esterno e fsync ogni otto, il p95 del secondo sale da 17,762 a 20,672 e da 18,880 a 20,002 ms, senza attese di barriera registrate. Il totale sale da 546,30 a 577,36 e da 541,37 a 563,77 ms.
- In loopback i controlli A e D con C4 e LDMIA trasferiscono 8 MiB integri ciascuno. Nessun drenaggio nelle otto fasi SMB tmpfs e NFS in cache. Un drenaggio in ciascuna delle quattro fasi SMB da ext4 rimontato. Conservato l'avviso al secondo arresto NFS dopo azzeramento dei thread. Mancano misure di servizio su C e rete fisica.
- Il controllo C4 libero senza campionamento per intervallo, RAID1-OPT-01 v4, a profondità 2 porta il p95 a 10,226 e 6,404 ms contro 5,315 e 4,291 a 4. Il primo intervallo comprende l'avvio. Nella verifica R-ML-01 a 512 MiB la regola appresa supera i criteri rispetto a R in 2 coppie su 18. Nessuna delle due prove è condotta su LDMIA-U.
- SIM-08 v2 misura altri pronti alla decisione MD nel 98,4% e 98,7% dei controlli fuori GET e nel 100% durante GET. Due ulteriori avvii classificano il solo worker RAID1 in 110/131 scansioni fuori GET. Con almeno tre pronti restano 338/1.866 e 140/1.953 casi fuori GET. Il contatore non identifica il servizio né separa lavoro già ammesso e domanda futura. Le scansioni ogni 61 passaggi non sono atomiche. Le sonde ON perturbano la banda di oltre il 5% nei due ordini.
