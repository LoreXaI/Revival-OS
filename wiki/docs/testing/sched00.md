# SCHED-00 · Serve cambiare la manutenzione dopo LDMIA-U?

**Conservare il comportamento nativo dopo tre tentativi senza una misura congiunta valida sul Kirkwood.** Sulla candidata 1.91 a `4734d02` il check isolato è molto più economico, ma può ancora occupare quasi tutto il core. Un servizio che parte dopo l'ammissione non fa cambiare il limite di velocità. La cessione condizionata R aiuta alcuni lettori e può rallentare uno scrittore. Nessun coordinatore generale introdotto.

[Indice](index.md) · [Quaderno SCHED-01](sched01.md) · [Modello, nuovi confronti e identità](https://github.com/LoreXaI/Revival-OS/tree/2b32f9b6967db76c309d5821d7f9e137fd2c0692/tools/kirkwood-sim/sched00) · [Metodo 1.1](https://github.com/LoreXaI/Revival-OS/blob/55dcc629b39a96f81bf3f073cee593295fa0ff97/wiki/docs/testing/metodo-laboratorio.md)

## Cosa resta dei tre tentativi con CTR?

Il turno 01 si ferma sul controllo di identità prima della prima READ registrata. La riproduzione della collisione fra variabili nella shell del laboratorio spiega un possibile falso veto. La ricevuta originale non identifica il campo discordante. Il turno 02 trova il lock occupato prima di avviare il check. Nel turno 03 passano due rinnovi della protezione dopo la correzione, uno prima di READY e uno durante il controllo attivo. Due letture IRQ ricadono nello stesso centesimo di uptime. I tempi delle risposte sul PC non permettono di ricostruire il tasso IRQ sul NAS. Nessun GET utile. Nei turni con check, annullamento confermato e due controlli finali in idle.

Il progresso fra primo e ultimo marcatore misura **53,42 e 57,50 MiB/s di check** durante la preparazione, rispettivamente nei turni 01 e 03. Restano indeterminati banda e pause SMB, avanzamento RAID durante la lettura e recupero dopo il servizio. Mantenere la politica attuale senza dichiararla sufficiente sotto carico.

Per U-02 isolata il numeratore è 4.862 tick occupati, esclusi idle e iowait. La quota sui 4.939 tick di sistema è **98,44%**. Rapportare 48,62 s CPU ai 49,40 s trascorsi dà **98,42%**. Lo scarto fra i denominatori vale un tick nominale. Entrambe le letture conservano 12,852 ms CPU/MiB.

[Marcatori del simulatore e procedura](https://github.com/LoreXaI/Revival-OS/blob/experimental/kirkwood-sim/wiki/docs/testing/sched00.md#cosa-resta-dei-tre-tentativi-con-ctr)

## Cosa succede se un servizio parte durante il check?

**La candidata `4734d02` decide se iniziare. A check già attivo, nessuna nuova soglia CPU o rete ne modifica il ritmo.** Su un array sano la risposta al traffico ordinario resta nel kernel. La telemetria di `workload-observe` viene pubblicata separatamente e non autorizza lavori.

### Prima della partenza

* Il [calendario](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L1092-L1144) viene valutato all'avvio e ogni cinque minuti dal minuto 1. I tre lavori sono disattivati nei valori iniziali della p1. Se abilitati con gli orari predefiniti, SMART breve cade sabato alle 02 UTC, esteso il primo del mese alle 03 e check il 15 alle 03. Il journal per volume accorpa gli arretrati conservando l'anzianità. A parità di scadenza vale quest'ordine. Un lavoro inammissibile lascia provare i successivi. La riserva segue le generazioni dei dischi, anche fra volumi. I test SMART procedono per membro con nuova ammissione.
* Il [campione di due secondi](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L436-L536) usa i contatori dei dischi padre. Nella prima ora richiede zero in volo ai bordi e settori letti e scritti invariati. Lo zero del padre non garantisce code vuote sulle partizioni. Poi richiede meno di 1.000 ms occupati e 2.000 ms pesati per disco. Esteso e check rinviano anche da 60% CPU (iowait incluso) o 2 MiB/s RX+TX aggregati su eth* ai valori predefiniti. Dopo 48 ore per il breve o sette giorni per gli altri cadono le soglie di carico. Restano i veti di protezione, identità, standby, contatori invalidi e stallo rilevabile.
* Il [preflight](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L761-L790) rilascia i lock storage durante il campione, poi riconferma protezione e generazione. Richiede dischi svegli, ATA con `-n standby,90,91`, MD disponibile e per check ext4 scrivibile senza errori, `sync_min=0` e `sync_max=max`. Servono almeno 300 s dalla prima ammissione favorevole dello stesso turno e generazione, senza monitoraggio continuo della quiete. Le impostazioni vengono rilette sotto lock prima dell'intento persistente.

### Durante e dopo

Il [ramo attivo](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L1746-L1765) riconcilia identità, proprietà e stato. Il launcher non imposta nice, ionice o limiti dinamici e non classifica i servizi. Per il check ARM la [0009](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch) rileva I/O ordinario sopra o alla soglia di 512 settori pendenti RAID1 nei punti di controllo MD. Una risposta da RAM può lasciare quei contatori invariati. Gli altri percorsi, incluso repair, restano sul controllo nativo.

L'[osservatore](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/observe-md.c#L139-L262) attende notifiche o FIFO con timeout di 30 s. Il successo richiede progresso completo testimoniato e zero discrepanze. La [cancellazione](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L1009-L1080) per protezione o stop richiede la proprietà. Solo il checkpoint esatto riconosciuto può essere azzerato nel tratto sysfs scrivibile. Un residuo ambiguo blocca il riavvio. Dopo interruzione o esito incerto il check riparte da zero se ammissibile, con attesa di 30 minuti poi giornaliera dal secondo insuccesso sullo stesso avvio. SMART richiede attenzione dopo due tentativi inconcludenti. Mismatch e fallimento restano distinti.

### Controprova senza banco

La fixture BusyBox registra i rinvii per CPU, rete e standby. Conta quattro chiamate SMART simulate alla prima quiete e sei alla partenza, comprese le riconferme dopo i passaggi di stato. Con domanda tardiva registra zero nuove finestre di carico e zero chiamate SMART dello scheduler. Il check continua. A parità di protezione il comando di annullamento è rifiutato con proprietario estraneo e riesce col proprietario corretto. La fixture verifica le decisioni, senza misurare latenza, costo CPU, risvegli reali o prestazioni del kernel. Nessun risparmio dimostrato giustifica eliminare le riconferme. Riaprire se i campioni mostrano costo ricorrente significativo o ritardo dei servizi durante il check.

## Quale misura distingue lavoro interno e domanda esterna?

La 0009 conserva la correzione contabile 0008. Alla finestra di riesame di 128 KiB, se ci sono meno di 256 KiB logici pendenti in RAID1, il controllo lascia intatti i riferimenti. Altrimenti verifica settori ordinari completati, richieste pendenti sul MD ed eventi esterni alle partizioni. La contesa può far attendere lo svuotamento del lavoro ammesso. La ripartenza non richiede una consegna al lettore. La soglia non è un limite alla coda SATA.

Un GET da RAM può interessare CESA, CPU ed Ethernet senza generare I/O ordinario. La vecchia prova SIM-08 osservava altri task pronti già nel 98,4–98,7% dei controlli fuori GET. In due ulteriori avvii, in 110 scansioni su 131 fuori GET si riconosceva soltanto il worker RAID1 oltre al produttore. Anche contando almeno tre task restavano 338/1.866 e 140/1.953 casi fuori GET. Le sonde modificavano la banda di oltre il 5%. Il conteggio non separa softirq, servizi, terzi eseguibili e completamenti indispensabili. Nessuna scansione di task nella politica proposta.

## Che cosa succede cambiando una sola leva?

Confronto retrospettivo ARM926 a 100 Hz. Nel pannello R-ML-02 la coppia D/C aggiunge R al riuso LDMIA, con gli stessi contatori. Usare il rapporto D/B risponderebbe a una domanda diversa, il costo del riuso in presenza di R.

| Prova | Risultato | Decisione |
|---|---|---|
| Due lettori | P95 del primo −23,98% e −33,43% | Evidenza locale favorevole a R |
| Lettore e scrittore buffered esterno, fsync ogni otto | P95 dello scrittore 17,762 → 20,672 e 18,880 → 20,002 ms. Durata congiunta 546,30 → 577,36 e 541,37 → 563,77 ms. Nessuna attesa di barriera registrata | Controesempio alla promozione generale |
| Lettore lungo, limite nativo 16 MiB/s | R riduce il ritmo MD durante il lettore dell'8,74–23,02%. Nessuna coppia a pari velocità entro il 3% | Non attribuire a R un guadagno a pari lavoro |
| Arrivo ritardato 125 ms | Drenaggi 35 → 57 e 30 → 56. Il p50 varia al massimo di 0,002 ms. P95 1,581 → 2,284 e 1,549 → 1,767 ms | Contare le attivazioni non misura il servizio |
| Credito 2/5, confronto R a pari ritmo | P95 −6,97/−6,90%, poi +10,09/+4,92% | Beneficio non replicato |
| Precedenti C4 | A profondità 2 il p95 peggiora in entrambi gli ordini. La regola appresa supera i criteri rispetto a R in 2 coppie su 18 nella riserva a 512 MiB | Nessuna estrapolazione a LDMIA-U |

Nei dodici controlli loopback precedenti, nessun drenaggio nelle otto fasi SMB tmpfs e NFS in cache, uno in ognuna delle quattro fasi SMB su ext4 rimontato. Rimane l'avviso al secondo arresto NFS dopo l'azzeramento dei thread. Mancano il braccio U senza R in quelle prove di servizio e i tempi sul MAC Marvell. Nessun vantaggio specifico attribuito a HTTP o ai download.

## La fase cambia il risultato?

**Sì, nei quattro nuovi avvii del guest con U e soglia 4.** A limite 32 il check intero procede a 36,18–36,82 MiB/s. Nella controprova con lettore diretto da 8 MiB, anticipare l'arrivo da 650 a 20 ms porta il p95 da 1,738 a 5,168 ms e da 1,654 a 5,655 ms. A 650 ms non si osserva avanzamento dei membri attribuibile al check durante il lettore, contro oltre 20 MiB equivalenti a 20 ms. Il check è attivo in entrambi i casi. La differenza fra velocità impostata ed effettiva dipende anche dalla dose breve. Questi tempi non sono previsioni sul NAS.

SIM-08 aggiornato con la finestra fisica U-02 stima a 32 MiB/s effettivi **41,13 punti CPU** di manutenzione se il costo rimane costante. Rispetto ai 28,766 ms/MiB di REF il margine sarebbe di 50,92 punti. Il credito frazionario rende più uniforme l'emissione solo quando il limite interviene. A 200.000 KiB/s nessuna limitazione nel modello isolato. Evitare di introdurre un limite permanente che rallenti il check a NAS libero.

## Qual è la prossima decisione?

A e B hanno come riferimento il check sano già in progresso e un GET cifrato di 49 MiB in RAM, CTR, QD1 e READ da 8 MiB. Il confronto usa 9,95 MiB/s utili, massimo 960 ms, almeno 32 MiB/s di check **nella stessa finestra**. Sono valori esplorativi congelati, senza effetti sull'ammissione. Le due prove CTR senza check precedono il boot integrato. Valutare separatamente integrità, ritrasmissioni, CPU worker e globale, validità dei bordi MD e recupero dopo il GET. Se mancano bordi stretti lasciare aperto il singolo risultato. Un solo caso lento non autorizza una modifica.

Se la contesa persiste e la capacità residua è insufficiente, verificare prima il limite locale di un check di proprietà certa, a velocità effettiva misurata. Richiedere ripristino del valore precedente e del checkpoint anche in caso di interruzione. Nessuna variazione per repair, recovery o rebuild. Il coordinamento SCHED-01 rimane differito.

## Come controllare le prove?

[Rinvii e proprietà](evidence/sched00/v1/policy.json) · [Sorgenti e p1](evidence/sched00/v1/policy-source.json) · [R e controlli precedenti](evidence/sched00/v1/guest.json) · [Manifesto](evidence/sched00/v1/manifest.json) · [Impronte](evidence/sched00/v1/SHA256SUMS.txt)

Da [tools/sched00](https://github.com/LoreXaI/Revival-OS/tree/b2cde847a108671964de316f56300ab40dcc5170/tools/sched00) eseguire `python3 -B policy.py ../.. | cmp - policy.json` e `python3 -B history/guest.py | cmp - history/guest.json`. La fixture richiede BusyBox. Il secondo replay usa dodici sorgenti Git immutabili. La verifica della p1 richiede l'immagine originale privata. Il test storico di osservazione richiedeva anche un aggiornamento di due sostituti della protezione, consegnato ad A separatamente. La politica distribuita resta invariata.
