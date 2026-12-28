# SIM-07C · G6 · La posizione segue il credito o la scrittura?

## Previsioni prima dell'avvio

[Il controllo G5](CREDIT.md) ha spostato le copie al variare del credito. Manteniamo il lettore nativo QK-TCP, 12 scritture da 65.536 B a 4 MiB/s nominali e il ponte isolato a 100 Mbit/s. Usiamo una sola coppia di guest ARM926 su Linux 6.12.119. In ciascun verso incrociamo tre MSS effettivi con quattro richieste SO_RCVBUF (12, 16, 24 KiB e 1 MiB) e tre condizioni, una connessione nuova per cella. In totale 72 casi. Stesso ordine nei due versi. I guest condividono l'avvio per tutto il lotto. Riferimento del simulatore 9267d3d, Metodo 1.1.

| MSS effettivo in B | Segmenti pieni per scrittura allineata | Lunghezza finale prevista in B |
|---:|---:|---:|
| 1.448 | 45 | 376 |
| 1.200 | 54 | 736 |
| 1.024 | 64 | 1.024 |

Impostiamo TCP_MAXSEG sul ricevitore prima di listen con 12 B aggiuntivi per le opzioni timestamp. Verificare annuncio SYN-ACK, MSS del mittente all'inizio e alla fine e massimo payload effettivamente visto. La coda teorica presuppone che non vi siano ulteriori tagli o aggregazioni. Se la divisione è esatta la coda è un segmento intero.

1. Lettore pronto, senza interventi né pausa del produttore. Ci aspettiamo avanzamento e nessuna finestra nulla dopo il terzo blocco. Registrare anche le eventuali repliche spontanee.
2. Lettore fermo per 150 ms dopo la terza consegna, senza interventi sul ponte. Attendiamo la pausa massima 3→4. Con i tre buffer ridotti prevediamo chiusura e riapertura del credito, con il primo ACK a finestra zero a byte crescenti all'aumentare del buffer per ciascun MSS e verso. Con il buffer ampio attendiamo minore pressione. Dove avviene una replica prevediamo fine sul bordo destro dell'ultimo ACK uscito dal ponte prima della riemissione, prima dello zero e distinta dalla fine di scrittura. Controllare separatamente il primo bordo di replica al variare del buffer e la presenza di DSACK.
3. Lettore pronto, pausa extra di 100 ms del produttore dopo la quarta scrittura e trattenimento per 60 ms del primo ACK che la copre, come in G. Se compare una replica attendiamo una fine a 262.144 B e la lunghezza in tabella, dopo l'ingresso e prima del rilascio dell'ACK sul ponte. Attendiamo DSACK e pausa massima 4→5. A 1.024 B una copia piena può seguire entrambi i meccanismi. Confrontare la posizione rispetto ai due bordi senza forzare l'esclusività se coincidono.

Mantenere gli stessi controlli di integrità e contabilità fra TCP e ponte. Verificare timeout, RTO, scarti del ponte e dei guest. Non escludere i casi contrari né contare l'assenza di repliche come conferma della loro posizione. Nessuna previsione di frequenza, misura dei timer interni o deduzione sul NAS. I tempi delle consegne e del ponte appartengono a clock differenti.

## Risultati

I due guest hanno consegnato 864 blocchi integri su 72 connessioni. MSS annunciati 1.460, 1.212 e 1.036 B. TCP_INFO a inizio e fine trasferimento e massimo payload sul ponte concordano con i tre valori effettivi. Nessun RTO, scarto del ponte o RX, arrivo fuori ordine contato al ricevitore o timeout del banco. Primo ritorno positivo entro 7,101 ms e primo blocco completo entro 13,061 ms. Nessuna pausa ≥500 ms.

| Intervento | Connessioni con replica | Ripetizioni | Fine sul credito | Fine sulla scrittura | DSACK successivo |
|---|---:|---:|---:|---:|---:|
| Lettore pronto | 0/24 | 0 | – | – | – |
| Lettore fermo | 18/24 | 26 | 26 | 0 | 26 |
| ACK trattenuto | 20/24 | 20 | 0 | 20 | 20 |

