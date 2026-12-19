# Kirkwood · rapporto di fase 4

**Decisione per il prossimo banco.** Misurare il profilo temporale di una singola callback NAPI, soprattutto l'intervallo fra ingresso e riarmo effettivo di MAIN. Su r4, C1 e C2 associare nella stessa osservazione TX, RX, tentativi e successi di refill, esito di completamento, uscita e tempo sottratto dalle hard IRQ. Campionare con e senza sonda per stimarne il costo. Questa misura distingue la raccolta dei TX a linea mascherata dal nuovo ingresso IRQ. I conteggi per secondo lasciano entrambe le possibilità aperte.

Nel simulatore **C2 risparmia CPU se i TX arrivano abbastanza separati dal servizio RX. Quando un lotto TX cade durante quel servizio, C1 può passare davanti**. Conta anche la durata ipotizzata del servizio. Nessuna promozione di driver, crediti o soglie SATA. La verifica sul TS-419P+ resta da fare.

## Stessi arrivi, esiti diversi

[505 replay individuali](examples/full-matrix.tsv) · [manifest](examples/full-manifest.json) · [comandi](README.md) · [dati di esempio](examples/sample/manifest.json).

C1 separa il credito TX. C2 conserva C1 e separa anche il refill. Nelle tabelle il credito TX delle due varianti è 64. r4 conserva il budget condiviso. RX 64, timer Ethernet RX/TX 250/0 µs, SATA 0/0. Ciascuna riga riporta la mediana delle tre repliche su 6 ms virtuali. Tempi in µs simulati, CPU occupata totale con un solo core. La colonna IRQ conta le azioni Ethernet in ordine r4, C1, C2.

| Rete e dischi | Costi | r4 | C1 | C2 | IRQ Ethernet | Ordine per CPU crescente |
|---|---|---:|---:|---:|---|---|
| spaced-light | mid | 1.925,421 | 1.925,421 | 1.909,821 | 24 / 24 / 24 | C2, r4 = C1 |
| edge-light | mid | 1.925,421 | 1.925,421 | 1.909,821 | 24 / 24 / 24 | C2, r4 = C1 |
| edge-light | high | 3.747,216 | 3.664,416 | 3.764,976 | 12 / 12 / 24 | C1, r4, C2 |
| spaced-light | high | 3.847,776 | 3.847,776 | 3.764,976 | 24 / 24 / 24 | C2, r4 = C1 |
| burst-light | mid | 1.876,851 | 1.869,051 | 1.861,251 | 12 / 12 / 12 | C2, C1, r4 |
| spaced-busy | mid | 2.584,861 | 2.584,861 | 2.569,261 | 24 / 24 / 24 | C2, r4 = C1 |
| burst-busy | mid | 2.535,551 | 2.527,751 | 2.519,951 | 12 / 12 / 12 | C2, C1, r4 |

