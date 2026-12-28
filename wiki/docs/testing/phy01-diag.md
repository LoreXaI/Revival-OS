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

## Serve una configurazione diversa per distinguere attesa e lavoro di MD?

**Per ricostruire gli intervalli bastano S5 e S7 del kit v1 con cronologia completa.** Per confrontarli con i contatori diretti `run_delay` e `pcount` è servito un guest separato. Le tre immagini QEMU sono distinte dalla build Kirkwood. Questo controllo lascia invariati il kit per B, la candidata e il regolatore.

[Contatori e tempi](evidence/phy01-diag/sched-v1/results.json) · [Manifesto e replay](evidence/phy01-diag/sched-v1/manifest.json) · [Impronte](evidence/phy01-diag/sched-v1/SHA256SUMS.txt)

### Quali dati sono disponibili in Linux 6.12.119?

| Simboli CONFIG | H3/96 e DIAG Kirkwood e6f1dd08 | SIM-08 nativo e DIAG ARM926 da0aea5b | Solo guest sched-v1 67bec6d9 |
| --- | --- | --- | --- |
| SCHED_INFO, SCHEDSTATS | n | n | y |
| TASK_DELAY_ACCT, TASKSTATS | n | n | n |
| IRQ_TIME_ACCOUNTING, VIRT_CPU_ACCOUNTING | n | n | n |
| PREEMPT, PREEMPT_VOLUNTARY | n | n | n |
| PREEMPT_NONE, TICK_CPU_ACCOUNTING, HZ_PERIODIC | y | y | y |
| HZ | 100 | 100 | 100 |
| /proc/PID/schedstat | escluso dalla build | ENOENT osservato | tre campi letti |

I simboli nascosti non selezionati valgono n. Le opzioni HAVE indicano capacità della piattaforma. Sulla 96 sono stati controllati configurazione risolta, auto.conf, autoconf.h, System.map e corrispondenza delle note del kernel con il precedente preflight PHY-01. Nessuna nuova lettura del NAS. In fs/proc/base.c sia la voce PID sia la voce del singolo thread richiedono SCHED_INFO. Il guest SIM-08 nativo è 2f02f1d6. La variante separata aafa74e1, riprodotta byte per byte, abilita SCHEDSTATS che seleziona SCHED_INFO. Con kernel.sched_schedstats ancora a zero la lettura restituisce già tempo di esecuzione, attesa in coda in ns e numero di ingressi sulla CPU. L'accounting aggiuntivo ha effetti anche con i gruppi spenti. Il costo incrementale sul Kirkwood resta da misurare.

### Cosa si ricava dai punti di controllo?

Nel guest DIAG v1 con controllo esplicito RAID1 metadata 1.0, due dischi SCSI virtuali da 64 MiB, limite 8.192 KiB/s e circa 3 s di domanda CPU, S7 ha ricostruito 226 coppie uscita e rientro. Tra il primo e l'ultimo punto S5 risultano 224,866 ms pronti in coda. La misura riguarda una parte del check. Il thread è stato poi lasciato terminare, con zero disallineamenti e array arrestato.

Nella prova distinta sched-v1, durante 4,563 s tra estremi omologhi, sono disponibili 339 calcoli di velocità, 19 ingressi e 18 uscite di attesa. In entrambe le catture nessun record perso e ultima attesa aperta al termine, esclusa dalle durate complete. I confronti seguenti usano gli stessi estremi **entro il solo avvio sched-v1**.

| Misura | Dal task MD | Ricostruzione S7 |
| --- | ---: | ---: |
| Attesa pronto in coda | run_delay +247,105 ms | 246,092 ms |
| Esecuzione | sum_exec_runtime +93,682 ms | 91,875 ms tra passaggi sul core |
| Intervalli bloccati | non deducibili da run_delay | 4.224,879 ms |
| Ingressi | pcount +175 | 175 ingressi e 175 uscite |
| Cambi di contesto | 151 volontari e 24 involontari | 151 uscite con stato 2 e 24 con stato 0 |

