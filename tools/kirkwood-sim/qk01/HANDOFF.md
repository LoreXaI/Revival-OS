# A0 → B0 · percorso dopo QK-01

## Consolidamento del ramo permanente

Il [profilo di rete](NETWORK.md) aggiunge il client NFS host su usernet, due calendari C2 e un recheck senza peer. B ha riesaminato RC8 e le ricevute H3. Le prove r5 di integrità e avvio non hanno il dominio o le misure richieste per stimare il costo MAC. La validazione successiva richiede sessioni fisiche distinte con geometria delle trame, descrittori e cadenza dei poll osservati sullo stesso intervallo. La matrice sotto descrive il perimetro originario.

## Registro di scambio

- Avvio richiesto e messaggio inviato sul canale della sessione «Aggiorna il NAS». B0 ha risposto indicando esclusiva e finestre CPU. Nessun test fisico richiesto per QK-01. L'avvio ARM è rimasto fermo durante le misure di B.
- Base del simulatore e contratti fissati a `ee95a8b1243a0d8f0f71a6054ba265b4a4733552`, candidata censita a `71e19781e4201df817714b7ea17e2b5a3f271e82`. Le immagini di laboratorio sono quelle del [manifest](inputs.json), con differenze nel [dossier](README.md). L'identità delle immagini non è ricavata dalla HEAD della candidata.
- [SATA H0/H1](https://github.com/LoreXaI/Revival-OS/tree/c6033672f863268b6b09c48972534d5944078812/docs/evidence/v1.91-rc1/sata-mv/k5), [MEM-01](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01), [consolidamento Ethernet](https://github.com/LoreXaI/Revival-OS/tree/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation). Il dossier Ethernet non identifica da solo una candidata congiunta.
- Controlli esterni K5/K6 tramite Ethernet `389ded37b221669903200be7f369efce8482325c` e Samba `9131d2989d3b01e17fb86486ccf0ddc3f273c942`. Serie successiva [P0–P2](https://github.com/LoreXaI/Revival-OS/blob/f5d0fb125865539cc2de4867d8305f29dbcf39e2/docs/evidence/v1.91-rc1/smb-8m-results.md) separata. Il guest usa Samba software. Nessun provider futuro preselezionato.

## Candidata congiunta in attesa

A e B dovranno fissare commit, manifest, ABI e configurazione realmente accesi. Conservare il presente inventario come versione storica e aggiungere quello nuovo separatamente. Sostituire soltanto gli artefatti ammessi su VersatilePB. Riportare per ogni componente SHA e differenze rispetto alla serie iniziale, compresi moduli, provider, eseguibili, librerie, sonde, configurazione, DTB e overlay. Ripetere la pipeline a due boot e le regressioni. Confrontare in modalità non appaiata le serie, tenendo separati gli inventari attestati. Non caricare kernel TS-419P+ nel banco ARM926. Inviare a B lo scarto sugli invarianti, le esclusioni e il piano di falsificazione. La replica sulla candidata non è eseguita.

## Ordine vincolante

1. **SATA-01 su mandato dedicato.** A controlla EDMA, INTx, ordine delle richieste, DTB e controller integrato. B coordina la finestra esclusiva, il recupero e il riscontro indipendente di Ethernet, GE1, servizi e quattro baie. Fissare identità della coppia di avvio e preflight, proteggere separatamente i dati, usare supporti di prova per interventi invasivi. H0 indica il 7042 PCIe. H1 richiede cablaggio, pinmux e link verificati. Se H1 resta indisponibile documentare il limite e preservare la topologia separata.
2. **SIM-07 dopo SATA-01.** Riutilizzare QK v1, i bilanci e [l'interfaccia di calibrazione](calibration/README.md) per le [12 geometrie](../../../docs/evidence/v1.91-rc1/storage-concurrency-data/arm926-6.12.119.tsv). A segue Linux MD, controller e contesa. B segue memoria, traffico, servizi e provider effettivo per READ. Entrambi verificano l'intera catena. Distinguere le richieste logiche dalle osservazioni per membro. Acquisire prima la profondità e l'ordine reali, i tempi di accettazione e completamento, la progressione MD e l'offerta applicativa. Tarare su RAID1 H0, misurare la deriva fra sessioni e depositare le previsioni prima di aprire il controllo indipendente. Dichiarare esplicitamente le coperture di H1 e H0+H1. Nessuna estensione automatica da RAID1 a RAID5/6.
3. **SCHED-01 sospeso.** Richiede review esplicita per famiglia. Prima di ogni apprendimento stimare il massimo beneficio teorico e confrontare con una baseline semplice, per esempio ultimo valore ammesso per carico e stato MD, congelata sul solo sviluppo. Separare per sessione madre le osservazioni precedenti alla decisione, le azioni ammissibili e gli esiti futuri. Nessun fit su riserve o lotti storici esclusi.

| Famiglia | Copertura attuale | Verifica mancante per una decisione |
|---|---|---|
| Disco e RAID1 locale | Funzione, volume e coda per membro a domanda fissa | Progresso e tempo di fine dopo variazione del lavoro MD, vs baseline e deriva sul NAS |
| SMB isolato | Digest, READ e configurazione software | Effetto su throughput, pause, memoria, crediti e provider per messaggio |
| NFS isolato | TCP interno, tick del generatore | Client indipendente e cadenza osservata sul filo |
| Check e carichi misti | Integrità e ammissione al check, estremi di memoria | Variazioni di latenza, disponibilità e dashboard, contesa CPU/DMA, memoria e ritardi durante il check |
| RAID0/5 | Trasferibilità della contabilità per membro | Parità, scritture, mapping e check dove ammesso, con validazione specifica |
| H1, RAID6, streaming e P2P | Nessuna previsione qualificata | Campagne dedicate e riserve indipendenti |

Per tutte le righe mancano un confronto controfattuale validato e una misura compatibile della deriva. La prova QK-01B muove il generatore esterno. Il kernel guest non reagisce alle decisioni del simulatore.

## Conservazione della conoscenza

La pagina [QEMU e Kirkwood](../../../wiki/docs/testing/qk01.md) e i suoi allegati appartengono alla wiki tematica di questo ramo. Alla promozione o prima del ritiro, il responsabile dell'integrazione trasferirà i risultati durevoli sotto Collaudi nella wiki di main, collegandoli al simulatore e ai flussi di verifica delle candidate. Conservare separatamente condizioni, correzioni, limiti e riscontri negativi della base r4. La futura replica della candidata richiede un nuovo manifesto.

## Ultimo scambio fisico ricevuto

B ha comunicato la [chiusura Samba](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/docs/evidence/v1.91-rc1/smb-closure-results.md). A ha verificato la punta remota, il documento e i digest di 52 file relativi ai 26 manifest di `tools/smb-datapath/{closure,p1}/sim06`, poi ha confermato a B. [Ricevuta](audit/closure.json). Per ripetere su repository contenente entrambi i commit Samba, eseguire `python3 -B audit/closure.py | diff -u audit/closure.json -` da qk01. Il sottoalbero dei dodici lotti precedenti è invariato. Si contano 100 esiti positivi, due interruzioni e 153 record TCP. Nessun aggiornamento K5/K6, nessun fit.

Per READ da 8 MiB e NFS offerto a 8 MiB/s i confronti H32/H120 misurano il profilo richiesto. Solo la diagnostica separata dimostra CESA nei due messaggi di dati. Nei confronti mantenere provider nullo. Non attribuire a P1 un risparmio CPU generalizzabile dalle differenze a ritmo pareggiato. Nel dominio NFS libero a 120 KiB verificare individualmente la progressione dei due servizi, anche quando il totale varia poco. Vincolo per la futura review SCHED-01. Questa acquisizione rimane esterna alla verifica temporale del banco.
