# RAID1-READ-04 · Quando si perdono i 400 ms?

**Nel primo MiB di ogni lotto lungo aumenta anche il tempo con richieste pendenti su rd0.** I contatori di blocco coprono l'intera dose. Senza gli istanti del primo BIO e del completamento rimane ignota la quota dovuta al dispositivo, alla coda o al servizio del completamento. Il dato più utile per il prossimo confronto è il tempo trascorso dall'ultima lettura, tenendo distinta la posizione nel lotto.

Fonte primaria fisica 1.91 RC2 su TS-419P+, diagnostico 03B-C, p1 `67d1d758`, [local.json e manifesto](https://github.com/LoreXaI/Revival-OS/tree/57ddd1e936bdc7f8054deec28b848eaaf5d40a73/wiki/docs/testing/evidence/raid1-read-03/physical-v1). Stesso avvio e file ext4 su RAID1. Ogni dose legge 264 MiB dall'offset 1 GiB, con chiamate sincrone da 128 KiB. I dati precedenti su DIAG v2 sono [controlli storici distinti](https://github.com/LoreXaI/Revival-OS/tree/2e8c41db4bd40368562fef93c2fcc72ac8a8beeb/wiki/docs/testing/evidence/raid1-read-phy/local-v1).

## Quattro contrasti REF iniziale meno REF finale

Tutti i tempi sono in ms. Le ultime quattro colonne sono differenze di contatori riferite all'intera dose. Evitare di sommarle, gli intervalli si sovrappongono.

| Lotto | Primo MiB iniziale / finale | Δ totale | Δ primo | Δ successivi 263 | Δ CPU lettore | Δ io_ticks rd0 | Δ tempo letture rd0 | Δ iowait globale |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MD512 prima | 418,92 / 25,60 | 405,41 | 393,32 | 12,09 | 18,58 | 390 | 349 | 360 |
| GROW poi COMPACT | 438,97 / 26,17 | 409,54 | 412,80 | −3,26 | 26,04 | 410 | 358 | 310 |
| COMPACT poi GROW | 424,77 / 28,66 | 401,87 | 396,11 | 5,76 | 19,53 | 360 | 338 | 410 |
| MD512 dopo | 428,14 / 40,22 | 377,97 | 387,92 | −9,95 | −5,93 | 390 | 387 | 390 |

Ciascun REF ha 2.113 letture, 540.928 settori su rd0, nessuna lettura su rd1 e 2.113 IRQ sul 7042. Lo scarto mediano del primo MiB è 394,71 ms. L'obiettivo condizionale del 75% corrisponderebbe a recuperare circa 296 ms. Nessuna correzione ha dimostrato questo guadagno.

Linux 6.12.119 calcola i campi 4 e 10 di `stat` in ms. Il primo accumula durate delle richieste anche sovrapposte, il secondo approssima il tempo con I/O in corso alla risoluzione dei jiffies. Vedere `block/blk-mq.c` (blk_account_io_start/done), `block/blk-core.c` (update_io_ticks), `block/genhd.c` (part_stat_read_all e pubblicazione). Il confine esterno è prima–drenato. Anche iowait, a 100 tick/s, può includere altro lavoro. L'effetto osservato rende poco plausibile una spiegazione esclusivamente CPU o di lancio del processo. La correlazione non localizza una singola richiesta.

## Cronologia

- Il lotto verifica le condizioni iniziali, acquisisce la custodia, esegue preflight e takeover una volta. In tutte le verifiche iniziali md0 è clean, sync è idle, nessuna manutenzione è in attesa, nessuna sessione SMB/NFS è stabilita. Sono presenti smbd, nfsd e rTorrent. Nessuna traccia continua dei processi nel primo MiB.
- A ogni dose il custode verifica il limite, apre il file per `evict`, applica DONTNEED se necessario, riapre per `probe` e rileva zero pagine residenti. Il controllo usa mincore sul file da 5 GiB. La cache del disco, le strutture ext4, inode, dentry e il codice eseguibile restano fuori dal controllo. Nessuna sincronizzazione globale nel ciclo di lettura.
- Dopo il campione prima, ra3_begin verifica il file, acquisisce lo stato del controllore e pubblica `active` prima di READBACK. Il PC invia D. Non si sottraggono clock del PC da quelli del NAS. Sul NAS intercorrono 758–849 ms fra active e start del lettore, comprendenti anche l'attesa della richiesta e la preparazione. Il marcatore active non è l'istante di consegna di D.
- L'esecutore apre di nuovo il file, passa FD3, esegue lo stesso lettore già usato per evict e probe. Il percorso `cold` verifica identità, O_NOATIME, assenza di O_DIRECT, mincore, posizionamento e tocco preventivo dei buffer. Solo allora rileva CLOCK_MONOTONIC subito prima del ciclo read. Primo punto dopo otto letture. Su 14/14 la somma dei 264 passi è esattamente last_ns meno start_ns. Primo MiB incluso nel tempo integrale. Restano esterni altri 353–424 ms fino alla chiusura, comprendenti mincore finale e controlli. Seguono disarmo, verifica e drenaggio. Il primo grant di GROW è a 16,25 MiB, COMPACT a 16,5. La prima posizione è sempre REF.
- Riferimenti nel deposito privato, con impronte in `first.json`. Il percorso attraversa `raid1-read-03/b-phy/{binding.py,custody/local-*/{keeper.c,ra3.h}}`, il modello `raid1-read-phy/b/named-hook.sh`, `diag-v3-final/b/ra-abi/named-exec.c` e `diag-v3-final/a/reader/reader.c` righe 89–147. I lettori v1 e v2 hanno lo stesso corpo temporizzato. Il cambiamento del controllo degli argomenti abilita il taglio aggiuntivo 259 × 64 KiB.

## Inattività e controesempi

Nei 10 passaggi interni ai lotti trascorrono 6,056–6,915 s dall'ultimo MiB al successivo start. Fra frame drenato e successivo frame prima, i due dischi non incrementano i settori letti o scritti. Tutti i primi MiB di queste dosi richiedono 23,79–46,79 ms.

1. Prima di MD512 iniziale il file era già verificato al bordo uptime 455,56 s, start a 645,88 s. Non è disponibile l'ultimo I/O preciso.
2. Fra il primo e il secondo lotto passano 262,45 s. Una lettura diretta di rinnovo termico su md0 da 4 KiB è documentata circa 53 s prima della dose a 930,49 s. Lo scarto dei contatori è coerente con questa sola lettura su rd0.
3. Fra i lotti successivi passano 64,35 e 119,86 s, senza settori aggiuntivi sui due dischi fra i frame. Gli intervalli fra lettori approssimano l'assenza di domanda host. I comandi ATA esterni alle statistiche di blocco restano possibili.

I campioni energetici riportano entrambi i dischi in rotazione decine di secondi prima di ciascuna prima dose. Non attestano né lo stato istantaneo di alimentazione alla read né la posizione delle testine. Parcheggio, servizio interno del disco e ritardo di completamento restano ipotesi distinte.

In DIAG v2 i primi MiB dei lotti lunghi A/A e confronto valevano 422,90 e 417,57 ms, ma sui MiB successivi la dispersione era maggiore. Nel breve A/A i 434,05 e 37,09 ms iniziali si accompagnano a 590 e 190 ms di io_ticks. **La prima posizione da sola non basta.** Nel confronto breve 05 la prima dose MD128 inizia in 9,72 ms. La seconda MD512 inizia in 10,07 ms e impiega 440,22 ms al 14° MiB. L'altro MD512 dello stesso lotto ha massimo di 23,82 ms dopo il primo MiB. Entrambi leggono 34.688 settori con 36 richieste. io_ticks vale 530 contro 130 ms. Non si può assumere la medesima causa. Nei test sintetici spostare la stessa pausa dal primo al 14° MiB conserva il totale e cambia il p99 residuo. Mantenere invece costante la pausa e variare il tempo a richiesta pendente separa i due segnali.

## Dispersione e decisione

Minimo–massimo fra dosi omogenee. p99 e massimo misurano il passo di 1 MiB dopo il primo, per rango superiore tra 263 osservazioni.

| Profilo | n | Intero MiB/s | Residuo MiB/s | p99 ms | Massimo ms |
|---|---:|---:|---:|---:|---:|
| REF iniziale | 4 | 84,88–86,58 | 97,72–100,34 | 12,75–21,64 | 17,85–26,38 |
| REF finale | 4 | 97,60–98,90 | 98,16–99,96 | 12,83–15,65 | 15,58–23,41 |
| MD512 | 2 | 98,23–98,58 | 99,47–99,95 | 12,38–12,87 | 18,22–20,96 |
| GROW512 | 2 | 96,60–98,28 | 97,81–99,49 | 12,74–17,00 | 14,12–22,32 |
| COMPACT | 2 | 98,08–98,78 | 99,29–99,32 | 12,94–14,48 | 14,14–16,45 |

Conservare il verdetto di READ-03. Al prossimo lotto utile, se autorizzato, confrontare due ripetizioni REF interne con intervalli breve (~6–7 s) e lungo (~60–65 s), a parità di keeper, offset, cache del file e servizi. Conservare anche l'iniziale. Non superare il tempo di custodia disponibile. Sfruttare esclusivamente dischi già attivi senza richieste di preriscaldamento. Se il ritardo segue l'intervallo anche a custodia invariata, l'avvio del lotto non è necessario. Per localizzare il costo, registrare sullo stesso clock la prima read, la prima emissione e il primo completamento sul membro, se disponibili, senza cambiare il timer esistente. Resta opportuno incrociare il profilo iniziale fra lotti se si riprende la qualifica competitiva.

## Riproduzione e dataset v1

Da `tools/kirkwood-sim`, con `E` directory `wiki/docs/testing/evidence` della candidata con le due fonti storiche e 03, `L` deposito privato `out/lab-results`, `F` estratto pubblico `first.json`, `OUT` directory esterna nuova.

```sh
python3 -B -m unittest read04.test_first read04.test_dataset03
python3 -B -m read04.first "$E" --verify "$F"
python3 -B -m read04.first "$E" --lab "$L" | cmp - "$F"
python3 -B -m read04.dataset03 "$OUT"
```

La verifica pubblica confronta le 16 dosi storiche, i tempi, le letture rd0 e iowait delle 14 dosi recenti, gli scarti e la dispersione. Per riprodurre le ulteriori colonne di blocco recenti e i dati di preparazione servono i grezzi. `first.json` ha SHA-256 `1f94bb1c2d9976822bf2bb4a16481bb7f67877fe99a403b529f7ca33ce3f4203`.

Il generatore v1 usa l'oggetto Git pubblico 57ddd1e9 e verifica l'impronta di local.json. Produce un solo scenario, quattro configurazioni, 14 letture fisiche con ordine conservato e 28 finestre disgiunte. Per ciascuna lettura il totale si ottiene da useful_bytes e coverage_ns. La CPU del solo processo lettore è nell'esito globale. Nessuna ripartizione artificiale delle misure di CPU, IRQ o blocco fra le due finestre. L'integrità dei contenuti non viene ricertificata a ogni dose. Le serie temporali complete sono in `traces.json`, legate alla stessa posizione e impronta del lettore.

Lo schema v1 offre train, validation e test. Si usa train per tutto l'avvio, come per H3 RC2, con `purpose=development_diagnostic`, `fit_allowed=false` e `validation_allowed=false`. Vietato usare queste righe per fit, validazione indipendente o graduatorie automatiche. Nessuna decisione ricostruita. `validate` rilegge l'export. Confrontare `file_hashes` e `split_hash` fra revisioni, perché il dataset_id comprende anche revisione del generatore e stato del checkout.
