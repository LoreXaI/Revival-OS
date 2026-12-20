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

La [replica bilanciata di B](https://github.com/LoreXaI/Revival-OS/blob/5fc315f0f9c0e619e512fcfbd22941d65b9c92d3/docs/evidence/v1.91-rc1/smb-k5-physical.md) misura 2,500 e 2,576 MiB/s SMB a 120 KiB contro 1,160 e 1,175 MiB/s a 128 KiB con NFS libero. L'ordine delle taglie si inverte fra le due coppie, il vantaggio osservato rimane. Sono due repliche esterne al confronto primario. La configurazione di produzione resta invariata.

## Verifica prospettica su quattro nuove finestre

**La pausa massima si riduce di 7,00 s con NFS limitato e di 13,40 s con NFS libero. Il throughput SMB cambia in direzioni opposte.** Il codice per la valutazione era già fissato a `5a8ebd66f9b23cf487c33c128cbf4c6cab9c24cd`. L'esecuzione dal suo archivio Git e quella dal ramo aggiornato producono gli stessi byte. [Importazione della riserva](examples/k5/exchange/prospective/import.json) · [Punteggi per metrica](examples/k5/exchange/prospective/scores.tsv) · [Acquisizioni B](https://github.com/LoreXaI/Revival-OS/tree/a5e7acba405c4e00af4efe4fa7a882d64c572b1e/docs/evidence/v1.91-rc1/k5-exchange/validation-01)

| Finestra in ordine di prova | NFS | READ | SMB MiB/s | Pausa max s | Previsione K4 s | Scarto assoluto s | Errore IRQ/s | Errore poll/s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| r3-1 | 8 MiB/s | 256 KiB | 1,946 | 1,70 | 8,50 | 6,80 | 0,49% | 1,78% |
| r3-2 | 8 MiB/s | 8 MiB | 2,400 | 8,70 | 8,50 | 0,20 | 9,57% | 4,97% |
| r3-3 | Libero | 8 MiB | 1,067 | 14,10 | 13,50 | 0,60 | 10,06% | 5,19% |
| r3-4 | Libero | 256 KiB | 1,208 | 0,70 | 13,50 | 12,80 | 7,22% | 4,49% |

La somma SMB più NFS diminuisce di 0,404 MiB/s a NFS limitato e di 0,892 MiB/s a NFS libero, dove il calo NFS supera il guadagno SMB.

Il controllo aggregato prevede due pareggi sulle pause. Le due riduzioni osservate sono entrambe fuori dagli intervalli empirici della prima serie. Per IRQ/s e poll/s riproduce il segno delle due coppie, con limiti evidenti nell'ampiezza. Per esempio con NFS limitato prevede +0,46 IRQ/s contro +59,21 osservati. Con NFS libero sia IRQ/s sia poll/s scendono quando si riduce READ, mentre nel caso limitato salgono. Un conteggio IRQ da solo non spiega la pausa. Non si può ancora verificare il riarmo di SIM-05 con C0.

Ogni cella contiene una sola osservazione. Minimo, mediana e massimo coincidono, senza stima della variabilità futura. In r3-2 erano residenti 564 pagine NFS su 196.608. In r3-4 la CPU ricostruita dai tick supera di 15 ms l'intervallo stimato e `cpu_ns` rimane nullo. Il contatore `tx_bytes` regredisce. Non si presume un avvolgimento e non si usa quel delta. I frame MAC provengono da `good_frames_sent`. I byte utili provengono dai protocolli, con verifica d'integrità ed esclusione di 262.144 B SMB oltre la scadenza. La dashboard fornisce 80 campioni. La riserva verifica la ripetibilità temporale su questo esemplare. Nessuna modifica al massimo READ di produzione.

### Registro congiunto e controllo del 7042

Il [registro ricostruito](examples/k5/exchange/bench.json) tiene distinti i cinque lotti nell'ordine s1, s2, s5, s4, s3. Le 30 finestre complete non si sovrappongono negli intervalli applicativi, CPU ed Ethernet, ciascuno confrontato nel proprio dominio temporale. Le 46 osservazioni TCP e i 526 campioni dashboard restano collegati alle finestre. Il record aggiuntivo r4-0 registra l'arresto SSH 255 prima del trasferimento e non ha un intervallo utile. Le due prove SSH successive, RX e bidirezionale, conservano il proprio protocollo. Le loro quantità non entrano nei confronti SMB.

Su **30 finestre su 30** il delta dei settori letti sull'array coincide con la somma dei due membri. Questo è un controllo di coerenza dei contatori a MD inattivo. Non sommare livello logico e fisico. I settori sono da 512 B e i membri non identificano prese o baie. Per il 7042, IRQ 35 diviso per la durata degli snapshot NAS nella riserva dà 70,5 e 62,5 IRQ/s a NFS limitato e 185,2 e 184,8 IRQ/s a NFS libero, nell'ordine della tabella. Nell'ultima coppia la pausa cambia di 13,40 s mentre il tasso SATA varia di meno di 1 IRQ/s. Questo confronto non misura la durata degli interrupt o la contesa DMA. Il profilo rimane 0/0, NCQ 31, SoC privo di binding. Nessuna promozione delle modifiche SATA.

### Riproduzione

Da `tools/kirkwood-sim` in un clone con gli oggetti dei rami Ethernet e Samba. I comandi leggono solo oggetti Git locali e scrivono in una directory nuova. I file della riserva e della prima serie sono confrontabili byte per byte con quelli pubblicati. Il registro conserva uno SHA di origine per lotto. I 77 test sono passati. La revisione indipendente ha ricalcolato le 64 righe dei due TSV e verificato i 31 record del registro.

```bash
set -eu
OUT=$(mktemp -d)
P=e93668261af071cc322365a92c9d3cbd47ee5a0e
T=ae3a9b3130222e4286f6b52367b559936666db6f
R=d467aa54dcf4077787d79926fd455dedab116bfe
X=d4848a20a13b3d57e48633e4811cefefef8dd5e4
V=a5e7acba405c4e00af4efe4fa7a882d64c572b1e
python3 -B -m unittest discover
python3 -B -m adapters.holdout "$P" pause-02 "$OUT/retrospective"
python3 -B -m adapters.holdout "$V" validation-01 "$OUT/prospective"
python3 -B -m adapters.bench_audit "$P:pause-02" "$T:threshold-01" \
  "$R:threshold-replicate-01" "$X:rx-01" "$V:validation-01" > "$OUT/bench.json"
diff -r examples/k5/exchange/retrospective "$OUT/retrospective"
diff -r examples/k5/exchange/prospective "$OUT/prospective"
cmp examples/k5/exchange/bench.json "$OUT/bench.json"
```
