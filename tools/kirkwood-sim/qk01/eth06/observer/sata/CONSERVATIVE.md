# SATA-02 · mantenere i controlli previsti dopo una notifica

Questo esperimento opzionale preserva le osservazioni di light30 e consente verifiche aggiuntive. Una risposta anticipata di standby lascia intatte la scadenza precedente e la fotografia dei contatori del controllo periodico. La visita seguente rilegge le richieste in corso e gli incrementi R/W. Se il controllo originario non avrebbe interrogato ATA e c'è ancora una notifica da verificare, si aggiunge una richiesta. L'osservazione resta pendente con I/O in corso e dopo un errore. Solo la risposta standby a coda vuota permette di riarmare. Le risposte aggiuntive servono a rilevare lo stato. Non sostituiscono le protezioni, la validazione della cache o l'autorizzazione SMART.

Gli input e il calendario di light30 sono gli stessi della prova [sulla latenza](LATENCY.md). Il riferimento continua sempre ad avanzare indipendentemente da eventuali verifiche extra. Le verifiche non consumano tempo nel modello, non alterano lo stato fisico e non interferiscono con la presa dei lock. Per costruzione, ogni risposta originaria rimane disponibile in queste condizioni. La griglia verifica tale vincolo e permette di contare le operazioni supplementari. Non è una misura indipendente della probabilità di successo o una dimostrazione di ammissibilità sul sistema reale.

| Dispatch ms | Conferme anticipate | Invariate | Entrambi senza conferma | Comandi ATA aggiuntivi | Visite extra | Riletture alle visite originali |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 16 | 1986 | 98 | 548 | 416 | 1704 |
| 1 | 232 | 1770 | 98 | 564 | 432 | 1704 |
| 20 | 510 | 1492 | 98 | 692 | 560 | 1704 |
| 250 | 510 | 1492 | 98 | 692 | 560 | 1424 |

La base per riga è 2.380 script, 2.100 cambi e 11.966 verifiche ATA. Ciascuna riga aggiunge anche 2.240 callback e 560 consegne, prima dell'eventuale traffico esterno. Le colonne inflight e delta contano le riletture periodiche che trovano le rispettive condizioni. Possono sovrapporsi. Un comando extra può cadere in una visita già prevista. Non sommare tempi di operazioni sovrapposte né trasformare questi conteggi in CPU risparmiata.

Nei quattro controesempi long_inflight la verifica extra al millisecondo 14.999 restituisce standby. I controlli regolari a 15 e 30 s vedono una richiesta ancora in corso, quello a 60 s legge il completamento avvenuto al secondo 45. La rotazione è già confermata al secondo 15. Il ritardo aggiunto di 45 s del primo modello scompare. In blocked_deadline il solo ramo sperimentale manca per ipotesi il controllo al secondo 60 e arriva ancora 30 s dopo il riferimento. La separazione delle cache non garantisce l'accesso al lock. Un'implementazione dovrebbe riservare tempo al calendario originario e dimostrare assenza di interferenza, copertura delle generazioni e gestione degli errori. Le richieste R/W dello script sono la sola fonte del conteggio in corso. L'equivalenza con i contatori reali e i percorsi diagnostici resta da verificare.

Riprodurre dalla cartella sata con Python 3.10 o successivo.

    python3 -B -m unittest -v test_conservative
    python3 -B conservative.py | cmp - conservative.csv
    python3 -B conservative.py --controls | cmp - controls.csv
