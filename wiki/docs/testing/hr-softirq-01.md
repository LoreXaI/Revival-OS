# Le pause di ricezione dipendono dalla scadenza delle softirq?

**L'attribuzione è aperta.** HR-SOFTIRQ-01 usa DIAG v2 per distinguere il
limite generico di 2 ms, il lavoro NAPI e la contesa sul core del TS-419P+.
Il riferimento ordinario della 1.91 resta H3 a 100 Hz, RX128, TX512 e N256.
Il kit è sperimentale. La stabile 1.90 resta invariata.

[Indice dei collaudi](index.md) · [Origine delle pause e bilancio MAC](asym-01-phy.md) ·
[Composizione N256](opt-02-phy.md) · [Piano e criteri iniziali](evidence/hr-softirq-01/v1/plan.txt)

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
