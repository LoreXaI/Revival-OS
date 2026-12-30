# RAID1-READ-02 · Quando conta la finestra e quando conta la copia?

**Due file sequenziali possono rallentare se la politica riduce l'anticipo e li concentra sullo stesso HDD.** Nel controllo a memoria costante bastano due finestre da 512 KiB e l'affinità di ciascun file con una copia diversa per eliminare i salti tra i file. Prima di considerare un cambiamento verificare se Linux li separa già. Per un solo file il beneficio dell'alternanza dipende dalla domanda, dai due supporti e dalla continuità del percorso.

Simulazioni temporali deterministiche di laboratorio. Base [RAID1-READ-01](../../raid1read/mech/README.md) c48b8be, candidata di riferimento a6c926c, Metodo 1.1 di main cde24dfb. Nessuna taratura sulle durate del guest. Nessuna qualifica del 7042, dei dischi o del firmware. Ipotesi e criteri iniziali in [PLAN](PLAN.md), verifiche esplorative in [CHECK](CHECK.md) e [AFFINITY](AFFINITY.md). Gli ultimi quattro confronti aggiungono PIN512 alle 340 righe precedenti, verificate invariate. Nella traccia ausiliaria two/PIN è stato esplicitato il permesso usato dal secondo lettore.

## Riproduzione

Dalla radice del worktree, Python 3.11 o successivo, sola libreria standard.

```sh
E="$PWD/wiki/docs/testing/evidence/raid1-read-02/v1"
cd tools/kirkwood-sim
python3 -B -m unittest raid1read02.adapt.test_adapt
python3 -B -m raid1read02.adapt --verify "$E/adapt.json"
```

Senza `--verify` il modulo scrive su stdout il JSON canonico. In Python `Replay("HYBRID", Scenario(), trace=[]).run()` restituisce le metriche e popola la lista fornita con tuple di comando IO, indice del flusso (−1 per la sonda) e permesso di cooperazione esercitato. Gli istanti di emissione alla coda, avvio sul dispositivo, fine meccanica, completamento CPU e fine consumo sono in ns. Consumo zero per dati non usati. I test confrontano le sequenze complete di sette controlli statici con il motore 01, verificano che l'arresto non anticipi la decisione, che la generazione precedente non alimenti il lettore dopo il salto e che la revoca della cooperazione impedisca nuove scelte sulla seconda copia.

## Motore e segnali

Il motore riusa `Case`, `IO`, `duration` di 01 e i prezzi mid e percentili di `core.lab`. Il nuovo ciclo gestisce due produttori, cambi di politica durante il trasferimento, controllo dell'ammissione aggregata e invalidazione su salto. Ogni HDD ha FIFO, quattro tag, un servizio meccanico alla volta e primo accesso in posizione. Il caso centrale ipotizza 80 MiB/s per membro, 30 µs per comando e 6+4 ms a ogni discontinuità. Un bus FIFO da 192 MiB/s sovrappone il trasferimento all'ultima parte del servizio. CPU unica, IRQ e lavoro differito per comando, 4 ms/MiB di lavoro utile sovrapposto alla consegna, 1 µs per scelta cooperativa e 2 µs per aggiornamento dinamico a ogni MiB salvo l'ultimo. La gestione dei consigli esterni è idealizzata a costo nullo. Il caso SSD imposta 240 MiB/s per copia e costo nullo per i salti, conservando il costo per comando.

File freddo da 264 MiB, primo lettore da 110 MiB/s. Il secondo compare a 500 ms e legge un file distinto da 32 MiB a 35 MiB/s. CPU, bus, membri e budget condivisi, vie di uscita indipendenti limitate a 111 MiB/s ciascuna. L'aggregato può superare una singola Gigabit. La sonda alternativa richiede 4 KiB al primo membro ogni 100 ms per 16 volte da 500 ms. In priority può superare solo la FIFO software. Nessuna replica ulteriore delle letture. I comandi sono di 128 KiB salvo il controllo wide, che consente aggregazione fino a 1 MiB nei limiti del credito e della prossima frontiera di MiB. L'aggregazione è un'ipotesi dopo il merge. Il modello non esegue Linux MD, readahead VFS, page cache, richieste NFS o NCQ.

