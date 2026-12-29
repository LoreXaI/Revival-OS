# Le pause da 16 ms sono un rinvio SCSI per risorse esaurite?

**R-ML-02, guest ARM926, Linux 6.12.119-opt01.** Nei quattro casi lunghi di dispatch la richiesta supera i controlli di budget e arriva alla chiamata del driver. Passano 14,835–14,902 ms prima del completamento SCSI. Non si osserva il secondo tentativo necessario a spiegare quell'intervallo con un rifiuto HOST_BUSY della stessa lettura. Resta aperto cosa abbia occupato il tempo fra la chiamata e la notifica di completamento. Sono eventi del controller emulato, senza trasferimento al SATA del NAS.

## Cosa mostrano i dati

Le 40 fasi con timeline di [pause](../PAUSE.md) contengono 10.240 consegne complete. Nelle **15** di durata almeno 10 ms il numero di blocchi di check già chiusi all'inizio di LAT è sempre 64 (10 casi) oppure 320 (5 casi), cioè 4 o 20 MiB. I corrispondenti ingressi in sync_request sono 68 in nove casi, 70 in uno e 324 in cinque. Il conteggio precede la durata LAT, non associa issue e done per indice. Questi confini sono compatibili con gli aggiornamenti di avanzamento [già descritti](README.md). Non dimostrano né la presenza di un flush in quell'istante né un'attesa causata dal flush. Nel solo pannello dispatch le otto fasi comprendono 2.048 letture. Per le quattro da almeno 10 ms la traccia contiene una sola sequenza E80–84 nell'intero LAT.

| Helper, ordine e profilo | Indice da zero | LBA sdb | E81→82 µs | E82→83 ms | E83→84 µs | Idle osservato fra E82 e E83 ms |
|---|---:|---:|---:|---:|---:|---:|
| C4 andata D | 152 | 28.674 | 2 | 14,835 | 3 | 14,71 |
| LDMIA andata B | 150 | 28.162 | 1 | 14,902 | 3 | 14,78 |
| LDMIA andata D | 155 | 29.442 | 2 | 14,878 | 3 | 14,56 |
| LDMIA ritorno B | 145 | 26.882 | 2 | 14,867 | 3 | 14,73 |

Il tempo idle proviene dalle commutazioni del guest in [latency.py](../latency.py), arrotondato al centesimo. Può includere attività di interruzione e ritardi di esecuzione della macchina virtuale. Nessuna delle quattro letture coincide con esecuzione osservata del produttore o di raid1d. Le fasi non strumentate headroom e verify non consentono la stessa attribuzione.

[dispatch.py](../dispatch.py) limita gli eventi ai READ. E80 precede submit_bio_noacct sul membro, E81 corrisponde a blk_mq_start_request, E82 precede queuecommand, E83 cade in scsi_done_internal e E84 in blk_update_request. E80 usa il minor disco e il settore assoluto. E81–84 usano il minor della partizione 3 e il settore alla sonda. Il settore basso a 24 bit è sufficiente su questi dischi. La chiave viene riutilizzata nei giri successivi e non è un identificatore permanente. La sequenza locale è interpretabile perché il lettore lavora con una sola richiesta alla volta e in questi intervalli non ci sono altri E80–84. Globalmente gli ultimi invii MD possono restare senza E83 registrato perché record08 si chiude prima del drenaggio finale. Non interpretare la differenza globale come conteggio di errori.

## Tre possibili rinvii prima di E81

Il sorgente di riferimento è il tag stabile 6.12.119, con le sonde aggiunte dai generatori del ramo. Le righe indicate sono anteriori all'inserimento delle sonde SCSI.

