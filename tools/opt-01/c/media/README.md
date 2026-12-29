# OPT-01 · Quando è utile intervenire su preload e streaming?

**1.91 a8ee03e · Metodo 1.1 · main 55dcc629.** Proporre ad A la correzione di correttezza MC-14 senza attivare il preload. Rinviare MC-13 e l'anticipo generalizzato. I dati di concorrenza provengono dal guest ARM926 MEM-04C. Le verifiche sui due componenti impiegano QEMU user ARM926 su host Linux, senza avviare servizi né contattare il NAS. Nessuna previsione di velocità del NAS.

## MC-14 · Perché il preload non attraversa tutte le pagine?

Nel ramo esplicito di libtorrent 0.13.8 il caricamento leggeva sempre la base del frammento, poi l'ultimo byte. Nel binario ARM di riferimento del censimento della 96, SHA-256 `afb9dce64a9498d8252e3f1ade02a357259ddbab014938afa7e839e48a35e082`, il salto a 0x6fae4 torna a 0x6fad8 dopo il caricamento a 0x6fad4. La libreria storica RC25 ha un altro digest. La correzione `MC14.patch` legge l'indice corrente e interrompe il ciclo prima che l'incremento oltrepassi il frammento. Il caricamento finale è conservato. L'oggetto corretto usa LDRB indicizzato nel ciclo. La prova impiega le vere classi Chunk, ChunkPart e MemoryChunk.

| Frammenti per 1 MiB | Pagine distinte REF | Con correzione | Attese |
|---|---:|---:|---:|
| Unico allineato | 2 | 256 | 256 |
| Unico disallineato di 47 byte | 2 | 257 | 257 |
| Due non allineati | 4 | 257 | 257 |

Il test rende inaccessibili le pagine anonime, intercetta il primo accesso e permette poi sola lettura. Verifica gli indici esatti e tutti i byte intatti, compresi vuoto, coda troncata, confine, sottoinsiemi e frammenti. Il primo tentativo di sonda classificava la seconda mappa usando un intervallo troppo ampio. Il controllo finale delimita ogni mappa in base alla sua lunghezza e ripete entrambe le versioni. Il ramo advice non tocca direttamente dati, senza deduzioni sull'effettiva anticipazione del kernel. Colonne di ref.txt e fix.txt in ordine caso, pagine toccate e attese.

`src/torrent/chunk_manager.cc` parte con tipo 0, minimo 256 KiB e 5 KiB/s. Nessuna attivazione nella rtorrent.rc di base. `src/protocol/peer_connection_base.cc` seleziona il consiglio per tipo 1. L'ammissione richiede anche parametri del peer, coda e storia. Nessun vantaggio atteso a impostazioni ordinarie. Il ramo corretto può generare più fault quando abilitato. Una promozione richiede applicazione alla serie libtorrent di A, verifica dell'ELF finale e regressioni applicative. La prova isolata del sorgente non attesta il binario installato sul NAS.

## DOM-01/02 · Cosa succede al secondo lettore?

Da MEM-04C, simulatore e6eb48382773b84af0e2c61d062f452ffea8f821, `wiki/docs/testing/evidence/mem04c/v1/shifted.json`, digest in dom.py. 84 finestre selezionate con letture da 128 KiB. A indica NORMAL, B SEQUENTIAL su apertura indipendente. In D e U ciascuno legge 16 MiB, concorrente ordinario, 6 coppie per caso con RAM nominale 96, 144 e 192 MiB e due ordini. La CPU include i due processi. Ogni finestra ha 16 consegne da 1 MiB e il p95 al rango superiore coincide col massimo. Il p95 aggregato su 96 consegne ha solo valore descrittivo.

| File | Banda totale | CPU/MiB | p95 appaiato lettore 2 | Peggioramenti | p95 aggregato ms | Massimo ms |
|---|---:|---:|---:|---:|---:|---:|
| Distinti D | +5,71% | −5,20% | −4,02% | 1/6 | 29,611 → 28,972 | 40,080 → 33,743 |
| Condiviso U | +4,04% | −3,94% | +2,39% | 4/6 | 28,851 → 28,670 | 35,213 → 38,435 |

Una sola scansione di 16 MiB passa da 129 a 65 operazioni mediane e da 256 a 512 settori da 512 B oltre la dose. Anche fermandosi a 1 MiB (X) la differenza mediana è +128 KiB. Le letture oltre dose potrebbero servire in seguito. Con un accesso precedente al file di 24 MiB la residenza piena in C è 6/9 per entrambe le politiche, con due accessi 9/9. La storia del riuso e il file condiviso limitano la generalizzazione. Nessun cambio del readahead globale.

## MC-13 · È possibile riconoscere la continuità in send_file?

ReadyMedia 1.3.3 con patch Revival, upnphttp.c fissato da stream.py. Il primo invio può già richiedere quasi 2 GiB. Nel test da 4 MiB è bastata una syscall. Il prototipo isolato `MC13.patch` limita il primo tratto a 1 MiB sul video GET intero da almeno 2 MiB e, prima di proseguire, richiede SEQUENTIAL una volta. Conserva Range, seek, sottotitoli e percorsi non eleggibili. HEAD resta fuori dal ciclo. La prova usa il corpo reale del ciclo con idoneità iniettata, socket locale e controllo di ogni byte, EINVAL per il ripiego e interruzione sintetica. In parallelo un processo legge e verifica un secondo file, sostituto del solo carico di scansione. Manca il vero scanner SQLite e manca la verifica dei chiamanti nel demone.

Colonne di stream.txt in ordine caso, variante (0 REF, 1 prototipo), byte, chiamate al wrapper sendfile, consigli ed offset del consiglio. Su 4 MiB si passa da 1 a 2 chiamate più il consiglio. L'interruzione dopo 4 KiB lo evita, quella a 1 MiB arriva quando il consiglio è già stato emesso. Nessuna misura del risparmio di CPU e dei settori attribuibile al vero servizio. Rinviare fino a un beneficio misurato con servizio, concorrente, cache e coda finale controllati.

## Riproduzione

Dalla directory pubblica usare `python3 -B replay.py` con Python 3.10+ per verificare estratti e calcoli senza banco. Per la ricostruzione facoltativa usare il percorso originale SHIFTED del JSON, RT sorgente preparato di libtorrent con config.h, UPNP sorgente di upnphttp.c, Q percorso qemu-arm e B prefisso assoluto della toolchain terminante in arm-linux-. Riferimenti GCC 13.3.0 e QEMU 10.2.1. Esportare le variabili e scegliere due cartelle nuove.

```sh
python3 -B dom.py "$SHIFTED" | cmp - dom.json
OUT="$SCRATCH/rt" sh run.sh
OUT="$SCRATCH/media" sh stream.sh
cmp "$SCRATCH/media/MC13.patch" MC13.patch
cmp "$SCRATCH/media/stream.txt" stream.txt
```

Conservare le due patch separate. Per il rientro basta ometterle e ripristinare il pacchetto di riferimento se venissero integrate. I controlli non cambiano la candidata, la libreria installata o i profili storici.