**Quando il lettore si ferma**, tutte le copie sono segmenti pieni. Il bordo destro era già visibile prima dell'originale. Le copie precedono il primo ACK a finestra nulla, seguito da riapertura nei 18 casi con buffer ridotto. La prima chiusura e la prima fine ripetuta si spostano entrambe verso byte crescenti aumentando il buffer in tutti i sei confronti per verso e MSS. Il buffer ampio non produce ripetizioni, pur totalizzando 18 incrementi del contatore globale delle sonde su sei casi. La pausa massima inclusa la prima consegna cade tra 3 e 4 in tutti i 24 casi, 151,844–171,201 ms. Il sonno effettivo varia da 150,224 a 160,210 ms.

| MSS in B | Prima chiusura per richieste 12 / 16 / 24 KiB in B | Copie a credito pieno | Repliche con ACK trattenuto | Dimensione con ACK trattenuto |
|---:|---:|---:|---:|---:|
| 1.448 | 215.432 / 221.224 / 232.808 | 9 | 6 | 376 B |
| 1.200 | 212.208 / 217.008 / 227.808 | 8 | 6 | 736 B |
| 1.024 | 209.920 / 214.016 / 223.232 | 9 | 8 | 1.024 B |

**Quando il ponte trattiene l'ACK**, tutte le repliche avvengono fra ingresso e rilascio del primo ACK che copre 262.144 B e terminano esattamente a quel confine. La trattenuta osservata dura 60,098–61,081 ms sul clock del ponte. La pausa maggiore è sempre fra 4 e 5, 105,516–119,996 ms, con i 100 ms aggiunti alla cadenza. La condizione combina pausa del produttore e ritardo dell'ACK. Manca un controllo con la sola pausa in questo lotto. Con MSS 1.024 la sola lunghezza confonde i due meccanismi. La posizione rispetto al credito e alla scrittura li distingue in questa prova.

**Contrasto esplorativo per i timer.** Nei quattro casi senza replica con ACK trattenuto il precedente ACK cumulativo lascia un solo segmento fino al quarto confine, di 376 o 736 B. In ciascuno dei venti casi con più segmenti residui il mittente ripete la coda. Contiamo i segmenti distinti osservati sul ponte fra quei due avanzamenti. La separazione è emersa dopo la prova. Non conosciamo il conteggio interno del kernel né il timer effettivamente programmato. I risultati non attribuiscono le 526 ritrasmissioni del NAS a uno dei due meccanismi.

## Verifica senza avvii

Dalla radice del simulatore, con MSS_JSON che indica l'estratto pubblico, il replay usa solo Python.

```sh
python3 -B -m unittest sim07c.test_mss
python3 -B - "$MSS_JSON" <<'PY'
import json, sys
from pathlib import Path
from sim07c.mss import report
r = report(json.loads(Path(sys.argv[1]).read_bytes()))
print(json.dumps({k:v for k,v in r.items() if k != "rows"}, indent=2))
PY
```

La fonte privata `sim-07c/mss-g6/guest.jsonl` ha SHA-256 `c2ddd5cb69946383f4154d44d3b8b8945c8e84575a6fb9818c1b51f5db13e3e0`. La trasformazione `extract(work)` usa quella directory e il suo `sources.json`. L'estratto `mss.json`, serializzato come in G2, ha SHA-256 `4e900fa63ed1f4d667be6c99026b952a714a8b8b43ffee46f3e2e127c5a3100f`. Il campo `sources.plan` identifica il testo fino a prima della sezione Risultati, esclusa la riga bianca di separazione.

Il costruttore `build(lab,work)` estende in privato l'endpoint G4. La raccolta `acquire(lab,work)` riusa il ponte G4 con l'ordine di `plan()`. Per ogni MSS, una copia in memoria del riduttore QK-TCP con sorgente vincolata a impronta cambia solo il valore atteso nel controllo dell'MSS. Restano attive le verifiche di dose e byte ripetuti. Il replay ricontrolla il totale dagli istogrammi e dagli intervalli. Le unità degli ACK e delle copie seguono G4. Per il residuo prima della trattenuta si conservano sequenza relativa e lunghezza in byte dei segmenti. I tempi del ponte non sono sottraibili ai tempi del lettore.
