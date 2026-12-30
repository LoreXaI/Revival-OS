# Le pause di ricezione dipendono dalla scadenza delle softirq?

**Manteniamo il limite originale.** Nelle due COPY osservate con DIAG v2
le decisioni che sarebbero cambiate con la soglia a 2 ms non coincidono con
l'inizio delle pause esaminate. A sonde spente il vantaggio di p99 non si
ripete. Il monitor LCD e il supervisore contribuiscono alla contesa sul
TS-419P+. [OPT-03](opt-03.md) separa il loro contributo. La verifica del ring è ancora parziale.
Il riferimento ordinario della 1.91 resta H3 a 100 Hz, RX128, TX512 e N256.
Il kit è sperimentale. La stabile 1.90 resta invariata.

[Indice dei collaudi](index.md) · [Origine delle pause e bilancio MAC](asym-01-phy.md) ·
[Composizione N256](opt-02-phy.md) · [Piano e criteri iniziali](evidence/hr-softirq-01/v1/plan.txt)

## Cosa spiega le pause su GE0?

**Il limite generale delle softirq a 2 ms non supera la selezione.** Sul
Feroceon a 100 Hz il primo controllo è già abbastanza frequente nei due
trasferimenti osservati. Non c'è evidenza per spostare la scadenza dentro
`net_rx_action()`, leggere il tempo per ogni pacchetto o modificare i
crediti di H3.

Il passaggio fisico ha conservato la p1 N256, USB e vassoi estratti a
macchina spenta durante la programmazione. Il kernel H3 non espone MTD.
Per il confronto precedente al recupero vendor era disponibile la copia
dell'installazione H3. A partire dal soccorso QTS sono disponibili due
letture identiche prima e due dopo. U-Boot, ambiente, coda e RootFS2
coincidevano con il riferimento, la configurazione NAS dopo normalizzazione
di quattro campi dei metadati ext2. La scrittura ha conservato tutta la
configurazione al bordo QTS. Il modello del writer sul banco usa padding
zero, distinto da quello generico a FF. RootFS1 è stata ripristinata dopo
il passaggio vendor. TFTP ritirato, soccorso in RAM verificato senza supporti,
quindi avvio installato con i supporti originali. Media, con avvio automatico
disabilitato, è stata ripristinata con il comando nativo dopo il primo veto
sulla presenza del processo. Nessuna modifica alle sue impostazioni.

### Cosa cambia con lo stesso ricevitore e le sonde spente?

Quattro COPY su GE0, 256 MiB per passaggio, 4.096 blocchi da 64 KiB.
Il tempo di trasferimento include l'avvio. I quantili e la somma
dell'eccesso oltre 2 ms si riferiscono ai 4.095 intervalli fra consegne.
Il processo verifica l'uscita del custode ogni 16 blocchi. HR usa il
regolatore senza sonde. REF nella DIAG conserva la decisione originale,
ma il codice diagnostico compilato può avere un costo residuo. Il controllo
FULL separato con HR ha verificato tutti i byte a 74,32 MiB/s.

| Ordine | Modo | MiB/s | Processo ms/MiB | CPU globale ms/MiB | p99 ms | Oltre 2 ms | Eccesso ms | Ritrasmissioni / DSACK |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | REF | 107,907 | 8,574 | 9,688 | 1,262 | 23 | 72,53 | 1 / 1 |
| 2 | HR | 108,224 | 8,468 | 9,766 | 0,889 | 21 | 97,51 | 2 / 2 |
| 3 | HR | 111,461 | 8,447 | 9,453 | 0,786 | 17 | 45,67 | 0 / 0 |
| 4 | REF | 111,410 | 8,293 | 9,258 | 0,785 | 12 | 39,55 | 0 / 0 |

La CPU globale include gli altri lavori entro i bordi e la risoluzione di
10 ms dei contatori. HR guadagna 0,29% e 0,05% in banda, sotto il 2% e
sotto lo scarto fra riferimenti. Il beneficio di p99 scompare nel ritorno.
L'eccesso cresce con HR in entrambi i confronti, entro la dispersione delle
REF. Manca una prova di peggioramento sistematico. Nessun errore MAC,
overrun o scarto nei cinque passaggi. I due zeri non dimostrano un effetto
sulle ritrasmissioni.

