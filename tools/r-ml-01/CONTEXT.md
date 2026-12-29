# R-ML-01 · Quale informazione precede davvero la cessione?

Nel laboratorio RAID1-OPT-01 i **130.944 settori** del volume entrano interamente nella regione zero. Il campione storico non separa il costo della replica dal vincolo spaziale delle barriere. Anche due file disgiunti usano lo stesso indice. Una cessione associata a una consegna rapida resta un'osservazione della politica eseguita. Manca l'esito della scelta contraria a parità di stato.

## Riferimenti e replay

Metodo Revival 1.1. Ramo di ricerca separato, base [RAID1-OPT-01 v10](../../wiki/docs/testing/raid1-opt-01-drenaggi.md). C coordina le simulazioni. Solo B opera sul banco. L'inventario usa oggetti Git immutabili, senza checkout delle altre revisioni. Serve un clone con le revisioni sotto indicate localmente disponibili. Dalla radice del ramo eseguire

```sh
python3 -B tools/r-ml-01/context.py | sha256sum
```

SHA-256 del JSON `dabc9d2e48a6af1802e60d7a8be18e4109f9bcb49a0b7bf3a9164548c0aa66e6`. [Lo script](context.py) riporta i commit completi, 84 impronte di documenti, sorgenti e indici, la geometria, il ricalcolo su `v6/samples.json` e 24 confronti con C4 più due con R da `v10/writers.json`. Verifica il manifesto contro la lista SHA-256 di ogni lotto e le impronte dei due estratti utilizzati. La verifica integrale degli allegati e delle console private resta distinta. Il JSON riporta anche le impronte di riferimento della configurazione H3 e dell'albero REF privato 6.12.119 di RAID1-OPT-01. Per confrontarle sui file usare gli argomenti facoltativi `--config96 FILE --linux ALBERO` prima della pipe. Una difformità arresta il programma. Senza argomenti i riferimenti locali sono soltanto dichiarati.

| Riferimento | Impiego | Limite |
|---|---|---|
| main `9b23c442`, candidata 1.91 `c2d0cab` | Metodo, registro opportunità, serie 6.12, patch 0008 di contabilità e 0009 di contesa | Su H3 MD comune e RAID1 modulari. Nel guest REF MD comune integrato e RAID1 modulare. Entrambi ARM32 a 100 Hz, PREEMPT_NONE |
| kirkwood-sim `295f13f` · ETH-06, SIM-07 v1/v2 (B), SIM-07C | Controlli su ritmo delle consegne, raffiche, ACK e recuperi TCP | Una pausa di rete non etichetta la scelta MD |
| Stessa revisione · MEM-04/B/C e RAM1 | Separazione delle fasi del p95, residenza, geometria. Nel confronto isolato sul Feroceon, 16 pagine per lato, circa 11,56 contro 2,14 ms CPU/MiB per REF e C4 | Numeri locali al confronto. Esclusi dal costo del guest e dalle etichette |
| Stessa revisione · PHY-01 resume-v1 | Due membri SATA, mq-deadline, anticipo 128 KiB, limite 1.280 KiB, 128 segmenti da 65.536 B al massimo. Controllo REF isolato 35,976 MiB/s, 27,79 ms CPU/MiB | QEMU usa storage emulato. Il campione a riposo del worker RAID1 non attesta la classe del produttore in check |
| Stessa revisione · SIM-08 v1/v2 | Immagini, credito frazionario, barriere, alternativa adattiva DRBD. Confrontare a dose MD fissa | Una variazione di velocità da sola può spostare la sovrapposizione fra i lavori |
| sched-01 `2c5585b` | DEP-05/06 e 08 su barriera, ammissione e journal. DOM-04/05/06 su pressione, fasi e lotti. DOM-09/10/11 su priorità, decisioni locali e pacing | Ipotesi. La differenza fra classi I/O non è stata isolata dal cambio di carico |
| raid1-opt-01 `0efa96c` · v1–v10 | Identità dei moduli, avvii, sonde, R, confronto con soglie e credito, prove con terzo processo e scrittore | I dati v8 riutilizzati nella serie mix v10 contano una volta sola. v9 è descrittiva. Nessun evento storico è un controfattuale individuale |
| raid1-opt-01 `9a7a4b6` · v11 successiva alla base | Riscontro dell'avvio C4 e riduzione della finestra storica REF isolata | Esclusa da apprendimento e selezione. Il riepilogo REF corrisponde allo stesso precedente fisico, senza replica indipendente |

