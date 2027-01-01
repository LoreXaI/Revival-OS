# TCP-CREDIT-01 · Controlli storici

Da `tools/kirkwood-sim` in un checkout che contiene anche gli oggetti Git
della candidata indicata in `__init__.py`, con Python 3.10 o successivo.

```sh
python3 -B -m tcpcredit.history > /tmp/tcp-credit-history.json
python3 -B -m unittest tcpcredit.history.test_history sim07b.test_tcp
```

La riduzione legge solo gli oggetti locali con `git show` e verifica i file
contro le proprie tabelle SHA256. La chiave `sources` conserva la provenienza
di ogni ingresso, tabelle comprese. I dati sono vincoli e controlli negativi,
esclusi da addestramento e taratura. Le finestre derivate da altre campagne
mantengono la stessa origine, quindi contano una volta sola.

## Come leggere le direzioni

- `workload` distingue le misure RC2 a riposo dalle vecchie dosi sotto carico.
  Il delta p1 rispetto a combined-8 è il solo file di release. Le 38 sonde
  SMART precedenti all'ottimizzazione servono solo come stress storico.
- GE1 è i3 diretto verso NAS, FULL, DIAG v2 N256, HR e sonde spenti, due
  ordini sulle tre capacità RX. Le dosi da 256 MiB comprendono 4096 blocchi
  da 64 KiB. Per le raffiche il p99 primario considera 3584 intervalli
  interni. I 30 errori MAC appartengono a un altro turno, tenuto separato.
- GE0 duplex libero usa due connessioni Ryzen e NAS con la medesima DIAG.
  `complete_mib` conta gli intervalli interi nel tratto comune di 2,497 s.
  Il rapporto 45,81% esclude una conclusione sulla capacità sostenuta a due
  versi. ASYM RX84 è un confronto precedente, con due COPY in finestre
  distinte. FULL verifica i byte, COPY li trasferisce senza confronto.
  Il campo `snd_mss_B` riporta l'MSS effettivo, nelle serie HR 1448.
  Il profilo di riferimento è MTU 1500. Le sole coppie TCP_INFO non
  riattestano MTU e percorso intermedio di ogni finestra.
- ETH-06 84a separa le porte e il carico simultaneo. PHY-01 usa il NAS
  mittente su GE0 a 4 MiB/s, MTU 1500, via R8000 verso i3 o Ryzen.
  I conteggi inversi includono controllo TCP. Il confronto con i3
  diretto in RX cambia anche verso, porta e domanda. I gruppi a 192 µs
  riguardano il Ryzen **ricevente**. Manca una prova A/B/A a estremi
  e carico invariati. Anche le READ NFS sono prevalentemente TX del NAS.

## Cosa misurano i contatori

`rwnd_us` e `busy_us` sono tempi TCP del socket mittente. L'aggregato
divide le somme in microsecondi. Il rapporto descrive il tempo segnalato
come limitato dalla finestra e non permette di stimare la CPU risparmiabile.
Le coppie `snd_wnd_edges_B` sono campioni agli estremi della dose, senza
la cronologia delle offerte nel SYN o del primo volo. Retrans, DSACK e RTO
riguardano il socket. `peer_host_probes` e `nas_host_*zero` riguardano
l'host, senza attribuzione uno a uno. La differenza fra repliche e DSACK
non misura perdite. I quantili di singole finestre non si aggregano.

Nel guest SIM-07C, G5 distingue il bordo del credito dal bordo di scrittura.
Le 15 repliche a quel bordo sono condizionate al loro verificarsi. Restano
separati l'ACK trattenuto con fine dati da 376 B e le chiusure HTTP senza
payload duplicato. Nei GET reali C e B2 restano possibili perdite,
riordino e duplicazioni, con localizzazione e cronologia solo parziali.
Il primo invio MEM-04 misura l'ammissione in coda del produttore TX.

## Ritmo di invio, TSO e softirq

`pacing.physical` separa la serie RX COPY REF/HR2/HR2/REF a sonde spente
dalla diagnostica S1/S9 su 16 MiB. HR2 varia la decisione softirq a 2 ms,
senza cambiare il pacing TCP. I tempi inclusivi dei kick comprendono lock
e strumentazione. Le cause esclusive si leggono nell'ordine vuota, END,
TX, END+TX, RX, END+RX, TX+RX, END+TX+RX. T0-85 a 4 MiB/s conta TSO,
SKB e descrittori. La dose TX libera a sonde spente fornisce soltanto
costi complessivi, senza prezzo marginale di un TSO o dei singoli ACK.

`guest_ARM926_MEM04_TX_4MiB` conserva le mediane grezze per dose da 4 MiB
con budget automatico o fisso 2048 KiB. Il tempo del processo va letto
con il tempo globale e la coda dopo l'ultimo invio. `synthetic.ASYM01_TX`
usa un modello con due clock, MSS 1448, tempi in ns, credito in segmenti,
variazioni per caso in `delta`. PORT16 e NEAR modellano il regolatore
hardware e PACE la spaziatura ideale. Sono sensibilità, senza stime
fisiche per il pacing di Linux. Le coppie TSO del primo passaggio
riportano descrittori recuperati e SKB restituiti nel modello da 64 KiB.
