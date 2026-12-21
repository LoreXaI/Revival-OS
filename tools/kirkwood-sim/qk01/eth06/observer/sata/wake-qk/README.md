# SATA · Uno stato ATA incerto tra standby e rotazione

**QK-01 ARM926 riproduce il risveglio mancato nel conteggio di e08fad1.** Nella sequenza con letture completate sul secondo disco durante la conferma, il campionatore originale aggiorna già attività e SMART. La modifica recupera il conteggio e la classificazione. Su varianti senza la stessa attività, il cambiamento può anche causare una lettura SMART aggiuntiva. Nessuna misura di prestazione, taratura o qualifica di silicio.

## Ingressi e risultati

Una copia della p1 del lotto e08fad155df79cfed2047ac12942c120c614b9e2, SHA-256 f84e7320300dc3f706383d9da3c0f14327514caa1ff747437447821bc6e63794, su kernel Linux 6.12.119 del laboratorio QK-01. In ciascun avvio si eseguono 10 scenari, 56 pubblicazioni con due dischi e 112 interrogazioni di alimentazione. Ogni scenario inizia con nuove directory di salute e protezione. Le due copie di confronto cambiano esclusivamente revival-storage-health rispetto alla fixture comune. Le impronte distinguono la versione originale 1638217e, la prima modifica 35116f88 e la finale 56e0b907.

A 3335 s i due membri indicano standby. A 3368 il ruolo 0 indica rotazione, le letture passano da 366 a 378. Il ruolo 1 risponde unknown e resta a 1153 letture. A 3401 il ruolo 1 indica rotazione con 1165 letture. Il caso match replica i campi selezionati dei tre campioni stabili dell'archivio H3. Il numero di interrogazioni è confrontato per delta rispetto a 3335. L'istante di avvio assegnato alla pubblicazione non individua la fine del comando ATA né l'istante fisico di risveglio. Il codice 91 è una causa sintetica di unknown, quella fisica non è identificata.

| Caso sul ruolo 1 | Originale | Con recupero |
|---|---|---|
| match | nessun wake, attività e SMART a 3401 | un wake block-io, stessa attività e SMART |
| early, incremento a 3368 | attività 3368, SMART 130, coppia termica indisponibile a 3401 | wake di causa ignota, attività invariata, SMART 3401 e coppia valida |
| none, contatori fermi | attività 165, SMART 130, uso termico quiet:31 | wake di causa ignota, attività invariata, SMART 3401 |
| young e youngio | SMART 3270, età 131 s, contatori fermi o incremento a 3401 | nuova lettura a 3401, causa ignota o block-io |
| age75 e age76 | nessun wake a 3410 o 3411 | recupero solo a 3410, 75 s inclusi dalla conferma standby |
| direct e direct0 | wake con o senza incremento di letture | invariati |
| back, ritorno immediato in standby | nessun wake | invariato |

A unknown l'ingresso di protezione non espone temperatura o data dell'attributo. Il lettore fan_cached_pair segnala indisponibilità anche se il file termico conserva l'ultimo campione. I dischi tornano in standby a 3434 s in tutti gli scenari, senza ulteriori letture SMART né conteggi. Il ruolo 0 conserva le osservazioni in tutti i passaggi. Stato normal, gate inattivo, ultima ricevuta valida con due membri, assenza di pending e overflow dopo ciascun campione. Verifiche al ritorno sincrono del comando, senza inferenza di continuità fra osservazioni.

## Sostituzioni e limiti

