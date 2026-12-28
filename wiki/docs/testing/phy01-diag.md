# Cosa può misurare PHY-01-DIAG?

**Kit offline per TS-419P+ 6282, Linux 6.12.119, ramo experimental/phy01-diag.** La variante della [candidata 96](p4.md) aggiunge sette gruppi di sonde selettivi. Le build coincidono e il recupero USB è verificato in emulazione. NAS e candidata sono invariati. Il kit è privo di firma per il dispositivo. Una sessione fisica richiede ancora la verifica della custodia completa, il presidio e un via specifico.

[Distinta](evidence/phy01-diag/v1/diag.json) · [Controverifica di B](evidence/phy01-diag/v1/review.json) · [Tempi e conteggi ARM926](evidence/phy01-diag/v1/guest.json) · [Regressioni e recupero](evidence/phy01-diag/v1/audit.json) · [Manifesto e riproduzione](evidence/phy01-diag/v1/manifest.json) · [SHA-256](evidence/phy01-diag/v1/SHA256SUMS.txt)

## Cosa si recupera dai turni precedenti?

La base c2d0cab usa TCP_DIAG e contatori nativi. BPF_SYSCALL, KPROBES, PERF_EVENTS ed eventi di tracing del kernel mancano nella configurazione di destinazione. Per misurare le decisioni interne senza ricompilare a ogni cambio di gruppo si usano punti statici con un registratore comune. Conserviamo il controllo esterno del ricevitore, i contatori MIB, le guardie e gli archivi dei turni precedenti con i loro decoder originali. I nuovi record richiedono il decoder PY01.

| Composizione | Kernel, DTB e radici | Trasferibilità |
| --- | --- | --- |
| 85 | H3 diagnostico, SATA-01B, RootFS1 e p1 speciali per EDMA v2 ed ext4 forced_shutdown | T0 campiona un poll ogni 97, 47.104 B per banca da 256. F2.5 usa fino a 8 MiB. 14/17 ammesse. Riusare bilanci e guardie. L'identità TX e le cause dei timer erano incomplete. |
| 91 R4 | H3 con selettori NAPI, R1 e TX, SATA-01B, RootFS1 H3 e P4 a9cf1df4 senza gli attributi EDMA ed ext4 di 85 | Validazione 4/4 consumata, caratterizzazione 48/52. Conservare il costo delle sonde cache e i veti 07, 28, 49, 50. |
| 96 operativa | Riarmo condizionale integrato su GE0 e GE1, budget 64/64/64, SATA-01B, ext4 modulare con attributo nelle due radici. NOR ec53dde3 e p1 b4a5403a | Riferimento senza registratore. Nessun selettore R1 o riciclo TX. Il vecchio abbinamento con la prima p1 5bec08e6 è superato. |
| DIAG v1 | Configurazione e DTB della 96, stesso MD depth 4 e regolatore nativo. Moduli sata_mv, md-mod e marvell-cesa allineati nelle due radici | 90 tipi di evento. Nessuna variante SIM-08, riapertura di TSO spento o modifica alle politiche dei servizi. |

La prova storica OFF/contatori/OFF di R4 dava 21,5/22,5/25,4% di CPU occupata. La deriva fra gli estremi impedisce l'attribuzione diretta dello scarto centrale. Il controllo igb di PHY-01 era sul Ryzen. Occorre misurare separatamente il costo sul NAS.

## Quali punti osserva il registratore?

