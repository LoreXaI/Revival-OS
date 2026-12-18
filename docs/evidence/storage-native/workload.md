# Osservazione del carico e controlli Linux · 1.90rc2

**Decisione sperimentale.** Il tick di manutenzione raccoglie un campione al termine delle decisioni. Gli interventi restano ai responsabili di protezione, array, manutenzione e applicazioni descritti nel [piano](../../resource-priority-plan.md). Il campione può spiegare un periodo di carico elevato. Per dimostrare contesa tra due servizi servono anche tempi e avanzamento misurati sui rispettivi client.

## Perché usare il tick esistente

Il TS-419P+ dispone di un core Kirkwood a 1,6 GHz e 512 MiB. In una campagna fisica precedente il campionatore storage completo ha impiegato circa il 3,45% del core, includendo cache, policy e controlli energetici. Il dato delimita il costo di quella versione e di quel lavoro. La spesa incrementale della candidata resta da misurare. [Banco fisico e condizioni](../../../wiki/docs/testing/performance.md)

| Alternativa | Vantaggio | Costo e limite |
| --- | --- | --- |
| [Scheduler](../../../buildroot/full-system/storage-maintenance/revival-storage-maintenance) e processi già responsabili | Conoscono turno, vincoli, identità dell’array e punto di avvio del lavoro. Una lettura ogni cinque minuti basta per una tendenza e lascia ai controlli immediati il compito di autorizzare l’avvio. | Una finestra lunga può nascondere picchi, cambi di stato e lavori brevi. Il processo di osservazione parte una volta per pubblicazione. |
| Demone aggiuntivo | Potrebbe reagire durante il lavoro, ad esempio su evento PSI o variazione MD. | Richiede supervisione, RAM residente, controllo della freschezza, gestione di riavvio e ripristino degli eventuali limiti. Un secondo scrittore richiederebbe arbitraggio esplicito con i proprietari attuali. |

Un demone è da rivalutare se il servizio soffre durante un lavoro già avviato e l'intervento locale del responsabile non basta. Prima occorre misurare il tempo di reazione utile e dimostrare che l'evento osservato anticipa il danno. Il watcher MD già dedicato al check conserva la responsabilità dell'esito. L'osservatore di carico rimane fuori dal percorso delle decisioni.

## Configurazioni di riferimento

Le verifiche usano i file di configurazione **generati** per Linux 6.12.119. [Procedura del kernel diretto](../../../buildroot/full-system/kernel/build-direct.sh) · [Inventario fisico e profili](sata-block.md)

| Configurazione archiviata | Riscontro |
| --- | --- |
| LCD Net, SHA-256 di `linux.config` `74c5925c2cb4d1d837b88ada3cef177e409f11ae8ae02953b96874085e44df7f` | Feroceon, HZ 100, RAID1 modulare, mq-deadline e Kyber. BFQ, cgroup, PSI, SCHEDSTATS, TASKSTATS, accounting IRQ dedicato e timer ad alta risoluzione disabilitati. |
| ARM926 di manutenzione, SHA-256 di `.config` `5824d512bf3df89d3cc3ea0e38bdd5a94685be73b16f9b725bbabfafaafdc006` | HZ 100, mq-deadline, Kyber, BFQ e timer ad alta risoluzione presenti. Cgroup e PSI disabilitati. |

Questi hash identificano i due riferimenti, senza presumere quale kernel avvii una specifica root aggiornata. Verificare sempre release del kernel, scheduler attivo sui membri e file disponibili sul sistema in prova.

## Semantica del campione

