# ASYM-01 · Conviene riattivare R1 in ricezione?

**Conservare il driver della candidata.** Le prove ETH-06 non dimostrano un
vantaggio globale ripetibile del riuso delle teste SKB. Il confronto fisico
più vicino alla 1.91 ha il riarmo condizionale attivo su entrambe le porte.
La banda imposta di 2 MiB/s non discrimina la capacità massima.

## Replay senza rete

Da questa directory nel laboratorio usare `./check.sh`. Fuori dall'albero
passare la directory `wiki/docs/testing/evidence/eth06` come primo argomento.
Il programma usa anche la directory sorella `hw-tx-01/v1`. Python 3 con sola
libreria standard. `python3 -B rx.py [directory]` emette il risultato.
`results.json` conserva le impronte delle otto fonti pubbliche del laboratorio
`7f28d58faefa5c9be93c1d14d5ce8d599387732b`. Il controllo delle coppie
rifiuta un selettore TX diverso o una finestra esclusa. Nessun nuovo fit.

Riscontro facoltativo sugli originali già disponibili con
`python3 -B verify_sources.py ARCHIVIO_ETH06 LINUX/net/core/skbuff.c`.
Richiede gli ingressi privati di 96 e l'inventario GE0. Le impronte esterne
restano consultabili nel manifesto di HW-TX-01. In questa revisione offline
il controllo è passato. Metodo da main locale `dede857`, candidata
`87030aa60f4a80351b5c9065f768a0fdead224e8`, Linux 6.12.119.

## Quali saldi sono confrontabili?

* 84a, GE0 e GE1 separati, RX TCP RAM a domanda libera, 256 MiB ciascuno.
  Dal primo I/O positivo all'ultimo completamento sul NAS risultano
  71,586 e 63,064 MiB/s. CPU globale 13,984 e 15,859 ms/MiB,
  ricevente 12,566 e 12,840, softirq 5,313 e 5,508. I tempi si sovrappongono.
  A volume e durata fissi, per un punto CPU occorrerebbe eliminare in media
  192 e 218 ns per segmento TCP in ingresso. È una sensibilità alle frequenze
  osservate. Serve una misura per collegare segmenti e rifornimenti reali.
* 94, 91 R4 diagnostico, due flussi simultanei opposti da 16 MiB per porta,
  2 MiB/s ciascuno. R1 meno controllo, selettore dell'altro flusso invariato.
  Nei confronti 33→35, 34→36, 37→38 e 39→40 il processo RX risparmia
  0,758 / 0,519 / 0,146 / 1,475 ms/MiB. CPU globale nella sola finestra
  GE0 +110 / +1140 / −60 / +210 ms. Ritrasmissioni del mittente verso RX
  +3 / +6 / +1 / +2, totali DSACK numericamente uguali e zero RTO.
  Una sola posizione per cella, ordine non invertito. Nessuna prova di perdite
  introdotte da R1. Qui il riarmo condizionale è spento.
* 95, 91 R4 senza sonde attive, RX GE1 a 2 MiB/s, 16 MiB. Il passaggio
  100→110 aggiunge R1 al riarmo già presente. CPU globale 1880→1800 ms,
  softirq già compreso 30→290 ms, processo +0,339 ms/MiB, pausa massima
  +3,247 ms, ritrasmissioni 0→4. Con riarmo spento 000→010 il processo
  risparmia 0,822 ms/MiB ma il totale aumenta di 1370 ms. Il profilo 100
  è il controllo logico più vicino alla candidata. Il binario resta diverso.
  I contatori delle due interfacce includono traffico estraneo. Si usano
  solo le RX ammesse 01–04. SMB 07–08 ha direzione e carico diversi.

Tutti i tempi CPU globali derivano dai primi otto contatori a 100 Hz,
escludendo idle e iowait. Le differenze di processo non isolano il costo
del driver. Vedere ETH-06 e ETH-06 F6 per osservatori e limiti originali.

## Cosa si riusa già?

La ricetta `kernel/candidate-191/build.sh` differenzia H3 da H3 più
`0002-napi-rearm.patch`. Il driver risultante `8686333b` e l'oggetto ARM
`79f6b2c8` coincidono con quelli di HW-TX-01. Il poll ammette 64 RX in
condizioni ordinarie, crediti separati di 64 TX e 64 refill, quanti di 16.
Il riarmo dipende da `napi_complete_done`. Su errore il retry RX usa HZ/10.

Nella softirq ordinaria a MTU 1500 e IRQ abilitate, Linux 6.12.119
`net/core/skbuff.c` righe 729–881 usa già `napi_alloc_cache.page`.
R1 in `qk01/eth06/f6_driver/derive.py` riusa anche teste SKB tramite
`napi_alloc_skb`, evitando il percorso BH di `__netdev_alloc_skb`.
Salva la geometria DMA con richiesta ridotta di due byte e ripristino
prima del mapping. Restano 1536 B mappati a ogni refill e un unmap a ogni
consumo. Al turno 94 con RX 010, TX 000, 35358 prelievi e 46 lotti da 16.
Con TX 001, 82496 e 141 lotti. I cambi pagina per richiesta restano vicini
a uno ogni 17 anche sul controllo. Sono rapporti aggregati su tempi diversi.
Nessuna identità di riuso tra porte e nessuna eliminazione del lavoro DMA.

## Ring e SDMA

128 RX e 512 TX secondo sorgente e inventario GE0 storico. Il DTB 01B
non sovrascrive le taglie. La porta GE1 attiva resta da attestare.
In ETH-T0 85, finestra 7 a 4 MiB/s, 0/3376 poll a budget e al massimo
38 pacchetti del flusso per poll. Manca l'occupazione del ring a saturazione.
A 1 Gbit/s con rifornimento fermo, 128 posti inizialmente liberi coprono
1574,912 µs di trame da 1518 B o 86,016 µs di trame da 64 B, inclusi
8 B di preambolo/SFD e 12 di pausa. Nessuna previsione di perdita.

Il valore iniziale little-endian 0x00800034 usa RX e TX da quattro parole
di 64 bit. Il driver chiede poi 250 µs RX, 781 unità al TCLK storico di
200 MHz, e zero TX. Nessun registro acquisito in questo replay.
Per 1520 B con prefisso hardware il conteggio ideale di gruppi pieni o
parziali passa da 48 a 24 o 12 per larghezze di 32, 64 o 128 B.
Allineamento, arbitraggio e transazioni effettive restano sconosciuti.

**Riapertura minima.** Solo se si osserva pressione RX a domanda libera,
distinguere ring privo di descrittori da core saturo e da variazione del
mittente. Se mancano descrittori, prima una prova reversibile sul solo
ring RX a geometria DMA invariata, con controllo del rientro e della memoria.
Per R1 confrontare 100 e 110 nei due ordini con stessa domanda e sentinella,
misurando anche CPU globale, pause e ritrasmissioni del secondo servizio.
Conservare percorsi IRQ, apertura, errori DMA, OOM, timer e arresto.
Nessuna attivazione, modifica SDMA o nuova acquisizione in questo kit.
