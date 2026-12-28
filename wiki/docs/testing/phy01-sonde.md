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
| S5 · MD01–05/09–11, MEM09/10. Attese interne di check, lettura anticipata e SATA | EDMA del turno 85 è un punto di partenza lato controller. La separazione fra attesa MD, emissione e completamento dei bio, servizio sui membri e attesa del core richiede correlazione aggiuntiva. | Se i contatori di avanzamento, CPU, code e membri non distinguono il collo di bottiglia. Una variante della profondità compilata sarebbe un confronto distinto, soggetto a revisione. |
| S6 · MEM05/06/15, NET18/21, APP01. Attribuzione interna del costo per MiB | Solo per separare accodamento CESA, completamento e risveglio, copia, DMA e lavoro TCP quando restano sovrapposti. La presenza di un modulo o il tempo di una chiamata AF_ALG non misurano il servizio esclusivo del motore. | Se il confronto fra costo locale e capacità aggregata cambia la decisione. Conservare il controllo NFS senza addebito CESA improprio. |
| S7 · MD06, SIM-08 v2. Interferenza fra produttore, worker e applicazioni | Collegare cambi di contesto, risvegli e ritorno sul core a PID e inizio in tick. L'attesa ricostruita su tratti completi è confrontabile con la variante separata SCHED_INFO nel guest. Le IRQ possono occupare parte del tempo sul core. | Abbinare a S5 solo dopo verifica del costo e dell'assenza di perdite. Il numero esatto di task eseguibili a ogni controllo resta aperto. |

## Cosa discrimina il kit v1 a check avviato?

La [scheda di acquisizione](https://github.com/LoreXaI/Revival-OS/blob/08b8e18cf59f2822c738546e4022a084b701e5d1/kernel/phy01/HANDOFF-B.md) conserva la build, senza varianti del regolatore. Fissare ai bordi identità e dimensione dell'array, produttore, avvio, clock, limiti ed estremi della cattura. Il riduttore separato per il regime richiede un riferimento esterno verificato quando manca S5.1. Nel guest conserva tutte le 344 decisioni già osservate. Distingue otto attese per il limite, quattro seguite da ulteriore sospensione prima del nuovo lavoro, e dieci attese per checkpoint. Le viste derivano dalla stessa cattura.

S5.6 segue la cessione volontaria del core. Le coppie S5.7/8 separano il limite (1) dal checkpoint (3). Misurare nuovo lavoro emesso e completamenti, intervallo di sospensione, risveglio, ritorno sul core e consegna applicativa. La prova S7 sul guest ricostruisce 175 ingressi su 175 e 246,092 ms di attesa contro 247,105 ms. Rimane distinto il campione SIM-08 v2 prima della cessione. Il secondo eseguibile può essere il worker RAID1. La soglia di tre è retrospettiva.

I riferimenti nel kernel a `mddev->thread` e `sync_thread` consentono di distinguere ruoli nel sorgente. Il tracciato v1 non esporta lo stato di entrambi a ogni decisione. Mancano pure gli indicatori per attribuire il singolo lavoro misto tramite `R1BIO_IsSync` e `ACTION_CHECK`, e la cronologia delle barriere. La durata di una richiesta include altro lavoro. Gli eventi aggiuntivi del guest v2 hanno un proprio schema. La loro assenza sul ferro lascia aperte queste domande.

Alla [velocità isolata misurata sulla 96](phy01.md#quanto-avanza-la-96-senza-client), 12 s consentirebbero circa 152 record per MiB prima di qualsiasi margine. Occorre contare anche EDMA e gli altri gruppi abilitati. La dimensione dell’array fisico sposta la soglia spaziale del checkpoint oltre 119.000 MiB. Il campione ordinario non risolve le cause 1 e 3.

Prima prova breve S5, poi 8–12 s quando sostenibili con almeno quattro cicli pertinenti. A 32 MiB/s per 12 s, 65.535 record permettono circa 170 eventi per MiB per tutti i gruppi insieme. Scartare perdite, saturazione, identità incerte e prove prive di rientro. Usare OFF/ON/OFF e variare fase e dimensione. Se una pausa coperta manca del motivo 1, non giustifica interventi sul ramo del limite.

## Cosa resta eseguibile sulla candidata?

- Velocità reale di MD, I/O dei membri, CPU, pressione osservabile e progresso dei servizi. Custodia e rientro verificati sul check isolato. Per il [confronto simultaneo](phy01.md#come-riprendere-il-confronto-fra-check-e-smb) resta da qualificare la gestione congiunta con SMB.
- Continuità SMB, READ effettive, profondità e crediti, verifica delle copie, confronto dei lettori su descrittori indipendenti, soglie di domanda e tempi di drenaggio. SD1 resta una condizione distinta della copia lunga.
- Contatori NIC, IRQ e TCP, ritmo di invio, ACK e chiusure osservabili sul peer. Su socket sintetici propri si possono provare TCP_INFO, SO_SNDBUF e SO_MEMINFO, anche per wmem_queued e backlog. Le fotografie sono successive alla chiamata e non atomiche. Separare le prove diagnostiche dal riferimento.
- Il collegamento diretto, GE1, il client Windows e i contatori delle porte R8000 dipendono da cablaggio, presidio o strumenti esterni. Nessun firmware del NAS rende disponibili le informazioni mancanti nello switch.

## Come si sceglierà la sessione?

Dopo il bilancio di PHY-01, A chiude le righe già discriminate e ordina le altre per decisione ottenibile. B verifica fattibilità, disponibilità e rientro. Preferire una sola composizione compatibile con la candidata allora qualificata, con strumenti attivabili separatamente. Prima del via servono verifica offline, assenza di regressioni a sonde spente, compatibilità dei moduli, spazio NOR, recupero RAM, abbinamento con la USB e rollback. Ogni eventuale programmazione richiede autorizzazione distinta e presidio.

Congelare una sessione nuova con clock verificati, budget, perdite, perimetro di acquisizione e verifiche OFF/ON/OFF. Separare i carichi Ethernet in RAM dalle prove storage. Conservare gli esiti negativi. Non riaprire le validazioni già consumate, le patch R1 e riciclo TX o il confronto TSO disabilitato.
