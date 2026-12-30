# ASYM-01 · Secondo flusso come sonda

**Il secondo flusso può avanzare durante le pause del primo e insieme rallentarlo.** Sul Kirkwood storico, ETH-06 84a trasferisce via TCP RAM 256 MiB per porta. Il confronto con la somma delle due durate singole favorisce i due invii simultanei del 26,60%, ma peggiorano durata e p95 su entrambe le porte. Il confronto separa attività applicativa e capacità aggregata. Manca la controprova sulla stessa porta per giudicare la cadenza del MAC. Nessuna modifica suggerita alla 1.91.

## Quanto avanza l'altro flusso?

Clock unico del NAS, intervallo dal primo I/O positivo all'ultimo, con drenaggio a parte. Ogni marcatore indica il superamento di un altro MiB locale. In TX si osserva il processo mittente, in RX quello ricevente. Per ciascun flusso si scelgono su 256 intervalli quelli almeno pari al suo p95 al rango superiore, poi si tengono soltanto gli intervalli completi dentro l'attività comune. La colonna «Altro» conta i marcatori concorrenti in tali intervalli (inizio escluso, fine inclusa).

| Principale | p95 singolo → doppio ms | Intervalli | Somma ms | Altro | Limiti MiB locali | Attesi uniformi | Fase spostata |
| --- | --- | ---: | ---: | ---: | --- | ---: | --- |
| TX GE0 | 13,82 → 25,08 | 13 | 392,17 | 39 | 29–50 | 26,12 | 21–34 |
| TX GE1 | 11,69 → 30,67 | 13 | 456,63 | 50 | 41–59 | 44,24 | 37–56 |
| RX GE0 | 23,14 → 42,82 | 13 | 630,76 | 17 | 6–28 | 21,75 | 18–25 |
| RX GE1 | 32,33 → 45,53 | 12 | 628,32 | 17 | 6–28 | 21,92 | 17–24 |

Per ciascun gruppo di intervalli contigui può rimanere una frazione di MiB a ciascun bordo. Il saldo dei due residui vale meno di un MiB in valore assoluto. Si sommano i limiti per gruppo, escludendo progressi negativi. I byte al filo e la frazione di tempo occupata dal MAC restano ignoti.

Il controllo uniforme ripartisce i marcatori dell'altro flusso in proporzione al tempo comune. Quello di fase trasla la sua cronologia circolarmente di 1–15 sedicesimi dell'intersezione, senza cambiare dose né intervalli circolari. Sono sensibilità a traccia fissa. Il segnale TX su GE0 supera questi 15 controlli ma il verso inverso vi rientra. Non è un test statistico. Il replay include anche la soglia del p95 isolato, che seleziona 67 e 90 intervalli TX. Così si vede l'espansione delle attese che una soglia ricalcolata in ogni braccio nasconderebbe.

- TX impiega 3,349 s per 512 MiB contro 4,562 s sommando gli isolati. Si ottengono 152,898 MiB/s, 3,370 s con drenaggio e zero ritrasmissioni. La CPU dei mittenti del NAS passa da circa 0,95 s complessivi a 1,94 s. Le CPU dei due ricevitori sono su host diversi e non vanno addebitate al NAS.
- RX impiega 7,361 s contro 7,636 s, vantaggio del 3,60%. I due processi riceventi occupano circa 6,57 s nel doppio. I mittenti registrano 616 ritrasmissioni contro 81, con altrettanti DSACK e zero RTO. Mancano i tempi degli ACK, quindi questi contatori non provano il meccanismo della ritrasmissione. Rapportare ogni durata e ogni costo alla sua dose. Non sommare tick globali di finestre sovrapposte.

## Controprove ARM926

