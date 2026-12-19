# Banco offline per Orion, PCIe INTx e SATA EDMA

[Decisioni della fase 3](../phase3.md) · [Percorsi IRQ e origine del codice](irq.md) · [Confronto con il C di Linux](oracle.md) · [Revisione del 7042](../workarounds-7042.md)

L’esperimento verifica se gli anelli avanzano, come cambia il numero di operazioni e quali ipotesi sono necessarie perché un completamento causi un nuovo ingresso. Il codice gira sul PC. Nessun programma da installare sul NAS, servizio residente o collegamento ad altri rami.

## Riproduzione

Dalla directory di questa nota in una copia del ramo SATA. Il minimo è Python 3.10 e la libreria standard. Il primo comando riproduce le quattro tabelle e i test Python. Il secondo ripete la prova includendo i due confronti nativi con i sorgenti locali r4 Linux 6.12.119. Richiede un host little endian e `cc` con ASan e UBSan. Il runner imposta `detect_leaks=0` per l’incompatibilità di LeakSanitizer con il tracciamento di questo ambiente.

```sh
python3 -B verify.py
python3 -B verify.py --tree "$TREE_R4"
```

[verify.py](verify.py) confronta i risultati byte per byte senza sovrascrivere gli allegati. Con i sorgenti, 27 test superati. Senza sorgenti, i due test nativi vengono saltati esplicitamente. I [test degli estratti](test_oracle.py) verificano anche le impronte del kernel e il confronto con [oracle.json](oracle.json). I dati del NAS non sono necessari.

| Prodotto | Generatore | Unità e contenuto |
| --- | --- | --- |
| [results.tsv](results.tsv) | [campaign.py](campaign.py) | 240 esecuzioni complete. Una riga per configurazione e carico, incluse le peggiorative |
| [comparisons.tsv](comparisons.tsv) | [compare.py](compare.py) con argomento `results.tsv` | 192 confronti B–E meno A a parità di chiave. Vietati profili mancanti o duplicati, errori e lavoro incompleto |
| [progress.json](progress.json) | [progress.py](progress.py) | 480 sequenze di arrivo concorrente, 35 recuperi, due prove prolungate e sette controlli negativi |
| [sensitivity.tsv](sensitivity.tsv) | [sensitivity.py](sensitivity.py) | 960 sequenze. Le stesse 480 più una seconda ipotesi sull’ACK. Conservati anche i 32 casi pendenti con maschere di causa e tag vivi |
| [oracle.json](oracle.json) | [oracle.py](oracle.py) con argomento `"$TREE_R4"` | SHA-256, passi, stato e contatori concordi degli estratti C. Richiede i file sorgente esatti |

## Regole di avanzamento

[edma.py](edma.py) modella un solo HC per istanza, quattro porte dirette sul PCIe o due sul SoC. Il punto iniziale è EDMA caldo in NCQ. Ogni porta ha due anelli da 32 elementi con indici modulo 32, fino a 31 richieste attive e tag locali 0–30. Il produttore pubblica CRQB dopo aver riservato il tag. Il consumatore preleva in ordine. Il completamento può tornare in qualunque ordine via CRPB. Il primo evento di risposta preleva per convenzione anche le altre richieste già pubblicate. `fetch` permette un prelievo parziale nei test.

Per ogni richiesta emessa esiste una sola posizione logica fra CRQB, dispositivo, CRPB, attesa di ERR e stato terminale. Le risposte in errore possono avere già lasciato il ring prima dell’ingresso di ERR. Il bitmap NCQ deve corrispondere ai proprietari. Un tag si libera solo al passaggio terminale. L’identificatore progressivo è un controllo del simulatore per distinguere generazioni dello stesso tag. La risposta hardware non contiene questo identificatore. Per il recupero fisico serve la garanzia che il vecchio motore abbia cessato il DMA.

La maschera software conserva i DONE di porta anche con coalescenza. La maschera hardware in quel caso abilita COAL ed ERR, escludendo i DONE individuali. Il conteggio è comune alle porte dello stesso HC. Parte il timer al primo evento e si asserisce COAL alla prima soglia raggiunta. MAIN è visibile all’handler anche per i DONE mascherati in hardware. La selezione delle porte usa lo snapshot MAIN, la conferma HC scrive il complemento delle cause da servire. Per porta si campiona una volta RSP_IN. I successi precedono la gestione dell’errore. I test C verificano la decisione a snapshot fissato. Le regole di generazione e riasserzione restano ipotesi.

Per SMART e FLUSH il generatore sospende le ammissioni successive della porta, attende il drenaggio, ferma EDMA e usa il percorso amministrativo in polling. Le altre porte possono avanzare. Il completamento positivo del flush chiude l’insieme delle scritture precedenti riuscite. Un flush fallito non lo chiude. Si controlla l’ordine fra barriere lasciando liberi i completamenti NCQ entro lo stesso intervallo. `persisted` indica scritture coperte da un flush logico. Mancano dati fisici su cache disco, FUA, riordino del filesystem e perdita di alimentazione.

