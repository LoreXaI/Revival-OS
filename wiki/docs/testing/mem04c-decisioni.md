# Quali interventi meritano una qualifica indipendente?

**MEM-04C · 96 invariata.** Mantenere le impostazioni native. Priorità alla misura del peso del predicato nel check RAID1 e all'anticipo selettivo su descrittori dedicati. Il 5% è una soglia di approfondimento sul lavoro completo. Valutare separatamente miglioramenti locali più piccoli solo se stabili, cumulabili, a costo trascurabile e senza regressioni di servizio.

[MEM-04C](mem04c.md) · [Registro DOM iniziale](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/sched01-mem04c.md) · [Dipendenze DEP](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/sched01-dipendenze.md)

[Riscontro fisico separato in RAM sulla 96](mem04c-ram1.md)

## Quali ipotesi hanno retto?

| Ipotesi | Esito circoscritto | Controesempio o misura discriminante |
|---|---|---|
| MC-01 · DOM-01/09 · DEP-02/03 | Aggregazione a monte sostenuta. 4.092 completamenti evitati senza merge su sdb | Nel check le fusioni sono numerose. Le 17 sui membri in 43.161 letture MD di ReadyMedia non contano i candidati rifiutati. Priorità bassa fino alla misura dei soli adiacenti compatibili. |
| MC-02/03 · DOM-03 | 512 KiB robusti nel modello SG della 96 sotto vincoli, 1 MiB condizionale | Offset, extent, pagine presenti e confini DMA interrompono l'aggregazione. Confrontare 508/512/516 KiB e 1 MiB. |
| MC-04 · DOM-02 | Ampliamento nativo coerente con sorgenti e settori guest | Il prefisso continua oltre la dose. Confrontare richieste VFS complete con ritorni parziali e file intero. |
| MC-05/06 · DOM-07 | Anticipo separato possibile, punto ottimo non unico | F/G riducono operazioni, Q peggiora sei massimi. Misurare l'abbandono dentro la finestra e il costo delle chiamate. |
| MC-07/08 · DOM-04/05 | Storia necessaria nel campione a bassa RAM | La regola binaria non predice le 422 pagine residue. Variare insieme e separatamente dose, ordine e memoria disponibile. |
| MC-09/10 · DOM-06/08 | Interferenza fra lettori osservata. Causalità del lotto aperta | E migliora la banda ma peggiora i due massimi. Servono ordine dispatch, tag NCQ e occupazione. |
| MC-11/12 | Discontinuità NFS e limite per riempimento pipe documentati | Massimo server, RPC e chiamate VFS possono divergere. Leggere i parametri reali ai bordi. |
| MC-13 | Beneficio ReadyMedia aperto | Un Range breve o un seek possono abbandonare l'anticipo. Controllare anche sottotitoli e scanner. |
| MC-14 | Anomalia del cursore di preload riprodotta in isolamento | Preload spento, differenza fra host e QEMU user per madvise. Qualificare separatamente solo se raggiungibile. |
| MC-15 · DOM-10 | aMule possiede già un coordinatore locale | Tre blocchi allineati superano 128 pagine. Verificare chiusura del peer e costo del lavoro speculativo. |
| MC-16 · DOM-11 | Aggregare a pari volume può risparmiare CPU nel modello | 256 × 1 perde sovrapposizione. La 96 ammette unità logiche da 64 KiB. Prima isolare il costo di confronto. |
| MC-17/18 | Coppie aggregabili e costo fisso entrambi ignoti | A parità di conteggio gli arrivi equidistanti non danno vantaggio. Misurare le due porte e l'intero gestore. |
| MC-19/20/21 | Benefici condizionali e decrescenti. Nessun recupero universale della latenza | Il p99 fino allo snapshot può migliorare mentre il completamento rallenta. Veto alla configurazione globale. |
| MC-22 · DOM-11 | Pacing frazionario attenua i massimi nel modello con offerta SIM-08 | Ripetere a CPU per MiB ricalibrata e stessa dose, con secondo lettore e scritture in attesa. |
| MC-23 | Riuso dimostrato, effetto sugli ACK ancora aperto | Per 128 KiB il controllo G13 con 16 o 192 µs passa da 2 a 16 segmenti liberati al massimo. Nessuna prova del circuito completo storage–rete. |
| MC-24 · DOM-10 | Opportunità locali, necessità di un coordinatore da dimostrare | Confrontare assenza di regolatore, scelte locali e limite comune con clienti intermittenti e lavoro residuo. |

