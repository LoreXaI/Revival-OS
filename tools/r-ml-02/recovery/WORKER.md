# Il worker RAID1 può trattenere il core durante più completamenti?

**Sì, nel guest può elaborare una serie di blocchi nella stessa permanenza sul core.** Una traccia DIAG precedente ne documenta fino a 31. Il massimo di 16,278 ms del gate LDMIA D resta senza una traccia del worker nello stesso intervallo. Il nome retry_list non prova un errore, la presenza di cond_resched non prova una commutazione e il sonno esplicito da un tick riguarda il produttore.

Linux 6.12.119-opt01 ARM926 UP, HZ_PERIODIC, HZ=100, HIGH_RES_TIMERS disattivi, PREEMPT_NONE. Percorsi e righe seguenti si riferiscono al guest generato da [build.sh](../build.sh). [Impronte light](../../r-ml-01/light.sha256) per .config 124afb7a, md.c 52df7dd0, core.c a60c248d e raid1.c C4 14a9192b. [Impronte del trasferimento](../transfer.sha256) per raid1.c LDMIA 23228f7c, zImage 541453f6 e moduli. I numeri di riga RAID1 seguono LDMIA. Le varianti differiscono nel confronto. Esclusi i kernel delle successive prove diagnostiche.

## Come il blocco arriva a raid1d

1. **Produttore md0_resync.** In `drivers/md/md.c` 9583–9650 md_do_sync apre un plug proprio e chiama sync_request. In `drivers/md/raid1.c` 2969–3062 e 3242–3255 raid1_sync_request alza la barriera, ottiene il buffer, marca R1BIO_IsSync e imposta remaining al numero dei membri leggibili. In check sano invia due BIO letti, uno per membro. L'unità è di 128 settori, 64 KiB. Al ritorno il produttore aggiunge i settori ad atomic recovery_active. Quella variabile misura settori ancora da chiudere. Non conta gli elementi già pronti nella lista del worker.
2. **Completamento dei membri.** end_sync_read (2167) marca Uptodate se il singolo BIO è riuscito. L'ultimo decremento a zero chiama reschedule_retry (380) anche se entrambe le letture sono riuscite. Sotto device_lock inserisce in testa alla retry_list e incrementa nr_queued[idx]. Poi sveglia wait_barrier e segnala il thread di gestione. `md.c` 8176–8242 usa il bit THREAD_WAKEUP. Più segnalazioni possono arrivare durante la stessa esecuzione. Una segnalazione non equivale a un ingresso sul core.
3. **Consumo.** raid1d (2835–2903, registrato a 3384) chiama md_check_recovery, tratta separatamente bio_end_io_list quando consentito dallo stato del superblocco, apre un plug e ripete flush_pending_writes e prelievo dalla coda. Estrae dal fondo sotto device_lock, decrementa nr_queued, rilascia il lock prima della lavorazione. La lista è FIFO rispetto agli inserimenti, che seguono l'ordine di arrivo dell'ultimo membro per blocco. Non c'è un limite al numero di estrazioni nel ciclo. Si esce trovando vuota la lista. Gli errori e le scritture completate hanno rami propri, fra cui handle_read_error solo per R1BIO_ReadError ordinario.
4. **Confronto e restituzione.** Nel caso sano R1BIO_IsSync conduce a sync_request_write (2501–2555). Per MD_RECOVERY_REQUESTED si passa a process_checks (2415–2499), che conserva lo stato delle letture, ricostruisce i vettori e sceglie un membro leggibile. Il confronto con l'altro membro percorre fino a 16 pagine di 4 KiB, senza punto di cessione per pagina. Se sono uguali non viene emessa una scrittura dati. In check una differenza a letture riuscite viene contata senza riparazione. Un errore su un solo membro può invece portare alla riscrittura. Se nessuno è leggibile il check richiesto viene interrotto. Con nessuna scrittura residua put_sync_write_buf (2199) chiama put_buf (362), restituisce il buffer e abbassa la barriera, poi md_done_sync (md.c 8981) sottrae i settori e sveglia recovery_wait. È il completamento logico del blocco. Le due letture del dispositivo sono già terminate.
5. **Fine iterazione.** raid1d esegue cond_resched dopo il singolo elemento ed eventualmente md_check_recovery se sb_flags contiene bit diversi da MD_SB_CHANGE_PENDING. md_check_recovery può includere md_update_sb (md.c 10279). È quindi possibile osservare lavoro di gestione fra due completamenti anche a volume sano.

In `raid1.h` BARRIER_UNIT_SECTOR_BITS vale 17. I 130.944 settori del volume rientrano nella prima unità da 131.072. La barriera del solo bucket viene incrementata **prima** di richiedere un valore strettamente inferiore a RESYNC_DEPTH=32 (raid1.c 1091–1122). Nel percorso normale ammette fino a 31 blocchi attivi nello stesso bucket, con il successivo eventualmente in attesa. Il limite si applica al numero simultaneo. Non è un budget del worker, una soglia di cessione o la dimensione della riserva del mempool. La soglia depth08=4 riguarda una decisione distinta del produttore sulla contesa in md_sync_may_continue, quando il ramo è raggiunto.