## Cosa determina l'indice sul Kirkwood e sul guest?

Nel sorgente 6.12.119 `drivers/md/raid1.h` righe 9–26 e 212–216, una regione copre 2¹⁷ settori MD da 512 B, cioè 64 MiB. Una pagina da 4 KiB contiene 1.024 contatori `atomic_t` da 4 B. Con `BITS_PER_LONG == 32`, `include/linux/hash.h` seleziona `hash_32`. Nessun `CONFIG_HAVE_ARCH_HASH` nelle due configurazioni né sostituzione in `arch/arm/include/asm/hash.h`. Si prendono i dieci bit alti **dopo** il troncamento del prodotto a 32 bit. L'oracolo indipendente è `bucket(sector)` in context.py.

| Regione MD | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Indice | 0 | 391 | 782 | 149 | 540 | 931 | 298 | 689 |

La prima collisione enumerando le regioni crescenti è **6 e 616** all'indice 298. La seconda inizia al settore 80.740.352, cioè 38,5 GiB. La prima altra regione con indice 0 è la 987. Un array di 512 MiB permette il confronto vicino/lontano, ma una collisione fra regioni diverse resta un caso analitico se la prova si ferma qui. Un disco sparso dovrebbe includere entrambi gli indirizzi MD e mantenere uguale la dose di check. Nessuna deduzione di attesa dall'indice da solo.

Nel percorso ordinario `raid1.c` righe 560–577 e 1694–1720, `raid1_make_request` calcola il limite fino alla fine della regione prima di passarlo al gestore di lettura o scrittura. Il punto di partenza è il settore logico MD. Per ext4 direttamente sul volume, prendere l'indirizzo fisico in byte dell'extent FIEMAP, aggiungere la distanza dell'offset dal suo inizio logico e dividere per 512. Esaminare inizio e fine inclusiva per ciascun tratto mappato. Scartare mapping ambigui e distinguere metadati, journal, anticipo e flush dai dati applicativi. I contatori aggregati e il primo e ultimo indice non ricostruiscono una cronologia BIO completa.

* In `wait_read_barrier` (1100–1141) la lettura incrementa `nr_pending` e passa salvo congelamento. Può tuttavia ritardare `raise_barrier` sul medesimo indice.
* In `_wait_barrier` (1031–1098) una scrittura trova la porta chiusa anche con barriera attiva. Nel percorso lento toglie il proprio pendente prima di attendere, registra l'attesa, ripristina il pendente se ammessa. NOWAIT può fallire senza attendere.
* In `raise_barrier` (970–1018) MD aspetta che non vi siano già richiedenti in attesa, innalza la barriera, verifica anche il congelamento, `nr_pending` e la profondità interna RAID1. Il percorso gestisce l'interruzione. Una scrittura può quindi ritardare il check ed essere a sua volta ritardata. Misurare entrambi i versi. Un tempo fino al ritorno include anche risveglio, scheduling e riacquisizione del lock.

## Cosa si può decidere dopo il drenaggio?

La 0009 opera in `md.c`. Sul check ARM con disco MD, sotto 4 × 128 settori pendenti (256 KiB logici) la verifica ordinaria esce senza spostare i riferimenti. Questo valore è una soglia di rivalutazione. La profondità interna `RESYNC_DEPTH` di RAID1 vale 32. Le code dei dispositivi sono ulteriormente distinte. `md_done_sync` sottrae i settori e segnala la coda a ogni completamento. Il predicato a zero governa la fine del drenaggio.