| Politica | Decisione ipotetica |
|---|---|
| REF, GLOBAL512, GLOBAL1024 | Primo membro, 128, 512 e 1.024 KiB rispettivamente |
| SINGLE4, SINGLE8, COOP4, COOP8 | 4 oppure 8 MiB sulla prima copia o con rotazione per regioni LBA da 4 MiB |
| STREAM, SEQUENTIAL | Da 128 KiB a 1 MiB o al doppio di 128 KiB |
| RATE | V × T arrotondato in eccesso al multiplo di 128 KiB. V dall'ultimo MiB consegnato, T di 32 ms nel caso centrale |
| DEVICE | 8 MiB e alternanza sugli HDD, 512 KiB e membro singolo sugli SSD |
| PRESSURE | 8 MiB con alternanza. Durante la concorrenza 128 KiB sul primo membro |
| HYBRID | Come PRESSURE sotto contesa. Altrimenti 512 KiB su SSD, RATE su HDD con possibilità di prova ad almeno 8 MiB |
| NO_PROBE, NO_HYST, NO_COOP | HYBRID senza prova di crescita, con decisione su un solo campione, oppure senza alternanza |
| BATCH, PIN | HYBRID con 1 MiB sotto contesa dopo la soglia oppure con seconda lettura sempre assegnata alla seconda copia se consentito |
| PIN512 | GLOBAL512 con la medesima affinità della seconda lettura, senza alternanza all'interno di un file |

Le politiche dinamiche richiedono 16 MiB consecutivi su un file di almeno 32 MiB prima di aumentare la finestra. Su salto tornano a 128 KiB e ricominciano il conteggio. Le vecchie richieste drenano a parte. PIN può assegnare il secondo file a una copia diversa fin dal primo comando. L'alternanza per LBA richiede invece una finestra effettiva di almeno 4 MiB e il permesso di cooperazione. I controlli senza rotazione mandano tutti i comandi sul primo membro salvo PIN e PIN512. **La scelta di Linux può differire**. Il test considera il caso limite di due flussi insistenti sulla stessa copia.

Ogni MiB la prova di crescita usa la frazione di tempo in attesa dei dati, escluse le pause proprie del lettore. Due campioni consecutivi con attesa di almeno il 10% o velocità di almeno 90 MiB/s attivano la prova. Quattro campioni consecutivi sotto entrambe le soglie la disattivano. Non c'è stima preventiva dei tempi del supporto. La contesa vale finché entrambi i lettori chiedono dati o nei 200 ms successivi all'ultima sonda. Il freno per contesa prevale sulla prova di crescita. Con pause di 50 ms ogni 4 MiB l'isteresi riduce le inversioni della finestra da 124 a 2 lasciando la banda a 46,24 MiB/s.

## Esiti e controesempi

- Nel caso centrale REF raggiunge 78,20 MiB/s e i due globali 78,47. RATE si ferma a 2.688 KiB e 78,45 MiB/s. Il ritmo già limitato dal supporto mantiene la finestra sotto la soglia per cooperare. Alzando T a 64 ms si arriva a 106,67. Con T a 32 ms HYBRID ottiene 106,67 contro 78,45 senza crescita o senza rotazione. COOP4 e COOP8 arrivano entrambi a 109,28. Su SSD classificato correttamente bastano 512 KiB a HYBRID per 109,97, mentre la classificazione errata da HDD impegna 8 MiB a pari banda.
- Se il massimo per comando passa da 128 KiB a 1 MiB, STREAM usa 624 comandi contro 2.112 REF e 264 GLOBAL1024. CPU rispettiva di 4.014, 4.043 e 4.005 µs/MiB. Il risparmio è limitato al lavoro per comando e non identifica il costo del protocollo. Le finestre più grandi da sole mantengono lo stesso numero di comandi nel caso centrale.
- Con due HDD da 80 MiB/s e due file, GLOBAL512 genera 128 salti, 52,25 MiB/s sul primo e p95 di 65,48 ms per MiB sul secondo. HYBRID scende a 34,09 con 531 salti e p95 di 185,48 ms. PIN riporta il primo a 93,83 e la p95 del secondo a 28,57 ms, con picco aggregato di 8 MiB. **PIN512 elimina i salti** e dà 78,47 e 28,57 ms a parità di anticipo con GLOBAL512, 1 MiB aggregato. Con la seconda copia da 20 MiB/s PIN512 conserva 78,47 sul primo e la p95 del secondo sale a 50,85 ms. Su SSD la stessa riduzione da 506 salti a zero lascia inalterata la banda.
- All'arresto dopo 20 MiB HYBRID ha già ammesso 8.064 KiB inutilizzati. Con T a 256 ms e arresto a 90 MiB i budget 4, 8, 16 e 32 MiB producono 3.968, 8.064, 16.256 e 28.800 KiB inutilizzati a circa 100,8 MiB/s in tutti i casi. Un salto a 40 MiB lascia 8 MiB inutilizzati. Uno stallo di 250 ms sul secondo HDD lascia il p95 a 12,78 ms ma porta il massimo a 201,16 ms.
- Nelle tre combinazioni separate da 320 MiB, domanda 106 MiB/s e costi di salto 7, 13 e 16 ms, HYBRID raggiunge 102,74, 100,09 e 105,95 MiB/s contro i migliori riferimenti di 70,76, 91,89 e 105,96. Solo il primo supera le soglie. Sono sensibilità sintetiche su ipotesi distinte.

