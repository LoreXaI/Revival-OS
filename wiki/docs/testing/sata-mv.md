# SATA Marvell sul TS-419P+

[Inventario r4](evidence/sata-mv/r4/inventory.tsv) · [Origine e limiti](evidence/sata-mv/r4/manifest.json) · [Impronte](evidence/sata-mv/r4/SHA256SUMS.txt)

**Ricerca sperimentale · 1.91-rc1 r4 · 20 dicembre 2026**

Il TS-419P+ dispone di due controller SATA. Sulla r4 osservata, **tutte e quattro le porte ATA registrate appartengono al Marvell 88SX7042 PCIe**. Il controller integrato nel Kirkwood non ha completato l’inizializzazione.

## Fase 5 · isolare i due controller

Con la configurazione r4 il PCIe del 7042 arriva all'ingresso 9 della banca Orion e serve i dischi dell'array. L'ingresso 21 appartiene al controller integrato. In assenza di binding i valori di I/O del secondo host restano sconosciuti. Nel laboratorio offline si può invece simulare un host associato senza dischi, oppure con due porte attive. Quando entrambi segnalano lavoro nella stessa fotografia, Orion serve prima il 21 e poi il 9. La conferma di un controller deve lasciare intatti causa e tag dell'altro.

Sul solo 7042 bastano due risposte per distinguere le ipotesi sul contatore di coalescenza. Con soglie 2 I/O e 50 µs, una risposta sulla seconda porta fra lettura di MAIN e conferma HC può restare pendente se la conferma cancella anche il nuovo conteggio. Un interrupt residuo può occultare il problema. È una sequenza sintetica. Sulla r4 resta il controllo 0/0.

La futura qualifica di SATA-01 cambia soltanto il Device Tree, con dischi di prova, entrambe le Gigabit e verifica di ciascuna presa a macchina spenta fra i collegamenti. La compilazione non conferma il cablaggio delle prese posteriori. MPP20–23 restano destinati a GE1.