In caso di errore di porta il modello consegna i successi già osservati e chiude le richieste incerte con fallimento esplicito, senza ritentare scritture. Un errore PCIe ha priorità e congela l’intero host modellato. Il recupero esplicito richiede assenza di tag attivi e una nuova richiesta deve completarsi. Questa è una politica conservativa di prova. Reset, timeout, log NCQ, EH di libata, PMP e FBS reali richiedono ulteriori verifiche. La matrice dei costi esclude i recuperi.

## Orologio e carichi

- La [fase 2](../performance/study.py) fornisce i cinque profili A–E e sei distribuzioni. Qui i 7.072 istanti in 31,25 s indicano **domanda in ingresso**. Gli I/O sintetici da 128 KiB sono ripartiti a turno fra due porte. Le profondità 1, 4 e 31 limitano le ammissioni per porta. Servizio costante di 40 µs dopo l’ammissione. Si ottengono 180 righe sui due percorsi. La dimensione e il servizio servono a isolare il modello. Nessuna equivalenza con un disco meccanico.
- `1x0` distribuisce gli ingressi uniformemente nel tempo, `2x10` forma coppie, `4x10`, `4x75` e `4x175` formano quartetti con distanza interna in µs. `iid7042` ordina istanti estratti con seme 7042. Lo stesso ingresso è ripetuto a ogni profilo.
- Le altre 60 righe `admin-burst` hanno 1.024 richieste su tutte le porte, gruppi di 16 ogni 40 µs, una scrittura ogni tre comandi dati per porta. Servizio di 40 + (37 × ordinale modulo 97) µs. Prima di ogni 32° comando della porta si alternano SMART e FLUSH da 75 µs. Ritardo di discesa su ciascuno dei due stadi pari a 0 oppure 7 µs.
- Tutti i valori temporali sono sintetici. Il dispatcher usa 2 µs per la CPU e un altro µs per il ponte PCIe. A pari istante si riabilita Orion se previsto, scade il timer, si pubblicano le risposte mature, si consegna l’eventuale IRQ e si ammettono richieste. Una risposta alla scadenza può ancora entrare nello stesso servizio. Gli handler sono istantanei per l’orologio. Le iniezioni all’interno di un handler sono prove separate.
- La guardia di progresso interrompe la campagna dopo oltre 32 ingressi consecutivi senza ritiro o al superamento di un limite finito di eventi. Le prove di confine avanzano fino a 64 scadenze e controllano ulteriori 64 µs di quiete. Questi limiti servono per i test e non stabiliscono timeout da applicare al NAS. L’esaurimento del lavoro richiede sia la quiete sia tutti i risultati attesi. `end_us` è l’ultimo evento osservabile, anche se resta una breve coda elettrica troppo corta per una nuova consegna.

## Dizionario delle misure

| Colonne | Interpretazione |
| --- | --- |
| `model, route, workload, ports, ncq_limit, lag_us, propagation_us, service_base_us, mixed, input_span_us, ios, bytes_io` | Chiave comune per il confronto. Stesso carico e percorso. `profile, count, usecs` identificano la politica |
| `good, failed, per_port, last_us, active_peak, mean_issue_depth` | Terminali e avanzamento per porta in ordine locale, separatore /. Profondità campionata dopo l’emissione, distinta dalla media nel tempo |
| `cpu_entries, irq_actions, handled, max_empty` | Eccezioni Orion, selezioni dell’azione SATA, callback gestite, massima serie di ingressi senza completamenti. Un padre PCIe può non trovare figli |
| `io_per_action, irq_gib` | I/O e azioni SATA, incluse quelle senza lavoro. Denominatore GiB simulati = I/O × 128 KiB / 2³⁰ B |
| `mmio_r, mmio_w, mmio_io, max_mmio_callback, peak_batch` | Operazioni logiche del driver e massimo per singolo servizio. Inclusi readback, stop e restart immediati. Esclusi ponte, core IRQ, polling prolungato e internals BMDMA. Un IRQ caldo con k porte non vuote richiede 3 + 3k accessi oltre ai due per emissione |
| `admin_locks, lock_io, edma_stops, edma_restarts, flush` | Conteggio modellato di un ingresso sotto lock per invio dati, comando amministrativo e azione IRQ. Divisore I/O dati. Nessuna misura di contesa o di attesa |
| `arrival_*, ncq_*, notify_*` | Percentili al rango superiore 50, 95, 99 in µs. Durata dalla domanda, dall’invio e dalla risposta pronta fino al servizio. Solo I/O dati |
| `irqoff_proxy_sum_ns, irqoff_proxy_max_ns` | Esercizio di sensibilità sulle callback gestite, con pesi arbitrari di 1.000 ns per ingresso + 300 per lettura + 200 per scrittura + 500 per risposta. Nessuna retroazione temporale. Per misurare gli intervalli IRQ-off reali serve il [profilo separato](../performance/README.md) |
| `anomaly` | Nessuna anomalia ammessa nella matrice ordinaria. In presenza di una violazione il runner fallisce. Anomalie deliberate e ipotesi alternative hanno tabelle dedicate |

Per una calibrazione futura usare le differenze appaiate e mantenere separate le famiglie di arrivo. Le righe di uno stesso carico e seme non sono repliche indipendenti. Prima di calibrare i pesi servono misure fisiche con costo della sonda noto, dimensioni reali, distribuzioni per porta e convalida su avvii diversi. Non ottimizzare una politica in base al solo numero di IRQ o al proxy temporale.
