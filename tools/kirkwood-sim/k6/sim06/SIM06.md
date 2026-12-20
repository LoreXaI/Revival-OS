# SIM-06 · pause applicative e punto di raccolta Ethernet

**Ridurre READ anticipa la consegna locale di un blocco completo.** Nel modello i byte avanzano sul socket anche quando la risposta intera è ancora incompleta. Crediti, lavoro in attesa sulla CPU, ordinamento delle risposte e granularità dell'osservatore determinano quando la crescita del file diventa visibile. Il throughput dipende invece da quanti byte arrivano nell'intera finestra. Si possono avere pause più brevi con throughput quasi invariato. Il modello non spiega il calo aggregato osservato e non identifica il provider.

## Riproduzione

Dalla radice `tools/kirkwood-sim`, con Python 3 e libreria standard, indicando una directory nuova esterna al clone

```bash
python3 -B -m unittest -v k6.sim06.test_sim06
python3 -B -m k6.sim06 "$OUT/sim06"
```

Per includere altre 12 sensibilità al bus, passare anche `--arbiter "$ARBITER"` con il modulo locale verificato di SATA-06, SHA-256 `c00845706ef4bc57f787cf7e8c73cd5e9273851dedd33d7d4bd1737c754a990d`. Il programma controlla l'impronta prima di eseguire il modulo. Le prenotazioni delle due classi di richieste sono ordinate per istante e progressivo e precedono la preparazione CPU. I tempi riservati possono proseguire oltre la finestra, sovrapposti alla CPU. Non sono sommati alla CPU. I profili sono ipotetici e non entrano nella previsione primaria.

Il manifest riporta impronte di codice, riferimenti K5 a `d2e34187354970327c84348bb04cd34e37b64ccb`, unità e digest dei sei file risultati. Si ottengono 243 simulazioni Ethernet in 81 triple, 44 scenari applicativi senza arbitro o 56 con arbitro, 108 confronti Ethernet, 56 confronti storici e cronologie ridotte. Due generazioni con arbitro e `PYTHONHASHSEED` pari a 4 e 5 sono risultate identiche. Le prove controllano la parità con il percorso K5 originario, i punti temporali, la geometria dei messaggi, il bilancio CPU e i casi censurati.

## Confronto applicativo

Le quattro celle del [controllo storico](../../EXTERNAL.md) sono già state esaminate. Nessuna riserva cieca né taratura sulle loro pause. La tabella usa il gruppo `prospective`, con una sola osservazione per cella. Nessuna stima della variabilità tra repliche è possibile da questo gruppo. Le righe `retrospective` in `forecast.tsv` riportano anche il gruppo precedente con tre osservazioni per cella. Pause in secondi. Le colonne throughput riportano previsto e osservato in MiB/s. CPU simulata in ms/MiB, IRQ ipotetici per MiB.

| NFS | READ | Pausa vista | K4 | Proporzionale | SIM-06 | SMB | NFS | CPU | IRQ |
|---|---|---:|---:|---:|---:|---|---|---:|---:|
| 8 | 8 MiB | 8,70 | 8,50 | 8,50 | 6,20 | 4,80 / 2,40 | 8,00 / 7,93 | 78,04 | 64,00 |
| 8 | 256 KiB | 1,70 | 8,50 | 0,27 | 0,30 | 5,13 / 1,95 | 8,00 / 7,98 | 76,14 | 64,00 |
| Libero | 8 MiB | 14,10 | 13,50 | 13,50 | 13,70 | 2,00 / 1,07 | 21,61 / 24,08 | 42,35 | 64,16 |
| Libero | 256 KiB | 0,70 | 13,50 | 0,42 | 0,50 | 2,03 / 1,21 | 22,60 / 23,05 | 40,65 | 64,00 |

Con 256 KiB gli scarti assoluti delle pause scendono da 6,80 e 12,80 s del riferimento K4 a 1,40 e 0,20 s. La regola proporzionale produce già 1,43 e 0,28 s. A 8 MiB limitato l'errore aumenta da 0,20 a 2,50 s. Il modello sovrastima SMB in tutte e quattro le finestre. L'aggregato simulato cresce in entrambe le coppie mentre quello osservato cala. L'ipotesi sui tempi CPU o sulla concorrenza può essere sbagliata. Nessuna raccomandazione di produzione.

