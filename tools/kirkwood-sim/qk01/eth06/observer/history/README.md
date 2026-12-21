# ETH-06 · Quanto pesavano le guardie storiche?

Le finestre Ethernet C1/C2 e ETH-H comprendono due interrogazioni periodiche. In MEM-02 la coppia compare nel GET diagnostico. Le prove di copia e CESA autonome hanno controlli agli estremi. La durata della risposta comprende trasporto, esecuzione e attese. Manca una contabilità CPU separata per guardie, figli e SSH. Non si può sottrarre un costo costante o ricavarlo dalle latenze.

## Controlli osservati sul TS-419P+

Il modulo comune `ethernet_guard.py` (SHA-256 9cc02c5b…60996, righe 11–54, 70–109 e 138–200) mantiene due canali SSH. Ogni richiesta avvia una subshell remota. Il canale IRQ legge uptime, vettore eth0 con awk e stato spurious. Controlla regressioni, unhandled e limite di 5.500 IRQ/s sul delta in centesimi di secondo del NAS. La salute legge anche lo stato SMART già disponibile, MD, manutenzione, identità con digest e requisiti dello scenario (`idle_watch.py` 13–55). Il periodo nominale è 1 s per IRQ e 4 s per salute, silenzio massimo 3 e 9 s, avvio 8 e 10 s. Una sola richiesta in corso per canale. La scadenza seguente parte dall'invio.

| Sessioni | Richieste temporizzate al secondo dentro le finestre, IRQ / salute | Mediane della latenza di risposta dell'intera sessione, IRQ / salute in ms |
|---|---|---|
| r4+C0 212357 | 1,000 / 0,222 | 54 / 3.508 |
| C1+C0 215002 | 1,000 / 0,225 | 51 / 3.355 |
| C2+C0 223425 | 1,000 / 0,222 | 54 / 3.157 |
| ETH-H rev2 F1 andata e ritorno, 6 sessioni | 0,993–1,024 / 0,241–0,263 | 25–30 / 834–943 |
| ETH-H rev2 RXFUNC, 6 sessioni | 0,983–1,000 / 0,249–0,253 | 17–31 / 532–762 |
| H3 r5 MEM-02 GET privato 49 MiB | 0,992 / 0,248 | 38 / 2.063 |

**Sensibilità al carico.** Nelle prime tre serie lo stesso supervisore copre sei finestre di lettura SMB cifrata e NFS da 60 s. Ci sono 60 interrogazioni IRQ per finestra. Con NFS a 8 MiB/s (finestre 1, 4 e 5) la salute registra 14–15 invii e mediane per finestra di 2.773–3.040 ms. Con NFS libero (2, 3 e 6) scende a 12 con mediane di 4.691–5.255 ms. La risposta supera spesso i 4 s e ritarda il campione successivo. L'ordine fisso e l'assenza di prove appaiate senza sonda impediscono un'attribuzione causale. Si somma la dashboard nominale ogni 3 s. Nelle ulteriori serie C2 si aggiungono TCP_INFO e, con parametri temporanei, la sorveglianza del ripristino con KEEP nominale ogni 4 s. Fonti `compare-mac.py` 37, 76–92, 127–155 e 218–244, `compare-mac-tcp.py`, `coalescence-run.py` 144–169.

**ETH-H.** Le guardie coprono ciascun caso separatamente. La dashboard F1 ha una verifica distinta nei primi 32 s. Qui l'intervallo include l'intera durata misurata, anche oltre i 32 s. Fonti `b0-f1-tcp-r2.py` 54–56, 92–94 e 188–207, `b0-f1-ssh-r2.py` 302–303 e `b0-rxfunc.py`. RXFUNC resta funzionale. In F1 la deriva dei controlli H e R0 preclude la selezione del driver. Questa estrazione limita le misure ai due passaggi ETH-H.