Il [lettore C](../../../buildroot/full-system/workload/observe.c) legge procfs e gli attributi sysfs dei soli dispositivi segnalati dallo scheduler. Per ogni dispositivo confronta la generazione `diskseq` attesa con quella letta prima e dopo i contatori. Accetta anche l'array senza membri o la sola macchina. Nessuna apertura di dispositivi a blocchi, richiesta SMART o modifica a sysfs. Un record privato `workload.previous` in `/run/revival-storage-maintenance` conserva la fotografia precedente. Il tick pubblica separatamente `workload.json` con rename nella stessa directory. Il [CGI](../../../buildroot/package/revival-lan-observer/telemetry-cgi) accetta al massimo 2 KiB quando la pagina di manutenzione aggiunge `workload=1` alla richiesta ordinaria. La [vista](../../../ui/phase4/view-storage-maintenance.js) scarta i campioni futuri o più vecchi di 330 s. Nomi dei dispositivi, UUID di boot e contatori grezzi restano locali.

- `uptime_s` è il tempo dal boot in secondi interi. `window_s` ammette 2–600 s nello stesso boot. Al primo passaggio, a fronte di contatori in regressione o di un cambio di generazione del disco, le misure differenziali interessate sono indisponibili. Il record successivo costituisce una nuova base.
- `cpu_pct` usa le differenze di user, nice, system, irq e softirq sul totale dei primi otto campi di `/proc/stat`. Il tempo guest è già incluso. `iowait_pct` resta separato. La politica di ammissione usa un suo campione breve che conta anche l'attesa I/O come occupazione. `available_kib` riporta MemAvailable. Le misure `psi_*_pct` usano il delta in microsecondi di `some total` sul tempo della finestra, se disponibile. [Contatori CPU](https://docs.kernel.org/6.12/filesystems/proc.html) · [PSI](https://docs.kernel.org/6.12/accounting/psi.html)
- Ogni membro espone richieste in corso, percentuale dei millisecondi occupati e profondità media in millesimi, ricavate dai campi 9, 10 e 11 di `stat`. Il tempo occupato è approssimato. I dischi comprendono anche altre partizioni e le operazioni interne al RAID. Sommare MD e dischi conterebbe due volte parte del traffico. [Statistiche Linux](https://docs.kernel.org/6.12/admin-guide/iostats.html)
- `md_action` e `md_speed_kib_s` descrivono l'operazione osservata e la velocità media recente di Linux MD. Il valore proviene da `sync_speed`, con finestra propria, ed è scartato oltre 1.048.576 KiB/s su questa piattaforma. `maintenance` indica un'attività MD, inclusi recupero e risincronizzazione. Il campo azione permette di distinguerli. Una fotografia non attesta titolarità, completamento o esito di un check. [ABI MD](https://docs.kernel.org/6.12/admin-guide/md.html)

### Soglie descrittive della candidata

Le soglie sono ipotesi di visualizzazione da calibrare. Le percentuali sono arrotondate all'intero. Il campo `attribution` resta sempre `unknown`. La protezione usa il proprio stato e i propri controlli di freschezza.

| Segnale | Condizione |
| --- | --- |
| `maintenance` | Azione corrente check, repair, recover, resync o reshape. Ha precedenza sui segnali aggregati. |
| `cpu`, `memory`, `io` | CPU attiva almeno al 90%, memoria disponibile sotto il 10% del totale, oppure almeno un membro occupato al 50% o più con profondità media almeno 1 e MD idle ai due estremi. Per ciascuna risorsa basta anche PSI some almeno al 10%. |
| `mixed` | Almeno due segnali di risorsa. |
| `quiet` | CPU sotto il 60%, iowait sotto il 10%, memoria nota, nessun segnale alto, MD idle ai due estremi e due membri stabili, entrambi sotto il 50% di occupazione e 0,5 di profondità media, senza richieste in corso agli estremi. |
| `unknown` | Ogni altro caso. I campi numerici mancanti sono nulli. |

## Condizioni per introdurre controlli

1. **CPU.** Sul percorso Linux il valore nice è del thread e viene ereditato dai nuovi figli. Una riduzione di priorità prima di exec o nel figlio scanner confina l'effetto al lavoro individuato. Verificare i thread reali, il percorso d'errore e la durata del lavoro. Un nice positivo può variare il livello BE implicito quando manca una priorità I/O esplicita. [setpriority](https://man7.org/linux/man-pages/man2/setpriority.2.html) · [Conversione in Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/ioprio.h)
2. **Disco.** mq-deadline discrimina le classi. Nel [banco ARM926](application-ioprio.md) IDLE favorisce il lettore sulla stessa coda e può moltiplicare per circa 2,7 il tempo del fondo. Nel [banco fisico ReadyMedia](readymedia-ioprio-physical.md) con 52 Range, CPU al 91,4–94,2% e profondità media per membro fino a 0,292, la p95 mediana è migliorata del 7,7%, la p99 è peggiorata e la scansione è durata il 21,5% in più. Verificare prima il thread emittente, la coda contesa, il costo di writeback e i servizi che condividono il worker. [Classi I/O](https://docs.kernel.org/6.12/block/ioprio.html)
3. **RAID.** Il [codice MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c) considera i settori estranei alla sincronizzazione e, oltre il minimo, può attendere il drenaggio delle richieste. Oltre il massimo applica attese. Un eventuale esperimento deve agire solo sul check di proprietà certa, distinguere `sync_speed_min/max` locali ed ereditati, preservare i valori iniziali e verificare il ripristino anche dopo errore. Un limite per array può sopravvivere al check e rallentare un recupero successivo. Questa candidata lascia invariati i limiti.
4. **Cgroup v2.** Su un kernel di prova verificare gerarchia e controller disponibili e abilitati nel padre. Valutare separatamente `cpu.weight`, `memory.high` e `io.max`, misurando anche reclaim, blocchi in scrittura, writeback ext4 e attribuzione MD/membri. Per `io.weight` verificare il provider effettivo. Il costo su ARM comprende immagine e margine di avvio, memoria kernel, contabilità e CPU in quiete e in carico. [Interfacce e writeback](https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html)

## Riproduzione e criteri di qualifica

La [fixture](../../../buildroot/full-system/workload/test-observe.py) è passata su host, su host con AddressSanitizer e UndefinedBehaviorSanitizer e in QEMU user mode ARM926 con gli stessi dati sintetici. Copre assenza e reset dei contatori, valori oltre la precisione degli interi in virgola mobile, cambio di boot e di disco, file incompleti, MD attivo e degradato simulato, iowait e segnali misti. Il lettore ARMv5TEJ compilato a `-Os` occupa 10.364 B text, 504 B data e 4 B bss nella build di controllo. Sono sezioni dell'eseguibile. RSS, librerie, avvio del processo ed effetti del tick completo richiedono un banco separato.

```sh
python3 buildroot/full-system/workload/test-observe.py
python3 buildroot/full-system/workload/test-observe.py --cc "$ARM_CC" --qemu "$QEMU_ARM"
```

Due esecuzioni native con `strace` su procfs e sysfs simulati hanno scritto soltanto il record privato da 216 B e lo standard output. Nessuna apertura sotto `/dev`, nessun ioctl, setpriority o ioprio_set. Nel secondo campione la finestra sintetica di 300 s aveva CPU al 50%, entrambi i dischi al 90% con profondità 2,5 e un check attivo. Il segnale restituito era `maintenance` con attribuzione sconosciuta.

Per ogni meccanismo confrontare lavoro in primo piano isolato, fondo isolato, entrambi con impostazioni ordinarie ed entrambi con una sola variante. Alternare A–B–B–A, fissare dati e client, separare cache fredda e calda e ripetere a carico sostenuto fino a fine lavoro. Rilevare digest indipendenti, p95/p99 per replica, CPU/MiB, avanzamento per intervallo, durata totale, richieste e settori per membro, errori, standby e risvegli. Confrontare anche il tick completo con e senza campionamento. Ammettere il cambiamento solo se il vantaggio supera la dispersione delle repliche, il fondo termina entro la finestra operativa concordata, integrità e protezioni restano valide e arresto, errore e riavvio restituiscono lo stato atteso. I numeri di emulazione verificano il comportamento del codice. Il beneficio per l'utente va misurato sull'hardware.