`forecast.tsv` usa le righe per metrica, NFS e READ dei due `examples/k5/exchange/*/scores.tsv`. Confronta le mediane e riporta gli scarti assoluti fra mediane. La baseline lineare moltiplica solo la pausa K4 per READ / 8 MiB, lasciando invariati i tassi. Gli estremi storici rappresentano la dispersione delle osservazioni. Gli estremi modellati variano profondità e costo software. Il confronto con visibilità locale immediata isola l'ipotesi sul campionamento. CPU e IRQ osservati per MiB restano mancanti per intervalli client e server diversi. La colonna IRQ usa un'ipotesi esplorativa di un'azione per 16 KiB trasmessi arrotondando in alto sul totale. Il rapporto con i byte consegnati dipende anche dalle code in volo. Nessuna attribuzione alle azioni reali di MAC o CESA.

## Assunzioni applicative

- Finestra di 60 s. Quattro READ concorrenti, due nel controllo. La regola di carica per READ multicredito SMB2 arrotonda per eccesso le unità da 64 KiB. La [qualifica SMB](../../../../docs/evidence/v1.91-rc1/smb-server-qualification.md) attesta il multicredito. La formula segue [MS-SMB2], campo CreditCharge, con lunghezza dati READ come risposta attesa. Il plafond sintetico di 512 consente quattro READ da 8 MiB a 128 crediti ciascuna. Rilascio alla callback, risposta successiva in ordine. Il plafond effettivo del banco resta da misurare.
- Scheduler virtuale a quanta di 4 ms, un turno SMB ogni due NFS con riassegnazione dei turni vuoti. NFS da 256 KiB ogni 31,25 ms oppure quattro richieste sempre pendenti. Costo 30 ns/B. Nessuna ricostruzione dello scheduler Linux. L'attesa sommata dei lavori concorrenti può superare il tempo di parete.
- I semi 601, 607 e 613 indicizzano rispettivamente le due mediane storiche software da 8 MiB e il loro punto medio in ordine crescente, da 1,0643516 a 1,14478202 s. Si sottrae la quota copie di 10 ns/B dal costo della chiamata prima di contare le copie separatamente. Gather e stream96 ipotizzano 5 ns/B di copie, stream96 aggiunge 5 µs per blocco extra. Preparazione 200 µs + 2 ns/B e socket 100 µs + 4 ns/B per blocco. Ipotesi di scenario, senza fit.
- FIFO condivisa a 1 Gbit/s con un blocco SMB da 256 KiB alla volta. Il progresso TCP è una proxy di consegna sul filo. La callback segue il messaggio intero di 100 µs. La crescita locale viene rilevata ogni 100 ms oppure subito. Pause massime includono gli estremi. Byte non consegnati alla scadenza censurati. Nessun modello di RTT, ACK, perdite, congestione o cache.
- Stock, gather e stream96 qui usano il software. Per GET semplici 120 e 128 KiB più 80 B danno 122.960 e 131.152 B. Il limite storico 131.072 B riguarda il backend osservato. Per stream96 il residuo interno del secondo messaggio è 32.848 B. Il residuo di file è distinto e le risposte composte richiedono la dimensione effettiva. CESA incrementale indisponibile nel modello. Il salto 1,17 → 2,54 MiB/s resta senza attribuzione.

## Bilanci e censura

L'orizzonte include gli eventi che terminano all'istante finale. Nessuna nuova richiesta ciclica parte all'estremo destro. Ogni esecuzione verifica che la somma di lavoro per fase e inattività restituisca l'orizzonte. I tempi di attesa sommano le attese già concluse all'ingresso del servizio. Non includono la coda residua alla scadenza. La sensibilità al campionamento confronta la stessa esecuzione con visibilità locale immediata e con tick di 100 ms. Non misura l'incertezza della sonda del client. Con il tick si arrotonda in avanti ciascun istante di meno di 100 ms, con uno scarto assoluto inferiore a 100 ms anche sul massimo intervallo.

Per SMB i byte utili emessi valgono READ × numero di richieste. Quelli in attesa di callback sono `smb_pending_bytes` e corrispondono ai crediti impegnati moltiplicati per 64 KiB in queste due geometrie. Dopo la callback i byte in attesa di visibilità locale passano a `smb_unobserved_bytes`. La somma di questi due saldi e di `smb_local_bytes` coincide con l'emesso. Il conteggio dei byte osservati sul filo usa blocchi interi consegnati, senza header. Anche i progressi TCP parziali rientrano nel primo saldo fino alla callback READ. Per NFS, emesso meno consegnato equivale alle richieste vive per 256 KiB. Un saldo finale positivo di uno dei due servizi imposta `censored`. Con offerta continua è normale che i saldi restino positivi.

`timeline.jsonl` contiene le prime cinque READ per dimensione del caso libero stock con seme 601 e tre estratti MAC dei primi 600 µs. Per associare ciascun evento alla configurazione cercare `run_id` in `app.jsonl` o in `ethernet.jsonl`. Il campo `bytes` degli eventi applicativi è la dimensione del blocco TCP oppure della READ lavorata. Sommare una sola volta i byte della fase scelta. Le cronologie di TCP, callback e avanzamento locale sono distinte.