- **Effetto del ritmo.** Su `spaced-light` e `edge-light` rimangono identici i dodici lotti RX, il periodo di 400 µs, le richieste software, i completamenti SATA e il jitter. Spostare i 63 TX da circa 80 a 320 µs dopo ciascun lotto di 40 ACK inverte la classifica a costo alto su tutti e tre i semi. A costo medio il cambiamento lascia invariato l'ordine CPU. Nella variante `burst`, periodo 155 µs e fase TX 250 µs, un timer può aggregare due lotti. A costo medio C1 guadagna sei poll su r4 e C2 altri sei su C1.
- **Effetto dei costi.** Su `edge-light` C2 risparmia 4,200 µs su C1 con costi bassi e 15,600 µs con quelli medi. Con costi alti C2 richiede 100,560 µs in più confrontando le mediane. Le differenze C2 meno C1 per seme sono +96,960, +96,960 e +100,560 µs. La differenza fra mediane può divergere dalla mediana delle differenze. L'inversione rispetto a r4 è più debole della somma delle escursioni delle due serie. La sola graduatoria numerica è insufficiente per selezionare la build.
- **Meccanismo e incertezza.** Nel primo lotto `edge-light` con seme 17 i TX arrivano a 327,668 µs. Con costi medi C1 ha terminato il secondo poll a 312,766 µs. Con costi alti il primo poll di C1 termina a 380,696 µs, con 40 RX e 24 refill. Il successivo tratta anche i 63 TX mentre r4 li divide in 48 e 15. C2 elabora 40 RX e 40 refill già nella prima callback. Nel modello l'effetto del riarmo avviene all'ingresso a 263,876 µs, benché il lavoro termini a 415,306 µs. Si ottiene quindi un secondo IRQ. **La posizione reale della lettura MAIN e del riarmo dentro la callback potrebbe eliminare l'inversione.** Il profilo edge è un controesempio costruito cercando la zona di transizione sul solo carico leggero. Non rappresenta una frequenza osservata.
- **Costo e latenza.** In `burst-busy` medio il p95 RX della replica mediana è 355,150 / 352,980 / 377,940 µs. Quello del produttore è 693,798 / 685,998 / 678,198 µs. Con C2 il produttore termina prima, ma l'RX riceve il credito di servizio solo a fine callback. Per replica ci sono 480 RX e 12 richieste software. Con 12 osservazioni il p95 coincide con il massimo. Nessuna inferenza su RTT, SMB o dashboard.

### Separazione della domanda

A parità di seme si filtrano le stesse triple di arrivo. In `spaced-light` con costi medi si ottengono le seguenti mediane in µs. Il solo disco ha 24 completion e nessun TX. I due profili storage hanno una coppia di completion ogni 430 o 70 µs con jitter indipendente. Il lavoro differito ha priorità inferiore a NAPI.

| Domanda | CPU r4 | CPU C1 | CPU C2 | p95 SATA C2 |
|---|---:|---:|---:|---:|
| Ethernet | 1.005,840 | 1.005,840 | 990,240 | assente |
| SATA | 140,025 | 140,025 | 140,025 | 13,880 |
| Entrambi | 1.145,865 | 1.145,865 | 1.130,265 | 60,182 |
| Entrambi e produttore | 1.925,421 | 1.925,421 | 1.909,821 | 60,182 |

Il costo CPU dei dispositivi qui si somma esattamente. L'attesa del completamento differito cresce di 46,302 µs con Ethernet. La priorità fissa scelta spiega perché un task aggiuntivo non altera quel p95. Il modello non quantifica la contesa sul bus.

### Cronologia verificabile

Nella [traccia](examples/sample/timeline.jsonl) filtrare `offset_ns=2000` e `cpu_first=false`. Unica modifica nel controllo a 60.000 ns è la posizione di una completion. CPU occupata totale 38.991 ns e tempo IRQ-off 7.540 ns in entrambi i casi.

| Istante virtuale in ns | Evento | Effetto |
|---:|---:|---|
| 0 | 1, 4 | 32 TX pronti, timer TX immediato |
| 2.000 | 2, 5, 8 | completion SATA e visibilità GE0, Orion vede solo 11 |
| 3.000 | 3, 11 | produttore pronto durante IRQ-off |
| 3.200 | 13 | inizio gestore MAC |
| 4.900 | 16 | NAPI inizia 13.610 ns di CPU |
| 5.000 | 6, 19 | il ponte diventa visibile su 9, NAPI sospeso |
| 6.200 | 22 | azione SATA, una risposta confermata |
| 9.640 | 25 | ripresa NAPI dopo 4.640 ns, restano 13.510 ns |
| 23.150 | 26, 27 | fine NAPI e avvio del completamento differito |
| 24.750 | 29 | il produttore parte dopo 21.750 ns di attesa |
| 40.991 | 30 | produttore completato |

