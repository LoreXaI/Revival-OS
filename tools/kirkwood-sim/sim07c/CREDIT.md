# SIM-07C · G4 · Il lettore esaurisce davvero la finestra?

## Aspettative fissate prima dell'acquisizione

[La prova G2](DELIVERY.md) distingue la consegna locale dal recupero sul ponte. Qui togliamo la pausa del produttore e fermiamo il lettore subito dopo il terzo blocco. Stesso QK-TCP isolato, una sola nuova coppia di guest ARM926, 12 blocchi integri da 64 KiB, 4 MiB/s nominali e 100 Mbit/s sul ponte. Nessuna iniezione di traffico, scarto, sorpasso o ritardo di ACK. Due versi, due passate in ordine opposto sullo stesso avvio. In ciascun verso partire con buffer ampio e lettore pronto, ampio e fermo, ridotto e fermo, ridotto e pronto. Ripetere in ordine inverso. Una connessione nuova per condizione.

- Impostare SO_RCVBUF a 1 MiB o 16 KiB prima di listen. Verificare su socket accettato il valore effettivo, che può risentire dei limiti del kernel. Misurare il campo finestra sugli ACK del ricevente ed espandere con la scala negoziata, esclusi i SYN. Una disponibilità locale in byte e la finestra offerta al mittente sono osservabili diversi.
- Con lettore pronto ci aspettiamo avanzamento e nessuna finestra nulla persistente. Con arresto di 150 ms al lettore attendiamo una pausa 3→4 di almeno 150 ms, anche senza recupero. Esaminare la prima consegna, il residuo 3→4 sottratta la sospensione realmente trascorsa, la pausa massima compreso l'avvio e il conteggio ≥500 ms.
- Attendiamo almeno un ACK a finestra zero dopo la terza consegna cumulativa col buffer ridotto e il lettore fermo, seguito da riapertura. Anche il valore ampio può essere limitato e chiudersi. Prevediamo più byte confermati prima della prima chiusura col buffer ampio, oppure completamento senza chiusura. Confrontare dal terzo confine ACK fino a prima della copertura integrale. L'ACK dei primi tre blocchi non data il terzo recv.
- Non sono necessarie ritrasmissioni per la pausa del lettore. Conservare casi contrari e contatori senza cambiare la soglia. RTO o scarti NIC impediscono l'attribuzione pulita. Timeout del banco, contabilità incoerente fra TCP e ponte, letture incomplete o perdita introdotta dal ponte impediscono la qualifica. Non allineare i clock di guest e host. Nessuna proiezione sui casi SMB fisici.

## Risultati G4

Le 16 connessioni hanno consegnato 192 blocchi integri senza scarti del ponte o RX, timeout del banco, RTO, fuori ordine o pause ≥500 ms. I primi ritorni positivi restano entro 7,108 ms. Il primo blocco si completa entro 7,516 ms. Ogni riga riunisce due passate in ciascuno dei due versi sullo stesso avvio.

| Condizione | SO_RCVBUF effettivo in B | Minima finestra per caso in B | 3→4 in ms | Residuo dopo sonno in ms | Repliche totali |
|---|---:|---:|---:|---:|---:|
| Ampio, pronto | 360.448 | 250.776–262.140 | 10,010–20,285 | 10,010–20,285 | 0 |
| Ampio, fermo | 360.448 | 123.676–154.440 | 153,659–155,692 | 1,397–1,791 | 0 |
| Ridotto, pronto | 32.768 | 20.272–23.168 | 19,724–20,222 | 19,724–20,222 | 0 |
| Ridotto, fermo | 32.768 | 0 | 157,819–159,253 | 5,506–6,378 | 6 |

Il sonno effettivo di 152,059–153,901 ms produce la pausa massima 3→4 in 8/8 casi. Con buffer ampio si osservano tre incrementi del contatore globale delle sonde per connessione fermata, zero ripetizioni. Con buffer ridotto e lettore fermo compaiono 2, 1, 2, 1 ripetizioni nei quattro casi, altrettanti DSACK e incrementi del contatore delle sonde. Il contatore da solo non identifica l'azione su una sequenza. Il residuo contiene lavoro del lettore e consegna ulteriore, perciò non quantifica il solo costo TCP.