| Gruppo e maschera decimale | Informazione | Confine |
| --- | --- | --- |
| S1 · 1 | K6, TX, pubblicazione, IRQ, MAIN, poll, richiesta ed esito NAPI, riarmo | Il timestamp dopo la scrittura non misura la deasserzione della linea. |
| S2 · 2 | Interfaccia, coda, ordinale e slot, occupazione, allineamento DMA, TSO/GSO, map, unmap, stop e ripresa | La prima osservazione della proprietà restituita è un limite superiore al completamento. Escludere errori, riaperture, ordinali ambigui e forzature. Servono ancora i MIB per il bilancio MAC. |
| S3 · 4 | Credito, sndbuf, wmem_queued, notsent, size_goal, MSS, testa skb, ammissione e backlog dopo 16 allocazioni | Il callback di spazio disponibile precede l'eventuale ripresa del produttore. |
| S4 · 8 | Sequenze, invii, recuperi, TLP, RTO, ACK e chiusure senza payload | Affiancare le opzioni e la cronologia pre-GRO del peer. Una richiesta di armamento non prova una ritrasmissione. Le 526 repliche storiche B2 restano prive di cronologia. |
| S5 · 16 | Check esplicito, mark, tick, soglie, profondità, lavoro pendente, sospensioni, richieste e completamenti, EDMA | Incrociare con S7 e statistiche per membro. Restano aperti il legame puntuale bio–disco, il readahead e il tempo fisico DMA. |
| S6 · 32 | Coda e completamento CESA, frammenti, tipo DMA, IRQ, allocazione, riuso, copia e checksum in percorsi selezionati | Tag a 32 bit per avvio con possibili collisioni. I byte richiesti non sono una misura del traffico DRAM. Nessun addebito CESA a NFS senza evidenza. |
| S7 · 64 | Risvegli, cambi di contesto, timer, workqueue e softirq | Associare ai PID e ai tempi di guardie, termico, observer e dashboard. Il nome del servizio non è nella traccia. |

Le maschere si sommano. Un solo proprietario privilegiato apre /proc/phy01 in lettura e scrittura. Nessun buffer finché la maschera è zero all'avvio. Il comando iniziale contiene quattro u32 little endian per maschera, porta, capacità e durata in ms. La porta serve solo a S3/S4 e corrisponde a uno dei due estremi. Per attribuire un socket servono anche tupla e cookie. Gli altri gruppi restano globali.

Al massimo 65.535 record, 30 s, 4 MiB di dati inclusa l'intestazione. Il comando di arresto contiene quattro zeri. Testata PY01 v1 di 64 B, otto u32 per magic, versione, maschera, porta, capacità, conteggio, persi e causa, quattro u64 per inizio, scadenza, fine e generazione. Ogni evento di 64 B contiene ns monotoni u64, PID u32, gruppo e tipo u16, dodici parole u32. Salvare anche l'identità di avvio. Il buffer conserva il prefisso e continua a contare scarti a saturazione. Solo arresto esplicito con zero scarti e copertura completa è ammissibile. Scadenza, dati parziali o ambigui vanno conservati separatamente.

## Quanto costa in ARM926?

VersatilePB, clock SP804, loopback TCP da 4 MiB, 64 scritture, verifica del contenuto e chiusura. Un riscaldamento escluso per avvio. Due avvii di controllo attorno a cinque terne OFF/ON/OFF nello stesso guest diagnostico. La CPU è la somma utente e sistema dei due processi, incluso il loro avvio. Il tempo trascorso copre dal fork alla raccolta del figlio. I contatori globali includono le letture ai bordi.

| Mediane | Dosi | Durata ms | CPU ms | MiB/s | IRQ | Softirq |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Controllo senza sonde | 10 | 32,021 | 35,965 | 124,94 | 8 | 80 |
| DIAG spenta | 10 | 27,741 | 31,825 | 144,19 | 8 | 92 |
| S3 e S4 | 5 | 30,354 | 34,259 | 131,78 | 9 | 83 |

Rispetto agli OFF aggregati la mediana ON sale di 2,61 ms di durata e 2,43 ms di CPU. Il controllo esterno è più lento di entrambi. Campioni brevi, granularità dei contatori e variazione fra avvii rendono incerto il costo del ramo spento. Nessuna correzione sottrattiva o previsione di velocità fisica. Nel primo trittico VmallocUsed passa da 420 a 4.524 e torna a 420 KiB. La durata del trasferimento esclude allocazione ed esportazione. Per ogni gruppo singolo e per la combinazione 127 sono disponibili le osservazioni descrittive nel JSON. S1 e S2 danno zero eventi in loopback, come previsto.