## Quali prove lasciare ad A e B?

Tutte le schede dipendono da autorizzazione, custodia di B, identità della composizione, protezioni fresche, quiete prevista e rientro verificato. Veto su temperatura, stato dischi inatteso, errori, interferenze estranee, perdita di dati o osservazione incompleta. Nessuna replica automatica. Riutilizzare le finestre PHY-01 già pianificate. Previsioni originarie nel [piano congelato](https://github.com/LoreXaI/Revival-OS/blob/64d89d2/tools/kirkwood-sim/mem04c/PLAN.md).

1. **Confronto RAID1, 96.** [Qualifica in RAM](mem04c-pagine.md). Solo se il guadagno locale è ripetibile, quantificare la quota in DIAG. Fino alla misura del costo globale nessuna promozione. La prima verifica in RAM è chiusa senza avvio del check.
2. **Lettore selettivo, 96.** In un turno dischi già autorizzato, dose fredda allineata da 128 MiB e ritorno inverso su file distinti equivalenti. Prima A/B con chiamate da 128 KiB, poi F solo se la differenza cambia la decisione. Attesi rapporto B/A delle letture sommate dei membri 0,45–0,60, settori entro 2%, CPU per MiB inferiore. Dati caldi come controllo nullo. Registrare anche byte, hash, latenza del secondo lettore, cache, reclaim e drenaggio. Costo minimo due scansioni per ordine, osservatori ai bordi. Chiudere i descrittori e ripristinare lo stato di partenza tramite il custode. Se manca un file idoneo rinviare. Scartare l'estensione generale in presenza di regressioni di continuità.
3. **Check e SMB, 96.** Solo nella prova già subordinata alla custodia della manutenzione. RAID più lento di 35,98 MiB/s e GET da RAM più lungo del proprio controllo. A comandi di check predominanti e 0/0 ipotizzato, attesi 0,95–1,05 IRQ aggregati per lettura. Misurare due estremi TCP, CPU, mdstat e membri. Controllo senza check e confronto a pari avanzamento. Arresto tramite titolare, verificare inattività e protezioni al rientro. Un esito contrario riapre il modello, non identifica da solo il dispositivo responsabile.
4. **Parametri e servizi, 96.** Con una finestra già ammessa, massimo nfsd atteso 64 KiB condizionale alla RAM gestita, `fifo_batch` previsto 16 per default, coalescenza prevista 0/0. Costo di letture ai bordi, nessuna impostazione. Correggere il modello se divergono. Per SMB 1 MiB conservare il controllo 8 MiB con cache calda e sorgente RAM. Per lo streaming affiancare Range breve e completo. Scartare il trasferimento se variano solo i contatori locali.
5. **SATA, DIAG.** [Matrice SATA-00 e S5](mem04c-sata.md). Se la media di intervallo supera 128 KiB attendersi comandi sopra tale taglia. Senza conteggio unico per IRQ, costi e accoppiamento fra porte restano aperti. Il 50% di ingressi evitati richiede circa 33 µs netti per recuperarne un punto di CPU. Un avvio alternativo ha priorità inferiore e richiede mandato separato.

## Cosa passa a SCHED-01?

Conservare il contratto di classe esistente. Prima della contesa, il produttore conosce distanza di riuso, consumo effettivo, credito e interruzioni. Limitarne l'anticipo sul descrittore dedicato quando cresce l'abbandono, proteggere i completamenti già impegnati e osservare durata fino allo svuotamento. Per il coordinamento generale restano il tetto di RAM speculativa aggregata, la pressione concorrente e l'avanzamento minimo. Quattro o sedici anticipi individualmente ragionevoli possono sommarsi. Misurare il servizio più penalizzato, incluse richieste brevi, seek e ritmi di ACK differenti.

Conservare separati gli interventi. Qualifica applicativa per SEQUENTIAL, possibile patch locale del preload, ramo MD per il predicato e le barriere, profilo SATA solo dopo misura del costo fisso. Autotuning TCP e configurazione globale nativa restano competitivi. Nessun risparmio energetico misurato e nessuna necessità dimostrata di trasferire il lavoro a Revival Cluster.