**Riscontro esplorativo G4.** Tutte e sei le copie di 1.448 B terminano sul bordo destro dell'ultimo ACK con finestra uscito dal ponte verso il mittente prima della ricomparsa dei byte. Ogni DSACK corrispondente arriva dopo il rilascio della copia. In ogni caso con ripetizioni compare poi un ACK a finestra zero al byte 221.224, esattamente 17 MSS oltre il terzo blocco. La riapertura compare 40,310–59,357 ms dopo al ponte. La finestra nulla viene osservata dopo le riemissioni. I sei segmenti pieni non sono la coda da 376 B della scrittura.

| Ultimo ACK in B | Finestra in B | Fine della copia in B | Occorrenze |
|---:|---:|---:|---:|
| 196.608 | 21.720 | 218.328 | 2 |
| 196.608 | 23.168 | 219.776 | 2 |
| 218.328 | 2.896 | 221.224 | 2 |

## G5 · Previsione fissata prima della coppia successiva

Cambiare solo la richiesta SO_RCVBUF tra 12, 16 e 24 KiB col lettore fermo. Stessa durata, geometria e guardie di G4, stesso codice di rilascio sul ponte. Due passate per verso in ordine diretto e inverso su una nuova coppia di guest. Il riferimento da 16 KiB permette di verificare la ripetibilità. Nessun obiettivo di frequenza.

1. Per ogni riemissione osservata prevediamo che la sua fine coincida esattamente con il bordo destro dell'ultimo ACK uscito dal ponte prima della riemissione, calcolato come avanzamento cumulativo più finestra espansa. Confrontare anche il limite alternativo della scrittura. Contare tutte le eccezioni. Un caso senza copie non conferma questa previsione.
2. A ogni verso e passata, prevediamo che aumentando il buffer il primo bordo a finestra zero oltre il terzo blocco si sposti verso byte crescenti, con 16 KiB come riferimento a 221.224 B. Dove si osservano copie, confrontare anche la fine della prima copia fra taglie nello stesso verso e passata. Se la chiusura o la copia mancano riportare la copertura. Una chiusura che precede la prima copia mette in discussione la sequenza di G4.
3. Conservare tutti i casi, gli altri recuperi e le differenze dai 17 MSS. Queste prove manipolano la disponibilità al lettore. Non misurano il credito contabilizzato dal kernel al momento della decisione di invio.

## Risultati G5

**La posizione si sposta in tutti e quattro i confronti per verso e passata.** La prima copia si sposta con il limite di credito osservato. Le 15 ripetizioni su 12 connessioni terminano tutte sul bordo previsto, nessuna sul limite del blocco. Ogni ripetizione copre 1.448 B e precede la prima finestra nulla, con DSACK corrispondente successivo. Nessun arrivo fuori ordine contato al ricevitore, RTO, scarto RX, scarto del ponte o timeout del banco. I 144 blocchi sono integri.

| SO_RCVBUF richiesto | Effettivo in B | Prima copia, fine in B | MSS oltre il terzo blocco | Primo ACK a finestra zero in B | Ripetizioni | Residuo 3→4 in ms |
|---|---:|---:|---:|---:|---:|---:|
| 12 KiB | 24.576 | 212.536 | 11 | 215.432 | 7 | 6,991–9,389 |
| 16 KiB | 32.768 | 219.776 | 16 | 221.224 | 4 | 5,695–6,119 |
| 24 KiB | 49.152 | 232.808 | 25 | 232.808 | 4 | 4,908–5,269 |

Con 12 KiB tre casi su quattro hanno una seconda ripetizione che termina al byte 215.432. La prima chiusura è a 13, 17 o 25 MSS dal terzo confine. A 24 KiB il byte finale della prima copia coincide con il futuro ACK a finestra nulla. L'ordine temporale resta lo stesso. L'intervallo fra ingresso di originale e prima replica al ponte è compreso fra 19,480 e 19,988 ms. Il primo ritorno del lettore è entro 4,652 ms, il primo completamento entro 13,087 ms. Il massimo, incluso l'avvio, cade sempre fra le consegne 3 e 4 con 161,203–165,982 ms. Nessuna pausa ≥500 ms.

