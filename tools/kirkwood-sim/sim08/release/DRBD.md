# DRBD e RAID1 · il controllo a due scale evita le raffiche?

## Piano prima del calcolo

Metodo 1.1 main `6e61704`, base `41ee111`. Confronto di meccanismi nel simulatore. Nessun caricamento di DRBD. Uso il riferimento locale di Linux 6.12.119. Mantenere il tetto logico di 32 MiB/s, due membri da 96 MiB/s, 31 richieste logiche pendenti al massimo nella prova centrale, dose fissa e drenaggio. Campionamento ogni HZ/10 a HZ 100. Separare le correzioni FIFO, la domanda non ancora emessa e i settori pendenti realmente emessi. Conservare il segno e il troncamento C nelle correzioni.

1. Un'emissione istantanea ogni 100 ms con 31 posti da 64 KiB può al massimo sostenere 19,375 MiB/s a regime. Con gli stessi posti prevedo che la ripartizione in tick di 10 ms a credito limitato riduca i picchi di emissione in 10 ms e superi quel limite di throughput per almeno un profilo. Contare le attivazioni aggiuntive, senza attribuire loro un costo sul processore reale.
2. Durante il fermo di un membro, il progresso dell'altro da solo non deve generare reintegro logico. A pressione sufficiente si devono osservare campioni a zero completamenti, quindi ripartenza e drenaggio. Se la FIFO conserva correzioni positive può restare offerta con zero completamenti. Confrontare obiettivo fisso, dipendente dal ritmo dei ritorni e controllo che omette il piano.
3. Mi aspetto maggiori oscillazioni omettendo il piano. Criterio descrittivo, variazione totale dell'offerta grezza fra campioni successivi sulla medesima dose, da riportare insieme al numero di campioni. Ammettere il contrario. Con un membro più lento del tetto verificare se il controllo offre un vantaggio rispetto alla sola distribuzione temporale. Conservare il riferimento senza retroazione e il controllo con orizzonte di una sola correzione.

SHA-256 delle prime nove righe `a420128ba8853ee1c3e96a4bc5600ff10c952b0a486c3f6dd4cf05481c0c1a04`.

## Quale parte si trasferisce?

**Il controllo dei completamenti limita il picco di rientro di un membro in stallo, ma può rallentare la dose completa.** Il beneficio di banda nei casi veloci deriva soprattutto dalla possibilità di emettere più volte nello stesso intervallo. [drbd.py](drbd.py) separa le due leve con 80 confronti deterministici, senza stime di CPU fisica o modifiche alla candidata.

Verifica diretta Linux 6.12.119 del laboratorio, `drivers/block/drbd/drbd_int.h` per SLEEP_TIME, `drbd_worker.c` per fifo_add_val, fifo_push, drbd_rs_controller e drbd_rs_number_requests, `drbd_receiver.c` per rs_sect_in, `include/linux/drbd_limits.h` per le costanti. Il meccanismo originale regola traffico di sincronizzazione tra peer. Nel trasferimento a RAID1 locale un ritorno richiede entrambi i membri. Si usa il settore logico da 512 B e si emettono blocchi indivisibili da 128 settori. DRBD usa blocchi bitmap da 4 KiB e un proprio controllo dei buffer. Qui la capacità è un vincolo indipendente di 31 operazioni logiche, con 128 solo come controprova sintetica, oltre il limite di un bucket RAID1. Non si trasferiscono parametri di configurazione o il significato di c_min_rate.

- Ogni 10 tick si misurano i settori tornati R e quelli ancora in volo F. All'avvio o quando R+F vale zero, obiettivo W pari al massimo per intervallo moltiplicato per l'orizzonte N. Per isolare la legge, tasso iniziale e massimo coincidono. A regime, W fisso a 2.048 settori oppure dinamico a R × delay con delay 1. In altri profili si usano N=20 e riempimento 100 oppure delay 10, valori dai limiti upstream. Il tetto locale resta esplicito.
- Calcolare `trunc((W − F − planned) / N)` verso zero e aggiungerlo a ogni elemento FIFO, estrarre la testa e inserire zero. L'offerta ammessa è R più la testa estratta, fra zero e il massimo intero dell'intervallo. `planned` è la somma delle correzioni prima dell'aggiornamento. `omit` mantiene l'aggiornamento della FIFO ignorando quella somma nel calcolo dell'errore. `open` offre sempre il massimo. Il campo `total_variation` si riferisce all'offerta prima dell'ammissione in coda, già dopo il limite esplicito. La saturazione può nascondere le oscillazioni interne.
- L'offerta viene usata una volta ogni 100 ms oppure frazionata su tick ideali da 10 ms. Il secondo caso ha credito in centesimi di settore, massimo un tick più meno di un blocco di resto. I blocchi interi inutilizzati scadono al rinnovo, la frazione di blocco si conserva. Offerta totale = emesso + scaduto + residuo. I settori in volo contano solo quanto emesso. La prima occasione è a tempo zero. Un'attivazione è un'occasione di emissione, inclusa la prima. I campioni di feedback coincidono con alcune di queste occasioni. Contarli a parte evita doppi addebiti. Non si simulano latenza della ruota, risvegli effettivi o costo delle scansioni della FIFO.
- Ogni membro ha una coda seriale, tempo per blocco arrotondato per eccesso al µs. Completamento logico all'ultimo dei due completamenti. Il fermo arresta il servizio di B per 500 ms a partire da 1 s e conserva il lavoro parziale. Nessuna corruzione, scrittura concorrente, cancellazione, barriera, confronto CPU o errore dispositivo. L'osservazione prosegue fino al drenaggio della dose logica di 128 MiB, cioè 128 MiB per membro. Lo stallo è imposto e la sua causa non è inferibile dal solo conteggio.

