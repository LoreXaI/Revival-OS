# R-ML-02 · Il timer di blk-mq può spiegare la pausa di 16 ms?

**La durata è compatibile, la posizione nella traccia contraddice il rinvio diretto della lettura.** Nel guest ARM926 Linux 6.12.119, su quattro letture lunghe del pannello `dispatch`, passano 14,835–14,902 ms fra inizio e fine comando SCSI (E82–83). La CPU risulta sul task idle per 14,559–14,775 ms di quell'intervallo. E82 precede la chiamata al driver, E83 indica il completamento osservato dal livello SCSI. La [sonda](../dispatch.py) verifica per ciascuna lettura la sequenza E81–84 sul membro e settore attesi. Un rinvio di quella richiesta prima di E81 non occupa E82–83. Rimane possibile un effetto di altre richieste, del controller emulato, dell'host o della consegna delle interruzioni. Il task corrente durante un IRQ può risultare idle.

## Quali percorsi chiedono 3 ms?

Riferimenti al sorgente 6.12.119, con numeri di riga locali prima di aggiungere sonde blocco.

| Percorso | Condizione e conseguenza |
|---|---|
| [blk-mq.c](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/block/blk-mq.c) 2003, 2209 | Lista rimasta in attesa con riavvio richiesto e `BLK_STS_RESOURCE` o `PREP_DISPATCH_NO_BUDGET`. Se non prevale il rilancio immediato, `BLK_MQ_RESOURCE_DELAY` rinvia un singolo contesto hardware. `BLK_STS_DEV_RESOURCE` da solo non imposta il flag. |
| [blk-mq-sched.c](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/block/blk-mq-sched.c) 77, 156, 248 | Budget ottenuto e poi restituito senza estrarre una richiesta. Con scheduler il rilancio a `BLK_MQ_BUDGET_DELAY` richiede anche il conteggio nullo. Il semplice fallimento della prenotazione segue un altro ramo. |
| [scsi_lib.c](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/drivers/scsi/scsi_lib.c) 652, 1781–1810 | Fallimento del budget SCSI, incremento di `restarts`. Se il dispositivo risulta vuoto e non bloccato si richiede `SCSI_QUEUE_DELAY`. Un completamento può altrimenti provocare il rilancio asincrono. |

Il percorso plurale `blk_mq_delay_run_hw_queues` salta i contesti già pendenti. Il singolare, su un contesto non fermo, passa `hctx->run_work` a [kblockd](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/block/blk-core.c) tramite `mod_delayed_work_on`. Il lavoro può essere riprogrammato. Il rilancio asincrono con ritardo zero può anticiparlo. Il dispatch sincrono può procedere direttamente. Contare le richieste di rinvio non misura le attese effettive.

A 100 Hz periodici, [msecs_to_jiffies](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/include/linux/jiffies.h) converte 3 ms in un tick. La [workqueue](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/kernel/workqueue.c) arma a `jiffies + 1`. Al livello 0 [calc_index](https://raw.githubusercontent.com/gregkh/linux/v6.12.119/kernel/time/timer.c) aggiunge un altro tick per evitare la scadenza anticipata. Con tick regolari e armamento mantenuto, la scadenza nominale a `j + 2` cade circa 10–20 ms dopo l'armamento, secondo la fase. L'esecuzione di `blk_mq_run_work_fn` può seguire più tardi anche con `WQ_HIGHPRI` e `PREEMPT_NONE`. Ridurre da 3 a 1 ms lascia invariato il calcolo. Zero salta il timer e può creare rilanci ripetuti senza progresso. Nessuna modifica proposta ai ritardi globali.

**Sonda discriminante.** Se serve escludere un effetto indiretto, registrare in RAM nel singolare subito prima di `kblockd_mod_delayed_work_on` tempo, jiffies, ID coda, indice hctx, ritardo anche zero, pendente lavoro e timer. Distinguere le tre origini ai chiamanti. Associare per contesto e generazione l'eventuale scadenza in `delayed_work_timer_fn`, ingresso in `blk_mq_run_work_fn`, dispatch inline ed E81. Scartare l'attribuzione diretta se la richiesta è già stata emessa, interviene un altro avvio o manca l'armamento. Per le quattro pause osservate dare precedenza ai due estremi interni al driver, accettazione del comando e IRQ di completamento. Nessuna inferenza su SATA fisico.

## Quanto conta la dimensione osservata dal lettore?

Da radice del ramo, solo lettura e JSON su stdout.

```sh
python3 -B tools/r-ml-02/tails/sliding.py wiki/docs/testing/evidence/r-ml-02/v1
```

[Il riduttore](sliding.py) convalida `gate.json` e `pause-samples.json.gz` tramite i riduttori originari. Per fase calcola il p95 al rango superiore di tutte le finestre da inizio prima lettura a fine ultima verifica, interstizi inclusi. Le finestre sovrapposte di 1, 8, 16 letture da 128 KiB sono descrittive. Otto letture consecutive non equivalgono a una richiesta singola da 1 MiB.

| Media dei p95 di otto fasi, 8/12 → 2/5 | 1 lettura (ms) | 8 (ms) | 16 (ms) |
|---|---:|---:|---:|
| C4 gate → headroom | 1,796 → 1,921 | 14,525 → 12,909 | 26,560 → 24,025 |
| LDMIA gate → headroom | 1,798 → 1,976 | 14,314 → 13,190 | 26,638 → 24,606 |
| LDMIA again → verify | 1,889 → 1,916 | 14,956 → 13,033 | 27,501 → 24,396 |

A parità di ordine ed etichetta, 14 delle 24 coppie rispettano ±3% fra pannelli sia sul check intero sia nella sovrapposizione. Per queste 14 il p95 migliora sempre a 8 e 16, peggiora 12 volte sul singolo. È compatibile con un costo distribuito su più letture. Le 24 coppie includono fasi dello stesso boot. Nessun recupero delle varianti escluse.

**Fronte di 4 MiB.** Nelle fasi da 1024 letture la posizione è solo una stima, tempo d'inizio relativo al check per velocità media dell'intero check. Le dieci pause ≥10 ms a 2/5 iniziano a 250,34–257,65 ms, entro 0,105 MiB dai primi 4 MiB stimati. Le 17 a 2/3 ricadono entro 0,204 MiB da 4, 8, 12 o 16 MiB con velocità ridotta a circa 12,5 MiB/s. La stessa precisione manca a 8/12.

Nelle tracce distinte da 256 letture si possono contare separatamente emissioni e completamenti `PAIR` strettamente prima dell'inizio della lettura. Le pause ≥10 ms sono 15 su 181 letture iniziate con completamenti multipli positivi di 64 e lavoro ancora in volo, zero sulle altre 10.059. Dieci pause seguono il completamento numero 64 e cinque il 320, cioè 4 e 20 MiB di lavoro da 64 KiB. La condizione è retrospettiva e poco specifica. La durata dello stato modifica la probabilità di osservarlo. Non identifica un settore contiguo, una barriera interna MD o un nesso causale. Il confine fornisce un punto di confronto con i 166 casi senza pausa.