## Che cosa scarica ciascun plug

- Il plug di md0_resync, quello del lettore e quello di raid1d appartengono a task diversi. `block/blk-core.c` 1113 e 1238 ignora un plug annidato e chiude quello installato sul task. Il termine del plug di raid1d non scarica quello del produttore. In `block/blk-mq.c` 1368–1398 e `block/blk.h` 349–350 l'aggiunta di una nuova richiesta può scaricare la lista per numero di richieste (32, raddoppiato su più code) o se l'ultima ha già raggiunto 128 KiB con fusioni ammesse. Non è un tetto universale per una richiesta.
- flush_pending_writes (raid1.c 1018) controlla pending_bio_list sotto lock. Se vuota, rilascia il lock. Se piena o parzialmente occupata, stacca i BIO e passa da flush_bio_list con cond_resched per invio. Serve anche in freeze_array. In `raid1-10.c` 133–145 le scritture ordinarie senza bitmap sono inviate direttamente dal relativo helper. I 17 flush per membro dei [bilanci](README.md) non contano invocazioni di flush_pending_writes. Un flush di cache del dispositivo, l'invio della lista di richieste del task e lo svuotamento di recovery_active sono eventi diversi.
- In `kernel/sched/core.c` 6778–6811 e 6835–6846 schedule passa da sched_submit_work per un task che si blocca e può scaricarne il plug. Un cond_resched da runnable segue invece __cond_resched (7289). Con PREEMPT_NONE prova a ripianificare se should_resched(0) e IRQ abilitati. Non impone la scelta del lettore, né lo scarico del plug. Neppure il ritorno positivo prova un cambio di task. Sul singolo core un lettore risvegliato mentre gira il worker può aspettare una decisione successiva. IRQ e softirq possono intervenire durante quella permanenza.

## Quando si può dormire per un tick

In raid1_sync_request (3034–3035), dopo le uscite anticipate e **prima** di raise_barrier, il produttore chiama schedule_timeout_uninterruptible(1) solo se trova nr_waiting[idx] diverso da zero. Le scritture nel percorso lento di _wait_barrier lo incrementano se trovano barriera o freeze (1190). Una lettura normale in wait_read_barrier aumenta nr_pending e prosegue subito salvo array congelato (1221–1264). Soltanto nel percorso lento incrementa nr_waiting. Il produttore può quindi aspettare il lettore dentro raise_barrier a causa di nr_pending anche se non ha mai chiesto quel timeout.

Sulle 132 fasi i contatori GATES[9,16,24,26,28,29] sono nulli. Non emerge un'attesa del lettore per freeze o una scrittura ordinaria in barriera. GATES[24] campiona nr_waiting **dopo** il punto in esame. Non basta per escludere un ingresso nel timeout. Anche la scansione finale dei bucket in close_sync usa _wait_barrier con sample falso. Per misurare l'attivazione occorre un contatore direttamente nel ramo.

In `kernel/time/timer.c` 2649 la funzione imposta TASK_UNINTERRUPTIBLE e chiama schedule_timeout. Questa imposta expire a jiffies+1 e chiama schedule (2613–2620). La ruota arrotonda in avanti (calc_index, 568–582), al livello zero alla tacca successiva a expire. Con tick di 10 ms il risveglio ordinario da timer può così richiedere circa 10–20 ms secondo la fase, prima dell'eventuale attesa per tornare sul core. Risvegli espliciti, ritardi del timer e virtualizzazione rendono improprio ricavare il ramo dalla durata. Nel gate il produttore può anche entrare in schedule_timeout(ticks) interruptible per il regolatore (md.c 9696–9717). Restano distinti il ripiego nativo msleep(500), l'attesa di recovery_active nullo per la contesa e quella per il checkpoint. Nessuno di questi sonni è un sonno imposto al lettore.

## Riscontro indipendente S5/S7

Ramo locale `experimental/phy01-diag`, commit `01728f3fee48c6d4e506a11a4c54e12a95b4410a`, pagina `wiki/docs/testing/phy01-diag.md` e `wiki/docs/testing/evidence/phy01-diag/raid1-v1/result.json` SHA-256 `e9297e2037f722774b2b631a7945a5593670153097422e35d6eebcbbe7a7eb89`. Codice `kernel/phy01/raid1_compare.py` al commit `cebb86ae12919b05a28ac675ae5539e7574aadec`. Guest DIAG a 8 MiB/s con confronto scalare. Ingresso privato `phy-01-diag/diag/md.bin` SHA-256 `e934143f1e28e3c2f6c7be0591d123108f2d57e9557288c6039e274ecec279b4`.

