# SIM-07 · Cosa rallenta quando il NAS è occupato?

**La misura più utile è il tempo fra due consegne, insieme ai byte che gli altri servizi completano nello stesso intervallo.** Un GET veloce può lasciare fermo il concorrente. Un GET più lento può consegnare dati con maggiore regolarità. Nel laboratorio sperimentale Kirkwood le READ da 1 MiB riducono la pausa massima in tutti i 36 confronti simulati con 8 MiB. Il segno della variazione di banda dipende dal carico.

Il risultato orienta la scelta delle prossime verifiche. La previsione puntuale dei tempi fallisce in due dei quattro GET fisici storici. Restano aperti il limite Samba ordinario, la gestione del carico in produzione e la conferma fisica sotto contesa. Nessuna modifica al firmware o alle priorità.

## Su quali evidenze si può decidere?

| Domanda | Riscontro | Impiego |
|---|---|---|
| A parità di lavoro, il solo tempo CPU spiega il servizio? | In ARM926 il tempo trascorso quasi raddoppia con un secondo produttore, a CPU del server quasi invariata | Misurare attesa, completamenti e lavoro concorrente |
| Una banda simile garantisce continuità? | Nel secondo avvio ARM926 quattro pause lunghe per finestra con le attese concentrate, zero con le attese uniformi | Confrontare anche le pause e la progressione a volume costante |
| 1 MiB mantiene il vantaggio sotto check RAID1? | Nel guest tmpfs zero pause di almeno 500 ms contro sei, a fronte di una banda inferiore del 3,5% | Confrontare la continuità a parità di profondità. La stima del costo MD fallisce |
| Quanto vale il guadagno sul NAS? | Due coppie storiche concordano sulla fascia delle pause, solo una sull'ordine della banda | Ordinare le geometrie per continuità. Sospendere la stima di capacità e il giudizio sulle sessioni ordinarie |
| Quale politica adottare? | Una variazione del quanto può aiutare SMB mentre rallenta il concorrente | Conservare il compromesso per SCHED-01. Nessuna scelta di policy da questa matrice |

## Come cambia il lavoro sul core?

