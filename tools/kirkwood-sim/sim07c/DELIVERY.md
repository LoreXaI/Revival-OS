# SIM-07C · G2 · Quale attesa raggiunge il lettore?

## Aspettative prima dei nuovi avvii

[Il piano G](PLAN.md) osserva la ricomparsa dei byte sul ponte. La ricezione da parte del processo rimane distinta. G2 aggiunge un solo incontro di due guest ARM926 isolati e due letture del clock monotono per blocco ricevuto. Stessi 18 casi, ordine, direzioni e interventi di G. I risultati si giudicano separatamente. La strumentazione e il nuovo avvio possono cambiare la replica spontanea.

- Verificare 12 blocchi da 65.536 B in ordine e integri per connessione, primo ritorno positivo di recv e completamento del blocco. Gli istanti sono relativi all'avvio del trasferimento locale dopo accept. Il primo ritorno positivo può consegnare insieme più byte. Nessun allineamento con il clock host.
- A parità di verso ci aspettiamo che almeno lo scarto interno e la coda condivisa aumentino il tempo fra fine del terzo e fine del quarto blocco oltre entrambi i riferimenti di inizio e fine. Verificare separatamente il tempo dentro al quarto, dal primo ritorno positivo al completamento. Il ritardo lungo può lasciare completare la copia prima del rientro dell'originale. Il sorpasso breve non richiede una nuova emissione.
- L'ACK ritardato viene trattenuto dopo la copertura del quarto blocco. Non ci aspettiamo che basti a portare il suo completamento oltre la pausa 4→5. Prevediamo la massima pausa fra 4 e 5 anche nei casi con recupero, per i 100 ms aggiunti alla cadenza nominale di 15,625 ms. Confrontare anche il tratto 3→5 e la massima pausa inclusa la prima consegna. L'avvio e ogni pausa ≥500 ms restano nel conteggio.
- Conservare ritrasmissioni inattese, violazioni delle previsioni, timeout e scarti di NIC. Se i contatori TCP e il ponte non concordano o i blocchi non sono integri fermarsi. Non trasferire al silicio una differenza fra due singole esposizioni.

## Riscontro sulla consegna

Una coppia di guest ARM926 QEMU VersatilePB con Linux 6.12.119 e rtl8139 ha completato 18 connessioni e 216 blocchi integri. Nessun RTO o scarto RX segnalato negli endpoint. I byte ripetuti e il numero di ripetizioni coincidono fra ponte e mittente. I primi ritorni positivi cadono entro 3,123 ms e il primo completamento entro 7,552 ms dall'inizio del ciclo locale. La pausa massima comprende anche l'avvio nel confronto. In tutti i casi vince il tratto 4→5 con 107,540–119,371 ms. Nessuna pausa ≥500 ms.

I valori seguenti sono in ms sul clock del lettore, arrotondati solo in tabella. Ogni coppia riporta prima il mittente 0, poi il mittente 1. Le colonne con frecce confrontano le **fini** dei blocchi. La colonna interna al quarto parte dal primo ritorno positivo del quarto, che può anche consegnarlo per intero.

| Condizione | Ritrasmissioni per verso | 3→4 | Dentro il quarto | 4→5 | 3→5 |
|---|---:|---:|---:|---:|---:|
| Inizio | 0 | 19,340 / 10,607 | 0,000 / 4,897 | 109,706 / 119,371 | 129,046 / 129,978 |
| Scarto interno | 1 | 11,503 / 21,573 | 6,959 / 4,747 | 118,860 / 108,560 | 130,363 / 130,133 |
| Sorpasso breve | 0 | 19,827 / 19,985 | 4,624 / 5,496 | 110,155 / 110,228 | 129,982 / 130,213 |
| Ritardo lungo | 1 | 21,445 / 20,706 | 6,850 / 2,312 | 108,645 / 109,273 | 130,090 / 129,979 |
| ACK trattenuto | 1 | 20,470 / 19,924 | 1,390 / 4,986 | 109,498 / 109,969 | 129,968 / 129,893 |
| Uscita separata | 0 | 20,241 / 19,883 | 5,309 / 4,747 | 109,971 / 110,000 | 130,212 / 129,883 |
| Fase separata | 0 | 19,894 / 19,859 | 4,291 / 4,868 | 110,251 / 109,985 | 130,145 / 129,844 |
| Coda condivisa | 9 | 22,388 / 22,444 | 7,257 / 7,359 | 108,193 / 107,540 | 130,581 / 129,984 |
| Fine | 0 | 19,750 / 20,226 | 5,661 / 4,574 | 109,823 / 110,231 | 129,573 / 130,457 |

