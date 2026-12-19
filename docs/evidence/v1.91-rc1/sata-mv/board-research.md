# TS-419P+ · cablaggio, precedenti Debian e revisione di SATA-01

**Il Kirkwood è il candidato più plausibile per le due prese eSATA posteriori del banco.** Il collegamento resta da verificare su questa scheda. L’[inventario r4](inventory.tsv#L4-L28) dimostra che entrambi i dischi interni in uso passano per il 7042, tutte e quattro le porte ATA visibili appartengono a quel chip e il SATA del SoC non ha acquisito il driver. MPP21 appartiene a GE1. L’esperimento [SATA-01](../../../../kernel/experiments/sata-mv/SATA-01-ts419-6282.patch) rimuove la richiesta dei gruppi in conflitto. La revisione indipendente è favorevole per il banco isolato. Restano da qualificare la nuova enumerazione dei dischi, la rete, gli indicatori e i connettori.

## Quello che distingue le schede

| Fonte | Cosa permette di concludere |
|---|---|
| [QNAP, specifiche TS-419P+](https://www.qnap.com/en-us/product/ts-419p%2B/specs/hardware) | 6282 a 1,6 GHz, quattro baie SATA II, due eSATA posteriori, due LAN e indicatori distinti eSATA e HDD. La scheda tecnica non assegna i connettori ai controller. |
| [SmallNetBuilder, prova del TS-419P+](https://www.smallnetbuilder.com/nas/nas-reviews/new-to-the-charts-qnap-ts-419p/) | È documentato un trasferimento reale su eSATA sul modello P+ con il software dell’epoca. Manca un percorso PCI o di piattaforma per quell’unità esterna. |
| [Log Debian 4.19 su TS-419P+](https://www.mail-archive.com/debian-arm@lists.debian.org/msg22093.html) | Un 7042 su PCIe, due porte SoC e sei link inattivi. Dimostra la coesistenza dei driver sul modello. [Confronto con il banco](hardware.md). |
| [APH Networks, ispezione TS-419P II](https://aphnetworks.com/reviews/qnap_ts_419p_ii/2) | L’autore attribuisce le quattro baie al 7042 e le eSATA al processore. È un riscontro esplicito su una variante con CPU a 2 GHz e USB 3.0. Trasferire questa mappa al P+ richiede una verifica. |
| [Debian #613499, febbraio 2011](https://bugs.debian.org/cgi-bin/bugreport.cgi?bug=613499) | Sul modello indicato come TS-419P+ due dischi su quattro risultavano invisibili. Il manutentore segnala un secondo chip SATA su PCIe1 e corregge l’inizializzazione del ponte. Mancano dati per assegnare una revisione PCB a quel rapporto. Conservare entrambe le porte PCIe. |

**Sorgenti QNAP.** Il [produttore](https://www.qnap.com/en/how-to/faq/article/where-can-i-obtain-the-kernel-source-code-of-the-qnap-nas-system-under-the-gpl-agreement) rimanda al proprio [archivio GPL](https://sourceforge.net/projects/qosgpl/files/QNAP%20NAS%20GPL%20Source/QTS%204.3.3/), dove compare il pacchetto kernel QTS 4.3.x del 20161219. È stato verificato l’indice, senza estrarre il pacchetto. Nel [mirror GPL QTS 20191121, profilo TS-419P](https://github.com/neuschaefer/qnap-gpl/blob/7bb76f6cfe7abef08777451a75924f667cca335b/kernel_cfg/TS-419P/linux-3.4.6.cfg#L294-L300) la configurazione seleziona 6281 ed esclude 6282. [SATA_MV è integrato](https://github.com/neuschaefer/qnap-gpl/blob/7bb76f6cfe7abef08777451a75924f667cca335b/kernel_cfg/TS-419P/linux-3.4.6.cfg#L1171-L1175). Questo file del P senza suffisso non identifica le piste del P+. Nessuna delle fonti esaminate fornisce uno schema elettrico della scheda del banco.

## Dalla configurazione storica al conflitto

Nel [codice Linux 3.12 della famiglia TS-41x](https://github.com/torvalds/linux/blob/v3.12/arch/arm/mach-kirkwood/ts41x-setup.c#L75-L110), UART1 per il microcontrollore usa MPP13–14, l’attività SATA usa MPP15–16 e GE1 usa MPP20–27 e 30–33. I GPIO 46–49 descrivono quattro indicatori di errore HDD. Il termine «external» del commento non assegna le due prese eSATA. [Lo stesso file](https://github.com/torvalds/linux/blob/v3.12/arch/arm/mach-kirkwood/ts41x-setup.c#L128-L160) inizializza il SATA integrato e, sul 6282, i due ponti PCIe.

Linux 6.12.119 eredita dal [TS-219](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-ts219.dtsi#L82-L87) la selezione di entrambi i [gruppi SATA generici del 6282](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-6282.dtsi#L85-L92). La [tabella pinctrl](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pinctrl/mvebu/pinctrl-kirkwood.c#L127-L190) distingue le funzioni seguenti.

| MPP | Scelta SATA del DTS ereditato | Funzione concorrente o alternativa |
|---|---|---|
| 4, 5 | Attività SATA1 e SATA0 | Il vecchio codice TS-41x lascia entrambi senza assegnazione esplicita. |
| 15, 16 | Esclusi dai gruppi generici | SATA0 e SATA1 attività, funzione 0x4 su entrambi. Nel DTB LCD UART1 usa 13–14 e SDIO, che include 15–16, è disabilitato. |
| 20, 21 | Attività SATA1 e SATA0 | GE1 TXD0 e TXD1 |
| 22, 23 | Presenza SATA1 e SATA0 | GE1 TXD2 e TXD3 |

**Precedente Debian.** Il [bug #855017](https://bugs.debian.org/cgi-bin/bugreport.cgi?bug=855017) nasce sul TS-419P II con la seconda Ethernet assente. A seconda di chi acquisisce per primo i pin, l’altro dispositivo può fallire. Nella r4 si osserva il fallimento lato SATA. La [patch di Ben Hutchings](https://sources.debian.org/patches/linux/4.19.194-1/bugfix/arm/arm-dts-kirkwood-fix-sata-pinmux-ing-for-ts419.patch/) sostituisce le liste di pin nel DTSI TS-419 con i soli 15 e 16, senza linee di presenza. Il confronto del 20 febbraio 2017 chiarisce che anche l’esclusione di 4 e 5 è intenzionale. La discussione propone gruppi specifici di scheda. Debian elenca ancora la correzione nella [serie 6.12.117-1](https://udd.debian.org/patches.cgi?src=linux&version=6.12.117-1). La famiglia del bug e la sua prova Ethernet non certificano la connettività eSATA sul P+.

## Revisione indipendente della patch sperimentale

**Ambito verificato.** Base Revival `388222a`, Linux 6.12.119 ricostruito r4 LCD Lab. SHA-256 della patch esaminata `91b90a1a75b71fa4c30c3a8c6cccafb7c01d701b32162f2475e70bcce17aaa75`. Applicazione di prova con `patch -p1 --dry-run --fuzz=0` riuscita. Il cambiamento è nel solo `kirkwood-ts419-6282.dts`, dopo le inclusioni. Riguarda tutte le macchine che usano quel DTB. Rimangono invariati il DTS 6281 e il file comune TS-219.

| Compilazione indipendente del DTS base | Prima, byte | SATA-01, byte |
|---|---:|---:|
| DTC ordinario | 11.620 | 11.548 |
| DTC con simboli `-@` | 15.340 | 15.300 |

Controllo eseguito in memoria con preprocessore C, inclusioni del kernel e `dtc` della build. Il confronto ordinato dei DTS decompilati mostra rinumerazioni dei phandle, anche per SDIO e pulsanti. Dopo aver risolto i riferimenti di `pinctrl-0` e il primo campo di `gpios` ai percorsi dei rispettivi nodi e ignorato i numeri dei phandle, in entrambe le prove scompaiono solo `pinctrl-0` e `pinctrl-names` dal SATA. I gruppi definiti restano nell’albero senza un consumatore SATA. Queste dimensioni precedono la personalizzazione LCD e il confezionamento dell’immagine di avvio.

**Perché il probe può proseguire.** Senza `pinctrl-0`, [il parser DT](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pinctrl/devicetree.c#L227-L243) restituisce `-ENODEV`, che [il core](https://github.com/gregkh/linux/blob/v6.12.119/drivers/base/pinctrl.c#L90-L104) tollera. Il binding [Orion SATA](https://github.com/gregkh/linux/blob/v6.12.119/Documentation/devicetree/bindings/ata/marvell.txt#L1-L22) non impone gruppi di pin. Un altro [6282 con due porte](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood-netgear_readynas_duo_v2.dts#L105-L109) adotta già questa configurazione. Il [driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L4103-L4124) cerca clock `0` e `1` e PHY `port0` e `port1`. Conservare questi nomi anche dove il vecchio esempio del binding indica PHY numerici. Il [driver PHY](https://github.com/gregkh/linux/blob/v6.12.119/drivers/phy/marvell/phy-mvebu-sata.c#L29-L49) alimenta il ricetrasmettitore tramite registri dedicati.

**Limite funzionale.** SATA-01 evita di richiedere nuovi pin per attività e presenza. Non forza a zero il mux lasciato dal bootloader e non programma MPP15–16 come Debian. L’[inizializzazione LED del SoC](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3384-L3390) è vuota, mentre il [lampeggio con NCQ](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1511-L1538) è globale sul SoC. Un LED da solo non identifica con certezza una porta. Se occorre ripristinare l’attività sugli indicatori, confrontare separatamente il profilo 15–16 dopo aver verificato i collegamenti della scheda.

## Criteri per una conferma fisica

1. Prima di coinvolgere dischi, usare un avvio reversibile su banco separato con DTB LCD finale verificato, accesso di recupero indipendente, NOR invariata e supporti di servizio esclusi. Controllare funzionamento di UART1, ventola, display, pulsanti e traffico su entrambe le LAN.
2. Verificare che restino il ponte e il 7042 con quattro porte. Per il SoC richiedere contemporaneamente associazione del driver, due porte figlie, interrupt di piattaforma e assenza di errori di pinctrl. Rilevare eventuali altri dispositivi PCIe. Un nuovo ordine di enumerazione può spostare `ataN`, `hostN` e `sdX`.
3. Con autoassemblaggio e automount esclusi, collegare un solo supporto dedicato per avvio a freddo, prima a ciascuna presa posteriore e poi alle singole baie del banco. Annotare posizione, antenato sysfs, `port_no`, velocità e lettura verificata. Solo un percorso fino a `f1080000.sata` per ciascuna presa conferma la destinazione proposta. Verificare separatamente gli indicatori. Tenere fuori dalla prova i membri RAID in servizio.
