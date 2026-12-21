# SATA-02 · quando la notifica precede il cambio di stato

La prima indicazione di accesso può arrivare prima della rotazione. Se il primo comando ATA trova standby e aggiorna la cache, la visita programmata subito dopo può riusare quel dato. Nella matrice originale il ritardo aggiunto al riscontro effettivo arriva a 30 s. Un caso aggiuntivo arriva a 45 s. Sono confronti sintetici, con tempi dell'I/O imposti e senza misure su hardware.

## Riproduzione

Dalla cartella sata con Python 3.10 o successivo, senza dipendenze esterne.

    python3 -B -m unittest -v test_sata test_latency
    python3 -B latency.py > latency.csv
    python3 -B latency.py --witnesses > witnesses.json

La matrice riprende tutti i 17 scenari di sata.sweep con 10 fasi del carico, 7 fasi cron e 2 etichette del bus. Le etichette 7042 e soc ripetono lo stesso modello. Ogni scenario conta 140 posizioni per politica. Il carico quieto e alcuni guasti hanno fasi ripetute. Non interpretare le frequenze come probabilità. I due riferimenti sono invarianti rispetto al dispatch. Ogni riga oneshot indica invece il tempo ipotizzato fra la richiesta e il consumatore. Le 102 righe del prospetto derivano da 14.280 esecuzioni logiche. Nessun adattamento dei coefficienti.

## Riscontro ATA contro light30

| Dispatch ms | Anticipi | Pari | Ritardi | Sfuggiti a entrambi | Ritardo aggiunto massimo ms | Consegne |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 1978 | 24 | 98 | 30000 | 560 |
| 1 | 174 | 1826 | 2 | 98 | 29999 | 458 |
| 20 | 364 | 1638 | 0 | 98 | 0 | 364 |
| 250 | 364 | 1638 | 0 | 98 | 0 | 364 |

Ogni riga considera 2.100 transizioni per indice nello stesso script. Le 98 sfuggite sono variazioni transitorie. I conteggi includono le variazioni silenti, la sostituzione con nuovo stato e i guasti. Per dispatch zero i 24 peggioramenti sono 14 in manutenzione, 8 in lettura MD e 2 NCQ. A 1 ms restano 2 NCQ. A 20 e 250 ms il risultato dipende dalla fase e dalla latenza fisica ipotizzata. I costi non sono latenze. Ognuna delle quattro righe include 2.240 callback modellati al netto del traffico estraneo opzionale. Si contano 12.406, 12.350, 12.334 e 12.302 comandi ATA. I costi per callback, per controllo e per consegna restano sconosciuti.

## Denominatori e orologi

Ogni colonna di ritardo ha N, mancanti, minimo, p50, p95 e massimo in millisecondi, ranghi arrotondati per eccesso sui soli valori disponibili. Nessun dato appare con zero osservazioni. I valori negativi del contrasto indicano anticipo.

- first misura dal primo issue R/W alla prima notifica elaborata o al primo incremento dei contatori R/W osservato per quella generazione. Su 980 script con R/W, 140 sostituzioni non consentono il riscontro. Il massimo tra gli altri è 30.001 ms con perdita.
- notice misura per singola richiesta il ritardo di consegna effettiva del suo evento. hint prende il minimo tra questa e il riscontro del relativo completamento. Sono 1.120 richieste R/W per riga della tabella, incluse le perdite. La seconda richiesta NCQ non riceve la notifica della prima. L'associazione per richiesta è effettuabile solo conoscendo lo script. Il contatore cumulativo sul sistema non certifica quale singola richiesta sia terminata.
- done misura dall'issue al completamento imposto, inclusa la coda NCQ da 31 s. seen misura dal completamento alla lettura del relativo incremento. Il massimo per una singola richiesta senza notifica può raggiungere 60.001 ms sommando il suo tempo fino al completamento e la sua attesa residua. Non sommare i massimi delle colonne.
- probe misura dall'issue alla prima interrogazione ATA riuscita sulla stessa generazione, anche quando questa vede ancora standby. confirmed misura da ogni cambio fisico nascosto alla prima risposta ATA coerente prima del cambio successivo sulla stessa generazione. vs_light sottrae il ritardo di light30 per la medesima transizione solo dove entrambi hanno una risposta. newly_seen, newly_missed e both_missed conservano le differenze di copertura.
- In assenza di errori o salti, con orologi ideali e scadenza indipendente a 60 s, un cambiamento persistente su disco stabile ottiene riscontro entro 60 s. Il massimo osservato per oneshot e light30 nella griglia con guasti è 89.999 ms per una transizione, 90.000 ms fra risposte. Mancate letture consecutive non hanno un limite finito senza ipotesi di successo.

## Causalità e contesa

witnesses.json aggiunge cinque casi per ciascun dispatch d, esclusi dal prospetto principale. In ogni coppia gli stessi eventi fisici avvengono nei due rami. Il loro posizionamento dipende da d per costruire un controesempio a ciascuna latenza. Non confrontare i quattro casi come variazioni di un solo fattore.

- early porta l'issue a 29.999−d, la notifica a 29.999, la rotazione al secondo 30 insieme a cron e termica, il completamento a 30.500 ms. Solo light30 osserva la rotazione a 30 s. oneshot usa la lettura anticipata di standby e ricontrolla a 60 s. In common_skip la mancata visita al secondo 30 è comune a entrambi e cancella il contrasto.
- long_inflight porta il cron e la rotazione a 15 s, con notifica un millisecondo prima. La visita termica leggera a 30 s non vede il completamento, imposto a 45 s. La verifica a 60 s conferma il nuovo stato, 45 s dopo light30. Questo ritardo aggiunto è un controesempio, senza pretesa di massimo universale.
- deadline conferma a 60 s anche con evento precoce perché la scadenza è obbligatoria. In blocked_deadline il solo ramo con notifica perde per ipotesi la visita del secondo 60 e conferma al secondo 90. I 30 s aggiuntivi dipendono dal salto imposto. Il modello non misura tempi di lock, probabilità di conflitto o durata del lavoro. Non attribuire la contesa al driver.

qk_first.c filtra disco, diskseq e REQ_OP_READ/WRITE dopo il conteggio globale. I bio MD e i completamenti di diagnostica hanno un perimetro separato. Il prototipo ARM926 a un core si stacca dopo la consegna di entrambe le notifiche su due dischi e non interroga ATA. sata.py tratta invece un bersaglio riarmabile dopo conferma standby e conteggia i callback sull'intero intervallo. La parità riguarda il filtro R/W. I risultati non autorizzano a trasferire costi, tempi o copertura fra i due programmi.
