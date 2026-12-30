# READ-02 · Quale apertura può ricevere un consiglio selettivo?

**Sulla candidata 1.91 il descrittore del lettore e l'identità di un flusso non coincidono sempre.** Per prima cosa confrontare l'anticipo nativo su MD con la crescita selettiva a MD128. Conservare il limite globale basso se la nuova regola trasferisce il costo al lettore breve. Nessuna modifica applicativa proposta per l'immagine in servizio.

Fonti al riesame del 30 dicembre 2026. [Main cde24df](https://github.com/LoreXaI/Revival-OS/blob/cde24dfb2c6046bbd2210ba141eaf0aff283e4ce/wiki/docs/testing/laboratorio.md), [candidata a6c926c e verifica v7](https://github.com/LoreXaI/Revival-OS/blob/a6c926c692ec84652811d394b080033b810ccab5/wiki/docs/testing/opt-02-phy.md), [READ-01 c48b8be](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/raid1-read-01.md). Linux 6.12.119. La verifica di avvio v7 registra 128 KiB sul volume e N256. Non attesta i parametri attivi a una data successiva.

## Il limite segue il file o il client?

- Il VFS crea lo stato per apertura (`fs/open.c:981`, `mm/readahead.c:139`). Un nuovo open prende il limite dal BDI. Dup e fork possono conservare la stessa descrizione aperta. Anche aperture indipendenti trovano pagine e marcatori nello stesso mapping. Il solo prefisso residente può appartenere a un altro lettore.
- [NFSv3 TCP sulla 1.91](https://github.com/LoreXaI/Revival-OS/blob/a6c926c692ec84652811d394b080033b810ccab5/buildroot/full-system/revival-nfs-read-only#L56-L70) consente un solo IPv4 privato. All'avvio imposta 262.144 B prima dei listener, due worker, export sync con root_squash e all_squash (righe 270–291). In `fs/nfsd/auth.c:40–43` gli identificativi diventano quelli anonimi e la lista gruppi è vuota. Nessuna estensione del perimetro di accesso per le prove.
- `nfs3proc.c:232` → `vfs.c:1287–1297` → [filecache.c](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/filecache.c#L967-L991). La ricerca usa inode, spazio rete, tipo di accesso, fsuid, fsgid, gruppi e classe GC, con controllo di validità e riferimento. Manca una chiave per endpoint, connessione TCP, worker o descrittore client. Anche client diversi potrebbero condividere lo stato a parità di tali condizioni in un altro ambiente. Qui bastano due lettori dello stesso inode sull'unico peer ammesso. Restano le verifiche di accesso per la singola operazione.
- L'offset della READ è esplicito. Sia splice idoneo sia iteratore lavorano sull'apertura in cache. Il rilascio del riferimento dopo la RPC può lasciare il file riutilizzabile. Il ciclo di raccolta su LRU a 2 × HZ non impone una scadenza certa. Remount e close client non attestano una nuova apertura server. N256 è un massimo RPC. Con pipe ordinaria a 16 slot da 4 KiB, una READ intera allineata può richiedere quattro passaggi. `mm/filemap.c:2920–2980` limita la domanda allo spazio disponibile e aggiorna prev_pos. RPC, chiamate VFS, anticipi e letture ai membri rimangono misure distinte.
- Nei rinnovi attesi Linux usa il massimo fra dimensione attuale e successiva (`mm/readahead.c:634–652`). Una revoca del permesso di crescita o POSIX_FADV_NORMAL non dimostra l'immediata contrazione. Verificare anche la dimensione emessa, il successivo miss, l'anticipo ancora residente e il drenaggio.

## Dove è realisticamente controllabile il flusso?

| Servizio | Punto di decisione e controprova |
|---|---|
| Lighttpd 1.4.81 | Su statico `stat_cache.c:1390` può restituire un fd esistente. `http_chunk.c:86–110` conserva il riferimento anche per intervalli. Due risposte possono condividere f_ra. Budget 256 KiB comprensivo di header, percorso sendfile idoneo, ritorni parziali e ripieghi. Evitare consigli persistenti sul fd comune. Dashboard HTTPS separata, nessun listener aggiunto. |
| ReadyMedia 1.3.3 | In upnphttp.c SHA-256 18475d6bcd5e60193722a0751395f4d4817658e6e8a2a453c0e4d36812c6bcb7, apertura del file regolare a 1674, dopo eventuale fork. Chiusura dopo la risposta. Il metadato last_file non implica riuso del fd. È il punto applicativo più circoscritto. Ma una sendfile può accettare tutti i 264 MiB. Per osservare una soglia di 16 MiB occorre spezzare la prima richiesta e confrontare prima lo stesso taglio senza consiglio. Escludere HEAD, Range anche ignorato, seek, velocità speciale, invio corto, fallback, errore e chiusura. MC-13 resta sperimentale. |
| File Manager | `buildroot/full-system/access/file-operations.c:148–259,265–332` elenca con readdir, O_PATH e fstat. Operazioni ammesse su nomi e directory, inclusi spostamenti con renameat2. Percorso media separato in media-move.c con staging e rinomina. Usare il listing HTTPS a dose fissa per la latenza interattiva. Nessun produttore sequenziale di payload identificato qui. |
| Samba 4.22.11 | Mantenere firma, cifratura, CTR e limite 8 MiB. Il percorso cifrato esclude sendfile. AIO o lettura VFS con offset su handle, più richieste concorrenti possibili. Una domanda buffered ampia può già superare ra_pages sino a io_pages. Un target da 1 MiB non è un guadagno garantito. Controllo di non regressione su servizio ordinario. |
| rTorrent | libtorrent 0.13.8, mapping dei pezzi, riuso, upload e hash distinti. MC-14 integrata, impronta c7fb0ded in v7. Il preload opzionale è corretto, tipo iniziale zero e nessuna attivazione in rtorrent.rc. Non inferire il consumo dal solo fd o dall'ultimo offset. |
| aMule 3.2.0 | UploadDiskIOThread.cpp:536–645 può riusare l'apertura del file completo. FileArea.cpp:255–287 tenta MAP_SHARED se abilitato, altrimenti buffer e ReadAt. Mapping disattivato di default. Gestione delle parti distinta, coordinamento con hash e writeback. Non estendere l'anticipo in base alla sola dimensione del file. |

Riferimenti di laboratorio [MEM-04C](../../../../wiki/docs/testing/mem04c-servizi.md), [ETH-06 F6](../../qk01/eth06/F6-PERCORSI.md), [OPT-02-PHY](../../../../wiki/docs/testing/opt02phy.md). Percorsi ricostruiti da codice e fixture, nessuna nuova attestazione dei servizi attivi. Per ReadyMedia la prova riproduce il corpo di invio, non il demone completo. Dopo interruzione a 64 KiB si erano osservati 2.048/768 settori a MD128 e 4.864/4.864 a MD256. Il socket aveva già accettato quantità diverse, con attesa di soli 100 ms senza drenaggio provato. Non attribuire la differenza al solo readahead.

## Come ripetere?

Dalla cartella services nel clone completo con oggetti READ-01:

```sh
python3 -B service_check.py | cmp - baseline.json
python3 -B service_check.py --test
python3 -B pressure.py | cmp - pressure.json
```

[Previsioni e protocollo](protocol.md) · [PIDFD e limiti delle aperture](pidfd.md) · [Segnali e controlli negativi](pressure.md).