**MEM-02.** In `observe.py` 125–191 e `diagnose.py` 354–355 il GET diagnostico con osservatore ha 43 e 11 campioni complessivi, 20 e 5 nel tratto client di 20,154 s. Serve alla geometria dei sette messaggi. A parte, 598 casi CPU e 35 NET autonomi (CESA) hanno 633 coppie before/after in 14 lotti. `physical.sh` 9–68 controlla all'avvio e prima e dopo ogni caso MD, ext4, manutenzione, backend S1, memoria, temperatura, TCP 445 e spurious. Le letture di memoria, CPU, IRQ e DMA racchiudono il processo sorvegliato, con timeout 12 s o 20 s per NET (`net_collect.py` 64–74). Restano possibili effetti su cache, estremi di contabilizzazione e stato al lancio. Nessun ritmo fisso dimostrato in questi casi.

Nell'estensione XOR in soccorso RAM, `rescue.py` 85–130 e 223–255 verifica il contesto per lotto di nove, con 6 lotti pilota X0D e 18 di matrice per X0D e X1D. `run-plan.py` 109–129 racchiude ogni richiesta con uptime, CPU e IRQ. Distinguere il RAID in RAM, dove `xor-raid.c` 338–348 e 440–445 verifica il ritorno idle con attesa richiesta di 20 ms fra iterazioni. Il tempo osservato include la granularità del controllo. La frequenza reale del polling non è registrata qui.

## Impiego nel simulatore

- `physical/split.json` e `physical/calibrate.py` 10–60 costruiscono coefficienti aggregati su sessioni MAC complete, finestre riuscite con cold_start. Rientrano 5 r4, 6 C1 e 6 C2. Per carico e kernel si prendono mediane di IRQ/s, poll/s e frazione softirq divisi per frame inviati/s, poi di velocità complessiva, SMB, NFS, pausa SMB e p95/p99 dashboard. I costi degli osservatori vi rimangono confusi con il lavoro. Il modello a eventi conserva costi sintetici separati.
- C2 TCP 224259, 225118, 230300 e 231441 forniscono 23 finestre fredde di validazione iniziale. Il piano K5 aggiunge 18 finestre di validazione esterna (232304, 233136, 234729). Le sessioni 231138, 234003 e 234421 restano escluse integralmente per heartbeat scaduto, aumento e poi azzeramento di unhandled. Il piano assegna 234421 al primo rientro 250/0. `eth06/history.py` 20–41 e 76–93 verifica la riconciliazione senza nuovo fit né nuova riserva.
- ETH-H e MEM-02 sono estranei a quel fit. Per MEM-02 `cost.py` 69–95 restituisce costi misurati per geometria e replica, con sensibilità locale in `sensitivity.py`. `review.py` 20 richiede il divieto di fit e aggiornamento di profilo. Nessuna calibrazione della CPU delle guardie. Un confronto futuro richiede pari scenario, guardie equivalenti e contabilità distinta dei processi, prima e durante il lavoro.

## Verifica

`sha256sum -c SHA256SUMS` controlla gli allegati. `result.json` contiene le impronte delle copie sorgente consultate e degli ingressi. I digest dei programmi identificano le versioni esaminate, senza attestare da soli ogni dipendenza eseguita allora. La replica integrale richiede gli archivi privati chiusi. Il raccoglitore resta con i grezzi privati.


Le triple riportano mediana, p95 per rango superiore e massimo. Solo record con invio, risposta e uptime disponibili. Gli intervalli fra richieste usano campioni contigui della stessa sessione. Le frequenze dividono il conteggio degli invii nell'intervallo PC chiuso a sinistra e aperto a destra per la somma delle durate. Le latenze per finestra seguono il momento di invio, anche se la risposta arriva dopo la fine. Per le serie interrotte si conservano le statistiche di sessione e si lasciano vuoti i confronti per finestra. Gli indici RXFUNC seguono l'ordine lessicografico dei casi.

Nel riepilogo pubblico `f1_source_sha256` indica il digest del documento F1 di ciascuna finestra. Il nome interno è omesso.