## Cronologia Ethernet

Il caso di sensibilità riusa [le sequenze SIM-05](../../profiles/sim05.py) e [l'ordine del poll](../../devices/timed_mac.md). Per ogni finestra di 6 ms si offrono dodici lotti RX da 40, dodici TX da 63, lavoro software da 512 B per lotto e coppie di completamenti SATA sulle prime due porte PCIe. Gli arrivi sono esterni. Le fasi TX di 320, 400 e 402 µs hanno lo stesso jitter per ciascun seme. Si conservano profilo di costo alto, RX/TX a 250/0 µs, budget RX 64 e, per C1 e C2, credito TX 64. I semi 601, 607 e 613 alimentano il generatore degli istanti. Le nove sequenze risultanti sono riusate nelle griglie di sensibilità. I 243 esiti validi non costituiscono altrettante repliche indipendenti.

La classe `TimedMain` riassocia due funzioni K5 in copie private del loro ambiente, senza modificare i moduli importati. Il costo di raccolta resta 950 ns. Prima della lettura MAIN si consuma lo 0%, il 50% o il 100% di quel costo. La lettura EXT è possibile solo dopo aver osservato il bit riassuntivo. Dopo richiesta ed esito del completamento si sposta analogamente la scrittura della maschera nel costo di 780 ns del riarmo. Visibilità MMIO con ritardo aggiunto nullo, propagazione della linea distinta. K5 è il controllo con MAIN allo 0% e scrittura al 50%. Gli estratti C vincolano l'ordine delle azioni. La loro posizione temporale resta da misurare.

La tabella indica minimo, mediana e massimo sui tre semi del costo CPU di C2 meno C1 nell'intera finestra, in µs. Valore negativo indica meno CPU con C2 a parità di lavoro. I tre punti del riarmo producono lo stesso risultato CPU in ciascuna cella.

| Fase TX µs | MAIN 0% | MAIN 50% | MAIN 100% |
|---:|---|---|---|
| 320 | −82,80 / −82,80 / −82,80 | −82,80 / −82,80 / −82,80 | −82,80 / −82,80 / −82,80 |
| 400 | −6,40 / +8,88 / +8,88 | −21,68 / −6,40 / +8,88 | −52,24 / −6,40 / +8,88 |
| 402 | +39,44 / +39,44 / +39,44 | +24,16 / +39,44 / +39,44 | +8,88 / +24,16 / +39,44 |

**A 400 µs la graduatoria mediana cambia spostando MAIN e dipende dal seme.** In 6 degli 81 gruppi a fase, MAIN, seme e build fissati, il solo spostamento del riarmo cambia il p95 TX tra i due estremi. A 402 µs su C2 il p95 sale di 523 ns con il seme 607 e di 398 ns con il seme 613, a ogni posizione di MAIN. Il p95 è il ritardo fino all'uscita della callback che recupera il descrittore. Non è una misura del tempo sul cavo. Prima di ETH-T0 restano aperte la graduatoria fisica e la verifica su sessioni esterne.

Esempio dal primo estratto C2, seme 601, 320 µs, MAIN iniziale e scrittura al 50%. Gli istanti sono simulati in ns.

| Istante | Evento |
|---:|---|
| 326224 | Arrivo TX a MAC mascherato, poi scadenza del timer TX a zero e registrazione della causa. Nessuna prelazione. |
| 403278 / 404228 | Lettura MAIN poi EXT e aggiornamento del lavoro. |
| 443727 | Vettore 9 SATA visibile. Orion sospende il poll per una hard IRQ. |
| 461377 | Ripresa dopo 17650 ns di IRQ. |
| 470378 / 471328 | Ultima lettura MAIN, poi richiesta e accettazione del completamento. |
| 471718 / 472108 | Scrittura e visibilità della maschera in due eventi allo stesso istante, poi uscita. |

Ogni poll terminato deve soddisfare durata = CPU NAPI + IRQ sovrapposte. I test includono 54 combinazioni con TX prima, dopo o esattamente su MAIN con entrambe le precedenze, e 27 con 65 TX, primo poll senza MAIN né riarmo e ripresa nel secondo. Il controllo `shift_ns` in `summary.json` sposta una sola completion SATA da 2 a 60 µs. Con gli stessi 38.991 ns di CPU complessiva, il produttore attende rispettivamente 21.750 e 15.510 ns. Le attese differiscono di 6.240 ns pur lasciando invariato il lavoro.