- In OPT-02 NFS, 8 MiB per lettore a passi di 64 KiB, N256 freddo richiede 135,27 e 136,63 ms isolato contro 260,68 e 251,16 ms nei due processi del doppio. Il p95 sale da 3,25/3,22 a 7,65/8,10 ms. La durata della coppia è almeno 260,68 ms. La banda non può superare 61,378 MiB/s. Per battere due volte il singolo più rapido, il primo processo elencato deve partire meno di 9,856 ms dopo l'altro, oppure l'altro meno di 19,379 ms dopo il primo. L'isolato riguarda un solo file. Manca la partenza assoluta e manca l'altro file isolato.
- Anche le 32 coppie HTTP Range di OPT-02-PHY con controllo rapido riportano gli intervalli senza origine comune. Esempio fAC, Lighttpd distribuito, RA128. Nei due intervalli lunghi del primo si collocherebbero 4,75 MiB di marcatori del secondo allineando arbitrariamente gli inizi, fino a 16 MiB variando la fase. Il riduttore esplora esattamente tutti gli sfasamenti interi con estremi di intervallo. La verifica del contenuto nel ricevitore occupa 280 e 533 ms trascorsi nelle due finestre. Nessuna ricostruzione dell'occupazione fisica da questi tempi.
- In OPT-02-PHY NFS con fsync ogni MiB si hanno origini comuni su 14 coppie. Nei 98 intervalli di coda del lettore si contano 430 accettazioni locali da 64 KiB e 23 ritorni di fsync. Le attese di fsync intersecano 579,207 ms su 1.119,702 ms. Nessuno dei 98 intervalli contiene due campioni proc3 completi. Il servizio concorrente confermato sull'intera lettura resta indeterminato per la singola pausa.
- In SIM-07 B01 l'altro produttore CPU completa 64 unità per finestra B, mentre il servizio da 1 MiB passa da circa 1,30 a 2,59 s. B02 concentra quattro pause senza unità concorrenti. Queste unità rappresentano lavoro CPU, distinte dai byte Ethernet.

## Controllo discreto e veto

Un quanto per slot. Il primo flusso invia 32 quanti, con quattro slot di attesa ogni quattro consegne, esclusa la fine. Il secondo rende disponibili 16 quanti, sempre a priorità inferiore. Una pausa richiede almeno cinque slot fra consegne. Il modello conta sia le consegne nelle pause osservate sia le emissioni negli slot liberi della traccia isolata. I due conteggi possono divergere.

In serie servono 76 slot. Con attesa indipendente ne bastano 60, con arresto condiviso ne servono 76. Un ritardo del ricevitore di tre slot subito dopo un invio concorrente o un ritardo ACK di due slot finché rimane domanda concorrente portano entrambi a 72 slot. Il p95 rimane cinque ma il massimo sale da cinque a otto o sette e il primo termina 12 slot dopo. Controlli senza domanda secondaria e con primario saturo. Sono ipotesi illustrative prive di taratura, senza simulazione dello stack TCP.

**Veto alla diagnosi di pacing di porta** se non si osservano dati disponibili alla trasmissione, credito TCP utilizzabile e assenza di recupero da perdita. Per la prossima misura basta conservare l'origine monotona comune accanto agli intervalli, acquisire i due singoli e la coppia sulla stessa porta a dose invariata, invertire le parti e ripetere il singolo. Controllare scarti di fase, richieste pendenti, consumo CPU dei ricevitori, retrazioni della finestra e ritrasmissioni. Senza misure locali di uscita rimane aperta la sede del ritardo. Nessuna prova fisica avviata.

## Replay senza rete

Laboratorio `experimental/kirkwood-sim` 7f28d58. Dal kit eseguire `sh check.sh` con Python 3.10+ o `sh check.sh --root /percorso/laboratorio` da copia separata. Il controllo verifica impronte, sei regressioni e identità byte per byte con [replay.json](replay.json). [flows.py](flows.py) legge soltanto cinque estratti pubblici già versionati sotto wiki/docs/testing/evidence e il campione NFS sotto tools/kirkwood-sim/opt02phy. Origini e SHA-256 nel campo inputs. Per readers le liste seguono up, down, peer1, peer2. La voce max_skew_for_gain_ns è una soglia esclusiva per ciascun possibile avvio tardivo. Per mixed un limite inferiore zero con dispatch_observable zero indica insufficienza del campionamento. Nessun aggiornamento dei coefficienti, nuovo guest o contatto con il banco.