70 dei 73 intervalli oltre 2 ms iniziano tra 7 e 9 ms del ciclo monotono
assoluto modulo 10 ms. Solo tre coincidono con il controllo ogni MiB.
Si contano 25 coppie di inizi distanti 310 ± 1 ms entro la stessa dose,
contro 2, 2, 3 e 3 a 290, 300, 320 e 330 ms. Non sono 25 episodi indipendenti.
La fase del tick reale e il processo coinvolto non si deducono da questi
soli tempi.

### Quali attività coincidono con le pause?

Una prima ammissione del controllo a 16 e 13 blocchi si è fermata prima
dei dati, al controllo storage. Dopo la verifica del punto di arresto e
il rinnovo nativo con i dischi già attivi è stata ammessa una nuova
finestra. Sei COPY da 256 MiB, sequenza REF, OBS, REF per ciascun periodo
di custodia. La modalità OBS 704 mantiene il comportamento a jiffies.

| Controllo ogni | REF iniziale | OBS | REF finale | p99 nelle tre dosi, ms | Ritrasmissioni nelle tre dosi |
|---|---:|---:|---:|---|---|
| 16 blocchi | 92,45 | 111,22 | 105,40 | 8,15 / 0,77 / 1,26 | 12 / 0 / 1 |
| 13 blocchi | 51,77 | 86,69 | 80,98 | 20,57 / 9,41 / 10,36 | 63 / 24 / 23 |

Le velocità sono in MiB/s. Le due OBS non sono più lente di entrambe le
proprie REF. La dispersione e il lavoro concorrente impediscono di
stimare finemente il costo della sonda o di preferire uno dei due periodi.
Le tracce contengono 41.235 e 42.502 record senza perdite. Fra la prima e
l'ultima consegna il primo controllo per ciclo ha richiesto al massimo
0,342 e 0,340 ms. Su 12.762 e 13.009 controlli, solo 77 e 144 avevano
lavoro pendente e lasciavano spazio alla scelta temporale. La decisione
virtuale sarebbe cambiata 38 e 25 volte. Nessuna di queste divergenze
cade nei 2 ms prima o dopo gli inizi delle pause lunghe coperti dal
confronto con intervalli brevi. Il controllo richiede i 2 ms precedenti coperti da intervalli brevi e considera il primo disaccordo di ogni ciclo.

Il monitor LCD è corrente in 7 pause su 10 e 9 su 73. Dei 14 periodi
fra risvegli osservati, 12 durano 31 tick e due 32. Nella prima traccia
tutte e quattro le coppie a 310 ms vedono il monitor alle due estremità.
Nella seconda accade per 6 coppie su 31 e le quattro distanze di controllo
producono 29, 24, 26 e 26 coppie. La semplice ricorrenza è poco specifica
durante una concentrazione di pause.

Nella seconda traccia, in 55 delle 64 pause senza LCD è corrente la
famiglia di `revival-supervise`. In queste pause alla famiglia competono
448 ms di calendario, incluse interruzioni. Anche il processo di controllo
termico compare in 16 intervalli. I gruppi possono sovrapporsi nella stessa
pausa. Una residenza durante l'attesa del ricevitore pronto misura un
contributo potenziale. Nessuno di questi tempi rappresenta automaticamente
lavoro evitabile.

### Che cosa dicono le cause di interrupt?

Nel primo controllo diagnostico a 16 MiB sono stati completati tre COPY
e un FULL integro. Il turno è **escluso dalla graduatoria**. Il preambolo
aveva usato un trattino in due assegnazioni di shell superflue e ha emesso
due errori. Il trasferimento e la verifica degli eseguibili hanno usato
una tabella separata. Il replay della shell ARM ha riprodotto i due errori
e poi l'assenza di errori con le assegnazioni rimosse e arresto anticipato
su errore. Nessuna ripetizione del lotto.