* Avvio del solo init di prova in ARM VersatilePB. Il lanciatore QK ha hub isolato senza interfaccia host. Sono omessi indirizzamento e avvio dei servizi. Il modulo meter è presente soltanto per identificare la fixture, mai caricato. Tre immagini sparse ospitano i due membri del RAID1 di prova e lo stato. Nessun dispositivo fisico.
* Come nel banco idle, sysfs è una gerarchia sintetica e i riferimenti mountinfo di revival-state e storage-topology.sh puntano a dati di prova. Il contatore di MD resta fermo. Sono pilotati i contatori di lettura sui dischi interi, senza riprodurre settori, code o I/O. Un file sostituisce /proc/uptime nel guest per i tempi logici. Il clock interno di generazione degli ID rimane indipendente.
* smartctl è sostituito dalla fixture a due dischi, temperatura 31 °C, stato SMART positivo. Il timer nativo è simulato già applicato a 60 minuti per lasciare osservabile il comportamento quieto. Il suo valore non è dedotto dal NAS. Il primo campione a 130 o 3270 s è sintetico. Le richieste sono thermal esplicite. Il lettore termico e il valutatore sono quelli della p1 senza modifiche. Si verifica la disponibilità degli ingressi del ventilatore, senza eseguire il controllo PIC.
* Non sono coperti la concorrenza cron, guasti del file accessorio, manutenzione, variazioni di identità, tempo di risposta ATA, temperatura reale, conseguenze energetiche o altri modelli di disco. Le ripetizioni dello stesso scenario sono controlli di riproducibilità.

## Verifica e replica

Per il replay pubblico bastano gli estratti, Python 3 e i file in questa directory.

~~~sh
sha256sum -c SHA256SUMS
python3 -B verify.py
~~~

verify.py confronta i 56 passaggi dei tre avvii. Le due versioni sperimentali devono produrre gli stessi valori estratti, salvo SHA del file grezzo. link.json indica il sottoinsieme del lotto H3 verificato. Il replay della sola estrazione richiede i file events dei singoli avvii e, per link.py, l'archivio snapshots.json. La rigenerazione completa richiede gli ingressi privati QK-01 e l'immagine p1. Usare un utente ordinario e una nuova directory di lavoro, copiare qui gli script di questa directory. Nessun dispositivo reale. Non eseguire le porzioni guest cases.sh e power.sh sull'host.

* Esportare Q sulla directory tools/kirkwood-sim/qk01 del simulatore alla revisione 1ebc3c916dc62ac86b494882cec10fe9b1529f61, J sulla sua sottodirectory eth06/observer/idle, LAB sul deposito QK verificato e K sulla build kernel ARM926 di idle con meter.ko nella directory module sorella. Vedere README di idle per il kernel e il lanciatore. SHA di launch.sh 2d8f3084b64d26554b5b6a7cdaa2a51896795078b1f1e3cc28936dd252c82a2b.
* Esportare T sulla directory tools/sys-01 alla revisione ef69a40bd5581dc613bf7f0fd07369c63477fcc5 con smart-fixture.sh di SHA 2361a3a06cf22cd809746f27330028fe44afc56e92906c13994f4072959019fd. Esportare P1_E08 sulla p1 esatta indicata sopra. Usare in FINAL il percorso assoluto del campionatore modificato con digest indicato in final-pins.json. I comandi esemplificano il confronto fra originale e finale. Per l'intermedia sostituire FINAL con l'artefatto archiviato del primo tentativo.
* Conservare i digest degli input e verificare la corrispondenza delle modifiche condivise nelle due immagini. Il flag icount del lanciatore è 3. Gli orari applicativi sono dettati da cases.sh. Le identità di generazione e gli eventi grezzi possono cambiare. Il confronto dei valori esclude il digest del grezzo.

~~~sh
bash run.sh refo
bash run.sh reff "$FINAL"
python3 -B reduce.py refo > replay-stock.json
python3 -B reduce.py reff > replay-final.json
python3 -B compare.py replay-stock.json replay-final.json input-refo/pins.json input-reff/pins.json | cmp - comparison.json
python3 -B link.py "$SNAPSHOTS" replay-stock.json | cmp - link.json
~~~

Prima della serie, un controllo di composizione si è arrestato perché revival-state contiene più riferimenti a mountinfo. Il primo avvio si è arrestato sul segnaposto di rete QK. Rimossa la configurazione IP superflua. La prima verifica su sei casi concorda con il sottoinsieme della serie estesa. Nella prima replica del file finale, dopo il completamento ed export del guest, una modifica prematura del lanciatore esterno per parametrizzare la p1 ha interrotto la sola rimozione dell'input. Il confronto usa un successivo avvio con lanciatore immutato fino all'uscita. I risultati precedenti restano distinti nell'archivio locale.
