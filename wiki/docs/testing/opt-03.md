# Quale lavoro si ripete quando i servizi sono già sani?

**Il monitor LCD spiega una parte delle pause a 310 ms.** La prova
temporanea su TS-419P+ ne sposta una parte a 510 ms e il controllo la
riporta a 310 ms. La variante a eventi riduce il lavoro a riposo.
Resta una seconda sorgente di contesa nel ciclo di recupero dei servizi.

Questa è una qualifica in RAM della candidata 1.91 con
[DIAG v2](hr-softirq-01.md), non una funzione della stabile 1.90.
Il riferimento è H3 RX128/TX512, GE0, 100 Hz, regolazione originale
delle softirq, [NFS N256](opt-02-phy.md). Al termine di ciascun passaggio
B ha riattivato il monitor normale e verificato identità, seriale e
ritiro dei file temporanei. Nessun aggiornamento della root per queste prove.

## Che cosa cambia se spostiamo la scadenza?

Il confronto usa il medesimo processo di custodia, con tre prestiti
indipendenti. Il primo cambia un solo byte del binario originale,
l'immediato del periodo da 300 a 500 ms. Il secondo riapre il monitor
a 300 ms. Il terzo prova LCD-EVENT B2. Le tre sequenze COPY usano
256 MiB per passaggio, consegne da 64 KiB, controllo del ricevitore
ogni 16 blocchi e sonde spente, accese e spente. La verifica FULL è
separata come nel [lotto precedente](hr-softirq-01.md).

| Monitor, passaggio con sonde | Intervalli lunghi con LCD / totale | Coppie a 310 ms | Coppie a 510 ms |
|---|---:|---:|---:|
| 500 ms | 6 / 31 | 0 su 4 | 3 su 6 |
| 300 ms riaperto | 10 / 23 | 7 su 7 | 0 su 0 |
| Eventi, solo diagnostica | 8 / 112 | 0 su 32 | 0 su 31 |

Contiamo intervalli oltre 2 ms con il monitor in esecuzione. Per ogni
distanza fra inizi con tolleranza ±1 ms il numeratore richiede l'LCD
in entrambi gli intervalli. I risvegli mostrano tre distanze di 51 tick
a 500 e sette di 31 tick al ritorno a 300. Anche durante queste
esecuzioni il ricevitore è pronto. Rimangono altre cause di ritardo.
Con molte pause basta la densità della serie per produrre numerose coppie.

| Monitor | MiB/s OFF, ON, OFF | p99 in ms OFF, ON, OFF | Ritrasmissioni nei tre passaggi | DSACK |
|---|---|---|---|---|
| 500 ms | 81,79 · 101,48 · 103,71 | 10,37 · 1,18 · 1,01 | 12 · 5 · 6 | 12 · 5 · 5 |
| 300 ms | 92,03 · 105,35 · 80,17 | 7,77 · 1,01 · 10,37 | 10 · 2 · 18 | 10 · 2 · 18 |
| Eventi | 104,64 · 77,03 · 105,24 | 1,51 · 10,48 · 1,23 | 2 · 27 · 1 | 2 · 27 · 1 |

La finestra ON a eventi dura 877 ms più della più lenta delle due OFF.
Il limite fissato prima della prova era 122 ms per questa coppia.
Conserviamo il contenuto della traccia, senza attribuzione quantitativa
del vantaggio sulla rete. L'intero giro del supervisore cade in questa
finestra. Nessun nuovo errore MAC o overrun nelle nove ricezioni.
Due incrementi di rx_discard nella prima OFF a 500 ms. Gli intervalli
di una stessa dose non sono repliche indipendenti.

## Quanto risparmia il monitor?

| Due finestre di circa 8 s, prima e dopo GE0 | Cambi volontari | Tick propri | Tick dei figli |
|---|---:|---:|---:|
| 500 ms | 22 · 24 | 3 · 2 | 2 · 2 |
| 300 ms riaperto | 34 · 34 | 4 · 5 | 2 · 2 |
| Eventi | 15 · 18 | 2 · 1 | 1 · 2 |

