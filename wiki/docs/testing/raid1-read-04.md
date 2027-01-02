# RAID1-READ-04 · Quando serve il secondo disco?

**2 gennaio 2027 · esperimento offline su TS-419P+, H3 6.12.119.** Conservare GROW512 e la scelta nativa di MD. [PIPELINE-01](pipeline-01.md) conserva separatamente il costo del primo accesso e la continuità restante senza compensazioni per il disco. Il solo posizionamento di rd1 ha un margine trascurabile nel caso contiguo con una richiesta indivisibile per finestra. Per aumentare la banda servono due letture utili indipendenti. La [ripartizione per completamenti](#serve-conoscere-la-velocita-dei-dischi) aiuta con dischi diversi, ma può aumentare le pause. [La revisione 04B](#04b-conviene-modificare-md) conferma la scelta del nativo e aggiunge le prove di errore ARM926.

La base fisica è [READ-03, diagnostico 03B-C](https://github.com/LoreXaI/Revival-OS/blob/57ddd1e936bdc7f8054deec28b848eaaf5d40a73/wiki/docs/testing/raid1-read-03.md), p1 RC2 `67d1d758`. La [versione ordinaria esaminata](https://github.com/LoreXaI/Revival-OS/blob/96f90f578ba6656a7325d6fca952c9f0d5a06242/kernel/grow512-191/grow512.patch) conserva il passo di crescita, con stato per apertura e ammissione autonoma. Nessuna nuova misura sul NAS, modifica di firmware o richiesta di intervento. Restano distinti [03](raid1-read-03.md), [03B](raid1-read-03b.md) e [gli esperimenti sul selettore](diag-v3-storage.md).

Le estensioni su [geometria RPC](#perche-n256-consegna-due-taglie-diverse) e [rivalutazione nativa](#si-puo-riusare-il-selettore-di-linux) separano la dimensione delle richieste del client dal lavoro svolto per ciascuna lettura.

## Dove si perdono circa 400 ms?

Quattro confronti a parità di lettore REF, 264 MiB dall'offset 1 GiB di un file di 5 GiB, chiamate da 128 KiB. Scarti iniziale meno finale in ms. [Dosi, preparazione e contatori](evidence/raid1-read-04/v1/first.json).

| Lotto | Primo MiB iniziale / finale | Δ primo | Δ successivi 263 | Δ totale | Δ tempo I/O rd0 |
|---|---:|---:|---:|---:|---:|
| MD512 prima | 418,92 / 25,60 | 393,32 | 12,09 | 405,41 | 390 |
| GROW poi COMPACT | 438,97 / 26,17 | 412,80 | −3,26 | 409,54 | 410 |
| COMPACT poi GROW | 424,77 / 28,66 | 396,11 | 5,76 | 401,87 | 360 |
| MD512 dopo | 428,14 / 40,22 | 387,92 | −9,95 | 377,97 | 390 |

**La mediana dello scarto sul primo MiB è 394,71 ms.** Recuperarne il 75% varrebbe circa 296 ms. La CPU del lettore varia fra −5,93 e +26,04 ms, iowait fra +310 e +410 ms. Il tempo I/O di rd0 è un contatore sull'intera dose a granularità di tick. Gli intervalli si sovrappongono, perciò non si sommano. Le 2.113 letture, i settori e gli IRQ restano invariati. L'evidenza punta a un'attesa con I/O pendente. Non permette di isolare dispositivo, coda e consegna del completamento.

Il primo passo e il totale condividono l'origine monotona dopo apertura, preparazione della memoria, posizionamento e controllo della cache. Preflight e acquisizione della custodia avvengono una volta per lotto. Ogni dose ripete apertura, espulsione e verifica di zero pagine residenti. Il controllo non svuota cache del disco, inode o metadati ext4. Fra dosi dello stesso lotto passano circa 6–7 s senza ulteriori settori e il primo MiB resta sotto 47 ms. Prima dei tre lotti successivi l'ultimo I/O host ricostruibile dista circa 53, 64 e 120 s. Il primo intervallo include una lettura termica da 4 KiB. I bordi energetici antecedenti indicano rotazione. Parcheggio delle testine e attività interna rimangono ipotesi.

Nei 16 controlli storici DIAG v2 compare anche una pausa di 440,22 ms al **14° MiB della seconda dose** breve, con circa 400 ms in più di tempo I/O. La prima posizione non è indispensabile a una pausa di quell'ordine. Non è provata la stessa causa. Nessun preriscaldamento né cambio alla politica di standby.

| Letture fisiche recenti | n | Intero MiB/s | MiB/s dopo il primo | p99 dopo il primo, ms | Massimo dopo il primo, ms |
|---|---:|---:|---:|---:|---:|
| REF iniziale | 4 | 84,88–86,58 | 97,72–100,34 | 12,75–21,64 | 17,85–26,38 |
| REF finale | 4 | 97,60–98,90 | 98,16–99,96 | 12,83–15,65 | 15,58–23,41 |
| MD512 | 2 | 98,23–98,58 | 99,47–99,95 | 12,38–12,87 | 18,22–20,96 |
| GROW512 | 2 | 96,60–98,28 | 97,81–99,49 | 12,74–17,00 | 14,12–22,32 |
| COMPACT | 2 | 98,08–98,78 | 99,29–99,32 | 12,94–14,48 | 14,14–16,45 |

Sono intervalli fra dosi omogenee. Tutti i primi profili erano REF. Conservare il tempo integrale per l'utente. Il merito già riconosciuto a GROW512 è l'efficienza. Nel sottoinsieme comparativo storico la CPU del lettore passa da 5,042 a 4,080 ms/MiB e quella globale fra frame da 11,487 a 10,947. La seconda misura include lavoro esterno all'intervallo interno del lettore.

## Le due testine possono lavorare insieme?

[Percorso, tracce ARM e controlli degli errori](evidence/raid1-read-04/v1/path.json). Nelle due dosi GROW512 si osservano 496 concessioni, 627 richieste su rd0, quattro fusioni, 541.440 settori, 627 IRQ SATA 7042 e zero letture su rd1. È compatibile con 131 richieste da 128 KiB e 496 da 512. La mappa dei sei extent e la cronologia delle due code fisiche mancano.

Il primo marcatore a 16,25 MiB autorizza l'intervallo da 16,375 a 16,875 MiB. Il lettore deve superare 384 KiB di quel lotto per incontrare il marcatore successivo. Se ext4 produce una sola BIO da 512 KiB, ne attende il completamento. La divisione concatenata di MD a 64 MiB conserva questa dipendenza. Con fase allineata quattro tagli e successive fusioni spiegherebbero i contatori. Altre geometrie possono produrre gli stessi aggregati. Con BIO indipendenti da 128 KiB a monte possono restare in volo 128 KiB, circa 1,25 ms ideali a 100 MiB/s. La barriera dipende dal prefisso, senza obbligo di drenaggio generale del controller.

Nelle 11 letture storiche ARM926 ricostruite, GROW1024 mostra zero incroci fra 45 coppie di concessioni successive. I dati del guest ordinario GROW512 indicano 389+241 richieste locali e 1.512+120 NFS loopback, senza cronologia. Il [controllo interlacciato con plug](diag-v3-storage.md#qual-e-il-contributo-del-plug) alza la sovrapposizione SCSI a circa 6,6–6,7%, ma conserva 64 comandi contro 17 nel lineare e peggiora il p99. La sovrapposizione di richieste pendenti non prova trasferimenti simultanei.

### Comandi e sistemi analoghi

- [Linux 6.12.119, libata](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/libata-scsi.c#L4726-L4752) completa SEEK con successo senza inoltrarlo. Lo descrive anche [T10 §3.15](https://www.t10.org/ftp/t10/document.04/04-136r0.pdf#page=35). PRE-FETCH SCSI riguarda la cache e manca la traduzione su questa via.
- [READ VERIFY EXT, ACS-3 §7.33](https://people.freebsd.org/~imp/asiabsdcon2015/works/d2161r5-ATAATAPI_Command_Set_-_3.pdf#page=217) legge il supporto senza trasferire dati al computer. Non garantisce una posizione futura. [sata_mv](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1387-L1440) può dover attendere la porta per un comando esterno a NCQ. Evitare accessi diretti al membro, risvegli e verifiche ridondanti.
- [FreeBSD GEOM MIRROR](https://github.com/freebsd/freebsd-src/blob/releng/14.3/sys/geom/mirror/g_mirror.c#L1494-L1618) può dividere una lettura grande. [OpenZFS](https://github.com/openzfs/zfs/blob/zfs-2.4.0/module/zfs/vdev_mirror.c#L169-L225) pesa coda e distanza logica. [OpenMediaVault](https://github.com/openmediavault/openmediavault-docs/blob/master/plugins/available/md.rst) gestisce MD, [TrueNAS](https://www.truenas.com/docs/references/zfs-primer/) usa vdev ZFS. Non emerge un comando di posizionamento dedicato adottabile qui. Il [confronto Linux su due Toshiba](https://lists.openwall.net/linux-kernel/2026/08/18/450) con blocchi da 1 MiB e profondità 16 dispone di una domanda nominale 32 volte il passo GROW512.

## Quanto margine rimane?

[Risultati del modello](evidence/raid1-read-04/v1/front.json). I 36 confronti di controllo riproducono l'archivio a barriera stretta. Con due HDD da 80 MiB/s e salti da 10 ms il caso storico da 512 KiB costa 3.848,875 ms anziché 3.405,6. La soglia di 256 KiB richiede 1.054 salti. A 8 MiB si arriva a 2.022,8 ms e con rd1 da 40 MiB/s a 3.672,8. La fase storica del primo lotto largo a 16.640 KiB è distinta dai 16.768 KiB ricostruiti a offset 1 GiB.

Nella nuova simulazione la prima fase rimane su rd0. Caso contiguo, due HDD già attivi da 100 MiB/s, 10 ms per accesso iniziale e salto, 50 µs per comando, regioni da 4 MiB. Stessi byte utili, ordine di consegna e credito fra uno e due membri per ciascun confronto. Le durate sono ipotetiche.

| Politica | Totale ms | Trasferimento utile simultaneo ms | p99 residuo ms | Coda inutilizzata KiB |
|---|---:|---:|---:|---:|
| Nativa | 2.685,1 | 0 | 10,4 | 384 |
| Rivalutazione HDD | 3.303,8 | 0 | 20,1 | 384 |
| RR per regioni | 3.295,1 | 0 | 20,1 | 384 |
| RR e posizionamento ideale | 2.685,1 | 0 | 10,4 | 384 |
| Divisione 256+256 | 6.403,8 | 1.235 | 25,1 | 384 |
| RR con 1 MiB in più | 2.679,0 | 3 | 10,4 | 1.408 |
| RR con 2 MiB in più | 2.062,9 | 606,95 | 10,4 | 2.432 |
| RR con 4 MiB in più | 1.762,9 | 908,5 | 10,4 | 4.480 |

Il singolo con anticipo scorrevole maggiorato rimane a 2.685,1 ms. Il posizionamento ideale nasconde circa 607 ms di movimenti senza anticipare dati. Il limite di un selettore perfetto a domanda invariata è la catena seriale delle BIO larghe sul disco più veloce, salvo al più una coda iniziale da 128 KiB. Dividere cambia la domanda e conviene qui solo con salti molto economici, ad esempio 2 ms. A 5 ms costa già più del nativo.

### Misure incorporate e controesempi

Le [14 sequenze del lettore](evidence/raid1-read-04/v1/traces.json) conservano 3.696 passi da 1 MiB con i contatori originali. Alle 60 frontiere logiche da 24 a 260 MiB dei due GROW, 1 MiB di preavviso copre 10 ms in 41 e 47 casi. Con 2 MiB le due durate minime sono 18,42 e 17,77 ms. Il modello usa anche i tempi osservati come inviluppo di servizio sul primo membro. Il totale del singolo è riprodotto per costruzione. L'interpolazione entro il MiB modifica i quantili. Con rd1 ipotetico a 100 MiB/s e credito aggiuntivo di 2 MiB si passa da 2.686/2.733 a 2.068/2.084 ms. Nessuna velocità del secondo disco è ricavabile da queste misure.

**Il risultato favorevole non giustifica una modifica generale.** Con 2 MiB ulteriori la coda logica massima passa da 640 a 2.688 KiB. Alla fine di 264 MiB lo spreco aumenta di 2 MiB. Alla prima interruzione a 16 MiB + 320 KiB resta 576 KiB in entrambi i casi grazie alla salita graduale. Con rd1 a 40 MiB/s il totale sale a 3.622,9 ms. Il massimo di un altro utente sintetico sale da 11,3 a 35,8 ms. A 20 ms per salto restano solo 18,95 ms di trasferimento simultaneo. Limitare l'extra ai soli confini preserva il beneficio ideale su due membri ma fa saltare avanti e indietro il singolo, fino a 7.030 ms. Mantenere anche il controllo lineare.

Nel modello di consumo sincrono a 90 MiB/s il singolo con uguale anticipo pareggia i due membri. A 110 e 220 MiB/s rimane margine ipotetico. I tre limiti illustrano un consumatore più lento e le diverse capacità aggregate. Mancano RPC N256, costi del single core, contesa fra porte e misure dei servizi reali. Con pressione a 96 MiB la simulazione ritira il supplemento senza revocare comandi già inviati. Costo reale di reclaim, CPU e IRQ delle varianti rimangono ignoti.

### Integrità e criterio di arresto

MD rimane unico arbitro delle copie. Visitare il secondo membro può cambiare R1BIO_FailFast anche scegliendo ancora rd0. Contano anche FailFast del membro, retry, BBL parziale, WriteMostly, degrado, sostituzione, recupero e manutenzione. Sei prove virtio-scsi storiche comprendono scelte RR attestate su entrambi i membri ed errori effettivi. Resta riprodotto anche il caso [UU] con BBL persistente. Nessuna di queste prove qualifica un selettore diverso. LDMIA-U resta intatto. Con idoneità incerta, standby o altra manutenzione conservare il percorso nativo. Nessuna attivazione speculativa.

### Scheda unica per una futura osservazione autorizzata

Incrociare REF e GROW come primo profilo in due ordini sullo stesso avvio. Includere due REF interni con intervalli di circa 6–7 e 60–65 s, invertiti al ritorno, a custodia invariata e con tempo sufficiente per completare e rientrare. Conservare entrambi i tempi integrali. Tenere fissi file, offset, cache fredda verificata e servizi. Niente richieste di preriscaldamento. Rilevare ultimo I/O già disponibile, prima read, primo invio e completamento su entrambe le code, primo MiB, intervalli dei BIO e dei marcatori a regime sullo stesso clock, ove disponibili. Un ritardo dopo la lunga inattività interna smentirebbe la necessità del cambio lotto. Un primo invio tardivo con servizio breve sposterebbe l'indagine a monte del dispositivo. Richieste larghe indipendenti simultaneamente pronte oltre il bordo iniziale smentirebbero la barriera stretta. L'assenza di un indicatore lascia aperta solo la relativa attribuzione. Nessuna prova richiesta ora.

## Serve conoscere la velocità dei dischi?

**Per migliorare sul 50/50 basta talvolta osservare i completamenti. Per proteggere il lettore più lento manca ancora una garanzia.** Nel [confronto offline v2](evidence/raid1-read-04/v2/share.json) ogni gruppo di 4 MiB parte sul membro libero se l'altro ha lavoro pendente. In caso di parità si prosegue sul precedente. La scelta richiede i due stati correnti e un bit di memoria per flusso. Il credito limita la distanza dal consumatore. Le code del modello sono ideali, il conteggio dei pendenti di MD richiederebbe una verifica separata.

Una lettura da 264 MiB, primo tratto su rd0, anticipo aggiuntivo di 4 MiB, salti di 10 ms, consumo senza limite. Banda integrale in MiB/s. La ripartizione informata arrotonda le velocità a sedicesimi su gruppi contigui da 512 KiB. La fase inizia al primo comando largo. Il p99 misura gli intervalli fra MiB dopo il primo.

| HDD in MiB/s | Solo rd0 | Metà ciascuno | Proporzionale | Membro libero | Quota effettiva rd1 dopo crescita | p99 libero / solo rd0 in ms |
|---|---:|---:|---:|---:|---:|---:|
| 100/100 | 98,32 | 149,75 | 149,75 | 149,02 | 50,79% | 10,4 / 10,4 |
| 100/75 | 98,32 | 121,31 | 133,80 | 134,45 | 44,44% | 23,03 / 10,4 |
| 100/50 | 98,32 | 87,92 | 118,80 | 108,22 | 41,27% | 29,7 / 10,4 |
| 100/40 | 98,32 | 72,87 | 107,06 | 104,03 | 34,92% | 25,1 / 10,4 |

Le quote includono la coda emessa. La variante che corregge la quota di un comando per ciclo usando il tempo di consumo dei due tratti si avvicina al 29% sul 100/40. Ottiene 100,70 MiB/s. Sul 100/100 scende a 141,26 con p99 di 20,1 ms. Il tempo del lettore risente anche dei dati che trova già pronti. Accantonare questo stato aggiuntivo.

**Il rapporto dipende dall'anticipo e dal consumo.** Sul 100/40 il miglior valore di banda fra 17 quote fisse passa da 3/16 con +2 MiB a 4/16 con +4 MiB. Quest'ultimo dà 110,99 MiB/s con p99 di 19,8 ms. A +2 MiB la regola del membro libero dà 97,51 MiB/s. A +4 MiB con consumo di 153 MiB/s la stessa regola dà 85,14 contro 98,16 del singolo. Ridurre a 3/16 in quest'ultimo caso pare risolutivo a fase zero, 104,36 e 10,4 ms. Ruotando le assegnazioni di 512 KiB alla volta, soltanto 6 fasi su 16 conservano insieme banda e p99 del singolo. A 15 ms di salto nessuna. Questa verifica è successiva alla ricerca del massimo.

Con sette richieste concorrenti sul secondo disco il massimo del concorrente passa da 11,30 a 36,45 ms sul 100/100. Ritirare la cooperazione al primo arrivo osservato lascia invariata la prima attesa sulle richieste già assegnate. Sul 100/40 si passa da 13,18 a 112,98 ms. Il limite di distanza in byte da solo non protegge la latenza.

### Si possono anticipare meno dati?

Spostando soltanto i primi tre comandi della regione seguente, distanza aggiuntiva 4 MiB, il picco logico scende da 4.736 a 2.176 KiB. Nei 128 arresti a passi di 64 KiB si sprecano da 1.664 a 2.112 KiB. Sul 100/100 senza limite di consumo si raggiungono 149,92 MiB/s. Impostando 153 MiB/s si scende a 84,46. Una finestra scorrevole ulteriore da 512 KiB recupera fino a 114,11. Il vantaggio senza limite dipende dall'avanzamento immediato attraverso i dati pronti. Conservare il controllo negativo a consumo finito.

### Quanto possono ricevere due porte?

La [prova TCP in RAM di ETH-06](eth06.md) usa un flusso per porta e 256 MiB per flusso, H3 P4, senza I/O MD. Il [record originale](evidence/eth06/turn84-v1/plateau-84a.json) dà 152,898 MiB/s fino all'ultimo completamento e 151,915468 fino al drenaggio. Il costo dei due processi trasmittenti è 3,782 ms/MiB. I contatori CPU globali si sovrappongono. A 153 MiB/s il core dispone di 6,54 ms/MiB complessivi. I due lettori locali GROW512 di READ-03 hanno richiesto 4,05 e 4,10 ms/MiB ciascuno nelle rispettive prove. Un percorso che pagasse per intero entrambi i costi supererebbe già il budget. Copie condivise, protocollo, softirq, filesystem e contesa del bus restano da determinare sul medesimo carico.

| Consumo simulato MiB/s | Anticipo aggiunto MiB | Singolo | Regioni alternate v1 | Membro libero |
|---|---:|---:|---:|---:|
| 90 | 2 | 89,37 | 89,37 | 89,30 |
| 110 | 2 | 98,09 | 107,97 | 107,39 |
| 153 | 2 | 98,16 | 118,09 | 118,45 |
| 153 | 4 | 98,16 | 143,22 | 142,48 |
| 220 | 2 | 98,21 | 121,66 | 121,05 |
| 220 | 4 | 98,21 | 145,15 | 144,41 |

Tutte le bande della tabella sono simulate, su un solo flusso logico e HDD uguali. Con +4 MiB rimangono 4.480 KiB inutilizzati a fine dose, contro 384 originari. Il consumo sincrono di 64 KiB ritarda l'emissione successiva. Sul primo membro, sostituendo al tempo di servizio gli inviluppi dei due lettori READ-03, il secondo disco ipotetico e la scelta del membro libero danno 149,38 e 146,81 MiB/s senza limite di consumo. Le stesse tracce alimentano il modello e il riferimento.

**Due file indipendenti** da 264 MiB ciascuno, idealmente uno per HDD, possono evitare tutti i salti fra fronti. A 76,5 MiB/s per lettore il modello dà 102,36 MiB/s complessivi col credito iniziale, 152,12 aggiungendo 512 KiB per lettore e ancora 152,12 raddoppiando il supplemento. Con dischi 100/40 si scende a 79,28 MiB/s sull'intero intervallo fino all'ultimo file completato. Questa geometria presuppone che i flussi rimangano separati e ignora la contesa del core. È il caso più economico da distinguere in futuro dal frazionamento di un unico file. Nessuna assegnazione forzata in MD.

## La pausa può presentarsi dopo l'avvio?

[Sì, nelle 12 letture NFS storiche DIAG v2](evidence/raid1-read-04/v2/startup.json). File e offset corrispondono alla geometria locale, con cache fredde lato server e client. Primo MiB in 15,29–21,28 ms. La prima pausa di almeno 350 ms dura 411–453 ms e cade al settimo MiB in nove dosi, all'ottavo in due e al decimo in una. Nessun timeout maggiore o ritrasmissione RPC READ registrata. Questo lascia aperta la dinamica TCP. In una dose concorrente due pause sommano circa 866 ms contro 440 ms di iowait globale. L'attesa aggregata non localizza il ritardo. Nei 3.696 passi locali READ-03 le quattro pause di questa classe sono tutte iniziali e il massimo successivo è 26,38 ms. Restano distinti boot e protocolli. Due acquisizioni parziali storiche servono solo per cronologia. Conservare la scheda di osservazione precedente.

## Perché N256 consegna due taglie diverse?

**Il lettore e l'anticipo del client determinano quanta domanda arriva a NFSD.** Con lo stesso server e lo stesso limite si può dimezzare il numero di READ cambiando la richiesta o il consiglio sul singolo descrittore. La serie fisica successiva conferma la geometria. Le pause possono ancora annullare il vantaggio su un trasferimento intero.

| Finestra fisica | READ completate | KiB medi | Risposta media ms | Profondità stimata | KiB pendenti stimati | MiB/s |
|---|---:|---:|---:|---:|---:|---:|
| OPT-02-PHY RAM 2 | 128 | 256 | 4,367 | 1,939 | 496 | 110,99 |
| OPT-02-PHY RAM 5 | 128 | 256 | 4,422 | 1,925 | 493 | 108,85 |
| GROW512 singolo A | 2.112 | 128 | 4,665 | 1,859 | 238 | 49,80 |
| GROW512 tandem 1 | 2.120 | 128 | 3,247 | 1,933 | 247 | 74,11 |
| GROW512 tandem 2 | 2.120 | 128 | 3,328 | 1,943 | 249 | 72,70 |
| GROW512 singolo B | 2.112 | 128 | 4,888 | 1,935 | 248 | 49,48 |
| GROW512 mista | 2.112 | 128 | 3,649 | 1,942 | 249 | 66,51 |

Gli originali [RAM v6](https://github.com/LoreXaI/Revival-OS/tree/6b9db256/wiki/docs/testing/evidence/opt-02-phy/v6) e [GROW512 services-v1](https://github.com/LoreXaI/Revival-OS/tree/6b9db256/wiki/docs/testing/evidence/grow512-191/services-v1) usano NFSv3 TCP, rsize 262.144 B. Cambiano anche p1, montaggio, carico, dose ed EOF. Il primo client privato legge con `readv` a passi di 1 MiB fino a 32 MiB. Il secondo esegue `preadv` da 128 KiB sul montaggio ordinario a partire da 1 GiB di un file di 5 GiB. Nei tandem le RPC includono il secondo lettore da 1 MiB, la banda è del principale. Esclusa la prima finestra senza verifica client. I vecchi archivi non registrano il BDI del PC.

**Contabilità.** La somma dei tempi di risposta READ divisa per il tempo utile stima le richieste in volo. Moltiplicare per i byte medi stima il volume, con incertezza ai bordi e per taglie miste. La risposta include lavoro server e ritorno. Il contatore di esecuzione include anche attese RPC. `req_u/sends` campiona tutte le RPC agli invii, circa 1,97 nei singoli. Il massimo di slot già allocati non dà la profondità di quel tratto. Nel singolo A il client registra 2.113 invii e 2.112 ricezioni, 2.113 ingressi VFS in readahead e 67.616 pagine. Il server ha letto 264 MiB più 128 KiB. Alla successiva osservazione iniziale compare una READ ulteriore da 128 KiB senza altri byte richiesti dall'applicazione. Stesso saldo fra tutte le quattro coppie di bordi. Per l'ultima dose manca il bordo client successivo. Il replay storico con drenaggio includeva la 2.113ª. Le medie fisiche non rivelano la taglia di ogni singola RPC quando questa è sotto il massimo.

### Quale meccanismo lo spiega?

Nel sorgente 6.12.119 del guest, `fs/nfs/super.c` assegna `io_pages` dalle pagine negoziate. `mm/readahead.c` con `ractl_max_pages()` permette di superare l'anticipo ordinario per una richiesta maggiore, fino al minimo fra richiesta e dimensione I/O. `mm/fadvise.c` raddoppia l'anticipo di quell'apertura con SEQUENTIAL. `fs/nfs/read.c` costruisce e chiude un descrittore di aggregazione per chiamata di readahead. Una finestra grande può generare più RPC limitate da rsize. Due finestre distinte da 128 KiB non si fondono automaticamente. Per il PC la dimostrazione è comportamentale.

**Quattro avvii ARM926, 75 dosi verificate byte per byte.** Linux 6.12.119 con p1 RC2, 256 MiB RAM, due worker NFSD, loopback, stesso MD128 e GROW512. A 32 MiB con EOF, sia su tmpfs sia su ext4 RAID1, il percorso 128 → 256 → 1.024 KiB → SEQUENTIAL da 128 → readv da 1.024 → ritorno 128 dà 256 → 128 → 128 → 128 → 128 → 256 RPC. A offset 1 GiB senza EOF l'anticipo continua oltre i byte utili. Su disco a 264 MiB si osservano 2.116 e 2.121 READ ai due controlli da 128, 1.058 a 256, 1.059 con SEQUENTIAL e 1.061 a 1.024. La verifica intermedia ogni 32 MiB interrompe il flusso. La coda e il ricambio della cache possono influire sul conteggio. Le cause delle singole differenze restano aperte.

**Profondità separata dalla taglia.** A EOF, disco, passo 256, BDI NFS 128, il primo controllo di volume stima 141 KiB in volo. Con BDI 1.024, 485 e 477 KiB nei due ordini, ancora 128 READ ma solo 33 ingressi VFS. Sul tmpfs dello stesso guest le stime corrispondenti sono 284 e 343 KiB a BDI 1.024. L'esperimento modifica solo il client isolato e ritorna a 128. Il clock di un guest che serve anche se stesso non predice la rete del Feroceon. La prova senza EOF registra fino a 1 MiB ulteriore già a BDI 1.024.

**Riscontro indipendente NFS-READ-01 di B**, client Linux 7.0.0-56, BDI invariato a 128 KiB e 264 MiB a 1 GiB. L256 e L1024 danno 1.056 READ e circa 490 e 494 KiB pendenti a 92,70 e 80,77 MiB/s. SEQUENTIAL sul descrittore da 128 KiB dà 1.057 READ nei due ordini, circa 489 e 467 KiB. Primo confronto 93,95 contro 73,73, inverso 70,70 contro 72,02. Al 3° e 5° MiB dell'inverso cadono pause di 405 e 415 ms. Dopo i primi 16 MiB restano 89,92 contro 71,33. Il taglio descrive il regime, non sostituisce il totale. I conteggi di entrambe le taglie includono una coda ancora pendente agli invii anche quando il payload completato è esatto.

### Le pause coincidono con il cambio di disco?

| Singolo | MiB rd0 / rd1 | MiB del massimo | Pausa ms | 16 MiB prima / dopo in MiB/s | Sostituendo il solo massimo con la mediana |
|---|---:|---:|---:|---:|---:|
| A | 177,0625 / 87,375 | 178 | 469,32 | 55,29 / 40,12 | 54,49 MiB/s |
| B | 94,9375 / 169,5 | 95 | 417,86 | 41,03 / 95,38 | 53,54 MiB/s |

Entrambe le coincidenze aritmetiche reggono. Ammettendo un solo cambio e attribuendo da zero a tutti i 448 KiB aggiuntivi al primo tratto, con rd0 iniziale il bordo sarebbe al MiB 177–178 oppure 95. Con rd1 iniziale sarebbe 87–88 oppure 170. Un esempio con due cambi in A produce confini a 51,25 e 138,625 MiB. Il selettore nativo su discontinuità sintetiche permette tutti e quattro gli ordini in ciascun singolo. Contatori aggregati e consegne al client non identificano la cronologia MD. Anche le pagine anticipate e le letture di metadati possono spostare i bordi.

- In A il primo MiB impiega già 424 ms. Dopo il massimo, 91 e 40 ms per i due MiB seguenti. In B seguono 10,75 e 10,15 ms. Senza primo MiB né massimo, prima e dopo si osservano 58,80 / 60,82 in A e 36,15 / 73,65 in B. La fase lenta può precedere il presunto cambio.
- rd1 non registra altre letture o scritture fra la fine di A e l'inizio di B, compresi i tandem. L'inattività del block layer non identifica lo stato meccanico. Nella serie indipendente, durante la prova inversa con due pause rd1 registra una sola lettura da 64 KiB, 396 ms. In L256 rd1 serve invece oltre 260 MiB senza una pausa da 350 ms. Il caso misto precedente perde 413 ms all'8° MiB su solo rd0 prima dell'HTTP. Manca l'ordine di emissione per attribuire una singola pausa al primo accesso a rd1 o a un risveglio.
- Nelle sei singole storiche MD128/512 la prima pausa lunga cade ai MiB 10, 8, 8, 7, 7 e 7. Nei sei tandem cade al 7°. MD1024 è disponibile solo localmente, prime consegne di 36,66 e 38,34 ms senza altri picchi da 350 ms. In GROW512 locale il primo MiB costa 426,76 e 20,50 ms, poi 98,03 e 97,98 MiB/s. Le finestre precedenti e successive a ogni picco restano nel replay.
- Nei singoli A e B i 1.452 e 1.200 ingressi MD, contro 631 per il primo locale, mostrano aggregazione variabile. Nessuno stall di allocazione o scansione diretta nei cinque intervalli. Le CPU globali di 4,02 e 4,90 s coprono finestre di 6,29 e 6,48 s, più lunghe dei trasferimenti. Nessun contatore dei marcatori. Un callback da oltre 32 pagine azzera il credito GROW512, ma la quantità residua passata da filemap al marcatore può essere minore della READ. I 634 ingressi MD nella migliore SEQUENTIAL smentiscono la necessità di una frammentazione sistematica con RPC grandi.

**Sovrapposizione.** A 100 MiB/s locali e 110,99 MiB/s su RAM, serializzare 264 MiB costerebbe 5,02 s, sovrapporre idealmente le due fasi 2,64 s. I tandem richiederebbero circa 1,46 e 1,39 s di sovrapposizione netta in quel modello. Nei singoli mancano ancora 0,28 e 0,32 s oltre la somma. Sono sensibilità a costi fissati, non tempi di sovrapposizione misurati. Con 1,94 richieste in volo, per 100 MiB/s servirebbero risposte medie entro 2,425 ms a 128 KiB oppure 4,85 ms a 256 KiB. La risposta stessa cambia al crescere della taglia. Due download lunghi restano un caso distinto.

**Decisione.** Per un client sotto controllo privilegiare il consiglio per apertura o una richiesta più grande nelle prove di lettura sequenziale. Nessuna modifica globale del BDI. Il NAS può preparare prima la cache e ridurre la latenza, ma non aumentare unilateralmente il conteggio richiesto da una READ del client. Conservare N256 e MD128. Prima di ampliare il limite GROW512 o preattivare rd1 servirebbe distinguere primo I/O per membro, marcatori e tempi RPC sullo stesso asse, con osservazione del costo sul core.

[Contatori](evidence/raid1-read-04/nfs-v1/physical.json) · [Guest](evidence/raid1-read-04/nfs-v1/guest.json) · [Serie indipendente](evidence/raid1-read-04/nfs-v1/series.json) · [Analisi](evidence/raid1-read-04/nfs-v1/analysis.json) · [Manifesto](evidence/raid1-read-04/nfs-v1/manifest.json) · [Impronte](evidence/raid1-read-04/nfs-v1/SHA256SUMS.txt).

## Si può riusare il selettore di Linux?

**Sì, per la sequenza contigua simulata.** La variante sperimentale `relative512` ottiene le stesse scelte della distribuzione per completamenti senza una nuova struttura per flusso. **Conservare il selettore originale sulla candidata.** Con l'anticipo corrente manca trasferimento utile simultaneo sui dischi uguali. Con anticipo largo si può perdere continuità o restare sul disco lento quando il credito si riduce.

### Che cosa basta riusare?

In Linux 6.12.119 `should_choose_next()` esclude gli HDD dalla rivalutazione sequenziale. La [sonda storica](https://github.com/LoreXaI/Revival-OS/blob/bc2a6497/tools/kirkwood-sim/diagv3/hdd/next/hdd-next.patch) riapre questa scelta su due membri rotazionali di md0. `choose_best_rdev()` conosce già il conteggio delle operazioni pendenti. Se il sequenziale è libero lo si può mantenere, anche quando sono entrambi liberi. Questo evita scambi superflui ma lascia la soglia attiva su tutte le BIO successive. Due invii nella stessa raffica bastano per divergere dalla politica a gruppi.

Il [prototipo a confine relativo](https://github.com/LoreXaI/Revival-OS/tree/bc2a6497/tools/kirkwood-sim/read04/mdcheck) usa la distanza da `seq_start` del membro, oltre la prima soglia. Se la BIO da 512 KiB comincia entro i primi 512 KiB di un gruppo e il settore coincide con `next_seq_sect`, il membro sequenziale occupato lascia che la scansione in corso cerchi un'alternativa libera. La maschera del gruppo è una potenza di due meno uno. Rimangono un parametro di prova disarmato, variabili locali e controlli di idoneità. Nessuna seconda scansione o stima della velocità. Il limite viene scelto all'esterno nel modello. MD non conosce il credito futuro del lettore, la provenienza di una BIO larga o lo standby. Una sequenza condivisa da più aperture, un salto di extent o lo split di una BIO può cambiare questa equivalenza.

### Quanto si guadagna a pari domanda?

Banda totale simulata in MiB/s, 264 MiB utili, salvo gli stop separati. GROW512 con supplemento indicato, 10 ms di riposizionamento. Le tre colonne centrali impiegano regioni da 4 MiB dopo lo stesso prefisso. L'ultima coppia usa gruppo pari al supplemento con minimo 512 KiB. La matrice contiene anche le soglie allineate, le rotazioni di fase e l'applicazione dall'apertura. I valori sono di servizio senza limite di consumo salvo indicazione.

| Dischi e supplemento | Linux | HDD storico | Conserva se libero | RR-LBA | Completamenti e relativa |
|---|---:|---:|---:|---:|---:|
| 100/100, zero | 98,32 | 79,91 | 98,00 | 80,12 | 98,00 |
| 100/100, 512 KiB | 98,32 | 88,12 | 88,12 | 88,38 | 67,41 |
| 100/100, 1 MiB | 98,32 | 98,22 | 98,22 | 98,54 | 98,27 |
| 100/100, 2 MiB | 98,32 | 127,44 | 127,44 | 127,97 | 127,44 |
| 100/100, 4 MiB | 98,32 | 149,02 | 149,02 | 149,75 | 149,02 |
| 100/75, 4 MiB | 98,32 | 122,52 | 127,48 | 121,31 | 134,45 |
| 100/50, 4 MiB | 98,32 | 88,55 | 92,61 | 87,92 | 108,22 |
| 100/40, 4 MiB | 98,32 | 73,31 | 76,73 | 72,87 | 104,03 |
| 100/40, 4 MiB, consumo 153 | 98,16 | 71,23 | 73,16 | 71,29 | 85,14 |

- **85 scenari.** Con `wide_open`, le 28.477 decisioni larghe passate al C estratto da Linux corrispondono una per una a Idle v2. Le 11.125 corte restano sul primo membro. Si proiettano sulla singola decisione la distanza e i bit di occupazione, senza ricostruire la concorrenza del kernel. Le 240 rotazioni separano l'ancoraggio al settore assoluto da quello relativo.
- **Tempi.** A +4 MiB su 100/100 si sovrappongono 908 ms di trasferimento utile e restano 4.480 KiB inutilizzati. Su 100/40 il p99 per MiB dopo il primo sale da 10,40 a 25,10 ms. Su dischi uguali il massimo per l'altro lettore sale da 11,30 a 36,45 ms. È un carico breve sul secondo disco, separato da MD. Con un consumatore da 90 MiB/s il nativo e la relativa raggiungono entrambi 89,37.
- **Stop.** Applicare la rivalutazione relativa anche alle BIO iniziali riduce la banda da 90,70 a 79,01 a 16 MiB con +4 MiB. A +192 KiB dal punto di arresto si passa da 90,43 a 75,71. Il vincolo di 512 KiB conserva entrambi i riferimenti. A 19 MiB rimangono già 2.944 KiB inutilizzati, con banda 86,64 contro 90,22.
- **Pressione.** Il controllo v2 fissa rd0 dopo il taglio a 96 MiB. Il nuovo replay ritira lo stesso credito lasciando che MD continui sul membro corrente. A 100/40 con +4 MiB il taglio avviene su rd1. Il totale scende da 104,03 senza taglio a 50,98 MiB/s anche disarmando la rivalutazione. Lo spegnimento restituisce la logica di Linux e conserva la storia acquisita. È una prova di ritiro della domanda, senza simulazione di reclaim.

### Le protezioni rimangono identiche?

La patch storica **non è equivalente**. Con rd0 sequenziale e FailFast, entrambi occupati, una visita in più può armare `R1BIO_FailFast` anche scegliendo ancora rd0. Nel caso `fast0-1-3-1` cambia il flag trasmesso e su errore di una lettura `REQ_RAHEAD` si passa al retry. Il controllo dei flag precede il ripiego per questo tipo di lettura. Su 2.816 stati sintetici per variante, la storica differisce 384 volte sul bit, 160 sul flag applicato e 120 sulla decisione di ritentare.

Le nuove forme conservano il bit della decisione originale a parità di stato iniziale, escludendo fra l'altro membri FailFast, retry, BBL popolata, recupero, degrado e sostituzione. Il replay include prefissi leggibili, entrambe le copie difettose, WriteMostly e ripiego nativo. Per la relativa da 512 KiB cambiano solo 16 scelte ordinarie. Nessuno scarto di lunghezza, flag o decisione su errore. Ulteriori 5.824 casi di bordo per ciascuna forma relativa. Il confronto non copre la durata degli oggetti sotto mutazione, il retry eseguito, il recupero su guasti reali o la persistenza dei blocchi difettosi. Le evidenze virtio-scsi precedenti riguardano altre varianti.

**Costo ARM.** Due compilazioni isolate di `raid1.o` riproducono il riferimento H3 e gli oggetti sperimentali. Incrementi di testo in byte secondo GNU size, più 4 B di BSS per ciascuna variante. Storica 258, conservazione protetta 458, relativa 530, relativa da 512 KiB 558, RR-LBA 664. Il risparmio rispetto a RR-LBA si riduce a 106 byte con le protezioni provate. Nessun nuovo modulo collegato o caricato. Riaprire solo con domanda larga effettiva, ritiro sostenibile e tutela del secondo utente. Nessuna modifica a LDMIA-U, al NAS, ai kit o alla candidata. Per il ritorno basta conservare i binari ordinari.

[Matrice](evidence/raid1-read-04/selector-v1/matrix.json) · [Decisioni e pressione](evidence/raid1-read-04/selector-v1/decisions.json) · [Protezioni](evidence/raid1-read-04/selector-v1/check.json) · [Oggetti ARM](evidence/raid1-read-04/selector-v1/arm.json) · [Manifesto](evidence/raid1-read-04/selector-v1/manifest.json) · [Impronte](evidence/raid1-read-04/selector-v1/SHA256SUMS.txt) · [Istruzioni per entrambe le estensioni](https://github.com/LoreXaI/Revival-OS/tree/bc2a6497/tools/kirkwood-sim/read04).

## Quanto codice si elimina?

- Nel [primo confronto](evidence/raid1-read-04/v2/cost.json) i tre file del simulatore passano da 514 a 496 righe. Con il supporto alle nuove varianti [il confronto finale](evidence/raid1-read-04/v2/cost-final.json) conta 501 righe e 116 diramazioni contro 125. Mediana su quattro passaggi per versione, da 907,73 a 690,41 ms CPU del PC, picco Python circa 1,77 MB in entrambi. Uguali i risultati v1, 8.748 scelte e 80 prove supplementari. Il codice degli strumenti e delle nuove prove si aggiunge separatamente. Nessun risparmio CPU del NAS è deducibile.
- Nel [confronto ARM](evidence/raid1-read-04/v2/arm.json) il riferimento riproduce byte per byte l'oggetto originale. La variante diretta usa il backing del superblocco dopo le esclusioni di GROW512 per file regolare ext4 su md0. In questo ramo `inode_to_bdi` restituirebbe lo stesso puntatore. Il testo di `readahead.o` passa da 3.420 a 3.416 byte e le chiamate statiche da cinque a quattro. Rinviare la ricerca in `ractl_max_pages` alle richieste oltre finestra lascia invece la dimensione invariata. Sulla funzione estratta con backing stabile, 2.117.680 confronti host coincidono e 530.448 evitano la ricerca. La distribuzione dei casi è sintetica. Nessuna prova del kernel completo o del costo sul silicio. Conservare le varianti riproducibili fuori dalla candidata. Mantenere le riletture di dimensione e i controlli contro cambiamenti concorrenti.

[Codice e replay v2](https://github.com/LoreXaI/Revival-OS/tree/c3878804ff216645a0048ab4f825959dee407704/tools/kirkwood-sim/read04) · [Manifesto v2](evidence/raid1-read-04/v2/manifest.json) · [Impronte v2](evidence/raid1-read-04/v2/SHA256SUMS.txt). La replica dei dati pubblici richiede il clone con la storia dei rami indicati. Le cronologie di preparazione complete e gli oggetti Kbuild richiedono l'archivio privato. Il ritorno consiste nell'uso del codice v1, rimasto disponibile. Nessun cambio al dispositivo.

## Riproduzione

[Codice e istruzioni](https://github.com/LoreXaI/Revival-OS/tree/27ba01dc509fcb42d31f310f5d34a8d2f78e4c88/tools/kirkwood-sim/read04) · [Dataset v1, ricevuta](evidence/raid1-read-04/v1/dataset03.json) · [Manifesto e fonti](evidence/raid1-read-04/v1/manifest.json) · [Impronte](evidence/raid1-read-04/v1/SHA256SUMS.txt).

Da `tools/kirkwood-sim`, con gli oggetti Git dei rami pertinenti per il percorso e l'importazione. Il replay numerico usa gli allegati del simulatore. Due esportazioni v1 hanno riprodotto 14 prove fisiche, 4 configurazioni e 28 finestre, stesso identificativo e digest delle tabelle. Uso diagnostico soltanto, nessun addestramento o validazione indipendente. I 16 controlli storici restano separati.

```sh
E=../../wiki/docs/testing/evidence/raid1-read-04/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B -m read04.front | cmp - "$E/front.json"
python3 -B -m read04.path "$E/path.json"
python3 -B -m read04.dataset03 "$OUT"
python3 -B -m unittest read04.test_front read04.test_first read04.test_path read04.test_dataset03
```

## 04B · Conviene modificare MD?

**No per la 1.91.** Nel simulatore un solo HDD può già alimentare un lettore vicino a 98 MiB/s se la lettura prosegue mentre il trasporto consegna i dati. Per due flussi Linux può scegliere spontaneamente copie distinte. Relative512 ha ancora un vantaggio teorico per un flusso molto veloce, ma il ritiro del credito sul disco lento può dimezzare la banda. Non proporre una nuova immagine o un turno fisico per questa variante.

Il riesame parte da `66537d67`. Restano intatti i replay precedenti. Il [confronto dei precedenti](https://github.com/LoreXaI/Revival-OS/blob/06968de63fa0d7334d99c067a80df70df58658a9/tools/kirkwood-sim/read04/REVIEW04B.md) e la [revisione sui lettori](https://github.com/LoreXaI/Revival-OS/blob/06968de63fa0d7334d99c067a80df70df58658a9/tools/kirkwood-sim/read04/STREAMS04B.md) riportano fonti, licenze, costi e limiti. MD RAID10 valuta le copie secondo il layout. OpenZFS e GEOM tengono conto del costo di perdere la continuità. L'affinità per processo di Btrfs è fragile con worker condivisi. Le politiche multipath su profondità e tempo di servizio confrontano percorsi verso un dispositivo. Il trasferimento a due testine indipendenti richiederebbe di valutare anche i salti.

### Dove si forma il divario fra 60 e 98 MiB/s?

[Replay della consegna e della meccanica](evidence/raid1-read-04/convergence-v1/cost.json). Un lettore, 264 MiB, HDD da 100 MiB/s, 50 µs per comando, consumatore a 110 MiB/s. La soglia ordinaria si incontra dopo 384 KiB della finestra da 512. Se la consegna blocca il lettore, a regime ogni mezzo MiB costa 5,05 ms di disco più 3,409 ms di trasmissione prima del marcatore successivo. Il prefisso con BIO più piccole porta il totale a 60,34 MiB/s. Il modello cambia se il produttore può affidare dati al trasporto prima della consegna finale.

| Marcatore anticipato di (KiB) | Consegna ammessa in coda (KiB) | MiB/s | p99 dopo il primo MiB (ms) | Comandi | Coda disco inutilizzata (KiB) |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 60,337 | 16,92 | 627 | 384 |
| 384 | 0 | 98,092 | 10,40 | 628 | 896 |
| 128 | 256 | 98,237 | 10,40 | 627 | 384 |
| 0 | 384 | 98,279 | 10,40 | 627 | 384 |

Il tempo include la consegna dell'ultimo byte. Il credito di trasporto è lavoro pendente, potenzialmente sulle stesse pagine della cache. Sommarlo come memoria fisica separata può contare due volte gli stessi dati. In Linux [filemap_get_pages](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2536-L2588) può incontrare un marcatore prima di attendere il completamento della pagina. Il replay non attesta il punto di avanzamento di NFSD. I dati [NFS](#perche-n256-consegna-due-taglie-diverse) restano misure distinte.

### Quando si ammortizza il secondo disco?

- Con due HDD da 100 MiB/s, consumatore senza limite e gruppi da 1, 2 o 4 MiB, il primo supplemento che migliora la banda di almeno il 5% rispetto al singolo a pari anticipo è 384, 1.408 o 2.432 KiB rispettivamente per salti da 2, 10 o 20 ms. Sono punti di una griglia a passo 128 KiB. A 10 ms con gruppo da 2 MiB e +1.408 KiB si ottengono 127,44 contro 98,32 MiB/s, 610 ms di dati simultanei e 1.920 KiB inutilizzati. Il 5% è una discriminante del modello.
- A +4 MiB con gruppo da 4 MiB si arriva a 149,02 MiB/s e 908,45 ms di dati simultanei. Con 400 ms aggiuntivi al primo uso di rd1 il primo vantaggio fra gli arresti provati si sposta da 24 a 144 MiB. Con 4 s ipotetici passa a 1.536 MiB. **A 110 MiB/s di consumo**, i tre esiti diventano 32 MiB, 512 MiB e nessun vantaggio entro 1.536 MiB. Su 264 MiB il margine di 236,38 ms diventa una perdita di 163,62 ms con 400 ms aggiunti.
- L'archivio fisico misura lo scarto iniziale soprattutto su rd0. Trasferirlo a rd1 o ripeterlo dopo inattività è una prova di sensibilità. Non identifica parcheggio o standby. Sette accessi concorrenti da 128 KiB in rotazione costano fino a 36,45 ms contro 11,30 sul disco libero. Un membro in standby o di stato ignoto resta escluso dal lavoro facoltativo.

### Si può ritirare il credito senza restare sul disco lento?

Nel caso 100/40 MiB/s con +4 MiB, senza taglio si raggiungono 104,03 MiB/s. A 96 MiB la sequenza è su rd1. La revoca immediata preserva le operazioni in corso, torna al marcatore ordinario e lascia la sequenza sul disco lento, a 50,98 MiB/s. Non occorre allocare nulla di supplementare per rinunciare al credito.

| Controprova del modello | Risultato in MiB/s | Limite |
|---|---:|---|
| Ridurre di 512 KiB per finestra e continuare la rivalutazione | 97,65 | A 99 MiB scende a 51,89 |
| Tornare a rd0 al primo punto libero per entrambi | 96,75 | Invertendo i dischi scende a 49,33 contro 91,60 proseguendo su rd1 |
| Preferire il membro con più KiB assegnati dopo il prefisso | 96,75 | A 17 MiB il solo rd1 ha ricevuto 1.536 KiB e si scende a 41,16 |
| Evitare l'ingresso, rd0 da 100, senza supplemento e senza limite di consumo | 98,32 circa | Si rinuncia al massimo teorico con due dischi uguali |

I ritorni forzati sono controlli ideali del modello. Il conteggio degli incarichi confonde assegnazione e velocità. SCHED-01 non deve imporre una destinazione o ritardare la revoca per cercare un confine migliore.

Nel [guest 03C](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/wiki/docs/testing/evidence/raid1-read-03/opportunity-v1/contrast.json) togliere solo `__GFP_DIRECT_RECLAIM` alle posizioni supplementari di COMPACT, comprese le inserzioni in cache, lascia le prime 32 pagine ordinarie. In quattro confronti il p99 scende di 133–734 µs ma aumentano le richieste storage e in un caso anche il reclaim diretto complessivo. La rinuncia è locale. In 04B la perdita sintetica del marcatore dopo 80 MiB di crescita, con prefisso ottenuto da 0 a 512 KiB e nuovo avviamento, conserva la copertura logica. Con 384 KiB pendenti al trasporto rimangono circa 98 MiB/s. Con il solo anticipo supplementare di 384 KiB si scende a circa 71. Nessuna prova VM nuova o modifica di GROW512.

### Servono due membri per due lettori?

[Replay dei flussi](evidence/raid1-read-04/convergence-v1/streams.json). Su due corsie da 76,5 MiB/s e +512 KiB per lettore il selettore nativo raggiunge 152,12 MiB/s con due file distinti, oppure con lo stesso file a distanza di 384 MiB. A posizioni coincidenti una sola copia fisica basta, con 271.232 KiB letti anziché 542.464. Senza supplemento storage, 320 KiB di consegna pendente per lettore permettono 152,50 MiB/s su file distinti. Su una porta condivisa da 110 MiB/s il supplemento da 512 KiB cambia il totale da 109,61 a 109,68.

Sfasando le aperture di 11, 12 e 13 ms si ottengono 151,64, 106,52 e 151,55 MiB/s, con 0, 135 e 0 salti. A 12 ms il primo comando è già completato ed entrambi i membri sono liberi. Il secondo lettore breve da 1 MiB richiede 54,62 o 26,15 ms iniziando a 500 o 501 ms. I risultati dipendono da tempi e riuso. I due collegamenti non raddoppiano il core. Le ipotesi su worker, frammentazione e cache non simulano gli stack NFS, Samba cifrato, HTTP e ReadyMedia.

### Quanto risparmiano le protezioni semplificate?

[Oggetti e differenziale](evidence/raid1-read-04/convergence-v1/arm.json). Small riusa il selettore senza modificare `should_choose_next`. Coincide con Relative512 su 156.672 decisioni e 5.824 bordi. Sul primo insieme cambiano 108 destinazioni rispetto al nativo e nessuna lunghezza, indicazione FailFast o decisione di retry. Se entrambe le copie risultano sequenziali, può essere scelta la seconda anche se occupata. Una BIO corta può oltrepassare il confine utile.

L'incremento GNU text scende da 558 a 526 B, la sezione eseguibile da +432 a +400 B, il saldo dei predicati da 24 a 22. I siti condizionali ARM passano da +20 a +22. BSS +4 B per entrambe. Il riuso del contatore delle copie leggibili ne altera il significato interno. Risparmio del 5,7%, nessun dimezzamento o risparmio di cicli dimostrato.

[Due boot ARM926 Virtio-SCSI](evidence/raid1-read-04/convergence-v1/guest.json) esercitano **Relative512 con sonde**, 256 MiB, p1 RC2 in sola lettura e RAID1 1.0 sintetico. Tre BIO dirette da 512 KiB provocano la rivalutazione da rd0 occupato a rd1 al settore MD 32.768. L'errore effettivo su rd1 al settore 34.816 è seguito dal retry su rd0 con dati corretti. Nel secondo boot un errore da 4 KiB è seguito da retry sullo stesso slot. Un errore di scrittura sul ricambio lascia `[UU]` con 15 intervalli difettosi. Un nuovo ricambio ripristina le due copie. Entrambi i boot terminano con dati attesi, zero mismatch, verifica ext4 e riassemblaggio. Dodici omissioni controllate sono respinte. Il bit R1BIO_FailFast osservato nel guest va distinto dal flag FailFast dei membri. Il guest non esercita Small, né tutti i casi buffered o le corse durante il cambio di stato.

**Decisione per A e B.** Conservare i binari correnti. Per riaprire serve osservare una carenza di domanda simultanea dopo aver distinto attesa della pagina e consegna al trasporto, dimostrare il rientro nei due ordini dei dischi e proteggere il lettore breve. Un futuro SCHED-01 può ammettere o ritirare solo lavoro facoltativo per volume. Restano a Linux la domanda necessaria, la scelta della copia e il recupero. Nessun vantaggio di selezione trasferito a RAID0/5/6. Nessun nuovo timer, worker o stato nella candidata.

[Manifesto e replay](evidence/raid1-read-04/convergence-v1/manifest.json) · [Impronte](evidence/raid1-read-04/convergence-v1/SHA256SUMS.txt) · [Codice e ricette](https://github.com/LoreXaI/Revival-OS/tree/06968de63fa0d7334d99c067a80df70df58658a9/tools/kirkwood-sim/read04).