Il [modello SIM-07](https://github.com/LoreXaI/Revival-OS/tree/6e8d9cf81912d2cf665de15c498568e2c18ecc53/tools/kirkwood-sim/sim07) estende il calendario di SIM-05. Una richiesta produce lavoro per il processo, il filesystem, MD e le risorse che usa davvero. La catena di trasmissione cifrata comprende preparazione S1 Direct120, memoria, DMA e CESA. Seguono le due direzioni di rete, le IRQ, i poll NAPI e il lavoro TCP. Il successivo blocco a profondità uno dipende dalla consegna del precedente. Le code autonome continuano ad avanzare mentre la CPU è occupata. Per ogni GET la somma di lavoro proprio e attese lungo la sua catena ricostruisce la durata. Le viste CPU globale, per produttore e per contesto descrivono lo stesso core.

I tre profili variano insieme i prezzi di rete, worker e motore. Sono ipotesi di sensibilità. Lo sviluppo riusa il derivato ETH-06 turno 89 per IRQ e poll GE0 e le geometrie MEM-03 per i lotti. I limiti dei ring, il percorso reale delle cache, l'arbitraggio SATA e i tempi del singolo completamento DMA rimangono incerti. I flussi del modello ripartono dopo ogni consegna. L'aggregazione in blocchi e il diverso numero di consegne per READ contribuiscono direttamente alla differenza tra 1 e 8 MiB. Le 36 coppie non sono repliche indipendenti.

### Tre domande al guest ARM926

**Contesa CPU.** Linux 6.12.119 su VersatilePB, una CPU, TCP locale, 16 risposte verificate da 64 KiB per finestra. Nel primo avvio ogni risposta richiede almeno 80 ms CPU. La sequenza A/B/B/A alterna lavoro isolato e un concorrente sempre eseguibile. I GET sintetici durano 1,310 / 2,595 / 2,591 / 1,302 s. Il rapporto medio B/A è 1,985. Il server impiega circa 1,29 s CPU, incluse le letture del clock. Con il concorrente si registrano 16 intervalli su 16 di almeno 130 ms in entrambe le finestre e 64 unità di lavoro concorrente da 20 ms entro la fine di ciascuna. In isolamento le pause sono zero.

**Distribuzione delle attese.** Nel secondo avvio si aggiungono 1,28 s richiesti per finestra, distribuiti in 16 attese da 80 ms oppure quattro da 320 ms. Nel modello la durata è identica. Nel guest il secondo profilo finisce in media il 4,48% prima, ma il massimo arriva a 406–407 ms contro 172–177 ms. Le attese effettive totali differiscono di circa 110 ms. La granularità del timer è una spiegazione possibile. Il contatore finale delle ritrasmissioni è zero in entrambi gli avvii. Entrambi i controlli superano i criteri congelati. I tempi delle syscall su QEMU e le soglie di questi due controlli non si trasferiscono al servizio SMB.

**SMB cifrato e controllo RAID1.** Su P4 `a9cf1df4` adattata al guest, il client Linux mantiene un buffer da 1 MiB e una sola richiesta in volo. Le tracce confermano sette READ con limite 8 MiB e 49 con limite 1 MiB per lo stesso file sintetico da 49 MiB. Le sequenze hanno due avvii separati. In ciascuno, 8 e 1 MiB a riposo, 1 e 8 MiB durante due check distinti, poi 8 MiB a riposo. Ciascun controllo usa due membri virtuali da 512 MiB, metadata 1.0, limite di 32.768 KiB/s. La velocità di SMB è misurata sul client. Il progresso MD include anche i margini prima e dopo il GET.

Il primo adattatore aveva conservato il file su ext4 del RAID. Il piano congelato richiedeva RAM. L'eventuale presenza nella cache delle pagine resta ignota. Conserviamo questa serie b03 come osservazione esterna al profilo. L'errore precedente di confronto fra liste e tuple è avvenuto prima di creare il guest. Per b04 abbiamo fissato l'obbligo di verificare tmpfs ed ereditato le stesse previsioni, soglie e sequenza. Il risultato b03 era già noto. Nessuna regolazione sui risultati.

| Sorgente | READ | GET con check | MiB/s con check | Massimo | Intervalli ≥500 ms | MD fra campioni |
|---|---:|---:|---:|---:|---:|---:|
| ext4, descrittiva | 1 MiB | 6,452 s | 7,59 | 218 ms | 0/49 | 224 MiB |
| ext4, descrittiva | 8 MiB | 5,971 s | 8,21 | 1.003 ms | 6/7 | 192 MiB |
| tmpfs senza swap | 1 MiB | 6,556 s | 7,47 | 221 ms | 0/49 | 224 MiB |
| tmpfs senza swap | 8 MiB | 6,324 s | 7,75 | 1.030 ms | 6/7 | 192 MiB |

**Esito b04.** Il limite da 1 MiB mantiene il 96,5% della banda da 8 MiB durante il check, con massimo inferiore alla metà, zero pause contro sei. A riposo mantiene il 97,1% nel confronto iniziale, con massimo di 106 ms contro 713 ms. Il test di continuità passa in entrambi i casi. Il test sulla grandezza del rallentamento fallisce in entrambi. A 1 MiB, 11,18 → 7,47 MiB/s, il rapporto con check rispetto al riposo è 0,669 contro 0,959 previsto. A 8 MiB si usa la media dei due riferimenti, 11,66 → 7,75 MiB/s, rapporto 0,665 contro 0,955. Lo scarto è circa 29 punti percentuali a entrambe le taglie, oltre i cinque ammessi. L'errore comune invita a controllare il costo della concorrenza. Un singolo avvio non lo identifica. Il controllo MD è avanzato anche con la sorgente su un dispositivo separato, con zero degrado e mismatch ai bordi e ritorno a idle.

**Localizzazione sul client.** Sulla serie ext4 da 1 MiB il tempo complessivo fra fine di `submit` e fine di `recv` sale da 4,500 a 6,429 s. La successiva consegna locale richiede circa 14 ms complessivi in entrambi i GET. Nella serie tmpfs a 1 MiB il tratto fra i ritorni di `submit` e `recv` passa da 4,361 a 6,533 s. Quasi tutta la differenza precede quindi il ritorno di `recv`. Il tratto comprende anche attese del client, lavoro remoto e trasporto. Le tracce non separano la quota dovuta al singolo processo, al bus o ai dispositivi. La 8139cp virtuale non esercita il MAC Marvell. Il provider crittografico del silicio resta fuori dalla prova.

### Quanto trasferisce il modello alle tracce fisiche?

B ha riletto i grezzi privati del [turno 92](eth06-f6.md). A ha ricostruito separatamente le soglie da 16 a 48 MiB dalle [consegne pubblicate](evidence/eth06/live-92-v1/physical.json). Le due riduzioni coincidono. Le quattro finestre H3/P4 condividono un avvio già studiato. La previsione delle nuove metriche precede la riduzione di B, ma i risultati di base erano noti. Nessun fit su queste finestre.

| GET da RAM, GE0 QD1 | MiB/s previsti → osservati | Massimo previsto → osservato in ms | Pause ≥500 ms osservate | Errore sulla variazione fra intervalli di 16 MiB | Tempi |
|---|---|---|---:|---:|---|
| a8 | 12,29 → 12,62 | 659 → 667 | 6 | −51 ms | entro i limiti |
| b1-r3 | 12,14 → 12,22 | 87 → 113 | 0 | +57 ms | entro i limiti |
| b2 | 12,14 → 11,64 | 87 → 307 | 0 | −273 ms | fuori |
| a2 | 12,29 → 9,55 | 659 → 1.157 | 6 | +436 ms | fuori |

Il primo intervallo misura il tratto 16–32 MiB e il secondo 32–48 MiB. L'errore è previsione meno osservazione. Il limite congelato è 15% della durata osservata per GET e per tratto, più 100 ms sulla differenza secondo meno primo. B2 supera il limite sul secondo tratto e sulla differenza. A2 lo supera anche sulla durata complessiva. In entrambe le coppie 1 MiB conserva almeno il 90% della banda con zero pause di almeno mezzo secondo contro 4–6 previste a 8 MiB. La seconda coppia inverte l'ordine della banda. La fascia delle pause è più affidabile dell'esatto tempo risparmiato.

Nell'insieme più ampio della campagna dedicata si osservavano 0/392 contro 21/28 intervalli di almeno mezzo secondo. I nuovi calcoli riusano un sottoinsieme e non aumentano la numerosità. Il massimo di 307 ms durante il GET con 526 ritrasmissioni non attribuisce da solo la pausa a TCP. QEMU ha riprodotto pause anche senza ritrasmissioni. La coincidenza temporale tra recupero TCP e consegna va verificata per ciascuna READ.

## Che cosa succede agli altri servizi?

La matrice contiene 125 scenari. Nei 12 carichi con tre profili di costo ciascuno, passando da 8 a 1 MiB la pausa massima scende dell'86,1–88,3%, mentre la banda cambia da −4,39 a +11,91%. In sei coppie nemmeno 8 MiB attraversa la soglia di 500 ms. A due secondi, l'avanzamento del servizio concorrente cambia fra 0 e +7,96% nelle 24 coppie pertinenti, quello di MD fra +2,68 e +9,35% nelle nove pertinenti. Questi intervalli descrivono i punti provati, senza significato probabilistico.

**Solo simulazione, READ da 1 MiB, profilo base.** Le velocità sono MiB/s completati fino all'ultima consegna dei 49 MiB. Il concorrente può avere una richiesta in corso alla fine. L'avanzamento di MD è per membro.

| Origine e concorrenza | SMB | Massimo in ms | CPU occupata | Altro servizio | MD |
|---|---:|---:|---:|---:|---:|
| RAM isolata | 12,14 | 87 | 57,1% | — | — |
| RAM e NFS GE0 | 10,31 | 98 | 65,9% | 45,10 | — |
| RAM e NFS GE1 | 11,42 | 91 | 70,9% | 46,97 | — |
| RAM e RX GE1 a 2 MiB/s | 11,98 | 89 | 59,1% | 2,00 | — |
| RAM e RX GE1 libero | 9,99 | 103 | 86,9% | 27,79 | — |
| RAM e RX libero, quanto 10 ms | 11,66 | 90 | 84,3% | 21,19 | — |
| RAID1 e NFS GE1 | 10,02 | 100 | 57,7% | 25,03 | — |
| RAID1 e NFS GE1 con check | 10,02 | 102 | 56,0% | 3,44 | 54,78 |

**Contesa e fase.** Separare le porte riduce l'attesa sulla fila TX comune. Il core rimane condiviso. Con RX libero passare da 2 a 10 ms di quanto favorisce SMB a costo dell'RX. Nel profilo RAID1 l'arbitraggio FIFO dei lotti riduce l'avanzamento NFS mentre il check prosegue. La dimensione delle richieste NFS e il prezzo della coda SATA sono ipotesi decisive. Aggiungendo un impulso dashboard da 100 ms il massimo SMB in RAM varia da 119 a 125 ms secondo la fase. Una ripresa disco imposta di 6,5 s porta la prima pausa a circa 6,59 s. Il tempo di riattivazione reale dipende dal dispositivo e dal suo stato.

**Controllo con le due porte fisiche.** Nelle tracce a domanda libera del turno 84a i traguardi mostrano 403 alternanze RX e 254 TX. Sono incompatibili con il completamento integrale di un trasferimento prima che l'altro avanzi. Non identificano la simultaneità di singoli descrittori. La banda aggregata RX osservata è circa 69,56 MiB/s contro 65,70 simulati, la TX 152,90 contro 115,35. Volume, estremi dell'intervallo e conteggio dei traguardi differiscono. È un controllo di plausibilità.

## Addendum · Limitare l'offerta aumenta la banda utile complessiva?

**Nessuna inversione robusta osservata.** La soglia fisica resta da determinare. Nel [turno 84](evidence/eth06/turn84-v1/ladder-84.json) il PC e il portatile hanno scambiato 64 MiB per porta, TCP RAM e blocchi da 64 KiB. B ha confermato con i grezzi privati anche il segno fino al drenaggio. Il valore libero è banda raggiunta. Non conosciamo la richiesta che si sarebbe prodotta senza vincoli.

| Verso del NAS | 8 MiB/s per porta | Domanda libera | Ritrasmissioni con limite → libere |
|---|---:|---:|---:|
| RX | 16,011 MiB/s | 62,455 MiB/s | 7 → 163 |
| TX | 16,015 MiB/s | 173,470 MiB/s | 0 → 0 |

La riduzione delle repliche RX da sola non compensa la riduzione di offerta. Mancano gradini prossimi alla saturazione a pari dose. In 84a RX su GE0 da sola arriva a 71,59 MiB/s, la coppia a 69,56. Cambiano numero di flussi e dose complessiva. In 83 i gradini da 2 e 4 MiB/s per porta seguono l'offerta su 16 MiB per flusso. Il confronto non localizza una soglia di regolazione.

**Sensibilità simulata.** SMB 1 MiB QD1 sempre disponibile su GE0, concorrente a offerta variabile su GE1. Sono 44 livelli inclusa la domanda libera, due servizi e tre profili di costo, 264 casi. Somma dei byte applicativi consegnati nello stesso intervallo. Confronti a 0–6, 1–6 e 0–5 s, tutti prima della fine del primario. Per isolare un'inversione si esige un guadagno superiore al margine conservativo di 4,25 MiB in tutti e tre gli intervalli, un blocco per flusso, bordo e configurazione. Il margine copre la discrezione delle consegne. Per ogni profilo si riportano anche i dati sotto soglia.

| Concorrente | Prima offerta con parità persistente con il libero, basso / base / alto | Totale libero di base | Totale al gradino precedente |
|---|---|---:|---:|
| TCP RX | 33 / 28 / 23 MiB/s | 37,64 MiB/s | 36,83 a 27 MiB/s |
| NFS | 51 / 47 / 42 MiB/s | 58,18 MiB/s | 57,23 a 46 MiB/s |

Il primo punto di parità indica che da quel limite in poi entrambi i flussi consegnano gli stessi byte del libero nei tre intervalli. A costo alto NFS, 41 MiB/s sembra guadagnare 128 KiB sul libero dopo sei secondi. Il controllo successivo lascia un vantaggio di soli 128 KiB anche a 20, 30 e 40 s, con gli stessi byte SMB. Fra 20 e 40 s il guadagno incrementale è zero. La differenza iniziale è compatibile con la fase di consegna.

Per superare il libero nei due confronti di base, il gradino inferiore dovrebbe evitare rispettivamente più di 0,80 e 0,95 MiB/s di lavoro utile perduto. A produttività costante equivalgono a circa 21 e 16 ms per secondo di capacità esclusivamente persa dal libero. È un calcolo di pareggio condizionale. Il modello non genera autonomamente perdite crescenti o il controllo di congestione Linux. I dati non giustificano un limite di produzione.

### Quali osservazioni distinguono le due direzioni causali?

La [riduzione TCP](evidence/sim07/v1/tcp.json) aggrega le sole 14 finestre valide del turno 85. Si conta ogni socket una volta e ogni delta globale una volta per host e finestra. I contatori globali includono eventuale traffico di controllo.

| Verso | Ritrasmissioni | DSACK | Loss Probe globali | FastRetrans globali | Fuori ordine al ricevitore | RTO |
|---|---:|---:|---:|---:|---:|---:|
| RX | 66 | 66 | 66 | 0 | 0 | 0 |
| TX | 271 | 0 | 7 | 264 | 207 | 0 |

- **RX.** Il resto su MSS 1.448 B vale 912, 376 e 752 B per scritture da 32, 64 e 128 KiB. È una firma aritmetica da verificare sulla segmentazione reale. In [189](evidence/eth06/f6-86-v1/block189.json) il secondo ingresso è a 3.947,170 µs, l'ACK cumulativo nel driver a 3.992,275 µs. I 45,105 µs possono includere la reazione al duplicato. Il [controllo Ryzen verso ARM926](evidence/eth06/live-92-v1/audit.json) riproduce spontaneamente armamento con 42 segmenti e SRTT 988,625 µs, quattro tick, scatto, replica da 376 B e DSACK. Questo identifica un meccanismo possibile. Sul blocco storico manca lo stato istantaneo del mittente. La [domanda libera](evidence/eth06/f6-86-v1/history.json) ha geometrie differenti.
- **TX.** SACK e recupero rapido ammettono perdita, ritardo dell'originale e riordino. Sul [GET con 526 ritrasmissioni](evidence/eth06/live-92-v1/physical.json), 761.648 B danno 1.448 B medi e un RTO. Manca l'allineamento evento per evento con il massimo della READ 42. Su un [altro GET con osservatore pre-GRO](evidence/eth06/physical-94-v1/igb.json) i tre buchi appartengono alla READ 47, con chiusura in 2,681 ms. La pausa massima di 113,429 ms appartiene alla READ 30 e 101,850 ms precedono il primo dato. I recuperi osservati non spiegano quel massimo.

**Ipotesi da tenere aperta per SCHED-01.** Il ritardo del core può ritardare ACK e risveglio, provocare recuperi e creare altro lavoro. Un concorrente può anche ritardare contemporaneamente servizio e TCP. La riduzione della finestra di congestione può smorzare la coda. Per distinguere le ipotesi servono precedenza sullo stesso clock e stato del socket, andamento di coda, IRQ e softirq per byte utile, intervallo prima del primo dato, ACK, DSACK, cwnd, dati pendenti e avanzamento del concorrente. Separare perturbazione e risposta dopo il ritorno alla stessa offerta. Misurare se l'eccesso di lavoro decade, persiste o cresce fra intervalli successivi. La verifica discriminante è una piccola riduzione reversibile vicino al limite effettivo, in entrambi gli ordini e a composizione costante. Richiedere più byte utili complessivi, senza scaricare il costo sull'altro servizio. Mancano queste osservazioni per stabilire esistenza, soglia e stabilità del circuito sul silicio. Nessuna nuova campagna avviata.

## Dove si sospende il giudizio?

- **Trasferibilità.** La [composizione 96](https://github.com/LoreXaI/Revival-OS/blob/a10ad8e6b058a84cb33755b7400c7bc6ce863b56/wiki/docs/testing/p4.md) include P4, NAPI condizionale, SATA-01B, ext4 modulare con `forced_shutdown`, SATA-02 e riaggancio dei servizi. Il riscontro passivo di B incontra le note kernel 96, una p1 successiva da ricevuta `596a925`, tre sostituzioni in RAM per aMule, dischi in rotazione e GE1 scollegata. La p1 non è stata riletta integralmente. Quattordici delle 17 impronte del lettore storico coincidono. Cambiano valutatore storage e due produttori. Nel replay host i frame del produttore C passano per il valutatore corrente e il lettore SD1 storico. La compatibilità del controllo completo resta da dimostrare. Nessun nuovo carico fisico o stop di servizi. Una replica isolata non chiarirebbe il progresso fra servizi.
- **Regressioni.** SIM-05 conserva le inversioni con la fase. SIM-06 conserva due inversioni sulla banda aggregata. Nella [validazione 94](eth06-f6.md) l'errore relativo medio assoluto delle IRQ e dei poll era sceso rispettivamente al 7,04% e al 6,57%, con due inversioni su sei per ciascuno. Nel turno 95 il ritmo imposto RX è ben riprodotto ma il costo CPU globale di R1 isolata cambia segno rispetto alla previsione. Solo 01–04 e 07–08 ammesse. 05, 06 e 09 diagnostiche, 10–12 mai avviate. R1, riciclo TX e selezione adattiva restano sperimentali.
- **Ponte e hardware.** [QK-01](qk01.md) conserva lavoro per membro, rete virtuale e replay del core. Mancano un contratto originale univoco QK-02 e una specifica identificata ETH-02G nelle revisioni ispezionate. Il censimento usa la copertura per funzione. Restano aperti la retroazione completa del guest, gli eventi reali dei ring, il costo delle sonde, la mappatura completa di baie, LED ed eSATA. L'enumerazione delle quattro porte 7042 e delle due SoC non qualifica i percorsi elettrici. Uno stato energetico incerto non dimostra lo standby.

## Che cosa consegniamo alle attività successive?

1. **SCHED-01.** Usare avanzamento per servizio allo stesso istante, tempo alla prima consegna, massimo intervallo, pause sopra soglia e lavoro completato per unità di CPU. Registrare la fase di dashboard e guardie. Un calo di progressione con coda CPU in aumento è un segnale da verificare. Se il core si libera mentre NFS rallenta, controllare le code dei dispositivi. Nessun limite permanente ricavato da questi esempi.
2. **MEM-04.** Separare copia evitata da S1, copie interne, riferimenti, DMA e cache. [MEM-03](mem03-close.md) mostra un vantaggio locale di QD2 su QD1 fino al 4,83% nei punti recuperati. QD1 rispetto al nativo aveva perso il 21,08%. Conservare profili distinti per la variante CPU XOR 0011 e il polling. Occorrono riscontri su callback, sveglia e ripresa effettiva di MD prima di preferire uno schema di notifica.
3. **Applicazioni e banco.** Per decidere il limite SMB ordinario servono READ effettive e profondità predefinite, scritture, riproduzione e concorrenza. Se la decisione dipende dall'isolamento tra servizi, il confronto minimo è una coppia a pari domanda, prima separata poi concorrente, con avanzamento di entrambi e identità dei controlli verificate da B. Preservare avvio, configurazione dei servizi e guardie. La copia Windows da 4 GB resta distinta dal GET Linux da 4.097 MiB. Nel tentativo SD1 -10 la sorgente era integra, ma `DIAG_FUTURE` ha fermato la copia a 1.048 MiB. Rimane da verificare la coerenza delle generazioni durante il rinnovo termico. Nessuna copia interrotta è una misura completa.

## Come verificare le evidenze senza il NAS?

Nel ramo `experimental/kirkwood-sim`, da `tools/kirkwood-sim`, eseguire `python3 -B -m sim07 --verify --jobs 4`. Il [censimento delle fonti](https://github.com/LoreXaI/Revival-OS/blob/6e8d9cf81912d2cf665de15c498568e2c18ecc53/tools/kirkwood-sim/sim07/COVERAGE.md) completa i limiti di copertura. Gli avvii già consumati rimangono separati dalla replica dei calcoli.

- [Previsioni e criteri iniziali](evidence/sim07/v1/predictions.json) e [verdetti con errori separati](evidence/sim07/v1/score.json)
- [Matrice completa con bilancio dei tempi](evidence/sim07/v1/matrix.json), [regressioni storiche](evidence/sim07/v1/history.json) e [controlli rete e memoria](evidence/sim07/v1/anchors.json)
- [Piano di riduzione del turno 92](evidence/sim07/v1/retro92-plan.json) e [soglie rilette da B](evidence/sim07/v1/retro92-results.json)
- [Offerta, byte concorrenti e controllo a 40 s](evidence/sim07/v1/offered.json)
- [Guest con concorrente CPU](evidence/sim07/v1/sim07-arm926-b01.json) e [guest con attese concentrate](evidence/sim07/v1/sim07-arm926-b02.json)
- [SMB da ext4](evidence/sim07/v1/sim07-arm926-b03.json) e [SMB da tmpfs](evidence/sim07/v1/sim07-arm926-b04.json)
- [Manifesto, revisioni e limiti](evidence/sim07/v1/manifest.json) e [inventario SHA-256](evidence/sim07/v1/SHA256SUMS.txt)

La replica dei calcoli usa gli estratti pubblicati. Nuovi avvii con le immagini di laboratorio, verifica degli identificativi originali e controllo dei grezzi privati richiedono il deposito dei responsabili. La sintesi destinata al [registro ufficiale di main](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/laboratorio.md) resta a carico di A in sede di integrazione. La pubblicazione qui riguarda il solo ramo di ricerca.