Il replay del binario con mask 80, porta zero, 5.161 record integri, identifica l'unico PID dei 668 md_done_sync da 128 settori riusciti e lo segue fra due sched_switch. Delle 293 permanenze complete, 13 non contengono done, 251 ne contengono uno, 29 ne contengono 417 in totale. Le due più lunghe contengono 31 done ciascuna e durano 13,907 e 12,729 ms, con 13,381 e 12,286 ms fra primo e ultimo done. Durata lorda complessiva 298,528 ms, di cui 296,796 nelle permanenze con almeno un done. Include altri lavori e interruzioni. Il tempo del confronto resta ignoto. La distribuzione non si trasferisce a LDMIA, al gate o al NAS.

Per ripetere il conteggio dalla directory `kernel/phy01` del commit DIAG con il binario privato indicato da `RAW` si può usare il decoder originale.

```sh
python3 -B - "$RAW" <<'PY'
from pathlib import Path
import sys
from raid1_compare import GUEST, checked, decode, worker
_, rows = decode(checked(Path(sys.argv[1]), GUEST), 80, 0)
print(worker(rows))
target = next(pid for _, pid, event, _ in rows if event == "md_done_sync")
spans = []
for t, pid, event, data in rows:
    if event == "sched_switch" and data["next"] == target:
        enter, done = t, []
    if event == "md_done_sync":
        done.append(t)
    if event == "sched_switch" and pid == target:
        spans.append((t-enter, len(done), done[-1]-done[0] if done else 0))
print(sorted(spans, reverse=True)[:2])
PY
```

## Quale traccia separa le ipotesi

Le finestre brevi di [timeline.py](../timeline.py) contano, durante il singolo LAT massimo, 18 e 0 done per C4 B e D, 44 e 24 per LDMIA B e D. I due vettori PAIR sono scritti con indici indipendenti in md.c 9628 e 8985. Una marca issue precede perfino l'ingresso in sync_request. Accoppiare per posizione non ricostruisce la vita di un particolare blocco. Il codice 70=3 classifica genericamente un altro task. Una sovrapposizione di 44 done con una lettura non identifica una sola permanenza sul core.

Per discriminare le cause, in una futura prova diagnostica separata e con confronto a sonde spente occorrono questi elementi.

1. Identificare i tre task a ogni avvio con nascita e PID. Collegare wake, switch in e out, stato uscente e intervalli di IRQ e softirq. Distinguere il lettore già runnable da quello addormentato in I/O.
2. Collegare blocco di check, ultimo end_sync_read, inserimento e rimozione dalla lista, tipo di lavoro, confronto, md_done_sync e cond_resched con un ID di generazione e settore. Un puntatore riutilizzato non è sufficiente. Registrare la profondità con contatore sotto il lock esistente, evitando scansioni. Osservare gestione del superblocco, invii e termine dei plug separatamente.
3. Per il lettore mantenere i due estremi del pread e la verifica separata, E14, le due E15, E60, E61 e gli ID di richiesta per membro con stato finale e requeue. Prima di E60 la coda può essere nel dispositivo, nel percorso di completamento o altrove. Fra wake e switch in è attesa runnable. Se il worker è sul core contare lì i done effettivi. Per il produttore marcare separatamente nr_waiting, raise_barrier, checkpoint, regolatore e drenaggio. Conservare scarti e perdite.
4. Solo se l'attesa runnable coincide ripetutamente con lunghe sequenze del worker, confrontare un budget condizionato alla domanda con il percorso corrente a pari dose. Escludere cessioni sotto lock e salvaguardare l'elaborazione di errori, il risveglio per lavoro residuo, l'ordine dei metadati e il completamento in assenza del lettore. Non ridurre automaticamente la profondità di emissione per un ritardo che precede l'invio del pread o segue la sua conclusione.

## Precedenti upstream verificati

- [Neil Brown, gestione del deadlock in recupero, 2008](https://lkml.iu.edu/0803.0/0401.html) motiva flush_pending_writes durante il freeze con le dipendenze fra scritture e lavoro del daemon.
- [Yu Kuai, limite dei BIO in plug per RAID1 e RAID10, serie v2](https://lkml.iu.edu/2304.3/02528.html) distingue il caso senza bitmap. [La prima patch](https://lkml.rescloud.iu.edu/hypermail/linux/kernel/2304.3/02529.html) riguarda RAID10 e richiama il cond_resched già presente nelle scritture RAID1. Non è una misura del check.
- [Protezione RCU del thread MD, serie v5](https://lkml.iu.edu/2304.1/00837.html) descrive l'interazione di raid1d con gestione e durata del sync_thread. È un vincolo per una sonda o un risveglio aggiuntivo.
- I commit [e5797ae7033f](https://github.com/torvalds/linux/commit/e5797ae7033f) e [03720d82d730](https://github.com/torvalds/linux/commit/03720d82d730) trattano attività ordinaria e profondità di sincronizzazione sul lato produttore. Il riferimento locale è il codice effettivo con 0009 e le varianti sperimentali descritte sopra. Nessuno di questi precedenti identifica la causa di una pausa di R-ML-02.