## Risultati a 32 MiB/s

Due membri da 96 MiB/s, orizzonte quattro salvo indicazione. Le colonne dei picchi indicano rispettivamente lavoro emesso e completato.

| Prova | MiB/s | Attivazioni | Picco emissione 10 ms KiB | Picco completamenti 100 ms KiB |
|---|---:|---:|---:|---:|
| Fisso, un rilascio | 19,342 | 67 | 1.984 | 1.984 |
| Fisso, tick | 31,658 | 405 | 384 | 3.328 |
| Dinamico, tick | 31,990 | 401 | 384 | 3.328 |
| Aperto, tick | 31,995 | 401 | 384 | 3.328 |
| Fisso 100, N=20, tick | 18,232 | 703 | 384 | 3.328 |
| Fermo B, aperto, tick | 28,808 | 445 | 384 | 4.992 |
| Fermo B, fisso, tick | 27,449 | 467 | 384 | 3.328 |
| Fermo B, dinamico, tick | 27,883 | 460 | 384 | 3.328 |

Nel caso fisso con fermo, da 1,1 a 1,5 s inclusi vi sono cinque campioni senza ritorni. In ciascuno A ha zero settori pendenti, B e il contatore logico 3.968 ciascuno. L'offerta va a zero. A 1,6 s tornano 3.968 settori logici, la correzione corrente vale +265, l'offerta 4.233. Senza planned due dei cinque campioni a zero conservano offerta positiva. Un campione con R=0 e F=0 ricade invece nel ramo di avvio. Il profilo lungo a singolo rilascio lo incontra tre volte dopo l'avvio.

**Previsione sulle oscillazioni smentita come regola generale.** Con fermo, a 47 campioni, la variazione totale del fisso vale 17.862 settori con piano e 13.106 omettendolo. A regime veloce, 41 campioni, vale 4.756 contro zero, perché il tetto taglia le offerte in eccesso. A un solo passo la FIFO residua è sempre nulla e si ottiene lo stesso replay. Su membro B a 24 MiB/s l'aperto e il dinamico ottengono entrambi 23,992 MiB/s, il fisso 23,946. A tetto 8 il fisso ottiene 8,000 con entrambe le cadenze ma le attivazioni salgono da 161 a 1.601. Con 128 posti e tasso 32 anche il singolo rilascio aperto raggiunge 31,995. Il vincolo di profondità è parte della spiegazione.

Per SCHED-01 distinguere intervalli senza offerta, crediti esauriti, coda piena e mancati completamenti a parità di settori pendenti. Associare in futuro i delta dei membri a tempo CPU disponibile, IRQ, softirq, backlog TCP e avanzamento dei servizi. Riaprire soltanto con un controllo aperto a pari tetto, lavoro completo, costo dei risvegli e andamento delle latenze concorrenti.

## Riproduzione

Da `tools/kirkwood-sim` con Python 3.12.

```sh
head -n 9 sim08/release/DRBD.md | sha256sum
python3 -B -m unittest sim08.release.test_drbd
python3 -B -c 'import json; from sim08.release.drbd import report; print(json.dumps(report(),sort_keys=True))'
```

`report()` conserva i parametri differenti dai valori predefiniti e dieci campioni centrali di tre replay con stallo. `simulate()` espone l'intera cronologia degli eventi e del feedback. Le code in `high_sectors` sono A, B e logica. I massimi possono cadere in tempi diversi. `full_checks` conta le attivazioni già a coda piena con almeno un blocco disponibile. I picchi mobili usano intervalli aperti a sinistra e chiusi a destra.
