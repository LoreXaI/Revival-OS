# SYS-01 · contabilità del solo fix storage

Il confronto riguarda la base cf20505 e il codice storage e08fad1 integrato in e7fc907. Non richiede una nuova misura sul NAS. Gli script di acquisizione guest e i dati con percorsi reali restano nel laboratorio. Per i risultati QK precedenti vedere [SATA-02 e baseline](../sata/README.md).

## Riproduzione delle riduzioni

Partire dalla radice del ramo simulatore. Usare Python 3.10 o successivo con le asserzioni attive. I test su dati pubblici non interrogano i dispositivi.

~~~sh
set -eu
T="$PWD/wiki/docs/testing/evidence/eth06"
D="$T/fix-v1"
(cd "$D" && sha256sum -c SHA256SUMS.txt)
cd tools/kirkwood-sim/qk01
J=eth06/observer/idle
python3 -B -m unittest eth06.observer.idle.test_storage_cost eth06.observer.idle.test_event_cost eth06.observer.idle.test_idle_e08
python3 -B -m eth06.observer.idle.event_cost --replay "$D/event-trees.json" | cmp - "$D/event-check.json"
python3 -B -m eth06.observer.idle.idle_e08 "$D/idle.json" "$T/observer-v2/ordinary.json" "$T/sata-v1/prices.json" | cmp - "$D/idle-compare.json"
python3 -B "$J/flock/report.py" "$D/observations.json" | cmp - "$D/flock.json"
python3 -B "$J/flock/test_report.py"
~~~

Per ricostruire gli alberi dai grezzi privati eseguire dalla stessa directory il comando seguente con la radice delle quattro sessioni archiviate. Le impronte dei file events e console devono coincidere con prices.json.

    python3 -B -m eth06.observer.idle.event_cost --extract "$ARCHIVIO" | cmp - "$D/event-trees.json"

Ogni albero è ordinato per nascita. Gli indici del padre sono locali, con −1 per la radice. I tempi di nascita e uscita sono nanosecondi del guest dal boot. Ogni riga rappresenta un task. Una catena di immagini separate da virgole rappresenta più exec nello stesso task. Il trattino indica assenza di exec osservata. Il tempo CPU è il valore cumulativo all'ultimo cambio di contesto. Si esigono processi terminati entro la finestra, parentela coerente, conservazione dei conteggi di task ed exec e uguaglianza della CPU per famiglia.

## Identificazione del ramo

Nella ricetta QK in esame dopo la verifica di mount e livello vengono lette generazione e ora intera, prima del monitor RAID. Non ci sono sospensioni. Gli indici 35–37 sono tre figli diretti consecutivi senza exec fra awk e rm. L'ultimo è associato a uptime_seconds dal sorgente. Entrambi gli estremi del figlio cadono nello stesso secondo intero in tutte le sedici attivazioni ammesse. Si tratta di una ricostruzione verificabile, non di argomenti o nomi di funzioni registrati dal kernel. Alla prima attivazione di ciascun avvio il secondo lock non è disponibile. Quel caso rimane separato.

Confrontiamo il ramo previsto dall'età con il sottoalbero osservato dopo trend_publish. Alla prima scrittura mancano i controlli ls e awk dei due file SCSI precedenti. In seguito il tratto ha 34 nascite se scaduto, zero altrimenti. Le verifiche di scadenza esterne al tratto rimangono nel conteggio complessivo. La forma dipende da questa fixture. I timeout dei due dischi esistono e valgono zero, mentre errors_count per ext4 manca. Un volume con il contatore presente o un allarme può cambiare il numero di task.

La [riproduzione delle soglie](metric/README.md) verifica la funzione dei due commit. La [prova di sostituzione](reuse/REVIEW.md) usa normali file temporanei e il sorgente della candidata. La [misura inclusiva delle chiamate flock](flock/README.md) usa processi ARM emulati con una sonda separata. In queste ricette D o DATA indica la directory degli allegati fix-v1, salvo indicazione esplicita della directory degli script. Gli eseguibili strumentati non entrano nell'immagine firmware.

Per la quiete fisica, la riduzione usa i quattro punti relativi per caso, il bracket del clock del NAS e i tempi dell'host sul proprio asse. Le due sessioni sono su avvii diversi. Le 290 fasi sovrapposte del guest sono posizioni del calendario di ogni traccia, non repliche fisiche indipendenti. Nessuna conversione dei tempi guest in prestazioni sul NAS.
