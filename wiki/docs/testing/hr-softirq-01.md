# Le pause di ricezione dipendono dalla scadenza delle softirq?

**Manteniamo il limite originale.** Nelle due COPY osservate con DIAG v2
le decisioni che sarebbero cambiate con la soglia a 2 ms non coincidono con
l'inizio delle pause esaminate. A sonde spente il vantaggio di p99 non si
ripete. Il monitor LCD e il supervisore contribuiscono alla contesa sul
TS-419P+. [OPT-03](opt-03.md) separa il loro contributo. I [due ordini su GE1](#quale-ring-supera-i-due-ordini-su-ge1)
confermano la scelta di RX128.
Il riferimento ordinario della 1.91 resta H3 a 100 Hz, RX128, TX512 e N256.
Il kit è sperimentale. La stabile 1.90 resta invariata.

La selezione Ethernet è chiusa. Le due modifiche selezionate riguardano
il monitor A125 e il supervisore dei servizi. Le prove in RAM e le
regressioni ARM926 sono raccolte in [OPT-03](opt-03.md). Il [GET SMB cifrato](#smb-cifrato-con-ctr) è riuscito su DIAG v2. La [composizione ordinaria](h3-191.md) è stata installata dopo il rientro H3.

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

## Quale ring supera i due ordini su GE1?

**Conservare RX128.** RX160 è il migliore nel primo ordine, ma perde il
vantaggio nell'ordine inverso. RX256 peggiora le raffiche in entrambi gli
ordini. Nessuna delle due alternative giustifica memoria aggiuntiva. Per
RX256 la stima preventiva su due porte era di circa 509 KiB.

Lo stesso i3 diretto ha inviato **12 FULL integre da 256 MiB**, per un
totale di 3 GiB. Su DIAG v2 erano attivi H3, il limite originale a jiffies,
TX512, NAPI e moderazione invariati. Sonde spente, LCD e supervisore originali
già ripristinati. GE0 gestiva il banco. A ha riaperto GE1 mantenendo 128,
poi è passato a 160 e 256. B è partito da 128 e ha provato 256, 160 e 128.
La tabella accosta le dosi corrispondenti. Ogni cella indica **A / B**.

| Domanda | RX | MiB/s utili | p99 ms | Eccesso oltre 2 ms, ms/GiB | Ritrasmissioni per dose |
|---|---:|---:|---:|---:|---:|
| Libera | 128 | 72,44 / 73,97 | 1,890 / 1,524 | 473 / 660 | 9 / 13 |
| Libera | 160 | 76,52 / 64,54 | 1,354 / 9,767 | 140 / 2.295 | 1 / 42 |
| Libera | 256 | 74,93 / 73,38 | 1,510 / 1,512 | 393 / 614 | 8 / 9 |
| Raffiche | 128 | 47,35 / 49,28 | 9,137 / 1,311 | 2.003 / 349 | 36 / 1 |
| Raffiche | 160 | 49,22 / 46,91 | 1,851 / 8,174 | 558 / 1.811 | 0 / 34 |
| Raffiche | 256 | 46,36 / 41,64 | 10,940 / 11,120 | 3.068 / 4.639 | 63 / 63 |

Il tempo totale comprende l'avvio. Per la continuità si usano i 4.095
intervalli fra completamenti di 64 KiB nella dose libera e i 3.584 interni
alle raffiche. Le 511 frontiere fra gruppi di otto blocchi sono separate
per posizione. Ogni gruppo parte almeno 10 ms dopo il precedente.
L'eccesso somma solo la parte di ogni intervallo che supera 2 ms.
Le repliche sono i trasferimenti nei due ordini.

Con RX256 libero l'eccesso cala del 16,86% e del 6,96%, sotto la soglia
del 20%. A raffiche cresce del 53,15% e dell'1.230,82%. La CPU globale
aumenta di 3,24 e 6,76 ms/MiB, oltre la dispersione fra i riferimenti
di 2,11 ms/MiB. Il p99 peggiora in entrambi gli ordini, ma il suo
scarto mediano resta entro la variabilità del riferimento. La CPU del
processo non presenta una variazione concorde. I bordi globali includono
gli osservatori e le altre attività del sistema.

### Che cosa mostrano TCP, MAC e memoria?

Le 279 ritrasmissioni corrispondono a **93 per GiB** e 309.064 byte
ritrasmessi. In ogni dose il numero di DSACK coincide con le ritrasmissioni,
i segmenti dati emessi e ricevuti coincidono e gli RTO e i fuori ordine
ricevuti sono zero. Le 311 `TCPLossProbes` sono globali sul mittente.
Questi totali non classificano i singoli episodi come ritrasmissioni spurie.

Con RX256 a raffiche il mittente risulta limitato dalla finestra TCP per
1.512 / 1.946 ms contro 1.018 / 0 ms con RX128. Nel ritorno con RX256,
all'ultimo accodamento restavano 2.794.641 byte da inviare, finestra a
zero e nessun segmento in attesa di ACK. Dopo il drenaggio la coda era
vuota e la finestra valeva 2.235.136 byte. Solo 3 delle 63 ritrasmissioni
sono successive all'accodamento. Il p99 fra avvii dei gruppi sull'i3 è
41,36 ms in quel passaggio contro 10,18 con RX128. La domanda programmata
era uguale, la cadenza effettiva è cambiata. I dati documentano un'attesa
del mittente. Non identificano la causa sul ricevitore.

Le 40 fotografie dei 40 contatori coprono 38 intervalli, compresi
transizioni, dosi e tempi intermedi. Nessun nuovo errore CRC, MAC, overrun,
flow control o scarto softnet nelle dosi. Dei 33 incrementi di `rx_discard`,
6 cadono nelle dosi libere, nessuno nelle raffiche, 9 nei cambi iniziali
o intermedi, 1 al rientro e 17 negli spazi restanti. Il numero di trame
multicast cresce della stessa quantità in ciascun intervallo. Non è
possibile identificare le trame scartate. I 30 errori della prima
campagna [restano separati](asym-01-phy.md).

I 16 campioni della memoria conservano blocchi liberi di ordine 10.
Nel passaggio diretto 128 → 256 `MemAvailable` cresce di 364 KiB e
`SUnreclaim` di 20 KiB. Alla sola riapertura di 128 la memoria disponibile
cresce di 1.288 KiB. Le variazioni globali non isolano la memoria dei
descrittori. Entrambe le sessioni terminano con RX128 verificato. Il
secondo rientro ha controllato la configurazione senza riaprire la porta.

Manca la misura diretta del refill in queste dodici dosi. Nel pilota
diagnostico **GE0** S9 conta 11.650 descrittori RX e altrettanti reintegri
in 971 poll, senza OOM né lavoro di refill ancora segnalato all'uscita.
È un riscontro sul solo pilota, escluso dalla graduatoria. Il confronto
dei servizi concorrenti e la conferma sulla 1.91 ordinaria restano distinti.

[Campioni dei due ordini](evidence/hr-softirq-01/ge1-v2/samples.json) ·
[Risultati](evidence/hr-softirq-01/ge1-v2/report.json) ·
[Metodo e replay](evidence/hr-softirq-01/ge1-v2/METHOD.txt) ·
[Provenienza](evidence/hr-softirq-01/ge1-v2/sources.json) ·
[Impronte](evidence/hr-softirq-01/ge1-v2/SHA256SUMS.txt)

### Perché il primo lotto su GE1 resta distinto?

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
lotto**. La selezione usa le due sessioni complete descritte sopra.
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
(cd "$e/ge1-v2" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/hr-softirq-01/ge1_pair.py "$e/ge1-v2/samples.json" | cmp - "$e/ge1-v2/report.json"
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

## Quanto lavoro concorrente si osserva su GE0?

Sul TS-419P+ con DIAG v2, H3 RX128/TX512, modalità REF e sonde spente,
il Ryzen riceve **112,15 MiB/s** dal NAS nel singolo trasferimento libero.
Il mittente sul NAS impiega 2,304 ms di CPU di processo per MiB. Il dato
esclude il lavoro del kernel eseguito fuori dal processo.

Le velocità si riferiscono al ricevitore dopo il primo blocco di 64 KiB.
Il vincolo di 2 MiB/s vale per ciascun flusso. Ogni direzione usa una
connessione distinta e verifica tutti i byte.

| Carico | Mittente | MiB | MiB/s | Segmenti dati TX / RX | Ritrasmissioni / DSACK | Fuori ordine RX |
|---|---|---:|---:|---:|---:|---:|
| Limitato | NAS | 16 | 2,00 | 11.776 / 11.776 | 0 / 0 | 0 |
| Limitato, due flussi | NAS | 16 | 2,00 | 11.776 / 11.776 | 0 / 0 | 0 |
| Limitato, due flussi | Ryzen | 16 | 2,00 | 11.782 / 11.782 | 6 / 6 | 0 |
| Libero | NAS | 256 | 112,15 | 185.394 / 185.386 | 8 / 0 | 184 |
| Libero, due flussi | NAS | 256 | 101,93 | 185.475 / 185.475 | 0 / 0 | 0 |
| Libero, due flussi | Ryzen | 256 | 46,95 | 186.236 / 186.218 | 58 / 40 | 93 |

A velocità limitata la sovrapposizione supera il 99,96% su entrambi gli
host. A domanda libera il tratto comune sul NAS dura 2.497,43 ms, il
45,81% del tratto dati più lungo. Al suo interno ricadono 255 intervalli
completi da 1 MiB in trasmissione e 41 in ricezione. Il trasferimento dei
512 MiB complessivi richiede 5.453,25 ms, pari a 93,89 MiB/s sull'intero
intervallo. La sovrapposizione resta sotto l'80% previsto per caratterizzare
la capacità bidirezionale sostenuta. I due flussi hanno durate diverse.

Nell'invio singolo libero si contano 14.140 segmenti di ritorno senza dati.
Per TX-RECLAIM-01 restano aperti la quota di ACK puri, la sequenza delle
cause IRQ e il costo isolato della loro ricezione. I contatori TCP sono
quelli dei socket. Nelle due direzioni libere simultanee le 58
ritrasmissioni dal Ryzen interessano 66.344 byte. La differenza fra
ritrasmissioni e DSACK coincide con lo scarto fra segmenti dati ai due capi.
L'uguaglianza da sola non identifica la causa. Nessun RTO nelle sei direzioni.

Il [metodo](evidence/hr-softirq-01/ge0-v1/METHOD.txt) specifica anche
i due tentativi fermati in ammissione prima del traffico. Sono disponibili
i [campioni](evidence/hr-softirq-01/ge0-v1/samples.json),
il [bilancio per direzione](evidence/hr-softirq-01/ge0-v1/report.json),
le [fonti](evidence/hr-softirq-01/ge0-v1/sources.json) e le
[impronte](evidence/hr-softirq-01/ge0-v1/SHA256SUMS.txt).

## Che cosa confermano i servizi sulla diagnostica?

### NFSv3 TCP N256

Su un file temporaneo in RAM da 64 MiB più 37 byte, NFS legge a
**110,68 MiB/s** in 578,23 ms e riscrive lo stesso inode a **66,39 MiB/s**
in 963,96 ms compreso `fsync`. La sola copia dura 5,49 ms e `fsync`
958,47 ms. Il client registra 257 READ, 257 WRITE e un COMMIT. Dopo lo
smontaggio il digest sul server coincide con il contenuto atteso.
Il risultato riguarda il servizio in RAM. La persistenza sul RAID e la
variabilità fra esposizioni richiedono evidenze diverse.

Il primo tentativo resta diagnostico. Un singolo avanzamento di riga
sull'uscita di errore del comando locale ha fermato la procedura prima
dell'impronta finale sul server. Dopo la verifica del parser, il secondo
turno ha completato controllo e rientro. Consultare il
[metodo](evidence/hr-softirq-01/nfs-v1/METHOD.txt),
i [campioni](evidence/hr-softirq-01/nfs-v1/samples.json),
il [risultato](evidence/hr-softirq-01/nfs-v1/report.json),
il [manifesto](evidence/hr-softirq-01/nfs-v1/manifest.json) e le
[impronte](evidence/hr-softirq-01/nfs-v1/SHA256SUMS.txt).

### HTTP in chiaro

Un GET Lighttpd isolato consegna 4 MiB dalla RAM in 36,829 ms, pari a
108,61 MiB/s. La finestra comincia a connessione stabilita e comprende
la richiesta, gli header e il calcolo del digest sui 64 blocchi. Il
contenuto è integro e il servizio temporaneo risulta ritirato. Questa
singola risposta breve verifica il percorso. Per interpretarla sono
disponibili i [tempi di consegna](evidence/hr-softirq-01/http-v1/window.json),
il [metodo](evidence/hr-softirq-01/http-v1/METHOD.txt) e le
[impronte](evidence/hr-softirq-01/http-v1/SHA256SUMS.txt).

### SMB cifrato con CTR

Il primo controllo ha fermato la prova prima dell’apertura del servizio isolato.
Entrambi i dischi erano in rotazione, mentre il protocollo richiede lo
standby naturale. Gli attributi di salute dei due membri avevano 63 s
di età ed erano validi. Il replay della fotografia iniziale riproduce il
rifiuto. Il controllo indipendente ha confermato il rientro.
Il GET da 49 MiB in RAM non è partito. Mancano quindi una misura di banda
e una verifica del lavoro CESA in questa finestra. Sono disponibili
l’[estratto](evidence/hr-softirq-01/ctr-v1/admission.json), il
[metodo](evidence/hr-softirq-01/ctr-v1/METHOD.txt) e le
[impronte](evidence/hr-softirq-01/ctr-v1/SHA256SUMS.txt).

Nella seconda finestra, dopo il ritorno naturale in standby, il client
ha ricevuto **49 MiB in 3,656 s, pari a 13,40 MiB/s**. Il server isolato
su GE0 ha servito sei READ da 8 MiB e una da 1 MiB, con profondità uno.
Il digest verificato dopo la chiusura coincide con quello atteso. Il
contatore dell’IRQ 38 di CESA è aumentato di 932 tra i due rilievi.
Tutte le quattro osservazioni indicano standby. Tra le osservazioni
lo stato dei dischi resta ignoto. B ha confermato il ritiro del servizio
e il rientro indipendente.

Il singolo GET su DIAG v2 con N256 conferma il funzionamento del percorso.
Per valutare la composizione con OPT-03 serve il riscontro sul firmware
ordinario. Sono disponibili le [sette richieste](evidence/hr-softirq-01/ctr-v2/transfer.json),
il [replay](evidence/hr-softirq-01/ctr-v2/replay.py),
il [metodo](evidence/hr-softirq-01/ctr-v2/METHOD.txt) e le
[impronte](evidence/hr-softirq-01/ctr-v2/SHA256SUMS.txt).

## Quando ha senso variare la moderazione TX?

Il profilo fisico di riferimento conserva RX250/TX0. Il programma
`ethtool` di N256 supporta il setter nativo. A 200 MHz il driver può
rappresentare 64 µs con 200 unità. Anche un cambiamento limitato a TX
riscrive la configurazione RX. Occorrono un controllo di lettura sui
due valori e il rientro autonomo a RX250/TX0 anche perdendo la sessione
sulla porta di gestione. Il ritardo di TxBuffer potrebbe separare due
cause prima concomitanti se TxEnd rimane immediato. Le 349 coincidenze
osservate durante la ricezione non quantificano gli interrupt evitabili.

La controprova T1 a 64 µs è rinviata. La si potrà valutare separatamente
se emergerà un costo attribuibile ai completamenti TX e il ripristino
sarà verificato. Su DIAG v2 la moderazione è rimasta invariata.
Il conteggio CPU globale del singolo TX libero è di 125 tick
sull'intervallo del mittente. Per risolvere differenze di pochi tick serve
prima un confronto fra riferimenti identici.

### Quale immagine identifica la prossima finestra?

La prima [diagnostica TX](https://github.com/LoreXaI/Revival-OS/tree/630b6d76ffa7f538d97336d71824d37b39fa08ee/tools/kirkwood-sim/diagv3)
mantiene il percorso di riferimento con la modalità 8. La modalità 4
evita la lettura del comando della coda quando manca TX_END. La sua
sicurezza operativa e il beneficio sul Kirkwood restano da qualificare.
Sonde, temporizzazione HR, interventi sulla lettura anticipata e modifiche
della proprietà RX restano separati dalla misura di questa modifica.

La preparazione offline ha rilevato che il pacchetto di ingresso
`bdd81c71…` conserva la dicitura DIAG v2 nell'intestazione U-Boot.
Il pacchetto `377a61ca…` riporta DIAG v3-TX. Cambiano solamente nome e
CRC dell'intestazione. Il contenuto dal byte 64 coincide. Le repliche
indipendenti danno gli stessi file. Restano 167.804 byte nel prefisso,
50 moduli invariati, stessa RootFS1, stessa radice N256 e identica
coppia di ritorno H3. Il modello su letture storiche distingue il
riempimento FF del pacchetto dal riempimento 00 usato in programmazione.
Il riscontro fisico richiede le letture della sessione effettiva.

L'[identità](evidence/hr-softirq-01/diag-tx-v1/identity.json),
il [procedimento](evidence/hr-softirq-01/diag-tx-v1/METHOD.txt) e le
[impronte](evidence/hr-softirq-01/diag-tx-v1/SHA256SUMS.txt) documentano
la verifica senza distribuire firmware o contenuti della NOR.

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

## Rientro da DIAG v2 a H3

Il 30 dicembre 2026 il TS-419P+ ha riavviato H3 con la p1 N256
`809b8018`. La qualifica della futura p1 con OPT-03, protezioni BBL
e messaggi LCD resta separata.

Con USB e dischi estratti a freddo, due letture della NOR da 16 MiB dopo
la programmazione hanno coinciso con l'immagine H3 prevista. Sono rimasti
invariati il bootloader, il suo ambiente e le regioni protette. Dopo il
ritiro del servizio TFTP temporaneo il soccorso ha avviato H3 senza supporti.
Al successivo avvio con i supporti originali sono stati verificati p1,
vincolo di p2, GPT, kernel, moduli MD e DTB.

Al primo controllo mancava Media, attivo prima dello spegnimento ma con
avvio manuale. Un solo avvio del servizio ha ripristinato lo stato precedente
a configurazione invariata. Il controllo completo sullo stesso avvio ha
confermato GE0 a 1 Gbit/s, GE1 scollegata, RX128/TX512, NFS a 256 KiB e
RAID1 pulito con entrambi i membri sincronizzati e anticipo di 128 KiB.
Le misure di prestazione restano quelle delle campagne dedicate.

L'[estratto](evidence/hr-softirq-01/h3-return-v1/return.json) riporta i due
controlli, con uptime in secondi, e le impronte delle ricevute private.
Verificare le [impronte](evidence/hr-softirq-01/h3-return-v1/SHA256SUMS.txt)
con `sha256sum -c SHA256SUMS.txt` nella directory dell'allegato.
La verifica indipendente dei byte NOR richiede l'archivio privato
DIAG-V3/B, serie nor-v2-to-h3, e il modello di ritorno H3.
