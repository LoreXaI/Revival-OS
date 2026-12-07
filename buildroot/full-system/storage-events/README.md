# Monitor passivi e registro storage

`S44revival-storage-events` avvia il monitor dopo l'importazione del RAID e il campionatore SMART. Cron richiama `revival-storage-events sample` ogni minuto. La procedura di arresto ferma solo il monitor della generazione attuale con il suo PID e istante di avvio verificati.

- **RAID.** `mdadm --monitor` osserva soltanto `/dev/md0` associato al mount ext4 dati gestito. Il monitor attende eventi MD e usa l'intervallo configurato come ripiego. `--no-sharing` disabilita il trasferimento di spare. Il processo usa `--config=none` e un programma locale con un elenco di eventi ammessi. La lettura periodica dello stato gestisce il rilevamento iniziale della degradazione e il ritorno alla ridondanza. [Manuale upstream mdadm](https://man7.org/linux/man-pages/man8/mdadm.8.html#MONITOR_MODE)
- **SMART.** Il campionatore annuncia direttamente un nuovo esito `FAILED`, appena lo rileva. Il monitor legge la sua cache privata ogni minuto, verifica freschezza e generazione e scarta l'avviso già emesso per quel campione. Lo script osserva esito, settori riallocati, settori in attesa e settori non correggibili. Il campionamento dischi usa il percorso esistente con protezione standby.
- **Errori kernel.** Il monitor legge da sysfs gli errori ext4 e i timeout SCSI (`iotmo_cnt`) dei membri dati. Il primo evento riporta il valore iniziale e i seguenti riportano gli incrementi. `ioerr_cnt` resta disponibile in sysfs per la diagnosi. Sul TS-419P+ cresce anche quando una lettura SMART riesce e SAT restituisce sense data ATA. Gli avvisi storici derivati da quel contatore sono pubblicati come dati diagnostici, preservando il registro originale.
- **Spazio.** Il controllo usa lo spazio del mount ext4 gestito. L'avviso scatta alla soglia impostata, sale a errore dal 99% e si risolve quando l'uso scende di almeno due punti sotto la soglia.

Il registro locale conserva 48 eventi in RAM e su p2 verificata quando disponibile. La dashboard riceve i 32 più recenti, con timestamp, severità, codice e messaggio. Syslog riceve gli eventi con la relativa severità. L'LCD può mostrare temporaneamente l'ultimo avviso, usando tempo monotono e senza interrogare i dischi.

In **Eventi storage**, **Svuota storico** richiede conferma e una partizione p2 verificata. Il comando usa la revisione del campione mostrato e richiede di aggiornare la vista se nel frattempo è stato registrato un altro evento. Per la stessa operazione da SSH, leggere la revisione con `revivalctl storage events` e usare `revivalctl storage clear-history REVISIONE`.

Lo svuotamento riguarda il registro RAM e la relativa copia su p2. Gli avvisi attivi, le prese visione dell'episodio, la segnalazione sul display LCD, lo storico SMART e syslog restano consultabili. La Panoramica collega direttamente a **Dischi e SMART** quando è ancora visibile un avviso attivo e manca una segnalazione storica.

## Storico SMART

La serie riusa soltanto temperatura e contatori dei campioni SMART già osservati. Il WWID viene letto da sysfs dalla pagina SCSI VPD già in memoria nel kernel. Il digest del WWID distingue unità diverse anche se occupano lo stesso nome Linux. In assenza di WWID valido o quando due membri presentano lo stesso ID, la serie resta in RAM con la generazione disco del boot corrente. L'identità hardware rimane interna.

Lo storico mantiene il primo punto valido di ogni giorno UTC e mostra anche l'ultimo campione della giornata mentre resta in RAM. Conserva fino a 32 punti per ciascuna delle otto identità più recenti. La dashboard riceve gli ultimi 16 punti per ciascun membro presente. La copia su p2 verificata raccoglie solo serie con WWID e avviene al più una volta ogni sei ore per boot. Per assegnare un giorno al campione serve un orologio UTC valido.

`test-storage-events.py` riproduce proprietà del volume, PID, eventi nativi, cache SMART, letture sysfs e spazio su una fixture separata. Verifica cambi di generazione, frequenze distinte, arresto, persistenza degli eventi e dimensione massima del payload. La fixture usa solo flussi locali e l'interfaccia BusyBox `flock -n`.