Spostando SATA a 60.000 ns il produttore parte a 18.510 e finisce a 34.751 ns. **L'attesa diminuisce di 6.240 ns** per 4.640 ns di gestione IRQ e 1.600 ns differiti fuori dal suo percorso. Le due precedenze al bordo danno qui lo stesso risultato. Con SATA a zero la linea 9 è visibile durante l'ingresso Orion, resta in attesa di una nuova fotografia e il produttore termina ancora a 40.991 ns. Quando i due ingressi sono già visibili insieme, il test `test_both_visible` verifica invece una sola entrata e l'ordine MAC, SATA, poll, completamento differito, produttore.

## Copertura, esclusioni e riproducibilità

I 405 replay principali combinano cinque famiglie, tre semi, tre profili CPU e nove configurazioni. Si aggiungono 81 prove con componenti disattivati, nove controlli misti, sei cronologie e quattro casi negativi. I semi base sono 17, 47, 83, con incremento di 100 per validation e 200 per test. Le varianti della stessa traccia mantengono lo split. Si confrontano i crediti 16/32/48/64 di C1 e C2 senza adattamento online.

- 446 simulazioni completate, 54 errori di capacità, tre timeout, un arresto del guardiano e un mancato progresso EXT. A costi alti in `burst` 53 su 54 hanno scarti, quindi manca una graduatoria valida. Due casi di `spaced-busy` superano l'orizzonte. I controlli negativi coprono anche 32 risposte sulla stessa porta, timer a fine finestra e arresto in un poll.
- La vista statica registra 221 astensioni, 189 configurazioni dominate, tre preferenze locali alla singola coppia di condizioni e 92 esclusioni sintetiche, compresi casi privi di obiettivi applicabili. Le 76 finestre fisiche restano disponibili separatamente e non entrano nella selezione a quattro obiettivi. La vista locale contiene 17.295 decisioni simulate. Nessun addestramento.
- [Taratura](adapters/physical.md), [errori assoluti e relativi](examples/validation.tsv) e [dispersione e inversioni](examples/replicas.tsv). Su 76 osservazioni da 152 file, 74 completate e due interrotte. Con C2 e TX 0 il riferimento per frame in validazione ha errore percentuale assoluto medio sugli IRQ/s del 13,20% a NFS 8 MiB/s e del 4,03% a NFS libera. A TX 64 e 128 libero sale al 20,02% e 18,97%. La CPU per callback rimane ignota. I contatori e i byte Ethernet non coprono lo stesso intervallo. La sessione quotidiana disponibile dura 1.722,855 s e resta indivisa. Mancano le singole cause EXT e una validazione esterna di r4 e C1.
- Le sei suite Ethernet storiche e i confronti C su 22.267 callback sono passati. La suite SATA con albero r4 ha superato 27 test, compresi 65.536 confronti di snapshot Orion e PCIe e la riproduzione degli allegati. Le 960 sequenze ACK sono identiche anche con i moduli importati. I 32 casi pendenti su 480 in una delle ipotesi sono costruiti e riguardano soglie attive. Il profilo 0/0 resta separato. Per TX sostenuto, deficit C3, OOM, EXT e mapping vedere i [risultati differenziali](devices/mac.md).
- Revisione indipendente del calendario contro un arbitro a singolo tick su 500 scenari e 17.500 lavori. Ricontrollati anche 2.160 replay per conservazione delle richieste e del tempo. Corretti il lock TX, il timer OOM, il doppio conteggio NCQ, le linee pendenti a fine finestra e l'isolamento delle tracce. Le ultime due verifiche proteggono inoltre impronte dei supplementi e separazione degli split.
- Due cloni locali puliti e superficiali del commit `fc45c257f8a77b933b8438d9c68445c7d41b357d`, con PYTHONHASHSEED 19 e 38, hanno superato 33 test ciascuno e riprodotto i [29 file scientifici](examples/scientific.sha256). I manifest coincidono salvo il timestamp. Senza albero Linux due prove SATA native sono saltate, già eseguite con l'albero. Il dataset completo e le viste rimangono fuori dalla storia Git. La [procedura](README.md) li ricrea nella directory scelta.