## Che cosa ha superato la qualifica?

- Due build Kirkwood con 50 moduli concordi. uImage da 1.670.116 B, 4.912 B in più della 96 e 164.892 B disponibili. Impronta residente di 5.374.608 B, incremento di 16.416 B. RootFS1 conserva 3.487.078 B liberi. B ha confrontato 137 voci CPIO e i 62 blocchi modificati della p1, compresi inode e superblocco. CRC, DTB, cataloghi e controllo ext4 in sola lettura superati.
- Fixture del driver su host e ARM926 emulato con 14.740 eventi sintetici, 10.752 slot, 649 map e altrettanti unmap nella prova di recupero. Sei riarmi su dieci richieste con negazioni simulate. Verifiche di calcolo MD, profondità e stati EDMA negli estratti. Nessuna osservazione dei controller reali.
- Quindici tracce principali e una aggiuntiva, 17.765 record senza perdite. Il test writev ha osservato 70 teste da 768 B e quattro coppie di ammissione e svuotamento al limite di sedici. Due FIN senza dati. Nessuna deduzione di causa TCP sul ferro.
- Check RAID1 sintetico metadata 1.0, 128.896 settori, limite 8.192 KiB/s. Nelle finestre da circa 5 s i 343 calcoli con S5 e S7 e i 345 con S5 sola coincidono col ricalcolo. In entrambe dieci superamenti e nove attese complete per limite, una troncata. Con S7 le nove durano fra 501,527 e 510,016 ms. Separare causa 1 per limite da causa 3 per checkpoint, soprattutto quando 1/16 del volume è vicino alla dose di un secondo. Il riduttore isola il primo risveglio osservabile. Un'attesa può contenerne più di uno. La periodicità delle pause SMB resta oggetto di SIM-08.
- Dodici configurazioni storage a sonde spente con p1 diagnostica in snapshot, moduli guest separati, 63 controlli di contenuto e 11 check MD. I recuperi della fixture riguardano esclusivamente dischi sintetici. Nessuna manutenzione fisica.
- Apertura concorrente, input invalido, isolamento per porta, saturazione, scadenza e morte del processo verificati. Dopo il recupero differito della memoria il descrittore ancora aperto restituisce ENODATA e conserva l'esclusiva fino alla chiusura. Il primo test aggiuntivo ha superato il limite della shell ed è escluso. Due comandi distinti hanno poi verificato abbandono e S5.
- Il test generico di soccorso cercava /state. Conservato il fallimento e riusato l'adattatore per /var/lib/revival-state. Writer ARM926 con chiavi effimere, p1 reali in file ordinari, andata e ritorno, p2 sintetica e GPT invariate, preparazione SWUpdate e formati Samba verificati.

## Cosa serve prima di un turno fisico?

Seguire la scheda kernel/phy01/HANDOFF-B.md e la ricetta kernel/phy01/README.md nel commit f313f74. Verificare in laboratorio l'esecutore completo e i suoi guasti, poi costruire e verificare le firme effettive per entrambi i versi. Solo B può operare sul banco dopo autorizzazione. L'abbinamento è NOR e2868ea4 con p1 9e3f6bfd e ritorno ec53dde3 con b4a5403a. Cambiare solo la NOR lascerebbe i moduli operativi ordinari dopo switch_root. Senza MODVERSIONS né scaricamento dei moduli, uname da solo è insufficiente.

Avvio della CPIO diagnostica sul Kirkwood, moduli effettivamente caricati, costo fisico e compatibilità sotto traffico restano aperti. Il controllo su ARM926 emulato copre il software comune e il writer USB, con un kernel VersatilePB distinto. Per RAID attendere le conclusioni di C. Nessuna variante del regolatore è inclusa. A conserva il trasferimento della sintesi al [registro di main](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/laboratorio.md) fino a integrazione autorizzata.