[Studio e risultati riproducibili](https://github.com/LoreXaI/Revival-OS/blob/12e54f2eaa2b3f826e2174d1f8cb88e06dbf00c4/docs/evidence/v1.91-rc1/sata-mv/k5/README.md) · [Scheda di qualifica e rientro](https://github.com/LoreXaI/Revival-OS/blob/12e54f2eaa2b3f826e2174d1f8cb88e06dbf00c4/docs/evidence/v1.91-rc1/sata-mv/k5/qualification.md)

## Fase 3 · simulare gli interrupt e le code SATA

Il ramo SATA contiene un banco autonomo per il PC. Abbiamo adattato il modello Orion di Ethernet e aggiunto la gestione del ponte PCIe, degli anelli EDMA e dei completamenti NCQ. Il 7042 passa attraverso INTx e l’ingresso Orion 9. Il SATA integrato usa l’ingresso 21 direttamente. La seconda configurazione è simulata in attesa della verifica fisica.

**La coalescenza resta a 0/0.** In 104 dei 192 confronti con il controllo diminuiscono le chiamate al gestore IRQ. In tutti e 104 aumenta anche il p99 simulato fra richiesta e completamento. Il banco non misura i cicli CPU del NAS. Il tempo eventualmente recuperato dal processore potrebbe cambiare il risultato fisico.

Una prova su due porte ha evidenziato un’incertezza precisa. Se un completamento arriva mentre il driver conferma un interrupt precedente, il controller deve conservarne la segnalazione o generare un altro risveglio. In una delle due ipotesi provate, 32 sequenze su 480 lasciano una richiesta in sospeso. Nell’altra, tutte le 480 sequenze avanzano. Le due ipotesi descrivono lo stesso codice Linux con regole hardware diverse. Sul NAS non è stato osservato questo stallo.

[Rapporto della fase 3](https://github.com/LoreXaI/Revival-OS/blob/8192ebe27ffa14f9c86c1f30c0051d4f20ccc517/docs/evidence/v1.91-rc1/sata-mv/phase3.md) · [Simulatore e test riproducibili](https://github.com/LoreXaI/Revival-OS/blob/8192ebe27ffa14f9c86c1f30c0051d4f20ccc517/docs/evidence/v1.91-rc1/sata-mv/sim/README.md) · [Confronti con Linux](https://github.com/LoreXaI/Revival-OS/blob/8192ebe27ffa14f9c86c1f30c0051d4f20ccc517/docs/evidence/v1.91-rc1/sata-mv/sim/oracle.md) · [Risultati completi](https://github.com/LoreXaI/Revival-OS/blob/8192ebe27ffa14f9c86c1f30c0051d4f20ccc517/docs/evidence/v1.91-rc1/sata-mv/sim/results.tsv) · [Workaround del 7042](https://github.com/LoreXaI/Revival-OS/blob/8192ebe27ffa14f9c86c1f30c0051d4f20ccc517/docs/evidence/v1.91-rc1/sata-mv/workarounds-7042.md) · [Compatibilità con C2 e prove S0–S4](https://github.com/LoreXaI/Revival-OS/blob/8192ebe27ffa14f9c86c1f30c0051d4f20ccc517/docs/evidence/v1.91-rc1/sata-mv/qualification.md)

## Quali porte servono il RAID

| Componente | Evidenza sul NAS |
| --- | --- |
| 88SX7042 | Il driver `sata_mv` gestisce ata1–ata4 su un solo interrupt INTx. I due membri del RAID1 di prova sono su ata1 e ata2. |
| Dischi | Entrambi negoziano 3,0 Gb/s con NCQ attivo e profondità 31. È il limite per disco, distinto dal numero di richieste effettivamente in corso. |
| Kirkwood 6282 | Il Device Tree abilita il controller e le due interfacce fisiche hanno un driver. Il log registra il rifiuto della richiesta del pin MPP21, già utilizzato dalla seconda Ethernet. |

I numeri ATA non identificano la posizione fisica dei vassoi. Il cablaggio delle prese eSATA resta da verificare. Nei due Device Tree controllati offline, i gruppi di pin della seconda Ethernet e del SATA integrato si sovrappongono su MPP20–23. Cambiare l’assegnazione potrebbe compromettere la rete. Il conflitto riguarda il controller integrato e lascia operativo il percorso PCIe del RAID.

## SATA-01 · recuperare le eSATA preservando le due LAN

**Per il primo banco dedicato sulla r5 H3 è candidata SATA-01B.** La tabella 6282 del bootloader originale e quella del kernel QTS indicano entrambe MPP15 e MPP16 per l’attività SATA. Il controllo passivo di QTS non ha restituito una lettura dei registri. Entrambe le varianti preservano GE1, i due ponti PCIe e le protezioni NOR nel confronto offline.

| Variante | Richiesta del SATA integrato | DTB LCD sintetico | Esito sui pin |
|---|---|---:|---|
| Riferimento | 4, 5 e 20–23 | 11.692 B | Conflitto GE1 in entrambi gli ordini |
| Debian #855017 | 15 e 16, TS419 comune | 11.668 B | Compatibile, modifica anche il 6281 |
| 01A | Nessuna, solo 6282 | 11.620 B | Mantiene il mux ereditato |
| 01B | 15 e 16 dedicati, solo 6282 | 11.828 B | Ripristina la selezione 4/4 e riserva le linee |

Se il firmware consegna già 4/4, il valore finale dei due pin coincide. La prenotazione esplicita distingue B. Conservare A come controllo su necessità. Il replay con entrambe le unità SATA e un MAC completa 324 operazioni e 720 trame con costi sintetici.

[Studio r5 e piano di banco](https://github.com/LoreXaI/Revival-OS/blob/d38bb3cc33f460a4aa14847a9a45b74a37ba4098/docs/evidence/v1.91-rc1/sata-mv/ts419-r5.md) · [Confronto DTB](evidence/sata-mv/debian-v1/compare.tsv) · [Profilo ricostruito](evidence/sata-mv/debian-v1/profile.json) · [Replay sei porte](evidence/sata-mv/debian-v1/six-ports.json) · [Manifesto](evidence/sata-mv/debian-v1/manifest.json) · [SHA-256](evidence/sata-mv/debian-v1/SHA256SUMS.txt)

Per dichiarare recuperate le eSATA occorre verificare fisicamente ogni presa con un disco dedicato, seguire il percorso fino al controller e trasferire dati verificati. La qualifica comprende entrambe le LAN, insieme e separatamente, le quattro baie, i LED e il ritorno al riferimento H3. I dischi di produzione restano scollegati. Il firmware di recupero non protegge i dati dei dischi.

[Studio della scheda e precedenti Debian](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/board-research.md) · [Patch e controllo del DTB](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/kernel/experiments/sata-mv/README.md) · [Piano di banco e controlli di ritorno](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/phase2.md)

## Quanto lavoro segnalano gli interrupt

Il controller trasferisce i dati via DMA. Linux MD gestisce il RAID e verifica il contenuto dei dischi. Sul singolo core del NAS le notifiche dei completamenti competono con la rete e con i servizi. La r4 usa le soglie di aggregazione degli interrupt SATA a zero.

| Prova fisica sulla r4 completa | IRQ storage/s | IRQ Ethernet/s | KiB medi per I/O sui dischi |
| --- | ---: | ---: | ---: |
| Senza check, NFS limitato a 8 MiB/s | 125 | 1.470 | 128 |
| Con check, NFS limitato a 8 MiB/s | 158–169 | 987–1.052 | 217–220 |
| Con check, NFS libero | 223–226 | 1.407–1.508 | 167–169 |

Le cinque finestre combinano SSH, NFS, video e telemetria. I tassi usano la durata effettiva fra i campioni del NAS. Gli intervalli mostrano le due repliche con check. Il conteggio degli interrupt non permette di attribuire tempo CPU al driver.

## Perché mantenere i valori attuali

Aggregare più completamenti può ridurre le interruzioni se i dischi terminano le richieste a breve distanza. Se arrivano distanziate, il primo completamento può attendere il timer senza alcun risparmio. Le misure disponibili non distinguono le due distribuzioni. La prossima verifica utile riguarda la distanza fra i completamenti e il tempo trascorso nell’handler durante un check.

La sonda temporanea **SATA-00** è stata compilata separatamente per ARM. Una seconda compilazione ha riprodotto il modulo byte per byte dopo aver uniformato con `-fmacro-prefix-map` il percorso del sorgente incorporato. La sonda misura il tempo di servizio nel driver, le risposte per lotto, la profondità all’invio dei comandi e gli arresti del motore EDMA. Più risposte servite insieme possono essere arrivate in istanti diversi. Le misure degli intervalli con interrupt disabilitati richiedono un profilo di tracciamento distinto.

Con gli stessi 7.072 I/O di una finestra r4, il modello prevede zero IRQ evitati con arrivi equidistanti e il 50% con coppie a distanza di 10 µs. Sono due scenari simulati. I profili da 2 a 4 I/O e da 50 a 250 µs attendono la verifica dei tempi reali. Il NAS mantiene le soglie originali 0/0.

[Revisione del driver](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/driver-review.md) · [Profili A–E e riproduzione](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/performance/README.md) · [Misure r4 con CPU, IRQ e percentili](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/performance/observed.tsv) · [Prove sui file dedicati](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/fixture/README.md)

[Rapporto e test riproducibili](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/README.md) · [Mappa dei controller](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/hardware.md) · [Driver, NCQ e coalescenza](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/driver.md) · [Storia upstream](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/upstream.md) · [15 finestre fisiche](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/r4-rates.tsv)

[Kernel e driver](../architecture/kernel-maintenance.md) · [Storage e SMART](../domains/storage.md) · [Prestazioni](performance.md)