Da 68 a 33 cambi volontari e da 13 a 6 tick complessivi, con
granularità di 10 ms. I cambi di contesto includono anche attese diverse
dalla cadenza. La soglia sui soli risvegli periodici a riposo richiede
una misura distinta. Il timeout effettivo del pannello è di 300 s,
oltre la durata del prestito. Lo stato luminoso non si deduce dalla
sola durata. Nessuna attribuzione alle condizioni di display spento
in assenza di una verifica specifica.

B2 mantiene l'esclusiva della UART. Usa notifiche inotify e la prossima
scadenza di secondo per validità e riconciliazione. Confronta il contenuto
prima di riutilizzare i campi già interpretati, ricalcola età e allarmi.
Perdita, saturazione o transizione di alimentazione riportano il monitor
alla cadenza originale. In laboratorio host e ARM hanno concordato su
28.566 valori ciascuno. La prova su pseudoterminale copre anche tasti,
banner e conferme di arresto. Esclude il tempo fisico della seriale.

## Quali discendenti del supervisore occupano il core?

Il giro effettua i controlli e poi attende 15 s. La discendenza ricostruita
con S7 è identica nelle due finestre. L'ordine e la parentela concordano
con una riproduzione del percorso sano in BusyBox. L'associazione con i
comandi rimane inferita, poiché S7 registra il creatore e non il nome
del programma eseguito.

| Ramo compatibile | Creazioni | Cadenza 04, ms residui | Eventi 01, ms residui |
|---|---:|---:|---:|
| Controllo, snapshot e attesa | 9 | 63,91 | 64,24 |
| SMB | 7 | 50,71 | 50,19 |
| NFS | 10 | 59,67 | 61,10 |
| rTorrent | 10 | 71,12 | 71,43 |
| Osservatore | 7 | 42,10 | 41,57 |
| Discovery | 27 | 153,35 | 152,93 |
| Totale | 70 | 440,87 | 441,45 |

Il totale comprende anche il padre. Dai 477,57 e 471,06 ms correnti si
sottrae l'unione degli intervalli visibili di vettori e tick. Altri IRQ e
costo della sonda restano inclusi. Il ricevitore era eseguibile. Questi due
casi sotto carico motivano il controllo a riposo e la prima discriminazione
su Discovery. Non misurano il risparmio ottenibile. Un listener può
smettere di funzionare senza terminazione del processo, quindi rimangono
necessari i controlli di servizio, protezione, manutenzione e arresto.

## Come verificare i risultati?

Nel [kit al commit c3e9d6a](https://github.com/LoreXaI/Revival-OS/tree/c3e9d6aa0fed03aaa7eb17aa821e33ed43553717/tools/opt-03)
sono disponibili ricetta dei monitor, previsioni, criteri, riduttori e test.
Scaricare nella stessa struttura gli [estratti LCD](evidence/opt-03/lcd-v1/runs.json)
e il [riferimento GE0](evidence/hr-softirq-01/v2/ge0.json).
Il [rapporto per ciascun discendente](evidence/opt-03/lcd-v1/report.json)
distingue tempi correnti, sovrapposizioni e residuo.
Consultare [unità e limiti](evidence/opt-03/lcd-v1/method.txt),
[fonti](evidence/opt-03/lcd-v1/sources.json) e
[impronte](evidence/opt-03/lcd-v1/SHA256SUMS.txt).

```sh
p=wiki/docs/testing/evidence
(cd "$p/opt-03/lcd-v1" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/opt-03/lcd_replay.py "$p/opt-03/lcd-v1/runs.json" "$p/hr-softirq-01/v2/ge0.json"
python3 -B -m unittest discover -s tools/opt-03
```