Un controllo successivo su entrambi i lotti trova lo stesso bordo di credito già prima dell'originale nelle 6 copie di G4 e nelle 15 di G5. In nessuno di questi intervalli tra originale e copia il ponte vede entrare un nuovo ACK. L'esperimento mostra un percorso con attesa imposta, pochi byte di credito, riemissione di un segmento pieno e conferma del duplicato. Lo zero della finestra non è un prerequisito. Il risultato rende insufficiente il solo deficit nullo per riconoscere una perdita. Non spiega da solo le 526 ritrasmissioni fisiche o l'assenza di DSACK della famiglia TX.

## Verifica e limiti di G4 e G5

Da `tools/kirkwood-sim`, con CREDIT e CREDIT5 che indicano i rispettivi estratti pubblici, eseguire senza avvii o rete.

```sh
python3 -B -m unittest sim07c.test_credit
python3 -B - "$CREDIT" "$CREDIT5" <<'PY'
import json, sys
from pathlib import Path
from sim07c.credit import report, report5
for path, reduce in zip(sys.argv[1:], (report, report5), strict=True):
    print(json.dumps(reduce(json.loads(Path(path).read_bytes())), indent=2))
PY
```

- G4 usa `sim-07c/credit-g4/guest.jsonl` privato, SHA-256 `78b4fb6b94b12cf14349a3cc87053efc82351cd5fba206ad9c4888b3065d20a7`. L'estratto pubblico `credit.json` ha SHA-256 `b0a7bc1d505c4f4da6c2261e8594c430cd5beab8bfbf808cb7ee45c3bc4b992d`.
- G5 usa `sim-07c/credit-g5/guest.jsonl` privato, SHA-256 `2fb68140b6f7ae6d06e111a3db6e22bc2f53dc21b44df4671f8511660f66ed6e`. L'estratto pubblico `credit5.json` ha SHA-256 `0b29f311fa05794ee40fd1257600dede015344e9c06efe507332c388e3cc8535`.
- Il campo `sources.plan` identifica il prefisso di questa pagina prima della rispettiva sezione Risultati, esclusa la riga bianca di separazione. Lo strumento usa la trasformazione di G2 su una nuova copia privata, la stessa compilazione e due ulteriori valori del guest per ricezione, SO_RCVBUF e durata del sonno. Il codice della sottoclasse di Bridge osserva i campi TCP nel percorso già attivo. Gli avvii sono separati per lotto. `build(lab,work,order)`, `acquire(lab,work,order)` e `extract(work,order)` usano `ORDER` per G4 e `ORDER5` per G5. Solo l'ultima funzione serve a rigenerare gli estratti dal deposito privato con la serializzazione di G2. La riproduzione pubblica non avvia guest.
- `syn` conserva finestra iniziale e scala di ciascun lato in ordine 0, 1. Per gli ACK puri dei dati fino al byte finale si riportano ingresso e uscita al ponte in ns sul clock host relativo, avanzamento cumulativo in B e campo grezzo della finestra. Si usa la scala del ricevente solo se negoziata da entrambi. Il bordo è una stima a partire dai messaggi offerti al mittente. Restano ignoti il tempo di trattamento nel kernel e lo spazio disponibile dopo contabilità dei byte in volo e dei limiti di congestione.
- La riduzione richiede corrispondenza fra ripetizioni di TCP e intervalli osservati, con una sola copia integrale per intervallo e campione QK-TCP completo. Il controllo DSACK cerca il primo intervallo SACK identico già coperto dall'ACK cumulativo. Il campo `clean` copre le esclusioni RTO e NIC di G2. I tempi fra ACK restano nel dominio del ponte. Gli intervalli fra consegne e il sonno sono misurati sul solo clock del lettore. Due passate per verso sullo stesso avvio non danno frequenze trasferibili a sistemi reali.