**La previsione sullo scarto isolato fallisce in un verso.** Il segmento di 1.448 B torna in entrambi i versi senza DSACK. Solo col mittente 1 il tratto 3→4 supera entrambi i riferimenti. Solo col mittente 0 la durata interna al quarto supera entrambi. Nel verso 0 persino i due controlli di separazione senza recupero superano entrambi i riferimenti sul tratto 3→4. Questo criterio da solo non identifica una ritrasmissione.

**L'effetto della coda cambia con l'intervallo osservato.** Nei tre casi con concorrente passano tutte le 16 trame sintetiche. Con uscita e fase condivise il ponte scarta 9 trame dati per verso e il TCP ripete 13.032 B, senza DSACK. Sia 3→4 sia la durata interna al quarto superano entrambi i riferimenti e i due controlli di separazione in entrambi i versi. Sul tratto 3→5 il vantaggio temporale dei controlli si riduce. Con il mittente 1 perfino il riferimento finale dura più della condizione con nove recuperi. I rilasci successivi sono programmati su tempi assoluti. Un completamento tardivo può accorciare l'intervallo fino al prossimo senza spostarlo di altrettanto.

Con sorpasso breve si osserva un arrivo fuori ordine per verso senza ripetizioni. Con ritardo lungo si osservano 1.448 B ripetuti e un DSACK per verso. Con ACK trattenuto sono 376 B, un DSACK e un incremento del contatore globale delle sonde per verso. Il banco di G2 non sincronizza il clock del ponte e quello dei lettori. L'istante di ritorno da recv include il tempo di servizio del processo e la granularità delle letture. Non identifica quale copia sia arrivata per prima alla scheda. Ritardi di rilascio del ponte fino a 3,560 ms, un solo caso per condizione e ordine fisso sconsigliano di attribuire i piccoli scarti al solo recupero TCP. Nessuna stima della latenza fisica, delle READ SMB o del peso del recupero nelle pause da 500 ms.

## Verifica senza avvii

Dalla radice del simulatore, con la variabile DELIVERY che indica l'estratto pubblico, il replay è locale.

```sh
python3 -B -m unittest sim07c.test_delivery
python3 -B - "$DELIVERY" <<'PY'
import json, sys
from pathlib import Path
from sim07c.delivery import report
print(json.dumps(report(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
PY
```

La fonte privata è `sim-07c/delivery-g2/guest.jsonl`, SHA-256 `c702c059fd38928632fdd6862ec3a7abd9ad271827e2495d2e6ff8b62dee3492`. La trasformazione `extract(work)` parte dalla sua directory con `sources.json` e dall'endpoint QK-TCP versionato. L'estratto `delivery.json` è il risultato di `json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)` con LF finale, SHA-256 `18a964460dcc8957fe4960866a4a92ef8f92f9d5441c014119d35a2794db9504`. Il campo `sources.plan` identifica il testo di questa pagina fino alla riga precedente la sezione dei riscontri, esclusa la riga bianca di separazione. Per ogni blocco si conservano istante del primo ritorno in ns, byte di quel ritorno e istante finale in ns. I contatori `rto` e `rx_errors` seguono l'ordine degli endpoint 0, 1. Le quattro colonne RX sono dropped, errors, missed e fifo. Il flag `clean` controlla solo queste esclusioni.

L'acquisizione privata usava `build(lab, work)` e `acquire(lab, work)` con ambiente QK-01, `PYTHONPATH=qk01`, radice locale degli ingressi come `lab` e directory nuova come `work`. Il primo copia solo l'endpoint trasformato e il manifesto degli ingressi, poi richiama il costruttore QK-TCP originale. Il secondo riusa il piano G e il suo ponte su socketpair. L'endpoint aggiunge fino a due letture del clock monotono per blocco, una sola se il primo ritorno è completo, e stampa dopo il trasferimento. Legge il conteggio RTO cumulativo a offset 240 di TCP_INFO, vincolato a questo kernel e al controllo della lunghezza. Le impronte della DTB con seme e dell'immagine ext4 descrivono questa acquisizione. Il replay non richiede una nuova immagine.