| Informazione a decisione | Disponibilità e costo | Rischio |
|---|---|---|
| Progresso in settori del volume dopo la baseline | Contatore del blocco già letto dalla 0009. R lo rilegge senza aggiornare la baseline, bit 1 in [poll.c](../raid1-opt-01/guest/pacing/resume/poll.c) | Qualunque produttore, anche metadati. Il confronto storico `>` su unsigned long ARM32 perde un incremento a cavallo del riporto |
| I/O in corso sul volume | Due direzioni per CPU possibile, bit 2 aggregato. Il guest UP permette di osservarle separatamente | Un BIO completato può aver lasciato un task ancora in attesa del core |
| Attività restante sul disco dei membri partizionati | Bit 4, letture di contatori e passaggio sui membri sotto RCU | Costo per membro. Con dischi interi il ramo salta il confronto. Zero non esclude un consumatore attivo |
| Differenza READ dalla precedente decisione | [Filtro 19](../raid1-opt-01/guest/pacing/resume/idle/validate/write/filter.py), un riferimento aggiuntivo, lettura statistica e stato locale UP | Un volume sintetico. Nessuna garanzia di fotografia atomica di più contatori |
| Indice, attesa, FIEMAP, prossima consegna, switch effettivo | Diagnostica e risultati a posteriori | Esclusi dal predicato. Portare informazioni private a RAID1 nel produttore comune aumenterebbe l'accoppiamento |

In v6 RAMP con C4 nativo e sonde, ogni ordine contiene 27 decisioni con maschera 0 e 31 con maschera 1 durante la lettura. Su questa sola traiettoria `bits == 0` replica le 54 scelte di cessione su 116 di R. I casi con bit 2 o 4 sono proprio quelli in cui le regole divergerebbero. Una prova con domande sovrapposte può smentire la semplificazione. Un incremento di settore avvenuto durante il drenaggio non prova l'avanzamento applicativo.

Il vincolo di correttezza segue `kernel/sched/syscalls.c` 1441–1468. Eliminando la chiamata a `yield()` deve restare possibile terminare o interrompere il check. In `kernel/sched/fair.c` 9103–9140 un'entità eleggibile può rinunciare al tempo virtuale restante. Il task corrente può essere scelto di nuovo. Il precedente Netlink in `net/netlink/af_netlink.c` 1549–1553 è una singola cessione dopo consegna, condizionata alla congestione e alla possibilità di bloccare. Nessuna garanzia di destinatario o di vantaggio MD ne deriva.

## Cosa distingue la maschera zero?

Il replay RAMP nativo C4 D4 con sonde incrocia le date di azzeramento del pendente MD con gli intervalli dal completamento software ordinario incluso al ritorno di read escluso. Su C4 libero, **98 zeri su 103** cadono in tali intervalli, riferiti a 68 letture distinte di cui 67 con successore. Più drenaggi possono ricadere nella stessa lettura. Il raggruppamento seguente misura anche se un nuovo BIO ordinario termina fra ingresso nel drenaggio escluso e ripresa del produttore inclusa. Una consegna richiede che il lettore completi la verifica dei dati fra lo zero e la chiamata MD successiva.

| Variante | Nuovo completamento durante il drenaggio | Consegna su tutte le occasioni | Consegna sugli zeri fra endio e ritorno |
|---|---|---:|---:|
| C4 | Assente | 1/38 | 1/33 |
| C4 | Presente | 11/65 | 11/65 |
| C4 + R | Assente, maschera 0 | 46/54 | 44/49 |
| C4 + R | Presente, maschera 1 | 21/62 | 21/62 |