Il tempo bloccato include le sospensioni deliberate e altre attese. Attribuirlo interamente ai dischi falserebbe il bilancio. Cinque risvegli con il task ancora corrente restano separati. La diversa posizione dei punti di misura e l'aggiornamento a scatti di sum_exec_runtime limitano il confronto. Gli intervalli sul core possono includere interrupt. Senza SCHED_INFO, sum_exec_runtime e i due conteggi dei cambi di contesto sono comunque disponibili nel kernel. Questi ultimi sono esposti anche da `/proc/TID/status`. Usare lo stesso thread vivo agli estremi.

La sonda legge al controllo della velocità e ai bordi delle attese. Su questa CPU singola `!single_task_running()` indica altra domanda eseguibile in 360 campioni su 376. Non distingue raid1d dai servizi esterni. `need_resched()` è zero in tutti i campioni. Può cambiare prima del campione successivo e lo scheduler azzera il flag prima dell'evento di cambio. Per stabilire la frequenza delle richieste servirebbe osservarne anche l'impostazione. Nessuna soglia decisionale per SIM-08 è deducibile da questo test.

Il [controllo indipendente SIM-08 v2](https://github.com/LoreXaI/Revival-OS/blob/fa5584868267a878c435308a48194b7b20d2193d/wiki/docs/testing/sim08.md) distingue i task su altri avvii. Fuori GET, md0_raid1 era pronto in 131 campioni su 131, smbd in zero. Durante il GET erano presenti rispettivamente in 101 e 103 campioni su 103. Evitare scansioni dei task a ogni controllo del firmware. S7 può identificare chi ha eseguito lavoro incrociando i PID già noti con i cambi di contesto. L'identità completa dei task pronti in un istante resta una misura diversa. In particolare nr_running non risulta esportata ai moduli della 96.

Il record privato al profilo sched-v1 usa il numero 5.12. SIM-08 v2 gli assegna un altro significato. Vincolare schema, impronta dell'immagine e grezzi prima della decodifica. Il parser di base rifiuta l'estensione. Ricetta e test in kernel/phy01/sched al commit 14e6337.

### Quanto costa leggere i contatori IRQ?

I percorsi ordinari di kernel/irq/chip.c e kernel/softirq.c incrementano già i conteggi. Un softirq eseguito può servire più eventi. I file procfs espongono conteggi per linea o vettore e aggregati. Il tempo CPU per categoria ha granularità di tick. S7 aggiunge l'ingresso e l'uscita delle softirq e S1 copre l'IRQ Marvell sul target. Manca una cronologia generale della durata di tutte le IRQ hardware.

Nel guest SIM-08 nativo, dopo il riscaldamento, otto serie da 128 aperture, letture fino a EOF e chiusure per file, in ordine alternato e ruotato. Mediana delle medie di serie in microsecondi per operazione, a sonde spente e prima del carico.

| File | Tempo trascorso | CPU del lettore |
| --- | ---: | ---: |
| /dev/null | 93,00 | 92,68 |
| /proc/interrupts | 219,64 | 219,32 |
| /proc/softirqs | 122,90 | 122,55 |
| /proc/stat | 210,38 | 209,48 |
| /proc/self/status | 225,49 | 225,15 |

Usare letture ai bordi della finestra, riutilizzando quelle delle guardie ove disponibili. La formattazione e il costo delle chiamate sono inclusi. Nessuna sottrazione del controllo vuoto. Il costo unitario di gestione dell'interrupt e quello della lettura su silicio rimangono aperti. Le istantanee successive dei file non sono atomiche.

## Cosa serve prima di un turno fisico?

Seguire la scheda kernel/phy01/HANDOFF-B.md e la ricetta kernel/phy01/README.md nel commit f313f74. Verificare in laboratorio l'esecutore completo e i suoi guasti, poi costruire e verificare le firme effettive per entrambi i versi. Solo B può operare sul banco dopo autorizzazione. L'abbinamento è NOR e2868ea4 con p1 9e3f6bfd e ritorno ec53dde3 con b4a5403a. Cambiare solo la NOR lascerebbe i moduli operativi ordinari dopo switch_root. Senza MODVERSIONS né scaricamento dei moduli, uname da solo è insufficiente.

Avvio della CPIO diagnostica sul Kirkwood, moduli effettivamente caricati, costo fisico e compatibilità sotto traffico restano aperti. Il controllo su ARM926 emulato copre il software comune e il writer USB, con un kernel VersatilePB distinto. Per RAID attendere le conclusioni di C. Nessuna variante del regolatore è inclusa. A conserva il trasferimento della sintesi al [registro di main](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/laboratorio.md) fino a integrazione autorizzata.

## Come si distinguono le attese del regolatore a regime?

**Ripresa PHY-01, 28 dicembre 2026.** Si conserva la build v1. Le decisioni sul limite, la distribuzione dei completamenti e la ripresa del produttore dopo una sospensione si possono verificare senza ricompilare il kernel. L'identificazione esterna serve quando il check è iniziato prima della cattura. La [scheda per B](https://github.com/LoreXaI/Revival-OS/blob/experimental/phy01-diag/kernel/phy01/HANDOFF-B.md) delimita assestamento, impronte, custodia, OFF/ON/OFF e arresto.

| Domanda | Misura utilizzabile | Limite |
| --- | --- | --- |
| Si supera il tetto? | S5.6, ricalcolo ARM32 con HZ e limiti effettivi. S5.7/8 motivo 1 per la pausa nominale di 500 ms | Il motivo 3 è un checkpoint. L'attesa può essere subito soddisfatta |
| Quando riparte il lavoro? | Ritorno, prima richiesta, primo lavoro positivo e cronologia dei completamenti. SATA ed EDMA per porta e tag | Un completamento successivo può riguardare lavoro precedente |
| Chi ha il core? | S7, passaggi e risvegli del produttore, worker e smbd identificati da PID e istante d'avvio | Si ricostruiscono tratti chiusi. Gli IRQ restano nel tempo sul core. I campioni ai controlli MD dipendono dal carico |
| Quale attività svolge il worker? | Con sorgente RAM e zero attività ordinaria sul volume si restringe l'interpretazione | Mancano classe del singolo lavoro, storia delle barriere e numero esatto di task pronti a ogni controllo |

In Linux 6.12.119 `mddev->thread` e `sync_thread` portano tramite RCU a `md_thread.tsk`. Il primo serve la personalità RAID1 e il secondo produce lavoro di sincronizzazione. In `include/linux/sched.h`, `task_is_runnable()` richiede anche l'assenza di dequeue differito. In `drivers/md/raid1.c`, `R1BIO_IsSync` distingue il lavoro di sincronizzazione. Occorre anche il vincolo ad `ACTION_CHECK` per isolarne la verifica. Questi dati non si ricavano dai soli cambi di contesto. La verifica puntuale della soglia retrospettiva di tre task, della concorrenza per ruolo e delle barriere resta aperta. Evitare scansioni periodiche. La controprova SCHED_INFO resta separata.

**Controllo sul guest ARM926.** Una sola acquisizione privata, quattro viste dipendenti. Escludendo l'inizio del check e usando l'identità già nota, si ottengono le stesse 344 decisioni e lo stesso digest della riduzione completa. Nove superamenti, otto attese per limite interamente visibili e quattro nuove sospensioni per limite prima di nuovo lavoro. Dieci attese di checkpoint chiuse. Due ritagli ulteriori verificano i bordi censurati. Identità esterna provata su fixture sintetiche. Resta da attestare sul silicio.

Da `kernel/phy01`, con il deposito privato di sched-v1, eseguire le prove seguenti. Il riepilogo pubblico consente il confronto delle viste. La ricostruzione delle singole transizioni richiede il binario.

~~~sh
SCHED_RAW="$LAB/phy-01-diag-sched" python3 -B -m unittest test_reduce test_steady
python3 -B steady.py --replay "$LAB/phy-01-diag-sched/diag/check.bin" | cmp - ../../wiki/docs/testing/evidence/phy01-diag/steady-v1/steady.json
~~~

[Viste e bordi](evidence/phy01-diag/steady-v1/steady.json) · [Manifesto](evidence/phy01-diag/steady-v1/manifest.json) · [Impronte](evidence/phy01-diag/steady-v1/SHA256SUMS.txt)

## Quanto costa confrontare le pagine RAID1?

**Il check della candidata 96 e di DIAG v1 confronta un byte alla volta anche su pagine allineate.** Abbiamo verificato il codice macchina e il suo percorso su due pagine identiche. Rimane da misurare la quota di CPU sul Feroceon. S5/S7 non delimitano il ciclo. Questa verifica MEM-04C / PHY-01 lascia inalterati i due firmware.

Il [precedente del 2018](https://lkml.rescloud.iu.edu/1810.1/02253.html) riguarda 128 RAID1 sotto carico. Il passaggio da circa il 50% al 4–10% era una quota del profilo ottenuto con perf. La [richiesta di verifica dell’architettura](https://lkml.rescloud.iu.edu/1810.1/02683.html) e la [risposta su x86_64](https://lkml.rescloud.iu.edu/1810.1/02893.html) circoscrivono il risultato. L’[intervento upstream del 2021](https://github.com/torvalds/linux/commit/291d47ccad191322524d77e0769dadcc8a811630) condiziona il confronto per parole al supporto efficiente degli accessi disallineati.

### Quale percorso eseguono i due kernel?

Le due configurazioni risolte hanno SHA-256 `e6f1dd08…`. CPU_FEROCEON, CPU_32v5, pagine da 4 KiB e PREEMPT_NONE attivi, MD_RAID1 modulare, HIGHMEM e IRQ_TIME_ACCOUNTING spenti. Il simbolo nascosto HAVE_EFFICIENT_UNALIGNED_ACCESS è assente, quindi disabilitato. Il [Kconfig ARM](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/Kconfig#L104) richiede MMU e una delle CPU v6, v6K o v7 per selezionarlo. L’allineamento dei puntatori a runtime non abilita il [ramo della funzione generica](https://github.com/gregkh/linux/blob/v6.12.119/lib/string.c#L654-L687) escluso in compilazione.

| Immagine | vmlinux · SHA iniziale | p1 · SHA iniziale | memcmp | bcmp |
|---|---|---|---|---|
| 96 e p1 c2d0cab | e6413c73 | b4a5403a | c0340754 | c0340794 |
| PHY-01-DIAG v1 | 7c6da053 | 9e3f6bfd | c0343b94 | c0343bd4 |

Gli indirizzi sono quelli di collegamento. Il modulo installato `raid1.ko` è uguale nei due RootFS1 e nelle due p1, 40.124 byte, SHA iniziale `017fd7f2`. Verificare il modulo installato dopo lo strip. Nel disassemblato `process_checks` è incorporato in `raid1d`. La rilocazione `R_ARM_CALL` a `.text+0x57e8`, cioè `raid1d+0x9f8`, risolve direttamente il simbolo esportato `memcmp`. Anche `bcmp` esiste e richiama `memcmp`. Il chiamante usa r0 e r1 per gli indirizzi di pagina costruiti con shift di 12 bit e r2 per la lunghezza effettiva.

Nel check richiesto esplicitamente, il pool prepara [pagine distinte per ciascuna copia](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1-10.c#L43-L60). Dopo le letture il worker entra in `sync_request_write`. [Il ciclo di confronto](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2300-L2335) visita le pagine a ritroso fino alla prima differenza. Per due copie sane e uguali di un blocco intero di 64 KiB sono 16 chiamate da 4 KiB. Ogni pagina inizia allineata, senza garanzia di contiguità fra pagine. Restano distinti lunghezze parziali, errori e mismatch.

I 64 byte del simbolo `memcmp` coincidono, SHA iniziale `63127aed`. Due esecuzioni degli stessi byte estratti, su pagine sintetiche distinte allineate in QEMU user ARM926, restituiscono zero. Per byte uguale si osservano confronto del limite e salto, due `LDRB`, sottrazione con flag, ritorno condizionale `LDMNE` non preso, incremento e salto al controllo. Una chiamata attraversa **32.778 posizioni di istruzione**, incluse le 4.096 posizioni del ritorno condizionale che non ripristina i registri. Le letture di byte sono 8.192. Il tempo del tracciamento non entra nella stima.

### Che cosa rimane indistinguibile?

S5.2 e S5.3 racchiudono la richiesta del produttore MD. S5.4 arriva al completamento logico, dopo il lavoro del worker nel caso sano. Le risposte EDMA S5.21–23 delimitano altre operazioni. Nessun identificativo collega univocamente confronto, allocazioni, singoli BIO, tag e richieste fuse. S7 registra risvegli e periodi sul core, comprese possibili interruzioni. La sottrazione dei tempi di attesa non isola `memcmp`.

Rilettura del **guest** DIAG v1 già acquisito a 8 MiB/s, 5.161 record integri, 343 decisioni verificate. Lo stesso contesto emette 668 completamenti da 128 settori in 293 intervalli completi sul core. Tredici non contengono completamenti, 251 ne contengono uno e in due casi se ne contano 31. Dei 298,528 ms lordi nel contesto, 296,796 ms cadono in intervalli con almeno un completamento. Il tempo del confronto resta sconosciuto. L’identificazione per PID vale per questa registrazione controllata. Su un altro avvio occorre attestare ruolo e identità del worker.

### Quale misura conviene fare prima?

Alla dose di [solo-03 sulla 96](https://github.com/LoreXaI/Revival-OS/blob/48a762b/wiki/docs/testing/phy01.md#quanto-avanza-la-96-senza-client), 1.763.520 KiB in 47,87 s, l’ipotesi di due membri sani con pagine intere uguali equivale a circa 9.210 coppie di pagine e 301,88 milioni di posizioni di istruzione al secondo. I byte letti dalle due sorgenti equivalgono a 71,95 MiB/s. Il traffico verso la DRAM dipende dalle cache. I 29.006 completamenti di lettura sui membri sono a una granularità diversa.

A 1,6 GHz nominali l’intero sistema dispone di 42,41 cicli per byte logico a quel ritmo. Per impegnare metà del core il confronto dovrebbe costare 21,21 cicli per byte. A 8, 12 o 16 cicli ipotetici corrisponderebbero rispettivamente 18,86%, 28,29% o 37,72%. Questi scenari non stimano i cicli reali né la capacità che una modifica restituirebbe ai servizi.

1. **Prima discriminante sul Feroceon**, da proporre a B per una finestra separata autorizzata. Eseguire in RAM il corpo binario verificato, senza privilegi e senza accessi ai dischi. Variare riuso di pagine calde, insieme rotante più grande della cache, distanze virtuali e ordine delle coppie. Confrontare a dose uguale con il costo del ciclo di chiamata, controlli con prima e ultima differenza e coda parziale. Cronometrare lotti, CPU del processo e tempo trascorso. Verificare i risultati ed evitare che il compilatore elimini il lavoro. La prova non riproduce automaticamente la mappatura fisica, la storia DMA o l’interferenza dei servizi.
2. **Per la quota nel check**, se il costo lo giustifica, due letture del clock intorno al solo ciclo sulle pagine per blocco, senza modificare la decisione. Un riepilogo di 64 B ogni 64 blocchi produrrebbe circa 576 B/s. Due eventi per pagina saturerebbero da soli i 65.535 record in 3,56 s. Un microsecondo supplementare per blocco varrebbe circa 0,058 punti di core. Misurare la perturbazione con parentesi vuota, sonde spente e OFF/ON/OFF. Restano inclusi il ciclo esterno ed eventuali IRQ. La [proposta S5](https://github.com/LoreXaI/Revival-OS/blob/cebb86ae12919b05a28ac675ae5539e7574aadec/kernel/phy01/s5.md) richiederebbe una variante separata e una nuova qualifica.

[Risultati e ipotesi](evidence/phy01-diag/raid1-v1/result.json) · [Manifesto e riproduzione](evidence/phy01-diag/raid1-v1/manifest.json) · [SHA-256](evidence/phy01-diag/raid1-v1/SHA256SUMS.txt)
