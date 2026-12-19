# Coalescenza sul 7042 · campagna A–E

**Mantenere 0/0 sulla r4.** Il 7042 può accorpare le notifiche dei completamenti EDMA. Restano da eseguire il lavoro per ogni comando, il confronto MD e l’elaborazione di rete. Sui dati r4 mancano la distribuzione temporale dei completamenti e il costo fisso evitabile di un interrupt. La priorità sul banco è misurare queste due grandezze. Nessuna prova fisica dei profili B–E è contenuta qui.

## Soglie native e verifica in C

Ogni profilo usa solo i due [parametri esistenti](../driver.md) di `sata_mv` al primo caricamento. Valgono per tutto il modulo. Il 7042 programma le soglie del gruppo di porte 0–3. La seconda Ethernet conserva il pinmux corrente, MSI resta a zero e NCQ rimane attivo.

| Profilo | `irq_coalescing_io_count` | `irq_coalescing_usecs` (µs) | Cicli HC0 | Confronto |
| --- | ---: | ---: | ---: | --- |
| A | 0 | 0 | 0 | Controllo, senza coalescenza |
| B | 2 | 50 | 7.500 | Coppie ravvicinate |
| C | 2 | 100 | 15.000 | Rispetto a B varia solo il timer |
| D | 4 | 100 | 15.000 | Rispetto a C varia solo il conteggio |
| E | 4 | 250 | 37.500 | Rispetto a D varia solo il timer |

[Prova C](verify_c.py) eseguita sui sorgenti Linux 6.12.119 e 6.18.68 tramite [estrazione delle funzioni](../test_thresholds.py). **68 casi superati** (17 per due configurazioni da 2 e 4 porte su due tag). Registri in RAM, verifica delle soglie, della conferma della causa e delle maschere. Con quattro porte attive si passa da `0xff` a `0x155` in hardware, preservando gli errori. Il test copre anche il ritorno ad A.

Una sola soglia nulla spegne entrambe. Il limite del conteggio è 255. Il timer usa 150 cicli/µs e satura a 16.777.215 cicli. L’ultimo intero in µs senza saturazione è 111.848. La moltiplicazione unsigned a 32 bit precede la saturazione, quindi 28.633.116 µs producono 104 cicli per riavvolgimento. I parametri sono interi con segno e valori negativi possono diventare grandi positivi o azzerare il prodotto. I casi anomali restano confinati alla simulazione. Sul banco scegliere solo le cinque righe della tabella. La prova in RAM non verifica il timer fisico.

## Dati fisici precedenti · carico complessivo del NAS

In [observed.tsv](observed.tsv) **md_variant A, D, B indicano le immagini MD** del [banco r4](../../storage-r4.md). Il profilo di coalescenza è una variabile separata. Il replay usa [delta esistenti](../r4-deltas.json) e [integrazioni anonime](r4-extra.json) rigenerate dai grezzi. L’estrazione verifica ciascuna finestra contro i delta già pubblicati e il p95 della [qualifica](../../storage-concurrency-data/r4-kirkwood-windows.tsv).

| Immagine B, finestra | IRQ/s storage / Ethernet / CESA | s CPU/GiB membri | s CPU/GiB MD | I/O medi in corso sui membri | Telemetria p50 / p95 / p99 (ms) |
| --- | --- | ---: | ---: | ---: | --- |
| 1 · senza check, NFS 8 | 125 / 1.470 / 0 | 65,59 | 65,59 | 0,155 | 1.301 / 1.821 / 1.821 |
| 2 · check, NFS 8 | 169 / 1.052 / 0 | 28,19 | 82,67 | 0,824 | 2.080 / 2.520 / 2.520 |
| 3 · check, NFS libero | 223 / 1.407 / 0 | 27,98 | 47,57 | 0,661 | 2.502 / 3.079 / 3.079 |
| 4 · check, NFS libero | 226 / 1.508 / 0 | 27,77 | 46,96 | 0,668 | 2.333 / 3.401 / 3.401 |
| 5 · check, NFS 8 | 158 / 987 / 0 | 30,27 | 84,99 | 0,780 | 1.874 / 2.450 / 2.450 |

- **CPU totale del sistema.** Si sommano i primi otto campi di `/proc/stat` esclusi idle e iowait, a 100 tick/s. Il numeratore include tutti i servizi e l’osservatore. I due divisori contano separatamente settori letti e scritti su entrambi i dischi fisici oppure su MD, divisi per 2²¹. Il traffico interno di verifica aumenta il primo. Il secondo misura lavoro logico a blocchi, distinto dai byte applicativi. I secondi CPU possono superare di un tick il tempo campionato. Con check e NFS 8 il costo per GiB fisico cala mentre quello per GiB MD sale.
- **IRQ.** Storage somma le righe SATA/AHCI/ATA del raccoglitore, senza isolamento storico della singola linea `sata_mv`. Per CESA il delta è zero in tutte le 15 finestre. Per le softirq CESA manca il vettore. Lo zero dei tick hardirq del kernel r4 non misura il tempo nell’handler. Ethernet genera molte più interruzioni, senza dare una stima del rispettivo costo.
- **Occupazione.** Somma dei tempi pesati di I/O dei membri divisa per il tempo fra snapshot, entrambi in ms. È una media temporale approssimata, distinta dall’occupazione NCQ osservata all’invio. Il [replay originario](../README.md) dettaglia i bordi non atomici e la copertura di 15,37–31,45 s.
- **Latenze client.** Nelle fasi da 40 s, il banco cronometra la richiesta di telemetria autenticata con verifica JSON e, separatamente, una lista SSH di 100 elementi con verifica. Le durate originali in ms sono arrotondate a µs interi nel TSV. Il percentile usa il rango superiore ⌈n·p/100⌉. Con 14 richieste e 5 liste per finestra p95 e p99 coincidono col massimo. Nessuna misura di latenza del singolo comando disco si ricava da questi tempi.

