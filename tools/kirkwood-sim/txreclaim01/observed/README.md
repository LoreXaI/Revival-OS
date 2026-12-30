# TX-RECLAIM-01 · Quali poll recuperano TX?

**Il completamento può emergere durante un poll aperto da RX.** Nella sola
traccia GE0 OBS 16 MiB con S1 e S9, 36 dei 557 poll attribuiti a un IRQ
esclusivamente RX recuperano 37 dei 482 descrittori. Tutti e 36 rilevano
anche T nel poll. I 408 controlli del kick trovano puntatori uguali.
I 230.925 ns includono sonde e interruzioni. Il turno con errori di
preambolo resta fuori graduatoria. Nessuna stima di IRQ eliminabili.

## Replay offline

Dalla radice del simulatore, con Python 3.10+ e oggetti Git completi di
candidata e simulatore, senza cambiare checkout né contattare il NAS.
Il riduttore scrive il JSON sullo standard output se si omette `--verify`.
Passare il percorso effettivo dell'allegato.

```sh
kit=tools/kirkwood-sim/txreclaim01/observed
python3 -B "$kit/test_observed.py"
python3 -B "$kit/reduce.py" --verify "$allegato/observed.json"
```

Il replay usa GE1 ge1-v2 da 32ac9874 e ricalcola p99 e delta TCP.
Il file `ge1.json` conserva la ricevuta anteriore e le sue impronte.
Il campione bc49ed35 è invariato. Il rapporto eb11e17f aggiunge
`good_fc_received` e `fc_sent` in 50 punti ciascuno, `nas_ooo` e
`sender_drain` per ogni dose. Rimuovendo soltanto queste chiavi si
riottiene il rapporto 88a98eb4 byte per byte. I risultati qui utilizzati
coincidono. Per verificare anche la copia locale aggiungere
`--ring "$LAB/hr-softirq-01/a/ring/public"` alla seconda invocazione.

## Finestre e unità

* Il profilo di riferimento 1.91 H3/96 usa RX128/TX512, RX250/TX0 µs,
  100 Hz, 300 pacchetti e 20.000 µs per NET_RX. I crediti indipendenti
  di TX e refill sono 64, quanto 16. LCD-EVENT e supervisore C descrivono
  la radice candidata 9a8e73e1. Le prove precedenti conservano i propri
  servizi, sonde e kernel. HR a 2 ms resta sperimentale.
* S1/S9 ABI2 è riletto con i moduli originali di 9a8e73e1 in un processo
  separato con directory temporanea. Le cause R, E (TX_END) e T (EXT TX)
  sono letture successive. Le celle dell'istogramma sono esclusive,
  i marginali si sovrappongono. ET comprende anche ETR. R senza T
  comprende ER. Il numero di letture durante NAPI può differire dai poll.
  Fra i 482 recuperi, 373 seguono un'origine solo TX, 17 mista,
  53 incerta e 2 al bordo iniziale. Il riarmo e la marcatura del ritorno
  possono sovrapporsi a un nuovo IRQ. Le ragioni di incertezza si sovrappongono.
* ETH-T0 v4 GE0 85 incrocia le quattro pagine censite in
  `v1/tx-history.txt` con i totali di eb35ccf. In 02 TX singolo ci sono
  474 E isolati su 3.575 IRQ di banca, distinti dai 3.945 esterni.
  Sono 2.036 R isolati e 51 ER. I dettagli coprono 38 poll su 3.652
  con passo 97. I 2.240 descrittori RX includono controllo. Mancano
  sequenza degli ACK puri e costo RX isolato durante TX. Le chiamate
  kick di T0 non riportano l'esito. I 48.080 descrittori TX restano
  distinti dai 1.302 SKB. Le altre tre finestre RX danno 19 E isolati
  su 9.641. Nessuna ricalibrazione o seconda validazione.
* Il turno 84a a due porte somma 512 MiB per verso, con verifica dei
  dati in RX e riarmo precedente alla 96. I corpi comuni di 7,361 s
  e 3,349 s misurano il servizio RX e TX in finestre distinte.
* Le dodici prove GE1 FULL su 256 MiB in due ordini senza S9 hanno
  279 ritrasmissioni e 279 DSACK, delta nullo dei segmenti dati.
  Il p99 usa tutti i 4.095 intervalli liberi o i 3.584 interni alle
  raffiche, escludendo i confini programmati ogni otto blocchi.
  Questi dati non attribuiscono recuperi a un IRQ e non giustificano
  una promozione di RX256. Tenere separati i precedenti errori MAC
  in ASYM-01-PHY.

Il campo `sources` conserva revisione, percorso e SHA-256. La prova
discriminante resta il progresso dell'ultimo SKB senza ulteriore traffico
e con proprietà DMA restituita, con drenaggio completo senza forzature.
