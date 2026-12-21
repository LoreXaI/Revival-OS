# SYS-01 · attribuzione delle ricevute QK-01

Sulla base funzionale e08fad155df79cfed2047ac12942c120c614b9e2, il controllo separa una nuova acquisizione da una rivalutazione della capacità che riusa lo stesso campione. Una richiesta che esce con 75 prima di invocare il valutatore lascia una contesa osservabile. Un 75 successivo alla sua invocazione va esaminato separatamente, perché la richiesta può essere già stata ammessa.

## Riproduzione

Dalla directory degli strumenti SYS-01, con le dodici celle concluse di `integrated.py`, eseguire su una copia di lavoro

```sh
python3 -B integrated_lifetimes.py --extract "$ARCHIVIO" >lifetimes.json
python3 -B integrated_lifetimes.py --replay lifetimes.json >lifetimes-report.json
python3 -B -m unittest -v test_integrated_lifetimes
```

Solo l'estrazione richiede i file privati. `pins` contiene nell'ordine gli SHA-256 di console e traccia binaria. L'estratto trattiene intervalli monotoni in nanosecondi dal boot, PID sintetici del guest, esiti di processo grezzi, ruoli e decisioni. Questi PID valgono solo nella singola cella.

## Che cosa controlla

* `meter.c` di QK-01 salva i passaggi tra programmi dello stesso PID e il valore grezzo di uscita Linux. Il controllo usa il nome completo registrato da exec, poiché il nome di attività in uscita può essere troncato. L'estratto distingue il lancio da cron con shell intermedia.
* I due figli diretti di health o events interrogano nell'ordine il lock di campionamento del proprio servizio (8) e il lock RAID comune (9). Le sequenze [75] e [0,75] dei figli e lo stato 75 del chiamante provano l'arresto prima della sottomissione. Health offre anche la controprova QKS. Si identifica il punto di contesa senza inferire chi deteneva il lock. L'assenza di una riga QKE last-skip non esclude contese poiché i file di diagnostica hanno un suffisso di ruolo.
* Con [0,0] il processo può eseguire `storage-protection` tramite exec. `generation.h` assegna l'ID all'ammissione in nanosecondi di CLOCK_BOOTTIME, eventualmente incrementando per mantenere l'ordine. Si controlla che una e una sola ricevuta QKH ricada nell'intervallo tra exec ed exit e che tutti gli ID siano riconciliati. Per health si esige anche il medesimo input_uptime di QKS submit. La verifica associa il richiedente all'ammissione e presuppone guest senza sospensione e senza correzioni dell'ID che alterino l'ordine rispetto alla traccia monotona. Chi drena e pubblica può essere un altro processo. Il controllo rifiuta abbinamenti ambigui e storico a capienza piena.
* Il perimetro è l'intera traccia fino all'arresto della raccolta, inclusi campioni iniziali e richieste ancora in corso. `exec_starts` è riferito al primo exec del servizio rispetto agli estremi MARK, con intervallo aperto a sinistra e chiuso a destra. Le statistiche per finestra basate sul tempo di QKS begin appartengono al rapporto integrato. Una richiesta troncata prima dell'invocazione resta censurata. Dopo exec, una fine mancante impedisce la verifica.

## Limiti della prova

La cadenza nominale di richiesta di 30 s si applica al richiamo termico. La cache ventola viene riletta ogni 5 s nominali. Il limite di 75 s riguarda il timestamp della pubblicazione termica e il limite di 300 s riguarda un campione di disco attivo, con trattamento separato del disco quieto fino a quiet_until. In standby il codice conserva la temperatura disponibile oppure adotta un valore prudente. L'età di input QKH deriva dal momento di valutazione in secondi interi meno input_uptime. Questa età è distinta da quella del campione SMART o dell'azionamento della ventola. L'ingresso di protezione è scaduto oltre 330 s. Le finestre di autorizzazione allo spegnimento da 30 e 90 s richiedono un episodio critico confermato.

Le risposte sane o in standby con disarmo della policy non esercitano l'allarme critico, il consumo del permesso di spegnimento o la sua scadenza. La natura sintetica del guest, la strumentazione e una sola replica per cella limitano ogni conclusione temporale. Nessuna stima di probabilità di contesa, rispetto di scadenze sul silicio o costo della policy può essere dedotta da questo controllo.
