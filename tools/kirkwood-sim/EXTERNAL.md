# Verifica esterna di fase 5

Il [protocollo](HOLDOUT.md) è stato pubblicato a `1c57c802b7aef9337de46d08c19802807d19fdae` prima della riserva fisica. [SIM-05](PHASE5.md) può spiegare come la posizione di una lettura MAIN cambia il numero di poll. Manca una sequenza fisica con i relativi tempi. Restano fuori dal modello l'accumulo delle risposte SMB e la retroazione TCP. Per le misure di servizio si verifica invece il [riferimento aggregato K4](adapters/physical/calibrate.py). Tutte le acquisizioni di B in questa pagina sono esterne alla taratura.

## Controllo retrospettivo

Le [14 finestre](examples/k5/exchange/retrospective/import.json) di `pause-02` sostituiscono le 14 di `pause-01`. Coincidono le chiavi, tutti i campi precedenti e l'impronta del file TCP. Le 24 osservazioni TCP appartengono alle dodici finestre miste, sei coppie. Due GET isolati da 25 s restano nel rapporto d'importazione. Ciascun GET misto dura 60 s. Per r1-3 B ha registrato `cold_start=false`, 399 pagine NFS già residenti e nessuna conferma di cache calda. La finestra è inclusa come previsto.

**La pausa massima scende in tutte le sei coppie.** Le differenze appaiate di 256 KiB meno 8 MiB vanno da −8,90 a −7,20 s con NFS limitato e da −11,90 a −10,90 s con NFS libero. Il riferimento prevede parità fra le taglie. Sono sei pareggi previsti smentiti, distinti dalle inversioni di segno. Le durate riguardano il massimo fra attesa iniziale del file, intervalli di crescita e pausa finale nella finestra. Il primo READ è una grandezza diversa.

| NFS | READ | Pausa osservata min / mediana / max, s | Previsione K4, s | Errore assoluto medio, s | MAPE IRQ/s | MAPE poll/s |
|---|---:|---:|---:|---:|---:|---:|
| 8 MiB/s | 8 MiB | 8,30 / 9,10 / 10,10 | 8,50 | 0,80 | 12,57% | 7,70% |
| 8 MiB/s | 256 KiB | 1,10 / 1,20 / 1,60 | 8,50 | 7,20 | 11,15% | 6,93% |
| Libero | 8 MiB | 14,00 / 14,00 / 14,20 | 13,50 | 0,57 | 15,57% | 9,25% |
| Libero | 256 KiB | 2,30 / 2,70 / 3,10 | 13,50 | 10,80 | 24,44% | 15,11% |

I [punteggi completi](examples/k5/exchange/retrospective/scores.tsv) comprendono tre osservazioni per cella. Con NFS a 8 MiB/s il segno del confronto di IRQ/s e poll/s è errato in una coppia su tre per ciascuna metrica. Con NFS libero il segno è corretto in tutte e tre, anche se l'errore percentuale medio assoluto degli IRQ/s arriva al 24,44%. Per il throughput SMB con NFS libero il modello a 8 MiB sbaglia di appena 1,37 B/s sulla media degli errori assoluti. A 256 KiB sbaglia di 145.637 B/s. Questi scarti descrivono le repliche disponibili e non sono limiti probabilistici della C2.

## Orologi e metodo

- Le mediane K4 sono ricalcolate soltanto dal gruppo MAC train a freddo per C2 e offerta NFS corrispondente. L'identità storica del kernel è il digest di zImage, quella della sessione corrente è il digest di `.notes`. Il [controllo di B](https://github.com/LoreXaI/Revival-OS/blob/ae2b47e6cb6abc49f2306351bc0dcc47e77dab10/docs/evidence/v1.91-rc1/tools/smb-datapath/provider/c2.md) documenta la corrispondenza. Le richieste negoziate e osservate devono arrivare al limite previsto.
- I tassi di IRQ 30, poll e frame MAC trasmessi usano le due letture Ethernet di uptime NAS, a passi di 10 ms. I primi due sono stimati a posteriori condizionando il riferimento ai frame osservati. IRQ 35, IRQ 37, CPU e settori usano invece gli estremi dei rispettivi snapshot NAS. Gli estremi CPU ed Ethernet differiscono in tutte le 14 finestre. Si omette la frazione softirq condizionata ai frame. CPU/MiB resta assente perché l'intervallo applicativo è su un altro clock.
- I byte SMB e NFS verificati sono divisi per la durata utile. Dalle stime restano esclusi 1.835.008 byte SMB successivi al termine della prima serie. Le copie SMB sono censurate alla scadenza prevista. Per la dashboard si usa il rango superiore, con 20 osservazioni per finestra mista. Il p99 coincide quindi con il massimo.
- Ogni riga dei punteggi ha unità indicate dal nome della metrica. MAE è la media degli scarti assoluti. MAPE considera soltanto osservazioni positive, contate in `n_relative`. Le colonne delle coppie sono ripetute sulle due righe READ per facilitarne la lettura. Contarle una volta sola per metrica e carico. Le differenze indicano sempre 256 KiB meno 8 MiB.

## Geometria osservata separatamente

Il [campione di B](https://github.com/LoreXaI/Revival-OS/blob/ae2b47e6cb6abc49f2306351bc0dcc47e77dab10/docs/evidence/v1.91-rc1/smb-server-data/k5-physical/threshold-wire.json) comprende tre GET da 16 MiB con osservazione del framing. I test di prestazione sono separati. Sommando 80 B a ogni risposta piena si ottengono 170 messaggi da 98.384 B con READ 96 KiB, 136 da 122.960 B con READ 120 KiB e 128 da 131.152 B con READ 128 KiB. Nei primi due casi il residuo del file è 65.536 B e il messaggio finale misura 65.616 B. Nel terzo caso il file termina senza residuo.

Solo per il profilo [stream96 software](https://github.com/LoreXaI/Revival-OS/blob/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/smb-arm926-read.md) un messaggio da 131.152 B si scomporrebbe in 98.304 B e 32.848 B. Questa coda interna è calcolata. La soglia del backend stock non attiva da sola stream96. Gather ha una propria strumentazione. Le dimensioni osservate e gli IRQ globali CESA non identificano il provider del singolo messaggio.
