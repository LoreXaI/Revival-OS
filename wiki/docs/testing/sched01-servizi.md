# Chi aspetta il core e chi può sbloccarlo?

**SCHED-R1, R3 e R6 · TS-419P+, candidata 1.91 a `c2d0cab`.** Il sistema sa già rinviare lavori e ridurre la priorità CPU di un produttore isolato aumentando il nice. Manca una misura affidabile del beneficiario del lavoro condiviso. La prima verifica è distinguere il concorrente dal collaboratore.

[Quaderno SCHED-01](sched01.md) · [Registro delle fonti e degli estratti](sched01.md#prove) · [Protezione storage](sys-01-functional.md)

## Quale politica esiste già? {#contratto}

Il [piano delle priorità](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/docs/resource-priority-plan.md) classifica **operazioni**. La stessa applicazione attraversa più classi. Le sigle qui indicano responsabilità funzionali, distinte dal profilo P4 di laboratorio.

| Classe | Operazione | Confine utile per il quaderno |
|---|---|---|
| P0 | Protezione termica e hardware, allarmi e arresto sicuro | Le protezioni mantengono autorità e disponibilità del core |
| P1 | Recupero, ricostruzione e ripristino storage | Tenere fuori dal controllo del check programmato |
| P2 | SMB, NFS, SFTP, HTTPS, streaming, trasferimenti e dashboard | Misurare il servizio consegnato, inclusi kernel e CGI |
| P3 | SMART passivo, inventario, telemetria di routine | Riutilizzare campioni freschi, preservare i dati necessari a P0 |
| P4 | Check RAID e self-test SMART | Ammissione, rinvio, arretrati e copertura verificata |
| P5 | Scansioni, miniature, verifiche pesanti isolabili | Limitare solo la parte differibile |

Nel [percorso Buildroot](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/docs/contracts/workload-policy.md) i servizi ereditano normalmente le priorità. `work-exec.c` serve un comando dedicato a percorso assoluto dopo la scelta dell'identità. `ordinary` conserva il valore ereditato. `background` usa [work-class.h](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/workload/work-class.h) e tenta `max(nice,5)`. Da 0 e +3 si arriva a +5, da +10 e +19 si resta a +10 e +19. Un errore di priorità viene segnalato e l'esecuzione può proseguire. Il nice riguarda il task e la condivisione relativa di CPU. Da solo non assegna banda, tempo massimo né una classe esplicita di I/O.

### Come arriva una richiesta dal pacchetto al task?

Esempio del solo campo `work` del [manifest firmato](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/apps/README.md) per Media.

```json
{"work":{"default":"ordinary","workloads":{"scanner":"background"}}}
```

1. Il builder senza opzioni produce schema 1. Nello schema 2 `workloads` è obbligatorio, anche vuoto. Il verificatore `admit_work` ammette solo `ordinary` e `background` per i profili supportati. Solo Media accetta `scanner`. Respinge valori numerici, classi protette e promozione dello scanner sopra un servizio di fondo. La fixture offline resta allo schema 1.
2. `declared_work` in `inspect` o `materialize` documenta la richiesta. Dopo verifica di firma e albero, il gestore materializza quando necessario `.background` nel payload. Il launcher dopo la riduzione dei privilegi legge dal bind in sola lettura. [app-work.h](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/apps/app-work.h) richiede file regolare root, senza seguire link simbolici, un collegamento, modo 0444, otto byte esatti `service\n` oppure `scanner\n`. Un marcatore assente o invalido lascia la priorità ereditata. Un manifest non ammesso viene respinto prima.
3. Il launcher applica la classe di servizio o trasmette al motore il segnale di scanner. Verificare identità, istante e nice del **task effettivo** (campo 19 di `/proc/PID/task/TID/stat`, distinguere riuso del PID), stato del servizio e contenuto consegnato. La priorità I/O esplicita richiede evidenza distinta. Per il ritorno a manager precedenti serve un bundle compatibile schema 1 secondo il contratto.

| Percorso | Cosa cambia e cosa resta da dimostrare |
|---|---|
| [ReadyMedia](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/apps/media/README.md) | Con `scanner=background` e motore aggiornato, 0027 anticipa la richiesta di almeno +15 nel figlio **prima di SQLite**. Anche senza selezione lo scanner la tenta più tardi in `start_scanner()`. Un +17 ereditato resta +17. Un vecchio motore può ignorare la richiesta. Il default globale di fondo coinvolge anche HTTP. 0028 corregge il risveglio nella finestra di attesa SSDP. |
| aMule | Il launcher può declassare daemon e API gestite a livello di servizio. Il percorso BusyBox di configurazione è distinto. L'accelerazione delle foglie AICH non isola il lavoro di hash in un task dedicato. |
| rTorrent | Verifica e trasferimento condividono worker. Abbassare tutta la priorità può ritardare proprio le richieste da proteggere. |
| Samba, NFS, HTTPS | Conservare i percorsi ordinari. Separare processi, thread `nfsd`, cifratura, consegne e lavoro differito. |
| MD | L'ammissione del job e il ritmo del thread kernel hanno responsabili diversi. Il nice dello script non descrive quello di MD. |

**Sulla 96 installata rimane un dato mancante.** Il materiale consultato di deploy e PHY-01 non attesta insieme versione del bundle, dichiarazione, motore e nice al confine SQLite. Il codice del ramo include anche sviluppi successivi alla composizione. Per un aggiornamento del dossier bastano ricevute già disponibili con questi quattro elementi e priorità ereditata. Se ne manca uno indicare “ignoto”. Evitare di dedurre la classe da un solo nice +15 osservato a scansione iniziata.

## R1 · Quanto discrimina la domanda concorrente? {#domanda}

**Addendum DEP-01 e DEP-07.** [Nella fotografia della 96](sched01-dipendenze.md#mappa) il processo osservato può avere lo stesso nice di chi gli consegna lavoro. Per distinguere l’urgenza seguire la singola operazione attraverso quattro informazioni diverse.

| Domanda | Evidenza utile |
|---|---|
| Chi richiede? | Servizio, task e generazione, priorità CPU e classe I/O grezza alla nascita della richiesta |
| Chi esegue? | Task corrente quando il lavoro viene emesso, worker o contesto di interrupt, eventuale condivisione |
| Quale priorità ha l’operazione? | Valore nel BIO o nella richiesta, classe scelta dalla coda e punto oltre il quale l’ordine è già deciso |
| Chi aspetta il completamento? | Risorsa trattenuta e richieste vive che avanzerebbero al rilascio. Una cancellazione può cambiare il beneficiario |

**Controllo negativo già disponibile.** In SIM-08 v2, due avvii ARM926 con osservazione prima della cessione del core mostrano almeno un altro task pronto nel 98,4% e 98,7% dei controlli di velocità fuori GET e nel 100% durante il GET. Al tick indipendente, con MD anche addormentato, almeno due pronti compaiono nel 35,4% e 30,7% fuori contro 78,1% e 78,3% dentro. Questi rapporti misurano istanti selezionati diversamente. Nessuno quantifica da solo il tempo sottratto a Samba.

In altri due avvii la scansione ogni 61 passaggi restituisce il seguente contrasto. Campioni correlati, lettura non atomica, archivio SIM-08 v2.

| Presenza oltre al thread di check | Fuori GET | Nel GET |
|---|---:|---:|
| `md0_raid1` | 131/131 | 101/103 |
| Solo `md0_raid1` | 110/131 | 0/103 |
| `smbd` | 0/131 | 103/103 |

Sottrarre sempre un worker MD sarebbe un altro errore. [raid1d](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2675-L2740) gestisce percorsi diversi. `R1BIO_IsSync` distingue richieste di sincronizzazione, mentre [l'azione MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c) permette di distinguere `ACTION_CHECK`. Correlare array, generazione, intervallo logico, operazione e completamenti. Un worker può servire un lettore ordinario. `PF_KTHREAD` include anche servitori di richieste remote. [task_is_runnable](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/sched.h#L2166-L2169) esclude il task rimasto in coda con `sched_delayed`. [single_task_running](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L5398-L5402) osserva la numerosità locale. `need_resched` segnala la richiesta di rischedulazione. Sono tre domande diverse.

**Prova futura che cambia la decisione.** Confrontare check isolato, servizio isolato, check più SMB da RAM e check più NFS. Tenere un lettore lento come controllo di assenza di domanda pronta. Distinguere risveglio, prima esecuzione, uscita volontaria e preemption. Un wake mentre il task è ancora corrente non apre necessariamente un'attesa. Confrontare con avanzamento applicativo sullo stesso clock e contare anche la quota non attribuita di IRQ, softirq e completamenti. La presenza di lavoro pendente non ne misura la durata. Evitare doppi addebiti al task interrotto.

Una misura utile deve anticipare il ritardo su un servizio diverso da quello di taratura, superare il semplice conteggio dei pronti e costare meno del guadagno, inclusi falsi allarmi sul check isolato. Con incertezza fra clock di 65,83–69,14 ms in SIM-08 non si attribuiscono pause di 50 ms a singoli wake. Sulla 96 manca `SCHED_INFO`. Scansione dei task per richiesta, PSI obbligatorio e dipendenza da `run_delay` restano fuori dal riferimento.

**Quanto si ricostruisce con le sonde esistenti?** Nel [controllo indipendente di A](https://github.com/LoreXaI/Revival-OS/blob/c20d25e/wiki/docs/testing/phy01-diag.md) sul solo guest esteso `sched-v1`, S7 ricostruisce 246,092 ms di attesa da pronto contro 247,105 ms di `run_delay` su 175 ingressi. I 4.224,879 ms bloccati includono sospensioni deliberate. Cinque risvegli col task ancora corrente restano separati. La vicinanza misura la ricostruzione dell'attesa del thread MD, senza identificarne il concorrente.

**Attenzione al formato.** Il codice evento `5.12` del guest `sched-v1` ha significato diverso da quello di [SIM-08 v2](https://github.com/LoreXaI/Revival-OS/blob/fa55848/tools/kirkwood-sim/sim08/release/README.md), dove nel profilo carry comprende il credito. Prima di combinare serie verificare profilo, digest dell'immagine, schema e impronta della cattura. Tenere separata l'estensione da DIAG v1. In caso di discordanza escludere la decodifica.

## R3 · Quale lavoro lasciar terminare? {#dipendenze}

**Addendum DEP-04–09.** La prima scelta da verificare è evitare di ritardare il detentore che può sbloccare un servizio. Ricostruire la sequenza richiesta, ammissione, risorsa acquisita, attesa del dispositivo, esecutore pronto, rilascio e ripresa del richiedente. Per rami concorrenti contare gli intervalli sul cammino che determina la consegna, senza sommare le porzioni sovrapposte. Un dispositivo occupato e un worker pronto richiedono interventi diversi.

- [Eredità su lock e delega](sched01-propagazione.md) distinguono il proprietario di un mutex dal prossimo lavoro utile in una coda.
- [Barriera RAID1](sched01-raid.md#barriera) e [fusioni](sched01-raid.md#merge) separano attese di ammissione, dispatch e restituzione. Il vincolo di sincronizzazione sullo stesso indice interessa le scritture ordinarie. Le letture possono comunque attendere il dispositivo.
- [Journal](sched01-filesystem.md) e [acceleratori](sched01-completamenti.md) mostrano due punti nei quali più richieste possono dipendere dalla stessa operazione.

In [RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2859-L3078) la barriera è acquisita prima dell'invio ai membri. Una scrittura ordinaria può dipendere dal rilascio. Il punto candidato per modulare il check è **prima** della prossima `sync_request()`, tenendo conto dei settori già ammessi. [DRBD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/block/drbd/drbd_actlog.c#L1015) offre un precedente per far avanzare il lavoro che sblocca un altro richiedente.

| Risorsa trattenuta | Attività che può liberarla | Segnale che smentirebbe una buona politica |
|---|---|---|
| Barriera, slot di sincronizzazione | Ultimo membro, callback e rilascio | Più tempo fra acquisizione e rilascio o peggiore coda delle scritture sincronizzate |
| Descrittore, mapping DMA o buffer condiviso | Completamento, restituzione di proprietà, refill | Code ferme o memoria trattenuta dopo la fine del produttore |
| Lock di servizio o catalogo | Risveglio, commit e conclusione del figlio | HTTP in ritardo o lock più lungo dopo il declassamento |

Conservare il legame con la richiesta originaria attraverso le code di completamento. Verificare arresto, errore di un membro, annullamento, rilascio e ripresa ordinaria. Un'inversione di priorità si dimostra con una catena di dipendenza e l'attesa del beneficiario. Il solo carico elevato lascia la causa aperta.

## R6 · Quale avanzamento proteggere? {#politica}

[revival-storage-maintenance](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L497-L536) usa due secondi e una soglia CPU configurabile del 60% predefinito. In `quiet_cpu` solo idle è libero, incluso iowait fra i tempi occupati. L'osservatore separa iowait dalla CPU attiva. SMART breve e modalità `overdue` saltano il controllo CPU/rete in `quiet_load`, con i controlli storage propri del percorso. La scadenza morbida del check è sette giorni. Nessuna scadenza autorizza a ignorare un veto. Telemetria facoltativa `storage_workload`, stato scaduto o mancante e ultimo successo verificato vanno distinti.

[revival-media](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/apps/media/revival-media#L318-L357) tenta il lock della manutenzione, controlla il volume, rinvia se osserva streaming già attivo e passa il lock al sorvegliante della scansione. Lo streaming può iniziare dopo. Prima di simulare un conflitto fra P4 e P5 controllare se le due attività siano davvero ammesse insieme. Registrare anche il tempo trascorso **prima** dell'ammissione, altrimenti il rinvio indefinito sembrerebbe un guadagno.

Per le richieste ammissibili distinguere quota minima, peso del surplus e tetto come in [mClock](https://docs.ceph.com/en/reef/rados/configuration/osd-config-ref/). Conservare unità separate per CPU, memoria, I/O e byte utili. I pesi in una coda non governano il lavoro già passato al dispositivo. [EEVDF](https://docs.kernel.org/scheduler/sched-eevdf.html) fornisce un confronto per equità CPU e scadenza virtuale. Nessuna garanzia end-to-end discende dal solo peso. Se la domanda supera la capacità, riportare il debito in lavoro e l'età del più vecchio lavoro ammissibile, con causa del rinvio. Verificare avanzamento anche sotto domanda continua e rientro dopo il picco.

**Addendum DEP-10–12.** Separare l'autorità di ammettere nuovo lavoro dalla responsabilità di terminare il lavoro impegnato. Una richiesta che libera un lock per altri servizi può restare urgente anche dopo la cancellazione del primo cliente. Verificare chi resta in attesa, il rilascio della risorsa e il ripristino sul successivo riuso del worker. Un ritardo del client remoto non giustifica da solo una promozione locale. Se il beneficio scompare eliminando una copia o limitando il prossimo lotto, conservare la soluzione locale e misurare il [margine residuo del coordinamento](sched01-dipendenze.md#ipotesi).