## Sensibilità agli arrivi · solo modello

[study.py](study.py) prende dalla finestra B4 solo 7.072 I/O e 31,25 s. Assume per ciascun I/O un evento EDMA aggregabile e, per A, un IRQ per evento. Nella realtà si contarono 7.067 IRQ storage. Un gruppo termina al raggiungimento del conteggio o alla scadenza dal primo evento, con precedenza al timer in caso di parità. Si lascia scadere anche l’ultimo gruppo. Gli arrivi sono imposti e identici fra profili. Nessuna retroazione su coda e disco, costo di servizio, errore o drenaggio opportunistico.

| Arrivi sintetici indipendenti, seme 7042 | IRQ simulati | Riduzione rispetto ad A | Attesa aggiunta p50 / p95 / p99 (µs) | Eventi medi in attesa | µs netti per IRQ evitato per recuperare 1 punto CPU |
| --- | ---: | ---: | --- | ---: | ---: |
| A | 7.072 | 0% | 0 / 0 / 0 | 0 | — |
| B | 6.989 | 1,17% | 50 / 50 / 50 | 0,0111 | 3.765 |
| C | 6.908 | 2,32% | 100 / 100 / 100 | 0,0218 | 1.905 |
| D | 6.906 | 2,35% | 100 / 100 / 100 | 0,0224 | 1.883 |
| E | 6.687 | 5,44% | 250 / 250 / 250 | 0,0550 | 812 |

Il [modello completo](model.tsv) confronta sei distribuzioni. `iid7042` ordina istanti estratti uniformemente nella finestra. `4x75` indica gruppi regolari di quattro eventi, distanti 75 µs all’interno del gruppo. Con eventi equidistanti nessun profilo riduce gli IRQ. Con coppie a 10 µs tutti i profili attivi dimezzano gli IRQ, ma B attende in media 5 µs ed E 245 µs. Con quartetti a 10 µs D ed E evitano il 75% degli IRQ ideali. La cadenza media da sola non seleziona il profilo.

L’occupazione simulata è la somma delle attese divisa per la durata. Conta risposte pronte in attesa di notifica. Il costo necessario per guadagnare un punto del core è 1% della durata diviso gli IRQ evitati. Anche dimezzando gli IRQ servirebbero 88,4 µs netti risparmiati per ciascuno. È una soglia di confronto, non un risparmio osservato.

## Banco fisico proposto e SATA-00

1. Bloccare immagine MD B, dischi e posizione della verifica, Ethernet, NCQ, cache e carichi. Misurare prima la variabilità di avvii A ripetuti. Confrontare lo stesso controllo con diagnostica spenta e accesa per quantificare il costo della sonda. Nessun cambio a caldo.
2. Con [SATA-00](../../../../../kernel/experiments/sata-mv/SATA-00-diagnostics.patch) e `diag=1`, archiviare due letture di `mv_diag` per porta dello stesso host e avvio, allineate a contatori CPU, IRQ per riga, dischi, MD e client. Verificare identità, assenza di reset e copertura temporale prima del delta. [diag.py](diag.py) scarta schema incompleto, diagnostica spenta, porta cambiata e regressioni dei contatori. Non può riconoscere ogni riavvio dagli istogrammi.
3. Usare **una sola porta per host** per `irq_ns` e `host_gap_ns`, replicati. Il primo cronometra la sezione gestita dopo il lock, inclusi drenaggi, senza misurare il solo costo fisso. Il secondo intervalla gli ingressi con risposte. `gap_ns` e `service_ns` riguardano drenaggi per porta. Il primo intervallo può iniziare prima della finestra. Il lettore sottrae i conteggi per classe e restituisce per i percentili la soglia superiore in ns o la classe aperta. Evita la sottrazione dei massimi cumulativi. `batch` misura risposte per drenaggio e `depth` comandi attivi all’ingresso di issue. Nessuno ricostruisce istanti individuali di completamento. Annotare anche `cmd`, `issue_ns` e `stop_ns`. Non sommare tempi annidati.
4. Se le distanze e i costi suggeriscono margine, alternare controlli A e candidati in ordine bilanciato su più avvii. Ripetere senza check, con check a carico fisso e a carico libero. Raccogliere serie client abbastanza lunghe da distinguere p95 e p99 e confrontare per avvio. Valutare IRQ gestiti per GiB fisico e per risposta, CPU totale per GiB fisico e logico a pari lavoro, throughput, pause, avanzamento MD, code ed errori. Richiedere beneficio ripetibile oltre la variabilità dei controlli. Interrompere per errori, reset o perdita di integrità. Scartare regressioni di servizio. Rientrare con immagine originale e verificare 0/0, link, NCQ e MD.
5. **Sysfs per controller non giustificato ora.** Un solo host serve le baie e i profili sono già selezionabili all’avvio. Rivalutare se due host simultanei richiederanno soglie diverse o se carichi reali dimostreranno benefici incompatibili fra loro. Una modifica durante I/O richiederebbe sincronizzazione con IRQ, svuotamento delle risposte e verifica di ripristino dopo reset.

