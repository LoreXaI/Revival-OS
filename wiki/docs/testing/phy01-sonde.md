# Quali misure richiedono un firmware diagnostico?

**Gruppo separato di PHY-01 · 1.91 sperimentale, kernel 96, Linux 6.12.119.** Il banco resta sulla 96. La sessione strumentata potrà seguire la [campagna ordinaria](phy01.md) e la valutazione dei suoi contributi. Il gruppo elenca misure condizionali. Per la ripresa è selezionato il [kit DIAG v1 verificato offline](https://github.com/LoreXaI/Revival-OS/blob/08b8e18cf59f2822c738546e4022a084b701e5d1/wiki/docs/testing/phy01-diag.md). Installazione e rientro richiedono un via NOR specifico.
[SIM-08](sim08.md) separa il superamento del limite di velocità dal drenaggio al checkpoint e indica le misure S5 per distinguerli.


## Qual è il limite della 96?

Il kit 96 usa la configurazione `e6f1dd08`, con TCP_DIAG e contatori nativi. Nel kernel mancano BPF_SYSCALL, KPROBES e PERF_EVENTS. FTRACE è selezionato, ma TRACING, EVENT_TRACING e TRACEPOINTS non sono attivi nella build. Le sonde esterne del ricevitore non vedono il momento in cui il driver NAS ha letto un registro.

Il [turno 85](eth06.md) e la [91 R4](eth06-f6.md) sono riferimenti tecnici. I loro kernel includono codice sperimentale, i loro abbinamenti con RootFS1 e p1 differiscono dalla candidata corrente. La 91 R4 abilitava il riarmo condizionale mediante selettore. La 96 lo integra direttamente. Un valore identico dei selettori fra due prove storiche non dimostra l'equivalenza con la 96.

## Gruppo unico di misure interne differite

I codici rimandano alle domande dell'[inventario](evidence/phy01/v1/inventory.json). Ogni riga riguarda la sola parte non osservabile dall'esterno. La colonna finale definisce quando mantenerla dopo il riesame.

| Misura | Riuso e lacuna | Quando serve |
| --- | --- | --- |
| S1 · K6, ETH F2, NET15/17/24, MEM01. Cronologia per poll di produzione e recupero TX, ultima lettura MAIN, esito di completamento e riarmo | ETH-T0 di 85 e 91 R4 conserva le ultime due letture MAIN del campione, esito di completamento e scrittura. Mancano identità e generazione del descrittore comuni alla pubblicazione e al recupero. Verificare che ogni punto sia sullo stesso clock e collegabile al lotto TX. Il tempo dopo la scrittura non misura la deasserzione del livello. | Se la differenza di IRQ o di progresso è riproducibile, separare produzione, attesa del poll e lavoro di recupero. Nessuna replica per aspettare un rifiuto casuale. |
| S2 · F2.2–4, NET05/10/16, MEM06. Costo per descrittore, map/unmap, linearizzazione, anello e restituzione della proprietà | Riutilizzare i bilanci driver–MAC di 85. Servono taglia, allineamento e identificatore di lotto per la distribuzione dei costi. La prima osservazione della proprietà restituita fornisce un limite superiore al completamento. | Se contatori e cronologia esterna lasciano una discrepanza locale misurabile. Una sonda software da sola non data il passaggio sul filo. |
| S3 · MEM12/13/14. Addebito reale e decisione interna TCP | Occorrono costo della singola testa, size_goal, max_window, wmem_queued, credito e posizione del controllo rispetto allo svuotamento del backlog, anche alla sedicesima allocazione. La cache NAPI SKB della 91 R4 riguarda un altro percorso. Nessuno dei due kit storici copre questa sequenza. | Se il parziale del primo invio o il rilascio del credito rimane ambiguo dopo le prove per socket. Discriminare configurazione, geometria e ACK concorrenti prima di cambiare il modello. |
| S4 · NET08–13/26, MEM17, APP03. Decisioni del TCP sul NAS e loro costo sotto contesa | Collegare per socket timer armato, scadenza, riprogrammazione, invio, ritrasmissione effettiva, sequenza e ACK. F2.5 scarta SYN/FIN/RST. Le marcature 6 e 7 delimitano parte della ritrasmissione senza la causa del timer, TSval o opzioni SACK. Riusare il metodo del mittente Ryzen solo come controllo esterno. | Se si riproduce un episodio osservabile senza causa discriminata. Per B2 occorre una nuova cronologia. Il vecchio totale di 526 non può essere scomposto a posteriori. |
| S5 · MD01–05/09–11, MEM09/10. Attese interne di check, lettura anticipata e SATA | S5.20–25 misura i drenaggi EDMA per porta. [L’attribuzione per IRQ](#quanto-si-puo-misurare-sul-7042) rimane aperta. La separazione fra attesa MD, emissione e completamento dei bio, servizio sui membri e attesa del core richiede correlazione aggiuntiva. | Se i contatori di avanzamento, CPU, code e membri non distinguono il collo di bottiglia. Una variante della profondità compilata sarebbe un confronto distinto, soggetto a revisione. |
| S6 · MEM05/06/15, NET18/21, APP01. Attribuzione interna del costo per MiB | Solo per separare accodamento CESA, completamento e risveglio, copia, DMA e lavoro TCP quando restano sovrapposti. La presenza di un modulo o il tempo di una chiamata AF_ALG non misurano il servizio esclusivo del motore. | Se il confronto fra costo locale e capacità aggregata cambia la decisione. Conservare il controllo NFS senza addebito CESA improprio. |
| S7 · MD06, SIM-08 v2. Interferenza fra produttore, worker e applicazioni | Collegare cambi di contesto, risvegli e ritorno sul core a PID e inizio in tick. L'attesa ricostruita su tratti completi è confrontabile con la variante separata SCHED_INFO nel guest. Le IRQ possono occupare parte del tempo sul core. | Abbinare a S5 solo dopo verifica del costo e dell'assenza di perdite. Il numero esatto di task eseguibili a ogni controllo resta aperto. |

## Cosa discrimina il kit v1 a check avviato?

La [scheda di acquisizione](https://github.com/LoreXaI/Revival-OS/blob/08b8e18cf59f2822c738546e4022a084b701e5d1/kernel/phy01/HANDOFF-B.md) conserva la build, senza varianti del regolatore. Fissare ai bordi identità e dimensione dell'array, produttore, avvio, clock, limiti ed estremi della cattura. Il riduttore separato per il regime richiede un riferimento esterno verificato quando manca S5.1. Nel guest conserva tutte le 344 decisioni già osservate. Distingue otto attese per il limite, quattro seguite da ulteriore sospensione prima del nuovo lavoro, e dieci attese per checkpoint. Le viste derivano dalla stessa cattura.

S5.6 segue la cessione volontaria del core. Le coppie S5.7/8 separano il limite (1) dal checkpoint (3). Misurare nuovo lavoro emesso e completamenti, intervallo di sospensione, risveglio, ritorno sul core e consegna applicativa. La prova S7 sul guest ricostruisce 175 ingressi su 175 e 246,092 ms di attesa contro 247,105 ms. Rimane distinto il campione SIM-08 v2 prima della cessione. Il secondo eseguibile può essere il worker RAID1. La soglia di tre è retrospettiva.

I riferimenti nel kernel a `mddev->thread` e `sync_thread` consentono di distinguere ruoli nel sorgente. Il tracciato v1 non esporta lo stato di entrambi a ogni decisione. Mancano pure gli indicatori per attribuire il singolo lavoro misto tramite `R1BIO_IsSync` e `ACTION_CHECK`, e la cronologia delle barriere. La durata di una richiesta include altro lavoro. Gli eventi aggiuntivi del guest v2 hanno un proprio schema. La loro assenza sul ferro lascia aperte queste domande.

Alla [velocità isolata misurata sulla 96](phy01.md#quanto-avanza-la-96-senza-client), 12 s consentirebbero circa 152 record per MiB prima di qualsiasi margine. Occorre contare anche EDMA e gli altri gruppi abilitati. La dimensione dell’array fisico sposta la soglia spaziale del checkpoint oltre 119.000 MiB. Il campione ordinario non risolve le cause 1 e 3.

Prima prova breve S5, poi 8–12 s quando sostenibili con almeno quattro cicli pertinenti. A 32 MiB/s per 12 s, 65.535 record permettono circa 170 eventi per MiB per tutti i gruppi insieme. Scartare perdite, saturazione, identità incerte e prove prive di rientro. Usare OFF/ON/OFF e variare fase e dimensione. Se una pausa coperta manca del motivo 1, non giustifica interventi sul ramo del limite.

## Quanto si può misurare sul 7042?

**Il kit DIAG v1 permette di contare le risposte EDMA drenate per porta. Per attribuirle al singolo ingresso IRQ serve un identificativo del gestore.** L’[analisi della 96](phy01.md#cosa-misurano-i-28998-irq-storage) e la prova ARM926 giustificano una piccola estensione solo se si decide di misurare quel costo. Il kit qualificato resta invariato. Coalescenza mai attivata in questa verifica.

### Quali dati esistono già?

| Fonte | Osservazione disponibile | Limite |
|---|---|---|
| [SATA-00 della r4](sata-mv.md) | Profondità, arresti, distribuzioni per porta del servizio e delle risposte drenate. Tempo IRQ dopo il lock e prima dello sblocco per chiamate gestite. Intervallo fra ingressi con risposte contato una sola volta anche su due porte | Tempi aggregati comprensivi dei completamenti. Manca l’associazione delle singole risposte agli ingressi |
| Turno 85, EDMA v2 | Arresti e transizioni del motore. Sei intestazioni verificate inattive con `edma_diag=N` | L’archivio conserva il controllo sintetico. Nessuna serie attiva utilizzabile |
| DIAG v1, S5.20–25 | Invio dopo la notifica alla coda, lettura di ogni risposta CRPB, ingresso e uscita dalla funzione di completamento multiplo libata per porta, arresto EDMA | Nessun orario di entrata e uscita da `mv_interrupt`, nessun identificatore del controller. S5.4 riguarda MD, senza legame univoco fra i due comandi del mirror |

Verifica dei moduli estratti dalle p1. Il modulo ordinario `5602fdb3` ha zero chiamate a `phy01_put`. Il diagnostico `970c0c1f` ne ha sei, tutte nei percorsi indicati. Un controllo per nome di versione sarebbe insufficiente. La r4 documentava 11ab:7042, INTx e parametri 0/0/0. La configurazione H3 `e6f1dd08` ha SATA_MV modulare, PCI attivo, PCI_MSI e IRQ_TIME_ACCOUNTING assenti. **I tre valori runtime della 96 restano da leggere**. Al prossimo bordo passivo già previsto B raccoglierà `irq_coalescing_io_count`, `irq_coalescing_usecs`, `msi`, appartenenza membro–porta–controller e riga IRQ, una volta se condivisa. Mantenere distinti parametro richiesto, trasporto effettivo e campo assente. Nel driver di riferimento basta una soglia nulla per disabilitare il raggruppamento. Sul 7042 il gruppo è il blocco di quattro porte. Nessuna scrittura di registri, ricarica o variazione dei parametri.

Il riduttore richiede una traccia integra, due porte NCQ univoche, identità esterna verificata, assenza di errori o altre sorgenti ambigue. Controlla indice circolare, tag e maschera. Censisce i comandi troncati ai bordi e scarta drenaggi parziali. Nella [traccia sintetica decodificata con l’ABI v1](evidence/phy01/sata-v1/witness.json), le porte 0, 1, 0, 1 drenano 2, 1, 1, 1 risposte. Sono compatibili da due a quattro ingressi normali con risposte. Anche fissandone tre, i lotti potrebbero essere **3–1–1 oppure 2–1–2**. Una soglia fra timestamp non risolve l’ambiguità.

### Quando è diventata disponibile la risposta?

Il driver fotografa una volta l’indice produttore `EDMA_RSP_Q_IN_PTR` per porta. Poi legge le risposte fino a quel limite. Il primo S5.21 di una porta e quello della successiva includono il lavoro sulla prima porta. Un intervallo corto può indicare che entrambe erano già pronte. Un intervallo lungo può includere i completamenti libata precedenti. Confrontare separatamente 0→1 e 1→0, le distanze entro porta e i confini dei lotti. Per parlare della stessa regione del mirror servirebbe una chiave comune del lavoro MD compatibile con fusioni e suddivisioni. Ordine e tag locali da soli non la identificano.

La [struttura CRPB di Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L489-L494) contiene `tmstmp`. Il driver usa identificatore e stato. Il [manuale di altri controller Marvell, tabella 34](https://13thmonkey.org/documentation/ARM/Marvell_FS_88F6180_9X_6281.pdf#page=111) indica una parola riservata. Per il **7042 PCIe** mancano conferme su validità, evento, frequenza, sincronizzazione fra porte e ritorno a zero. Evitare qualsiasi conversione in µs. Anche osservare sul bus la scrittura DMA indicherebbe il transito dei dati verso la memoria, distinto dalla fine dell’operazione sul disco.

Un’opzione a costo limitato sarebbe cronometrare **la lettura già esistente** dell’indice senza interrogazioni aggiuntive. Con coda coerente, nessun reset, progressione univoca e una fotografia precedente che escludeva la risposta, la pubblicazione visibile cade fra l’inizio della lettura precedente e la fine dell’attuale. S5.20 è già successivo all’invio. S5.21 fornisce soltanto un estremo superiore. Date due finestre valide [a,b] e [c,d], la distanza assoluta è compresa fra `max(0,a−d,c−b)` e `max(b−c,d−a)`. Classificare come sicuramente vicine solo le coppie con massimo inferiore alla soglia. Se l’intervallo attraversa la soglia conservare l’incertezza. Con dischi interrogati a distanza di millisecondi il limite può essere poco informativo per 50 µs.

### Qual è la misura minima per IRQ?

Prototipo **solo in RAM simulata**, estratto dal driver e da libata con controllo delle impronte. Il riepilogo di 64 B registra due tempi, progressivo, controller, causa principale, causa mascherata, esito, conteggi e maschere per quattro porte e conferma finale. La prima lettura del clock precede il lock, la seconda segue lo sblocco. Include il percorso software fra i due punti. Restano esterni il dispatch del kernel, parte del prologo e della coda, l’uscita dall’interrupt e l’eventuale lavoro differito.

Per un’eventuale versione kernel usare una sequenza per controller e generazione di cattura, compresi ingressi vuoti, condivisi e di errore. Riservare lo spazio all’ingresso, confermare all’uscita. Leggere le variabili già acquisite. Tenere separati incremento circolare dell’indice, bit validi in `done_mask`, chiamate effettive e gestione degli errori. Nessun puntatore esportato. Richiedere clock monotono con risoluzione e avvolgimenti verificati, cattura delimitata, arresto a saturazione e veto su record mancanti o incompleti. Il prototipo usa un solo controller, un contatore sintetico e riserve di 8 riepiloghi e 32 dettagli. Verifica anche il rifiuto a capacità esaurita.

Solo per un sottoinsieme predefinito di ingressi, conservare ulteriori 16 B per comando con progressivo, porta, tag e durata. Salvare l’identità **prima** di `ata_qc_complete(qc)` e prendere il tempo subito dopo, senza dereferenziare nuovamente il comando. L’ordine dei bit completati può differire dall’ordine CRPB. Questo tratto comprende il lavoro sincrono di libata, potenzialmente rilascio delle mappature DMA e callback. Il tempo fino alla ripresa del servizio richiede anche il seguito della richiesta. Dividere S5.23 meno S5.22 per i bit della maschera darebbe al più una media inclusiva.

### Quanto pesa la sonda?

[Misura ARM926 ripetuta](evidence/phy01/sata-v1/arm.json) con GCC 13.3.0, QEMU user 10.2.1, codice ARM, registri e clock simulati. Nove geometrie, sei modalità, due percorsi uguali per caso, riproduzione integrale identica. Numeri di passi ARM fra due etichette, compresi gli slot condizionali. La disposizione del codice, la sincronizzazione reale, le latenze PCIe e l’intero callback cambiano sul NAS.

| Risposte per porta | Riferimento | Sonda compatta spenta | Riepilogo | Riepilogo e tempi per tag | Byte attivi senza / con dettagli |
|---|---:|---:|---:|---:|---:|
| 1 + 0 | 477 | 498 | 548 | 588 | 64 / 80 |
| 1 + 1 | 719 | 750 | 812 | 892 | 64 / 96 |

Rispetto al prototipo spento, il riepilogo aggiunge 50 o 62 passi, ogni dettaglio altri 40 e due letture del clock. Anche il ramo spento ha un costo. Il modello separato dei soli append S5.21–23 scrive 192 o 384 B con 3 o 6 marche, oltre a S5.20 fuori dal gestore. Il costo del vero registratore PY01 resta da misurare. Alla frequenza media del gruppo storage, un riepilogo per ingresso richiederebbe circa **37,9 KiB/s** e 454 KiB in 12 s. Aggiungere tutti i dettagli a 606 comandi/s costerebbe altri 9,5 KiB/s. Riservare margine per le raffiche. Preferire il solo riepilogo e un campione separato di dettagli. L’esempio compatto non modifica il formato PY01.

### Sono plausibili 33 µs evitabili?

Sulle otto geometrie non vuote del riferimento, i passi coincidono con `235 × ingressi + 173 × porte servite + 69 × risposte`. È una scomposizione del percorso emulato con callback sostitutivo. Per due risposte, una per disco, si passa da 954 a 719 passi raggruppando gli ingressi. Due risposte **sulla stessa porta** nello stesso ingresso richiedono 546 passi. Resta il lavoro per ogni comando. Un ingresso senza causa utile richiede 58 passi e non rappresenta il costo fisso di uno gestito.

| Percorso INTx simulato, un blocco di porte | Letture MMIO | Scritture MMIO |
|---|---:|---:|
| Due ingressi, una porta per ingresso | 8 | 4 |
| Un ingresso, due porte | 6 | 3 |
| Un ingresso, una porta con due risposte | 4 | 2 |

Fra porte diverse si risparmiano la lettura MAIN e la scrittura di conferma del blocco con rilettura di completamento. Per ogni porta rimangono la lettura del produttore e l’aggiornamento del consumatore con rilettura. Il conteggio riguarda operazioni del driver. Le scritture PCIe possono essere accodate e il successivo accesso può attendere il loro completamento. Il numero di pacchetti PCIe, i cicli di attesa e il ritardo del ponte restano ignoti. Non eliminare le riletture di sincronizzazione. La fixture raggruppa le cause già pronte senza programmare la coalescenza.

Per recuperare un punto percentuale di core evitando metà di 605,766 ingressi/s servono **33,016 µs netti per ingresso evitato**, circa 52.826 cicli nominali a 1,6 GHz. Se si evita un quarto servono 66,032 µs. Per i soli 235 passi comuni occorrerebbero circa 225 cicli per passo. Assumendo quattro cicli per passo e altri 5 µs già recuperati al di fuori della funzione, resterebbero 27,43 µs da spiegare sul percorso MMIO, circa 13,71 per lettura a scrittura interamente nascosta. **Un punto di CPU appare poco plausibile per il solo percorso comune**. Senza misura delle attese non è un limite superiore. Contare come evitabile l’intero tempo del gestore sovrastimerebbe il beneficio.

### Può migliorare la continuità sotto soglia?

In un [controesempio temporale](evidence/phy01/sata-v1/cost.json) arrivano due risposte distanti 25 µs ogni 3.300 µs. Con 5 µs fissi e 10 per porta con risposta, due interruzioni da 15 µs diventano una da 25 µs. Sulle 3.300 fasi di partenza a passo di 1 µs il tempo massimo di un lavoro CPU interrompibile da 500 µs scende da 530 a 525 µs. Per uno da 4 µs sale da 19 a 29 µs, mentre il p99 scende da 6 a 4 µs. La prima risposta attende 25 µs in più prima del servizio. Il risparmio è appena 0,152 punti nel modello. Sono esempi di direzioni opposte, senza tempi SMB misurati.

Se il servizio ha ripreso a eseguire fra due IRQ, la seconda interruzione può rimuovere dalla cache codice e dati appena riutilizzati. Se non ha ripreso, conteggiare due riscaldamenti sarebbe arbitrario. L’analisi confronta anche una penalità ipotetica di 5 µs per interruzione. I blocchi di codice visitati da QEMU non contano cache miss. Restano possibili costi di refill, TLB, traffico DMA e ritardi dei worker. Un IRQ non implica sempre un cambio di contesto.

**Criterio per riaprire.** Prima stimare la perturbazione con riferimento ordinario, diagnostico spento e OFF/ON/OFF della sola sonda, a stessa dose e fase. Confrontare progressione MD, richieste e byte sui due dischi, CPU globale, latenze di consegna, periodi ininterrotti dei servizi e risveglio→esecuzione S7 quando sostenibile. Separare ingressi, visite per porta e chiamate libata. Se variano sempre insieme non stimare tre costi da una sola pendenza. Verificare anche la durata di due letture consecutive del clock. Escludere errori, saturazione, reset e carico estraneo. Solo con sovrapposizione frequente, costo ripetibile o effetto sul servizio distinguibile dalla sonda sarebbe motivato progettare un confronto fisico separato. Nessuna autorizzazione a cambiare le soglie o il firmware.

## Cosa resta eseguibile sulla candidata?

- Velocità reale di MD, I/O dei membri, CPU, pressione osservabile e progresso dei servizi. Custodia e rientro verificati sul check isolato. Per il [confronto simultaneo](phy01.md#come-riprendere-il-confronto-fra-check-e-smb) resta da qualificare la gestione congiunta con SMB.
- Continuità SMB, READ effettive, profondità e crediti, verifica delle copie, confronto dei lettori su descrittori indipendenti, soglie di domanda e tempi di drenaggio. SD1 resta una condizione distinta della copia lunga.
- Contatori NIC, IRQ e TCP, ritmo di invio, ACK e chiusure osservabili sul peer. Su socket sintetici propri si possono provare TCP_INFO, SO_SNDBUF e SO_MEMINFO, anche per wmem_queued e backlog. Le fotografie sono successive alla chiamata e non atomiche. Separare le prove diagnostiche dal riferimento.
- Il collegamento diretto, GE1, il client Windows e i contatori delle porte R8000 dipendono da cablaggio, presidio o strumenti esterni. Nessun firmware del NAS rende disponibili le informazioni mancanti nello switch.

## Come si sceglierà la sessione?

Dopo il bilancio di PHY-01, A chiude le righe già discriminate e ordina le altre per decisione ottenibile. B verifica fattibilità, disponibilità e rientro. Preferire una sola composizione compatibile con la candidata allora qualificata, con strumenti attivabili separatamente. Prima del via servono verifica offline, assenza di regressioni a sonde spente, compatibilità dei moduli, spazio NOR, recupero RAM, abbinamento con la USB e rollback. Ogni eventuale programmazione richiede autorizzazione distinta e presidio.

Congelare una sessione nuova con clock verificati, budget, perdite, perimetro di acquisizione e verifiche OFF/ON/OFF. Separare i carichi Ethernet in RAM dalle prove storage. Conservare gli esiti negativi. Non riaprire le validazioni già consumate, le patch R1 e riciclo TX o il confronto TSO disabilitato.