La traccia 963 da 7.229 eventi resta descrittiva. Su 971 IRQ complessivi
602 presentano solo RX, 349 TxEnd e completamento insieme senza RX,
17 le tre cause, 3 solo TxEnd. Nessun completamento isolato. Si contano
altri 39 TxEnd rilevati nei poll. Su 408 controlli di riavvio della coda
i puntatori coincidono sempre. Il tempo inclusivo dei controlli è 231 µs,
nessuna riattivazione. Dei 482 descrittori recuperati normalmente, 37
ricadono in 36 poll attribuibili a un'origine RX esclusiva. Il conteggio
non dimostra che si sarebbero potuti risparmiare altrettanti interrupt.

Nel solo regime fra prima e ultima consegna la classe più popolata per gli
IRQ con RX è centrata a 248 µs con ampiezza 8 µs, 513 su 552 intervalli.
Nessuno entro 192 ± 8 µs. Per i lotti positivi la moda è 20 descrittori,
104 su 577, con soli quattro lotti da 16. Descrittori, segmenti TCP,
quanti H3 e IRQ sono unità diverse. La configurazione rilevata è RX250/TX0.
Non si giustifica una modifica della moderazione con queste sole osservazioni.

### Che cosa resta utilizzabile su GE1?

Il confronto con l'i3 diretto ha isolato RX128 dopo una riapertura
a capacità invariata, con GE0 riservata alla gestione. Entrambe le FULL
da 256 MiB sono integre. Il custode ha convalidato soltanto quella libera.

| RX128 | MiB/s | p95 ms | p99 ms | Massimo ms | Pause >2 ms | Ritrasmissioni / DSACK |
|---|---:|---:|---:|---:|---:|---:|
| Libera | 76,49 | 1,184 | 1,323 | 9,76 | 17 / 4.095 | 1 / 1 |
| Raffiche, diagnostica | 49,26 | 1,226 | 1,473 | 16,08 | 21 / 3.584 | 3 / 3 |

Le raffiche hanno 8 blocchi ogni 10 ms o più. I quantili interni escludono
le 511 frontiere, 491 delle quali superano 2 ms. Il mittente ha drenato il
TCP in entrambi i casi. Sulla seconda dose il controllo storage successivo
ha rifiutato il confronto dell'intera sestupla di protezione prima di
`READBACK` e `DRAINED`. Il codice 1 è lo stato di uscita del confronto.
Non è stato salvato il bit che lo ha causato. Sono compatibili con il
risultato una protezione attiva e una decisione provvisoria in attesa di
pubblicazione. Il riscontro indipendente ha poi verificato protezioni
ordinarie, indirizzo temporaneo ritirato e RX128 ripristinato.

I 40 contatori prima e dopo riapertura, trasferimenti e rientro non
mostrano nuovi errori MAC o overrun. `rx_discard` e multicast aumentano
entrambi di uno alla riapertura e di uno durante il primo passaggio.
Non si può identificare il pacchetto scartato. I segmenti dati emessi
e ricevuti coincidono nei due passaggi. **Nessun dato RX256 in questo
lotto**. Il vantaggio storico di RX256 resta da confermare in ordine inverso.
Non si attribuisce al nuovo controllo la classificazione dei 30 errori
della prima campagna.

### Come ripetere i confronti fisici dai dati conservati?