La distinzione tra un completamento precedente e uno intervenuto durante il drenaggio è informativa. In C4 libero, senza un nuovo completamento, il produttore riparte prima della consegna in 37 casi su 38. In R la classificazione dai timestamp coincide con la maschera in 116/116 occasioni. La maschera 0 porta ad almeno un cambio del produttore durante l'azione in 49/54 occasioni. Anche dopo aver osservato un completamento nuovo, in 41/62 occasioni la consegna avviene dopo il riavvio di MD. Il segnale misurato al blocco non garantisce il completamento applicativo.

La maschera completa è osservata solo sotto R. Il criterio retrospettivo sui completamenti non ricostruisce eventuali bit 2 e 4 assenti dalla strumentazione C4. Il confronto dipende dalla politica che ha determinato gli stati raggiunti e non isola l'effetto individuale della cessione. Le unità di replica rimangono i due avvii, non i singoli drenaggi.

## Che cosa cambia se aspettiamo entrambe le attività?

Riduzione indipendente v10 dai tempi dei due job da 8 MiB e della finestra. Per ogni ordine, a parità di carico, si calcola 100 × (tempo C4 / tempo R − 1). Il tempo di servizio è il maggiore dei due tempi finali dall'origine comune. Il secondo indicatore usa l'intera finestra fino al riscontro del check completato. Entrambi hanno per numeratore 16 MiB applicativi. Le percentuali sotto sono nell'ordine andata / ritorno.

| Serie e secondo lavoro | Rendimento applicativo | Rendimento fino a fine check |
|---|---:|---:|
| mix, lettura | +15,69 / +3,16% | +1,41 / −5,84% |
| mix, scrittura diretta con fsync ogni otto | −4,12 / −3,32% | −5,54 / −0,15% |
| writers, lettura | −3,52 / +8,61% | −5,18 / +1,96% |
| writers, diretta con fsync ogni otto | −24,47 / +1,93% | −12,01 / −1,95% |
| writers, buffered con fsync ogni otto | +10,23 / −0,68% | +9,75 / −4,36% |
| writers, diretta con fsync finale | −3,69 / +9,41% | +0,23 / +3,09% |
| writers, buffered con fsync finale | +15,90 / +2,99% | −1,34 / −3,42% |

Il cambio di segno con buffered e fsync finale sopravvive ai due ordini. La finestra include riscontri e polling. Non misura lo svuotamento di ogni futura transazione ext4. Nella serie writers tutti pagano la lettura dei contatori aggiuntivi, cache e journal mantengono storia fra celle. La serie mix usa un'altra immagine. Le divergenze impediscono di attribuire il costo residuo al solo writeback o di convertire un drenaggio storico in un'etichetta. Vanno conservati separatamente servizio, verifica del volume e lavoro residuo.

### Conta quante volte si cede o quando si cede?

Per lo scrittore diretto con fsync ogni otto, il filtro READ 19 contro R al ritorno migliora il rendimento applicativo dell'**8,50%** (241,048 → 222,169 ms) e quello a check concluso del 3,80% (513,382 → 494,601 ms). Entrambe concedono tre volte. Cambia il denominatore, da 19 a 23 drenaggi eleggibili. Nell'ordine di ritorno il filtro occupa la quarta cella, R la nona e C4 la quattordicesima. All'andata le posizioni sono dodicesima, settima e seconda. Qui il guadagno del filtro contro R è del 14,31% sul servizio e del 5,96% a check concluso, con 4 cessioni su 28 contro 13 su 30.

Il conteggio da solo non spiega il rendimento. Il posizionamento temporale delle tre cessioni resta un'ipotesi. La serie writers v10 conserva i conteggi finali, la cronologia delle consegne e la posizione delle celle, senza istanti individuali delle cessioni né FIEMAP. Il verso di esecuzione non ricostruisce lo stato di cache e journal. I dati non consentono di attribuire l'8,50% alla collocazione delle cessioni, alla distanza fra extent o al livello di occupazione della barriera.