## Riproduzione

Dalla directory di questa nota con Python 3.10+ e `cc` per la sola prova C. I primi tre comandi usano gli allegati pubblici. Gli ultimi tre richiedono rispettivamente i sorgenti Linux, l’archivio privato o due snapshot diagnostici della stessa porta.

```sh
python3 -B study.py | diff -u observed.tsv -
python3 -B study.py --model | diff -u model.tsv -
python3 -B test_study.py -v
python3 -B verify_c.py "$K612/drivers/ata/sata_mv.c" "$K618/drivers/ata/sata_mv.c"
python3 -B study.py --extract "$ARCHIVIO_R4" | diff -u r4-extra.json -
python3 -B diag.py "$PRIMA" "$DOPO"
```

I [cinque test](test_study.py) coprono replay, timer, confronto col modello precedente, istogrammi sintetici ed errori di acquisizione. Il parser attende ancora la verifica su snapshot hardware reali.

## Verifica incrociata della sonda e intervalli con IRQ disabilitati

`python3 -B test_diag_c.py` compila dalla patch le funzioni di conteggio e formattazione con API simulate. Superati i confini delle dieci classi, porta assente, output massimo di 3.247 B e due snapshot elaborati dal parser. Il delta sintetico restituisce tre invii, tre risposte in due lotti e 80.000 ns di servizio IRQ. La simulazione non esercita il lock ARM.

Per misurare gli intervalli generali con IRQ locali disabilitati serve una build diversa. La r4 ha `CONFIG_IRQSOFF_TRACER` disabilitato. Verifica offline con sorgente r4 **senza SATA-00, SATA-01 o modifiche Ethernet**, configurazione LCD Lab e toolchain Bootlin ARM, in una directory vuota. KOBJ indica quella di riferimento, TRACE la nuova. Per riprodurre le dimensioni mantenere le variabili Kbuild della r4.

```sh
set -eu
mkdir -p "$TRACE"
cp "$KOBJ/.config" "$TRACE/.config"
"$SRC/scripts/config" --file "$TRACE/.config" -e IRQSOFF_TRACER
make -C "$SRC" O="$TRACE" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" olddefconfig
"$SRC/scripts/diffconfig" "$KOBJ/.config" "$TRACE/.config"
make -C "$SRC" O="$TRACE" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" zImage modules
python3 -B test_irqoff.py
```

Oltre a IRQSOFF_TRACER, Kconfig abilita TRACE_IRQFLAGS, PREEMPTIRQ_TRACEPOINTS e il buffer eventi. Compilati zImage ARM da 1.808.088 B e 39 moduli. Con il DTB LCD r4 sintetico da 11.692 B e 64 B di intestazione il totale stimato è 1.819.844 B. Restano **15.164 B** nei sette blocchi del kit. Il margine non qualifica l’avvio, il layout RAM, la compatibilità dei moduli già installati o RootFS1. Evitare di mescolare moduli dei due profili. Nessuna immagine di boot distribuita.

Il tracer irqsoff individua il **massimo**. Per la somma acquisire a parte, con tracer nop, solo gli eventi [preemptirq irq_disable e irq_enable](https://github.com/gregkh/linux/blob/v6.12.119/include/trace/events/preemptirq.h) su CPU0, nella forma testuale standard con flag e timestamp. Verificare a monte assenza di overrun, eventi scartati o sovrascritti nelle statistiche per CPU. Separare le prove di calibrazione con tracciamento spento e acceso, stesso carico e stessa durata. In caso di pressione sul buffer accorciare l’acquisizione. Conservare i grezzi privati.

`python3 -B irqoff.py "$TRACE_TXT"` restituisce conteggio, somma, massimo e percentili delle coppie complete. Scarta i due bordi incompleti segnalando la loro presenza. Rifiuta inversioni temporali, eventi non alternati, altre CPU e marcatori di perdita. La stampa a sei decimali quantizza al µs anche quando il risultato è in ns. Il parser non può rilevare ogni coppia mancante o il ritardo indotto dalla sonda. Due test sintetici superati. Il totale riguarda l’intero core. Non sommarlo a irq_ns o stop_ns. L’attribuzione al SATA richiede correlazione temporale e un controllo senza il carico sospetto.