Con gli [strumenti al commit 2e81950](https://github.com/LoreXaI/Revival-OS/tree/2e8195058c159830c6c4479236646f329540b555/tools/hr-softirq-01)
usare le [serie GE0 e le tracce con TID rinumerati](evidence/hr-softirq-01/v2/ge0.json),
il [metodo e le impronte delle fonti](evidence/hr-softirq-01/v2/method.txt)
e il [manifesto GE0](evidence/hr-softirq-01/v2/SHA256SUMS.txt). Il campo
`steady` limita il conteggio dei controlli al tratto fra prima e ultima
consegna, mentre `trace` copre anche il lavoro ai bordi.

Su GE1 sono disponibili [campioni](evidence/hr-softirq-01/ge1-v1/samples.json),
[risultati](evidence/hr-softirq-01/ge1-v1/report.json),
[istruzioni e limiti](evidence/hr-softirq-01/ge1-v1/METHOD.txt),
[impronte dei riduttori](evidence/hr-softirq-01/ge1-v1/sources.json)
e [manifesto GE1](evidence/hr-softirq-01/ge1-v1/SHA256SUMS.txt).

```sh
e=wiki/docs/testing/evidence/hr-softirq-01
(cd "$e/v2" && sha256sum -c SHA256SUMS.txt)
(cd "$e/ge1-v1" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/hr-softirq-01/physical.py "$e/v2/ge0.json"
python3 -B tools/hr-softirq-01/ge1_replay.py report "$e/ge1-v1/samples.json" | cmp - "$e/ge1-v1/report.json"
```

## Che cosa sappiamo prima delle prove?

Su GE0 due COPY da 256 MiB in finestre diverse hanno restituito
103,65 e 90,03 MiB/s. Dei 98 intervalli superiori a 2 ms, 97 iniziano
nella stessa fascia di 1 ms sul ciclo relativo di 10 ms. La periodicità
della custodia, un controllo ogni 16 blocchi da 64 KiB, a 100 MiB/s
produce anch'essa 10 ms. RX84 permette di portare quel passo a 13
conservando il controllo. Occorre correlare i marcatori con il tick
effettivo e mantenere il mittente e il profilo di domanda confrontabili.

Su GE1 il p99 scende da 1,98 ms con RX128 riaperto a 1,46 ms con RX256
nella singola esposizione libera. Mancano ordini inversi e conferma sotto
raffiche. Le 30 trame errate sul primo RX128 restano separate. La
fotografia cumulativa del MAC non attribuisce i sottotipi alla finestra.
Per le nuove prove servono differenze MIB anche ai cambi di ring.

Il [riscontro passivo H3](evidence/hr-softirq-01/v1/baseline.txt) conferma
orion_clocksource, orion_event, moderazione RX 250 e TX 0 µs su entrambe
le porte, budget 300 e 20.000 µs, tcp_backlog_ack_defer a 1. L'IRQ 17
è avanzato in media di circa 100 unità al secondo dall'avvio. Questa
media non indica la fase istantanea.

## Quale decisione cambia?

Linux 6.12.119 converte 2 ms in un jiffy a HZ100. Nel ramo ordinario
di `kernel/softirq.c` la possibilità di ricominciare dipende anche da
lavoro pendente, `need_resched()` e numero di passaggi residui. Se il
tick cade poco dopo l'ingresso, il controllo può fermarsi prima di 2 ms.
Se cade tardi può consentire un altro passaggio anche dopo 2 ms. Una
singola azione già in corso arriva al proprio termine in entrambi i casi.

| Profilo | Scelta effettiva | Dato utilizzabile |
|---|---|---|
| REF | Jiffies, controllo chiuso | Costo del riferimento nella stessa immagine |
| OBS | Jiffies, confronto virtuale su tempo monotono | Primo disaccordo per ciclo e motivi simultanei |
| HR | Tempo monotono dall'ingresso, 2 ms | Prestazioni a registrazione spenta, maschera 0 |

Il punto di decisione rimane quello esistente. Nessun timer aggiuntivo
per i 2 ms. La durata del prestito diagnostico ha una salvaguardia
distinta. Una decisione campionata prima della scadenza può concludersi
dopo. Un'acquisizione scaduta è esclusa. In HR con traccia il controllo
può ancora autorizzare il giro appena campionato se la traccia scade
durante la registrazione. Sul banco si usa OBS per osservare ed HR senza
registrazione per il confronto.

Timer0 fornisce la base monotona e Timer1 l'evento su Orion. S8 delimita
l'aggiornamento periodico del kernel. Rimane ignoto il ritardo fra segnale
elettrico e ingresso nel gestore. La riduzione esclude dalla fase i marcatori
nei bordi incerti, fuori copertura e nei cicli osservati di almeno 20 ms.
S7.10 distingue l'ora effettiva del controllo da quella del record. La
differenza comprende solo parte del costo della sonda. Gli intervalli
adiacenti di 2 ms confrontano il primo disaccordo prima e dopo l'inizio
della pausa. L'associazione temporale non prova la causa.

S7.8/9 e S9 contano azioni NET_RX per ciclo, poll per azione e lavoro
RX, TX e refill per porto e invocazione. Un primo controllo già oltre
2 ms limita il beneficio possibile della regolazione esterna. Prima di
intervenire più in profondità occorre localizzare questi superamenti.
I lotti sono descrittori e possono includere scarti. Medie vicine a
192 µs o a 16 segmenti non dimostrano una moda. Il riduttore usa classi
da 8 µs per gli intervalli e dimensioni esatte per i lotti.

## Quanto pesa TX durante la ricezione?

Nel [riesame di ETH-T0 v4 e del GPL QNAP](evidence/hr-softirq-01/v1/tx-history.txt)
le tre finestre RX storiche 06, 07 e 11 di GE0 contano 9.641 ingressi IRQ.
Su 3.542 ingressi con TX_END, 3.523 includono il completamento TX.
Solo 19 ingressi contengono esclusivamente TX_END. In 3.489 casi
(1.164 + 1.225 + 1.100) compaiono le due cause TX insieme senza RX.
La frequenza di questa combinazione, 36,2% del totale, giustifica
un conteggio distinto. Non stima la quota eliminabile. Nel TX singolo
02 la sola fine coda pesa invece 474 ingressi su 3.575.

Il [precedente Linux sulla corsa di fine coda](https://github.com/torvalds/linux/commit/226bb6b732f8c2cc7004279c509333fa41186a6d)
motiva il controllo di avanzamento. In H3 TX_END può richiedere
`txq_kick()` mentre INT_EXT_TX attiva il recupero dei descrittori.
DIAG v2 separa le raccolte dell'IRQ da quelle interne al poll. S1.16
distingue coda attiva, puntatori coincidenti e comando di riattivazione
emesso. Le durate includono lock, interruzioni e strumentazione.
L'emissione del comando da sola non dimostra l'invio sul cavo.

La riduzione attribuisce a un ingresso di sola ricezione i recuperi TX
effettivi del poll quando il precedente ha completato, un solo IRQ RX
utile si colloca interamente fra i due poll e non vi sono sovrapposizioni
ambigue. Conserva a parte cause miste, ripetizioni, forzature, mancanze
e bordi censurati. Il rapporto usa come denominatore tutti i descrittori
recuperati normalmente. Con entrambe le cause TX abilitate manca il dato
sui descrittori che sarebbero stati disponibili senza quegli interrupt.

### Quando riaprire TX-RECLAIM-01?

Nel GPL QNAP 4.3.3, ramo HAL Marvell 3.4.6, il percorso senza
`ETH_TX_DONE_ISR` prevede una soglia di ingresso di 16 pacchetti HAL
pendenti e un riavvio periodico con recupero anche sotto soglia.
Il timer nominale di 10 ms dà una via di avanzamento a traffico fermo,
con costo anche a vuoto. L'opzione di correzione durante l'accodamento,
disattivata per default, è un meccanismo distinto. La configurazione
commerciale attiva resta da dimostrare. Il precedente segnalato per
Synology DSM 6.2-25556, 6282 HZ100 RX128/TX532, resta un riferimento da
riscontrare sul sorgente esatto, come le abbreviazioni upstream
`8fa89bf` e `1fa38c5`.

Aprire il prototipo solo se le cause e il costo misurati lasciano
margine dopo Orion e RX256. Richiedere progressione dell'ultimo pacchetto
senza un altro invio, raffiche sotto soglia, frammenti, TSO, wrap,
stop/wake e drenaggio alla chiusura. Tenere interruzioni e politica TX
invariate nella campagna attuale. Nessuna attesa attiva aggiunta.

## Quali verifiche sono riproducibili?

La base `95fa192` della candidata include il runtime N256 di `a6c926c`.
Il [kit a 9e868aa](https://github.com/LoreXaI/Revival-OS/tree/9e868aab4f80a7b63c16e85a4db74306327558c1/kernel/hr-softirq-01)
applica DIAG v2 alla ricetta corrente. Il [manifesto](evidence/hr-softirq-01/v1/diag.json)
è identico nella ricompilazione da checkout pulito. Note kernel
`ad72b9b9`, zImage `8ca24114`, coppia diagnostica `980b1aa3`,
ritorno H3 `ec53dde3`, p1 `809b8018` e RootFS1 `217a0435`.
L'[audit](evidence/hr-softirq-01/v1/verified2.json) confronta 50 moduli
e verifica i 12 del percorso USB. Le differenze dei moduli di soccorso
MD, RAID1 e CESA richiedono di controllare le note operative dopo il
passaggio alla root. Il [replay del writer](evidence/hr-softirq-01/v1/nor-dry-final.json)
copre sei scenari per direzione. Il modello FF del prefisso e la
programmazione QTS con zeri hanno digest differenti. Il kernel H3 con
MTD disattivato non consente una fotografia NOR immediatamente prima
del recupero. Le immagini e i dump restano privati.

[Disassemblato ARM](evidence/hr-softirq-01/v1/arm-code.txt) e
[conteggi statici](evidence/hr-softirq-01/v1/arm-code.json) indicano
76 parole A32 sul percorso ordinario di ktime_get_ns, 74 per mono_fast
e 56 per local_clock. La prima primitiva allinea la misura con il
ricevitore. Il costo in cicli sul Feroceon resta da misurare.
Anche REF nel kit comporta lavoro aggiuntivo. Il confronto finale
richiede il firmware ordinario.

I test della decisione coprono 84.000 combinazioni su host e ARM.
Nel [guest ARM926](evidence/hr-softirq-01/v1/guest.json) i cinque profili
hanno prodotto 84 tick e 588 azioni NET_RX. OBS registra 184 controlli
in 180 cicli e HR con sonde 146 in 145 cicli, senza divergenze locali
nelle due prove. Nel secondo profilo un tentativo di risveglio precede
di 69 µs il successivo ingresso TIMER in un altro contesto. Il passaggio
a ksoftirqd arriva dopo 141 µs. Attribuire al lavoro pendente il ciclo
del demone osservato dopo 10,392 ms introdurrebbe un errore.

Le [regressioni](evidence/hr-softirq-01/v1/arm926.json) su 14 avvii,
16 finestre HR, coprono 12 configurazioni MD, NFSv3 e SMB cifrato
software. I [limiti del guest](evidence/hr-softirq-01/v1/arm926-method.txt)
includono l'assenza del MAC e dell'acceleratore CESA reali.
Per OFF/ON/OFF sul Kirkwood si impiegano 16 MiB. I due ricevitori
predisposti accettano 1, 16 o 256 MiB. I 64 MiB suggeriti nel piano
non sono supportati. Le prove prestazionali a sonde spente restano
da 256 MiB.

### Come ripetere il controllo offline?

Nel [codice a 2144cd8](https://github.com/LoreXaI/Revival-OS/tree/2144cd8775405f1af3e93046331e348e16a8841a/tools/hr-softirq-01)
usare Python 3.10 o successivo, il [replay dei servizi](evidence/hr-softirq-01/v1/arm926-replay.py.txt)
e le [impronte degli allegati](evidence/hr-softirq-01/v1/SHA256SUMS.txt).
Dalla radice del checkout eseguire i comandi seguenti.

```sh
e=wiki/docs/testing/evidence/hr-softirq-01/v1
(cd "$e" && sha256sum -c SHA256SUMS.txt)
(cd tools/hr-softirq-01 && python3 -B -m unittest discover)
python3 -B tools/hr-softirq-01/replay_guest.py "$e/guest.json"
python3 -B "$e/arm926-replay.py.txt"
```

Per l'audit completo servono gli originali privati di HR-SOFTIRQ-01
nelle directory a/run1, a/regress, a/cost, a/package, a/kit2 e b.
Le otto esposizioni GE1 precedenti rimangono nel dossier ASYM-01-PHY.
