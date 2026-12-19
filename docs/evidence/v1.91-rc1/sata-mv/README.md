# SATA Marvell sul TS-419P+ · Revival OS 1.91-rc1 r4

**19 dicembre 2026 · Ramo sperimentale `experimental/sata-mv` · Base [8e196b6](https://github.com/LoreXaI/Revival-OS/commit/8e196b60a6d73fac3d5d5e93a74d8785533a9250)**

**[Fase 5 · indipendenza dei due controller e SATA-01](k5/README.md)** · [Scheda di qualifica futura](k5/qualification.md)

**[Fase 3 · simulazione Orion, PCIe INTx ed EDMA](phase3.md)** · [Banco e dataset riproducibili](sim/README.md) · [Workaround del 7042](workarounds-7042.md) · [S0–S4 e compatibilità C2](qualification.md)

**[Fase 2 · SATA-01, diagnostica e qualificazione](phase2.md)** · [Patch separate e verifica LCD](../../../../kernel/experiments/sata-mv/README.md) · [Misure e profili A–E](performance/README.md)

**Decisione della fase 1.** Conservare NCQ, INTx e le due soglie di coalescenza a zero. La priorità per le baie è misurare i tempi dei completamenti sotto check. Il problema del secondo controller riguarda invece l’assegnazione dei pin. Va studiato separatamente, preservando la seconda Ethernet.

| Domanda | Riscontro sul TS-419P+ | Cosa resta da stabilire |
| --- | --- | --- |
| Quale controller serve il RAID1? | Entrambi i membri su **88SX7042 PCIe**, ata1 e ata2. Le quattro porte registrate condividono IRQ 35 INTx. | Ordine fisico dei vassoi e collegamento delle prese esterne. |
| Funziona anche il SATA Kirkwood? | Il nodo è abilitato e le due PHY hanno un driver. **Il controller è senza driver**. Il kernel registra un conflitto su MPP21 con GE1. | Quali segnali di presenza e attività richieda il circuito della scheda e come preservare GE1. |
| Code e segnalazione | Su entrambi i dischi link a 3,0 Gb/s, NCQ 31/32, profondità SCSI 31, priorità NCQ disattivata. Parametri del modulo tutti a zero. | Comandi contemporanei, distanze fra completamenti e durata dell’handler. |
| Quanto pesano gli interrupt? | Su r4 B, da 125 IRQ storage/s con check inattivo a 223–226 con check e NFS libero. Ethernet nello stesso caso arriva a 1.407–1.508 IRQ/s. | La frequenza non dà la quota CPU. Il conteggio è aggregato per classe. |
| Sono emersi errori dei dischi? | Zero corrispondenze per reset ed errori ATA nel log disponibile. Le 15 finestre di qualifica hanno superato le verifiche di integrità. | Il filtro copre solo i messaggi conservati. L’errore pinctrl riguarda l’host integrato. |

[Inventario e mappa](hardware.md) · [Percorso EDMA, NCQ e IRQ](driver.md) · [Cronologia e verifica dei backport](upstream.md) · [Inventario TSV](inventory.tsv) · [Misure per finestra](r4-rates.tsv)

## Due controller previsti, un solo host SATA operativo

La sessione di rete ha eseguito il censimento passivo dopo le proprie prove, leggendo procfs, sysfs e il log kernel. L’[estratto](inventory.tsv) conserva i dati tecnici senza seriali, indirizzi di rete o identificativi dei volumi. La campagna fisica analizzata sotto era già conclusa. Nessun nuovo carico, comando SMART, riavvio, cambio di modulo o scrittura di registri per questo studio.

```text
ext4 → Linux MD RAID1 sul Feroceon → code dei due dischi → SCSI/libata
                                                        ↓
                                    sata_mv → 88SX7042 PCIe → ata1 e ata2
                                               ↓
                                    IRQ 35 INTx → completamenti → MD

GE1 usa MPP21 → richiesta pin del SATA Kirkwood respinta
              → f1080000.sata senza driver → nessuna porta ATA del SoC
```

Il 7042 trasferisce i dati via DMA. Linux MD gestisce la ridondanza e confronta i dati dei membri durante il check. La profondità 4 di r4 riguarda il lavoro di verifica MD. Il controller conserva il proprio limite di comandi. I due controller potrebbero usare lo stesso modulo con registri e interrupt separati. In questo avvio gli IRQ di due host SATA simultaneamente attivi non spiegano il carico.

**Verifica offline del pinmux.** Sul DTB del kit r4 (SHA-256 `440e20007d71348bb3874639b3675d1613da6b5bf101a377c12f2ec2386679a0`) e sulla fixture Ethernet con indirizzi sintetici, [check_pins.py](check_pins.py) ha seguito i riferimenti pinctrl e trovato **MPP20, 21, 22 e 23** richiesti da entrambi. Nel log del NAS compare il rifiuto su MPP21. I due riscontri hanno portata diversa. Liberare un solo pin potrebbe lasciare altri conflitti. Le correzioni upstream per risorse platform e LED agiscono dopo questa fase. Nessuna prova del cablaggio eSATA deriva dalla sola enumerazione.

## Provenienza del codice

La [qualifica r4](../storage-r4.md) distingue A con MD originale, D con sola correzione contabile e B con contabilità e profondità 4. Lettura offline con debugfs del modulo `kernel/drivers/ata/sata_mv.ko` sotto l’ABI LCD Lab nelle tre root. Tutte le copie misurano 37.884 B e hanno SHA-256 `5602fdb349bd6f4842f71c6f33419deddd190b955d671a4ceda3ed81e7c73b68`. La copia di build LCD Lab da 38.196 B restituisce la stessa impronta dopo `objcopy --strip-debug` su una copia temporanea. Questo verifica il modulo distribuito. Resta il [limite d’identità del kernel in NOR](../storage-raid-modules.md).

Il [driver](driver.md) conserva le stesse funzioni di completamento in 6.12.119 e 6.18.68. La coalescenza configurabile introdotta nel 2009 usa due parametri globali in sola lettura dopo il caricamento. Nel 7042 contano le quattro porte dello stesso gruppo. Il [TODO iniziale](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L15-L29) propone soglie sysfs per chip o gruppo, gestione energetica e uno studio della modalità target. Queste idee non costituiscono interfacce operative. L’eventuale confronto delle soglie globali può usare i parametri esistenti a un avvio di laboratorio, senza patch al driver. Una regolazione indipendente per controller richiederebbe altro lavoro.

## Quindici finestre fisiche r4

**Misurato sul NAS, ricalcolato offline.** SSH, NFS, video DLNA e telemetria, senza SMB. Un controllo con RAID inattivo e quattro intervalli di check per ciascuna immagine. Le condizioni sono le stesse della [tabella originale](../storage-concurrency-data/r4-kirkwood-windows.tsv). Ogni finestra client dura 40 s dopo 12 s di assestamento. I 38 campioni utili forniscono 15 intervalli fra primo e ultimo snapshot per 357,84 s complessivi, con copertura da 15,37 a 31,45 s per finestra. Non sono 600 s di contatori. A, D e B sono varianti MD, **mai varianti di coalescenza**.

| r4 B | s contatori | IRQ storage/s | IRQ eth/s | I/O membri/s | KiB per I/O | IRQ storage/MiB | ms per lettura | s CPU/GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 · Idle, NFS 8 | 30,82 | 125,11 | 1.470 | 125,08 | 127,77 | 8,02 | 1,24 | 65,59 |
| 2 · Check, NFS 8 | 15,51 | 169,12 | 1.052 | 168,67 | 220,28 | 4,66 | 4,89 | 28,19 |
| 3 · Check, NFS libero | 31,08 | 222,59 | 1.407 | 221,85 | 169,01 | 6,08 | 2,98 | 27,98 |
| 4 · Check, NFS libero | 31,25 | 226,14 | 1.508 | 226,30 | 166,91 | 6,13 | 2,95 | 27,77 |
| 5 · Check, NFS 8 | 31,08 | 158,49 | 987 | 159,23 | 217,43 | 4,69 | 4,90 | 30,27 |

**Interpretazione.** Con NFS richiesto a 8 MiB/s, durante il check gli IRQ/s crescono ma gli IRQ/MiB calano. La taglia media passa da circa 128 a 217–220 KiB. La lettura media sui membri dura quasi quattro volte tanto. Media per richiesta e latenza di servizio al client hanno denominatori diversi. Le letture di verifica aumentano i GiB fisici mentre il core è già quasi sempre occupato. Il calo dei secondi CPU per GiB non dimostra un aumento di efficienza del driver.

Nella finestra B4 i membri trasferiscono in totale 36,89 MiB/s e MD contabilizza 21,81 MiB/s in lettura. Il check avanza di 7,486 MiB/s logici. La differenza fra 36,89 e 21,81 è vicina a due letture per blocco verificato. Il residuo di 3,25 MiB sull’intervallo indica perché questa relazione va usata come controllo di scala, senza attribuzione esatta di ogni richiesta. Evitare di sommare nuovamente MD ai membri.

### Cosa misurano i contatori

- Il raccoglitore del banco `measure/md-sample.sh` (righe 126–153 e 159–196) somma le colonne CPU delle righe di interrupt riconosciute come SATA, AHCI o ATA e separatamente Ethernet. Una singola riga INTx visibile oggi non certifica l’esclusività storica della linea. Le softirq storage raggruppano BLOCK e IRQ_POLL. Lo zero osservato è compatibile con completamenti in altro contesto.
- [Delta anonimi](r4-deltas.json) per ruolo MD, con settori da 512 B e tempi cumulativi. Il [formato del kernel](https://docs.kernel.org/6.12/block/stat.html) conta letture e scritture completate. I/O = somma letture + scritture dei due dischi interi. MiB = somma dei settori letti e scritti / 2.048. I flush sono separati, compresi gli otto in A1 con 14 scritture. Nessun discard. IRQ storage / I/O va da 0,9930 a 1,0033. Più completamenti per IRQ, altre cause e letture non atomiche dei contatori impediscono una corrispondenza uno a uno.
- `read_ms_io` divide il tempo cumulativo di lettura sui due membri per le letture completate. `weighted_inflight` divide la somma dei tempi di lettura, scrittura, discard e flush per la durata in ms, come in [genhd.c](https://github.com/gregkh/linux/blob/v6.12.119/block/genhd.c#L1000-L1020). È una stima del lavoro medio concorrente aggregato, sensibile ai bordi e distinta dai tag NCQ effettivamente occupati.
- `cpu_s_GiB` usa i primi otto campi di /proc/stat meno idle e iowait, a 100 tick/s, divisi per GiB fisici dei membri. Include servizi, MD, rete e osservatore. La ricostruzione LCD usa TICK_CPU_ACCOUNTING senza IRQ_TIME_ACCOUNTING. Zero tick hardirq in tutte le finestre lascia **ignoto il costo CPU SATA**. Il replay controlla anche le percentuali CPU e il ritmo MD rispetto alle 15 righe pubblicate.
- Stessa selezione temporale del banco, con inizio dello snapshot entro la finestra. Le letture nel singolo snapshot sono sequenziali. In D3 l’ultimo termina 70 ms oltre il bordo. Nei delta sono conservate le durate ai due estremi. Due o tre snapshot per finestra non ricostruiscono raffiche a distanza di microsecondi.

### Confronto con SMB e rete

Il [pilota r3 H](../smb-server-data/physical-idle-controls.json) registra zero IRQ storage e 53.811 Ethernet in 26,97 s durante la prova con pausa SMB di 13,50 s. Il banco [Samba r4](https://github.com/LoreXaI/Revival-OS/blob/a7ea1b4ac7088a586804c0d31ba2ab07faddc455/docs/evidence/v1.91-rc1/smb-datapath.md) ha osservato un’altra pausa interna di 11,12 s, con il worker spesso pronto e in forte competizione per CPU. Nel [riepilogo dei contatori delle stesse due prove](smb-comparison.tsv), il misto ha 19 IRQ storage e 55.998 Ethernet in 29,23 s. SMB solo ne ha 17 e 9.311 in 29,19 s. Entrambi leggono 360 settori MD. Sono delta globali estratti da `phases.jsonl`, non conteggi durante la singola pausa. Il caso r4 resta fuori dalla definizione rigorosa di cache calda.

**Inferito.** Gli IRQ SATA non sono necessari per la pausa r3 e hanno poca evidenza a favore come causa principale del caso SMB r4. Durante un check il regime è molto diverso. Anche un breve periodo a interrupt locali disabilitati nel passaggio tra EDMA e comandi amministrativi merita verifica temporale se coincide con un ritardo Ethernet. Nessun ingresso prolungato in quel ramo è stato misurato.

## Quanto potrebbe cambiare aggregando gli IRQ?

B4 ha 7.072 completamenti R/W in 31,25 s e 7.067 IRQ storage. Un intervallo uniforme fra completamenti sarebbe circa 4,42 ms. Con gli stessi conteggi [spacing.py](spacing.py) costruisce tre sequenze sintetiche. Assume un timer a partire dal primo evento, soglia 4 o 100 µs, nessun altro interrupt e arrivi indipendenti dall’attesa. Sono valori per una controprova matematica, non parametri raccomandati.

| Distribuzione ipotetica | IRQ nel modello | Attesa media aggiunta | Massimo |
| --- | ---: | ---: | ---: |
| Uniforme | 7.072 | 100 µs | 100 µs |
| Coppie distanti 10 µs all’interno del gruppo | 3.536 | 95 µs | 100 µs |
| Gruppi di quattro, passo interno di 10 µs | 1.768 | 15 µs | 30 µs |

Il modello trascura completamenti già drenati insieme, retroazione sulle code e costo per descrittore. Mostra perché la frequenza media è insufficiente. A 226 IRQ/s, anche ipotizzando di eliminarne metà, per recuperare un punto percentuale del core occorrerebbe evitare circa **88 µs di lavoro netto per IRQ eliminato** (10.000 µs/s diviso 113). Il lavoro necessario per completare ciascun comando rimane. Il tempo risparmiabile non è noto.

## Prove riproducibili

Dalla cartella di questa nota, con Python 3.10 o successivo, i primi tre comandi usano solo gli allegati. Per i successivi servono i due alberi Linux, un compilatore C host e `fdtget` per il DTB di riferimento.

```sh
python3 replay.py | diff -u r4-rates.tsv -
python3 test_replay.py -v
python3 spacing.py
python3 test_thresholds.py "$K612/drivers/ata/sata_mv.c" "$K618/drivers/ata/sata_mv.c"
python3 check_pins.py "$DTB_R4"
```

[Replay](replay.py) e [test](test_replay.py) riproducono i dati e controllano contatori mancanti o azzerati, identità dei membri, stato e ordine dei campioni, carichi e riferimento originale. Con l’archivio privato autorizzato si può rigenerare il derivato tramite `python3 replay.py --extract "$ARCHIVIO_R4" | diff -u r4-deltas.json -`, indicando il genitore di `results-a`, `results-d` e `results-b`. Il ramo contiene solo delta e riepiloghi selezionati.

**Esito e revisione.** Cinque test di replay superati. Ricalcolo indipendente di 13 colonne numeriche per 15 finestre dai grezzi, concordanti alla precisione del TSV. [40 casi su funzioni C estratte](test_thresholds.py) superati fra i due kernel, con MMIO simulato su host. Due verifiche DTB concordi. Nessun test sintetico dimostra il comportamento temporale del silicio.

## Decisioni alla chiusura della fase 1

1. **Completamenti e interferenza con la rete.** Durante una futura qualifica autorizzata, conservare kernel, driver di rete, geometria e stato cache. Registrare IRQ per riga, I/O e byte per disco, avanzamento MD, CPU, throughput, pause e p95/p99 del servizio con e senza check, sulla stessa scala temporale. Separare attività SMART, flush e recuperi. La telemetria ordinaria non basta per gli intervalli fra completamenti. Servirebbe una successiva misura mirata del costo IRQ e della distribuzione dei completamenti EDMA con costo della sonda noto.
2. **Coalescenza condizionata.** Solo se si osservano raffiche aggregabili e costo fisso significativo, confrontare su banco dedicato avvii di controllo e sperimentali alternati, a parità di carico servito e impostazioni Ethernet. Verificare i parametri dopo il primo caricamento. Il profilo LCD non consente lo scaricamento del modulo. Nessuna rimozione del driver in servizio. Scartare in caso di reset, errori, perdita di integrità, peggioramento ripetibile della latenza o minor lavoro utile. Rientro con avvio della root originale, verifica di soglie, link, NCQ e stato MD.
3. **SATA integrato e cablaggio.** Prima ottenere schema della scheda o evidenza equivalente. Valutare offline i segnali ausiliari senza sottrarre MPP20–23 a GE1. Un futuro banco isolato dovrà verificare entrambi i MAC, collegamento delle prese, segnali chassis e ordine delle baie con dischi dedicati. La fase 1 si è conclusa senza modifiche al DTB o al firmware.