- In [scsi_lib.c, scsi_mq_get_budget](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/scsi_lib.c#L1776-L1812) un token negativo incrementa restarts. Se non restano comandi occupati sul dispositivo e il dispositivo non è bloccato si richiede un rilancio dopo SCSI_QUEUE_DELAY, **3 ms**. Altrimenti una conclusione può far ripartire la coda. Non è un sonno a ogni comando.
- Anche dopo il budget, [scsi_queue_rq](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/scsi_lib.c#L1828-L1920) può non superare stato del dispositivo, disponibilità target, recupero host, disponibilità host o preparazione. BLK_STS_RESOURCE segnala risorse non disponibili e può diventare BLK_STS_DEV_RESOURCE se il dispositivo è bloccato. Solo dopo questi controlli si esegue blk_mq_start_request.
- [blk-mq.c](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L2127-L2210) rimette in lista i due esiti RESOURCE e DEV_RESOURCE. Solo il primo imposta qui needs_resource, così come la mancanza di budget nel ramo di preparazione. A seconda dei tag e dello stato di restart il rilancio può essere immediato oppure usare BLK_MQ_RESOURCE_DELAY, 3 ms. Anche [blk-mq-sched.c](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq-sched.c#L77-L156) usa BLK_MQ_BUDGET_DELAY, 3 ms, in specifici casi senza invio. [La pianificazione](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L2291-L2298) converte in jiffies e passa da kblockd. A 100 Hz 3 ms diventano un tick, con possibile ulteriore arrotondamento della [ruota dei timer](WORKER.md). Una richiesta di rinvio non garantisce che l'attesa sia effettivamente trascorsa.

Sono cause possibili di ritardo **prima** dell'avvio o fra tentativi. Nelle quattro letture E80→81 dura appena 43–45 µs. Una classificazione fondata sulla sola somiglianza tra 15 ms e un timer arrotondato perderebbe la posizione delle sonde.

## Dopo E82

[Il banco](../../raid1-opt-01/guest/run.py) collega i membri scsi-hd allo stesso lsi53c895a virtuale. La configurazione guest ha SCSI_SYM53C8XX_2 e MMIO attivi, tag predefiniti 16, massimo configurato 64. La profondità effettiva non è deducibile da questi limiti.

1. **Rifiuto sincrono.** [scsi_dispatch_cmd](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/scsi_lib.c#L1646-L1662) emette la marca di avvio **prima** della chiamata. Il [driver sym53c8xx](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_glue.c#L487-L518) può restituire SCSI_MLQUEUE_HOST_BUSY durante l'assestamento o se sym_get_ccb non ottiene una struttura di comando. Un ritorno non nullo passa da trace_scsi_dispatch_cmd_error, scsi_set_blocked e dal percorso RESOURCE. Per quel tentativo non si deve attendere scsi_done. Un successivo invio normale produrrebbe un nuovo E81 e un nuovo E82. Il singolo E82 non certifica l'accettazione. La sequenza fino a E84 senza ripetizioni è invece incompatibile con questa spiegazione ordinaria per i quattro picchi.
2. **Comando preso in carico.** sym_queue_scsiio prepara il comando, sym_setup_data_and_start dispone il DMA e chiama [sym_put_start_queue](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_hipd.c#L1467-L1521), che pubblica il CCB e segnala SIGP. Il percorso opzionale SYM_OPT_HANDLE_DEVICE_QUEUEING è disabilitato in [sym_glue.h](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_glue.h#L54-L61). Rimangono la coda del controller, l'esecuzione emulata, la gestione del file sottostante e la consegna dell'IRQ. Un errore locale nella preparazione può anche terminare immediatamente tramite sym_xpt_done senza avviare il dispositivo.
3. **Completamento.** Nel percorso ordinario [sym_interrupt](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_hipd.c#L2799-L2827) tratta INTF, sym_wakeup_done scorre i CCB terminati e sym_complete_ok prepara esito e residuo. sym_xpt_done libera la mappatura DMA e chiama scsi_done. [E83](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/scsi_lib.c#L1732-L1757) segue i controlli del submitter e dei completamenti duplicati. Non certifica un esito positivo. [scsi_complete](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/scsi_lib.c#L1549-L1579) può ancora scegliere un retry, un reinserimento o l'error handler. E84 non registra qui né errore né byte. Il pread intero con contenuto corretto documenta l'esito finale. Non certifica tutti gli stati intermedi.

## Prova minima discriminante

In una futura traccia separata registrare anche WRITE, PREFLUSH, FUA e SYNCHRONIZE CACHE per entrambi i target. Il filtro corrente su READ e rq->part ometterebbe flush senza partizione. Correlare host, target, LUN, tag e generazione per tentativo, opcode, settore, lunghezza ed esito. Conservare il numero di eventi persi. Iniziare dalle seguenti sonde e usare la stessa finestra di riferimento con sonde spente.

- Registrare il rifiuto presso trace_scsi_dispatch_cmd_error con reason e il ritorno RESOURCE o DEV_RESOURCE di scsi_queue_rq. Per il caso senza budget distinguere richiesta di rinvio da effettivo inizio di run_work. Non dereferenziare il comando dopo un ritorno positivo del driver, che potrebbe aver già completato sincronicamente. Salvare la chiave prima della chiamata.
- Marcare la pubblicazione del CCB in sym_put_start_queue prima di SIGP e l'IRQ con il valore ISTAT già letto, poi la rimozione del CCB terminato, result e residuo prima di scsi_done. Non aggiungere letture MMIO né alterare le barriere. Per gli errori registrare anche la decisione di scsi_complete e i reinserimenti.
- Marcare md_super_write e il completamento associato. Verificare anzitutto se il ritardo cade fra SIGP e IRQ e se coincide con scrittura o flush del checkpoint. Se sì, separare, sul lato emulatore, arrivo del comando, fine del backend e segnalazione dell'IRQ prima di cambiare il kernel. Un controllo con **volume di dimensione diversa** sposta il primo confine di 1/16 lasciando intatti velocità e contenuto applicativo. Confrontare anche intervalli senza picco allo stesso confine. Non spegnere flush o garanzie di persistenza.

## Replay senza guest

Dalla radice del worktree, dopo il controllo delle impronte del dossier. Input `pause-samples.json.gz` SHA-256 `f6d3b9cb1f4acbab430767e2c7e3206cddab9913e0ffd3070dc8443051cd47c2`. Per l'analisi dei tempi idle usare anche [latency.py](../latency.py). Il frammento conta gli inizi di LAT rispetto ai due flussi temporali indipendenti ed emette i tre intervalli in ns.

```sh
python3 -B - wiki/docs/testing/evidence/r-ml-02/v1/pause-samples.json.gz <<'PY'
import gzip, json, sys
from pathlib import Path
from collections import Counter
boots = json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))
c = Counter()
for b in boots:
    rows = b["records"]
    indices = [i for i, x in enumerate(rows) if x[0] == "POINT"] + [len(rows)]
    for i, j in zip(indices, indices[1:]):
        p = rows[i:j]
        pairs = [(int(x[1]), int(x[2])) for x in p if x[0] == "PAIR"]
        if not pairs:
            continue
        ev = [tuple(map(int, x[1:])) for x in p if x[0] == "E"]
        base = int(next(x[1] for x in p if x[0] == "SPAN"))
        ns = [int(v) for x in p if x[0] == "LAT" for v in x[2:]]
        assert len(ns) == 512 and len(pairs) == 1023
        for n, (at, dt) in enumerate(zip(ns[::2], ns[1::2])):
            a = base + at
            c["reads"] += 1
            if dt < 10_000_000:
                continue
            issued = sum(t < a for t, _ in pairs)
            done = sum(t < a for _, t in pairs)
            c[issued, done] += 1
            if b["name"].startswith("dispatch-"):
                sub = [(t, k, v) for t, k, v in ev if a <= t < a + dt and 80 <= k <= 84]
                assert [k for _, k, _ in sub] == [80, 81, 82, 83, 84]
                assert all(v == sub[0][2] + (3 << 24) for _, _, v in sub[1:])
                print(b["name"], p[0][1], n, sub[0][2] & 0xffffff,
                      sub[2][0]-sub[1][0], sub[3][0]-sub[2][0], sub[4][0]-sub[3][0])
print(c)
PY
```
