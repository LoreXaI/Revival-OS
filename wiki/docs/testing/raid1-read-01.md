# RAID1-READ-01 · Quando aiuta leggere da due dischi?

**La prima prova sul 7042 è il confronto fra anticipo nativo di 128 KiB e 1 MiB su md0.** Conservare il selettore della 1.91, le impostazioni dei membri e NFSv3 TCP N256 a due worker. La prova discriminante successiva riguarda l'anticipo per file. La ripartizione forzata per regioni resta nel laboratorio. Nessuna modifica alla candidata o alla stabile.

Una lettura sul secondo disco può sovrapporsi alla prima solo se MD ha già ricevuto altre richieste. Se il file viene letto a piccole finestre, spostare la prossima richiesta sull'altro membro può aggiungere un posizionamento senza nascondere l'attesa. La crescita della finestra ha anche un costo per chi legge pochi dati o interrompe il trasferimento.

## Quali risultati si trasferiscono alla 1.91?

Base di sviluppo [a6c926c](https://github.com/LoreXaI/Revival-OS/tree/a6c926c692ec84652811d394b080033b810ccab5), Linux 6.12.119 con LDMIA-U, [N256](opt02phy.md) e anticipo 128 KiB. La prova ARM926 usa RAID1 ext4 su SCSI emulato e client nello stesso guest. Il modello meccanico ha costi espliciti ipotetici. Nessuno dei due misura il 7042, la latenza dei piatti, la CPU Feroceon o la rete Gigabit.

Il riferimento QTS conservato richiede 1 MiB su RAID1 e 4 MiB sui dischi tramite `hdparm -a 8192`. La presenza delle istruzioni nel firmware non attesta i valori in esecuzione. Il confronto separa le due leve. Il limite storico di richiesta di 512 KiB e gli otto worker NFS appartengono ad altre configurazioni. Cambiarli nello stesso turno impedirebbe l'attribuzione. Il confronto GPL TS e Linux 3.4.6 trova lo stesso corpo di `read_balance`. Nessuna inferenza sul codice di un'altra NOR.

Sul Feroceon il check LDMIA-U ha movimentato 153,08 MiB/s aggregati per confrontare due copie. Le sei letture locali RA-02 da 128 MiB hanno usato un solo membro, dimezzando le letture da 1.024 a 512 a pari settori con RA256. La dispersione della banda impedisce una promozione. Il confronto NFS-04 in RAM non determina il costo degli HDD. [Inventario e provenienza](evidence/raid1-read-01/v1/physical.json).

## Cosa dimezza il lavoro?

Sul guest VersatilePB da 256 MiB, ext4 RAID1 metadata 1.0, due dischi rotazionali dichiarati, 96 segmenti massimi contro 128 attesi sul ferro, finestra I/O di 320 pagine. Ogni avvio usa dischi sintetici. Il file lungo da 264 MiB viene letto dopo sincronizzazione e rilascio delle cache **nel solo guest**. Il profilo di andata usa il guest LDMIA-U originale. Il ritorno ha anche gli osservatori e il selettore disattivato. Gli ordini sono controlli di meccanismo e risentono della strumentazione.

| Anticipo MD / membri in KiB | Letture membri andata / ritorno | Max finestra osservata in pagine da 4 KiB | CPU guest ms/MiB andata / ritorno |
|---|---:|---:|---:|
| 128 / 128 | 2.179 / 2.189 | 32 | 25,34 / 25,57 |
| 256 / 128 | 1.123 / 1.141 | 64 | 24,66 / 25,27 |
| 512 / 128 | 609 / 643 | 128 | 24,47 / 24,09 |
| 1.024 / 128 | 339 / 385 | 256 | 23,83 / 24,17 |
| 128 / 4.096 | 2.157 / 2.196 | 32 | 25,57 / 25,42 |
| 1.024 / 4.096 | 388 / 381 | 256 | 23,86 / 23,86 |

Ogni valore di CPU somma i tick occupati del guest, client, server e verifica compresi. I tempi includono il confronto del contenuto ripetuto ogni 8 MiB. Questo pattern non distingue scambi a distanza multipla di 8 MiB. Il lettore locale verifica parole distinte per posizione, EOF e accessi disallineati. I due lettori NFS concorrenti da 8 MiB con passi di 1 MiB e 64 KiB hanno completato ogni profilo. Durata e massimo del secondo non migliorano concordemente. I loro intervalli si sovrappongono.

La finestra segue md0, senza chiamate di anticipo su dispositivi SCSI grezzi rilevate dalla sonda. Il solo aumento sui membri non dà motivo per una prova dedicata. L'apertura conta. Su richiesta locale da 64 KiB, il descrittore aperto a 128 KiB conserva 32 pagine dopo il cambio a 1 MiB. Riaperto, ne vede 256. Una singola richiesta da 1 MiB al VFS arriva già a 256 pagine con valore nominale 32. Il controllo caldo rilegge 16 MiB senza I/O sui membri.

**Il costo dell'interruzione è ripetibile nel guest.** Dopo 256 letture da 64 KiB e chiusura, nei due ordini, i settori da 512 B sono 33.026 e 33.036 a 128, 34.572 in entrambi a 512, 36.620 in entrambi a 1.024. Rispetto a 128, il volume aggiuntivo è 1.797 e 1.792 KiB con 1 MiB di anticipo. Include metadati. I casi completi locali a 128, 1.024 e 4.096 KiB leggono 540.684 settori per 540.672 utili. Il caso con arresto a 13 MiB aggiunge quattro letture sparse e cambia due fattori, perciò resta separato.

## Quando il secondo disco anticipa veramente?

[La selezione nativa](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/md/README.md) favorisce la sequenzialità degli HDD. Il controllo degli SSD con ottimo positivo e ricerca del membro inattivo non descrive questi dischi. Con NFS anche la configurazione originale distribuisce parte della dose, contrariamente a una lettura rigida della previsione iniziale e diversamente dal file locale di RA-02. A 128 KiB il membro minore serve il 15,42 e il 18,42% dei settori. La contemporaneità osservata resta appena lo 0,71% nel ritorno.

Il prototipo [RR-LBA](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/md/RR-LBA.patch) sceglie in base alla regione del primo settore, senza spezzare il BIO. Per i casi ammessi cambia solo la preferenza in raid1.c. Il parametro parte da zero. Soglie e precedenze native di protezione, retry, risincronizzazione e LDMIA-U restano attivi. Il contatore delle decisioni e la sonda delle richieste sono solo per il guest. La quota seguente è il tempo con letture pendenti su entrambi gli slot diviso per il tempo con almeno uno attivo. Include metadati e misura il tratto invio–callback. Non identifica attività simultanea delle testine.

| Anticipo su MD | Politica | Quota simultanea in due ordini | Durata NFS in secondi |
|---|---|---:|---:|
| 128 KiB | RR 4 MiB | 0,75 / 0,63% | 6,804 / 6,753 |
| 1 MiB | RR 4 MiB | 3,25 / 2,83% | 6,319 / 6,327 |
| 8 MiB | Nativa | 10,70 / 9,72% | 6,301 / 6,330 |
| 8 MiB | RR 4 MiB | 47,28 / 42,50% | 6,305 / 6,293 |

Anche nell'ultima riga la sovrapposizione vale solo 53,10 e 48,73 ms, meno dell'1% dell'intera lettura. Il vantaggio temporale cambia segno. La ripartizione ad anticipo ordinario porta il membro minore oltre il 47% con poca sovrapposizione. Il vantaggio applicativo della patch resta da dimostrare.

Sul file locale da 264 MiB a 4 MiB di anticipo, la sovrapposizione passa dal 10,38 al 51,26% con RR. I 96,43 ms comuni sono circa il 2,27% dell'intervallo tra primo invio e ultimo ritiro. Con anticipo nominale limitato al file tramite `POSIX_FADV_WILLNEED`, otto richieste da 1 MiB iniziali e reintegri da 1 o 4 MiB conservano una finestra di domanda fino a 8 MiB ma la sovrapposizione con RR rimane fra 1,11 e 1,24%. Nel controllo a gruppi di otto, sequenziale e interlacciato, l'intero intervallo è 0,88–3,16% con RR. Una promessa di anticipo non garantisce lavoro simultaneo. Lo sfalsamento per offset del file non garantisce alternanza per LBA. Nessun produttore aggiuntivo selezionato.

## Come cambia il risultato con veri costi di posizionamento?

Le seguenti sono **sensibilità simulate**. Nel [modello HDD](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/mech/README.md) con due copie da 80 MiB/s e riposizionamento da 10 ms, un solo membro a 1 MiB di orizzonte raggiunge 78,47 MiB/s. Con 8 MiB di orizzonte e regioni da 4 MiB il modello arriva a 109,28. Con regioni da 128 KiB scende a 21,58 pur tenendo impegnate entrambe le unità quasi sempre. Con dischi da 80 e 40 la ripartizione uniforme produce 72,27 e quella pesata 101,35, subordinata alla conoscenza dei due ritmi. Code, distanza, crescita adattiva e limite di domanda sono confronti distinti. [Percorso, fonti Linux, OpenZFS e Btrfs](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/PATH.md).

La sonda interattiva simulata passa da p95 di 22,71 ms con un membro e orizzonte 1 MiB a 132 ms con 8 MiB, o 70,79 ms con due membri a 8 MiB. Uno stallo porta la pausa massima a 201,16 ms. Per [SCHED-00 e il futuro SCHED-01](sched00.md) conservare come segnali domanda futura, completamenti utili, lavoro in attesa, memoria e ritardo del secondo servizio. Preferire il ritorno alla finestra ordinaria alla fine del flusso. Il modello non misura risvegli, usura o energia.

## Cosa può qualificare B?

1. [Scheda di prova e rientro](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/evidence/protocol.md) per **128 contro 1.024 KiB sul volume**, prima sullo stesso file freddo da circa 5 GB, poi con la finalista su NFS. Riaprire, invertire l'ordine, verificare contenuti fuori tempo e misurare anche chiusura a 16 MiB, drenaggio e secondo lettore. Se a pari dose non calano le richieste per MiB nei due ordini, la previsione locale è smentita. Per promuovere servono anche beneficio globale ripetibile e continuità preservata.
2. **512 KiB come intermedio** se 1 MiB costa troppo nelle interruzioni. Nel guest conserva 85,33 e 85,70% della riduzione di richieste ottenuta a 1.024. Nessuna percentuale di banda implicita. Mantenere 128 se i controlli falliscono. Rimandare variazioni di worker, scheduler e limiti dei membri.
3. **RR-LBA resta sperimentale**. H3 ricostruita con modulo U identico, RR aggiunge 1.112 byte e il solo import `param_ops_uint`. Verifiche host su 4.563 decisioni con primitive simulate e 2.359.296 casi aritmetici. In ARM926 superate le 12 configurazioni, check, repair, annullamento, ripresa, reinserimento, scrittura concorrente, riassemblaggio e verifica ext4. Sui RAID1 a tre e quattro membri il contatore resta a zero. Le altre personalità servono da controlli di compatibilità.
4. **Limite della prova di errore**. EIO nel check su ciascun membro con modulo senza sonde, recupero e nuovo check riusciti. Primo tentativo strumentato sul membro 0 scaduto dopo FAULT-BEGIN, escluso. Replica con manifesto iniziale identico riuscita. Il messaggio SCSI bad DSA e l'abort compaiono anche sul riferimento riuscito. Causa aperta. Prima di considerare un modulo fisico occorrono un beneficio rispetto alla migliore nativa e il controllo del retry di una normale lettura sotto guasto, distinto dal check. Mai sostituire il modulo di un array attivo.

## Come verificare?

[Kit ed esecuzione](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/README.md) e [previsioni congelate](https://github.com/LoreXaI/Revival-OS/blob/88ac6c93b94515082d8214d193e15dbd98edf6ff/tools/kirkwood-sim/raid1read/FORECAST.md). Gli avvii funzionali e le durate del guest non costituiscono campioni fisici indipendenti. Nessuna variante selezionata per l'installazione.

- [Estratto guest con impronte](evidence/raid1-read-01/v1/observations.json)
- [Riduzione e percentili](evidence/raid1-read-01/v1/results.json)
- [Compatibilità e guasti](evidence/raid1-read-01/v1/regression.json)
- [Finestre fisiche pregresse](evidence/raid1-read-01/v1/physical.json)
- [Simulazione e controlli](evidence/raid1-read-01/v1/mechanics.json)
- [Manifesto](evidence/raid1-read-01/v1/manifest.json)
- [Impronte SHA-256](evidence/raid1-read-01/v1/SHA256SUMS.txt)