## Quanto impiega una contrazione?

Il [quaderno SCHED-01](../SCHED.md) discute l'eventuale supervisione. Qui solo quattro valori interi cambiano a istanti multipli di 250 ms. Limite per flusso e totale in KiB, permesso di cooperazione e riduzione a 128 KiB. Ogni lettore riceve al massimo la sua quota uguale del budget, limitata anche dalla domanda e arrotondata per difetto a multipli di 128 KiB. La contrazione blocca immediatamente le nuove ammissioni in eccesso. Il limite comprende lavoro in coda, pendente e pronto fino alla presa in carico del consumatore, che può trattenere a parte un comando per flusso. Il minimo di 128 KiB serve all'avanzamento della domanda. Nessuna garanzia sulla RAM fisicamente liberata.

Nella prova cut a 500 ms HYBRID ha 8.192 KiB ammessi, di cui 6.400 pronti. I comandi cooperativi precedenti terminano dopo 20,06 ms. Si torna entro 128 KiB solo dopo 70,48 ms. Il massimo tra consegne sale da 13,92 a 20,01 ms. Limitare invece a 1 MiB richiede 62,52 ms e mantiene il massimo a 13,92 ms. Il solo divieto di cooperazione lascia il credito invariato. Nella variante pool su COOP8 la contrazione aggregata da 8 a 4 MiB con due lettori richiede 45,85 ms. Con lettore da 13 MiB/s e COOP8 la revoca da 8 MiB a 128 KiB viene superata dopo 250 ms dalla nuova istruzione con ancora 4.864 KiB trattenuti. Un comando ricevuto non attesta un rientro.

## Lettura dell'estratto

`adapt.json` contiene 39 scenari e 344 righe `[scenario, politica, valori, obiezioni]`. Le condizioni sono in defaults e changes, le metriche in columns. Gli stati levels sono per lettore, ogni cambiamento registra istante ns, fronte di consumo KiB, tetto KiB e uso della cooperazione. transitions contiene istante ns, anticipo iniziale KiB, nuovo tetto esterno KiB, durata per rientrare ns, KiB pronti e durata per completare il lavoro cooperativo dopo revoca ns. Zero se non c'è attesa, null se un vincolo è superato prima di essere soddisfatto.

La banda primaria usa il tempo fino all'ultimo byte utile. L'aggregato considera i due file fino all'ultimo lettore. Il drenaggio include gli eventi residui, la CPU include anche sonde e drenaggio. I settori da 512 B e i comandi coprono i file, i salti includono le sonde. I massimi di anticipo, pronto e pendente non si sommano. joint_ns include i posizionamenti contemporanei fino al termine del primo lettore. Le obiezioni confrontano il riferimento più veloce sul primo file in ciascuno scenario, con gli stessi eventuali limiti esterni. Null identifica un riferimento, lista vuota il superamento dei soli criteri numerici di PLAN. Conservare il costo dell'abbandono, la durata del secondo servizio e le regressioni anche in presenza di una lista vuota.
