# RAID1-READ-04 · Quando serve il secondo disco?

**2 gennaio 2027 · esperimento offline su TS-419P+, H3 6.12.119.** Conservare GROW512 e la scelta nativa di MD. Il ritardo della prima lettura merita una verifica separata. Il solo posizionamento di rd1 ha un margine trascurabile nel caso contiguo con una richiesta indivisibile per finestra. Per aumentare la banda servono due letture utili indipendenti. La [ripartizione per completamenti](#serve-conoscere-la-velocita-dei-dischi) aiuta con dischi diversi, ma può aumentare le pause.

La base fisica è [READ-03, diagnostico 03B-C](https://github.com/LoreXaI/Revival-OS/blob/57ddd1e936bdc7f8054deec28b848eaaf5d40a73/wiki/docs/testing/raid1-read-03.md), p1 RC2 `67d1d758`. La [versione ordinaria esaminata](https://github.com/LoreXaI/Revival-OS/blob/96f90f578ba6656a7325d6fca952c9f0d5a06242/kernel/grow512-191/grow512.patch) conserva il passo di crescita, con stato per apertura e ammissione autonoma. Nessuna nuova misura sul NAS, modifica di firmware o richiesta di intervento. Restano distinti [03](raid1-read-03.md), [03B](raid1-read-03b.md) e [gli esperimenti sul selettore](diag-v3-storage.md).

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
