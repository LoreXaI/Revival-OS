# OPT-02 · NFS-01 · N256 a due worker

Esperimento per la candidata 1.91 `8c18797d74b81813ff5fdf2dbec0e931226179e3`. Cambia il massimo comune RPC di NFSD a 262.144 B prima della creazione dei listener. La scelta interessa sia READ sia WRITE e READDIR. Il confronto fisico con negoziazione libera resta necessario. Il solo abbattimento del numero di RPC non garantisce banda o CPU.

## Integrazione sperimentale di A

Applicare `patch -p1 < /percorso/N256.patch` alla base indicata in un checkout di prova. Per escludere la modifica eseguire `patch -R -p1 < /percorso/N256.patch`. Le impronte dei due script sono in [native.json](native.json). Prima del test sulla composizione verificare l'impronta di `usr/sbin/revival-nfs-read-only` nell'immagine, la destinazione del collegamento `revival-nfs-read-write` e la presenza di due worker reali. Lo script originale coincide byte per byte con quello della p1 CTR+MC14. Nella base, `buildroot/full-system/build-ext4-root.sh` installa lo script e crea il collegamento. Nessun pin letterale SHA-256 dello script originale rilevato in buildroot, tools o kernel. L'impronta della nuova immagine va ovviamente ricalcolata.

Il setter è comune a start e al ramo di recover che riavvia davvero il servizio. Sotto il lock originale, dopo i controlli di volume, ownership, export, configurazione e versione, scrive una volta e verifica la rilettura. Nessuna scrittura su status, inspect, config-active, stop o durante un trasferimento. La configurazione respinta, il file assente o una lettura discordante impediscono l'avvio prima di registrare il proprietario o creare export. Il codice di stop e le protezioni restano identici. **Se il setter ha già scritto e una fase successiva fallisce, il valore può restare impostato.** La pulizia nativa riguarda i servizi e gli export. Il limite permane anche dopo un normale arresto. Per rimuoverlo a caldo seguire il rientro seguente.

## Prova temporanea di B sulla versione originale

Da eseguire esclusivamente entro la custodia fisica coordinata da A e B. Serve una finestra di indisponibilità NFS concordata. Usare il profilo già autorizzato, senza ampliamento degli accessi. Nessun caricamento firmware. Il massimo RPC è globale al modulo. Non procedere con utenze, mount condivisi o servizi NFSD concorrenti. Conservare log e affidare il rientro allo stesso custode anche se una prova si interrompe.

1. Acquisire prima di fermare il servizio lo stato e la modalità originali tramite `revival-nfs-read-only inspect`, la verifica `status` del relativo launcher, le opzioni dell'export privato, `threads`, `portlist` e `max_block_size` in `/proc/fs/nfsd`. Il riferimento per la prova è il valore numerico effettivo, atteso 65536 e due worker. Con valore zero, controllo mancante, configurazione o proprietà incerta, sospendere. Zero è il sentinella iniziale e **scrivere zero imposta 1024**.
2. Misurare il riferimento prima di cambiare limite. Svuotare il lavoro dei client, smontare normalmente il mount di prova e confermare la quiete. Usare `stop` del launcher proprietario, controllare stato fermo, assenza di export e demoni, `threads` a zero e `portlist` vuota. Nessun arresto forzato. Escludere autostart, recover o altro intervento fra stop e start. Se questo non è garantito, rinviare la prova.
3. Per la sola scrittura a servizio già fermo, acquisire il lock comune in un processo del custode e ricontrollare le precondizioni nella sezione protetta. Il frammento mostra la transazione locale, non l'intera custodia. `old` e `new` sono rispettivamente 65536 e 262144 per l'andata. Il lock deve essere rilasciato prima di chiamare il launcher, che lo riacquisisce.

```sh
(
    set -eu
    case "$old/$new" in 65536/262144|262144/65536) ;; *) exit 1 ;; esac
    ctl=/proc/fs/nfsd
    runtime=/run/revival-nfs-read-only
    exec 9>"$runtime/lock"
    flock -n 9
    test ! -e "$runtime/owner" && test ! -L "$runtime/owner" || exit 1
    test "$(cat "$ctl/threads")" = 0
    ports=$(cat "$ctl/portlist")
    test -z "$ports"
    table=$(exportfs -s)
    test -z "$table"
    if pidof rpcbind rpc.mountd rpc.statd >/dev/null; then exit 1; fi
    test "$(cat "$ctl/max_block_size")" = "$old"
    printf '%s\n' "$new" > "$ctl/max_block_size"
    test "$(cat "$ctl/max_block_size")" = "$new"
)
```

4. Usare lo stesso launcher originale e la stessa policy con `start` e `status`. Verificare due worker, valore attivo e export identico con `sync,secure,root_squash,all_squash`, utente e gruppo invariati. Ripetere un mount nuovo, senza forzare rsize/wsize, `vers=3,proto=tcp`, senza condividere un superblock di un mount precedente. Controllare i valori negoziati in `/proc/mounts`, i delta READ/WRITE, FSINFO e ritrasmissioni in `/proc/self/mountstats` del client, i delta di proc3 e io in `/proc/net/rpc/nfsd` del server. FSINFO chiamata non prova da sola la dimensione annunciata. Distinguere le RPC di verifica fuori misura, i byte utili e gli eventuali dati anticipati. Conservare i tempi di consumo e i contatori di produzione separati. Usare contenuto identico, cache confrontabile, pari dose, tempi, code, CPU globale e softirq per MiB, pause, memoria disponibile e settori dei membri. Interrompere su errori, mancata integrità, protezioni discordanti o rientro incerto.
5. Rientro anche dopo errore. Verificare proprietà e profilo, smontare il client e fermare l'eventuale servizio di prova tramite il launcher. Se il valore è ancora N256, ripetere la transazione con old=262144 e new=65536. Se è già quello iniziale, evitare la riscrittura. In tutti gli altri casi sospendere e riconciliare lo stato con B. Non forzare un EBUSY. Per l'immagine modificata ripristinare anche lo script originale prima del riavvio del servizio. Tornare allo stato iniziale, confermare limite, worker, export e negoziazione su mount nuovo. Ripetere il riferimento nello stesso ordine operativo. Nessuna variazione al numero di worker, ai client autorizzati o alla durabilità.

## Kernel e memoria

Linux 6.12.119 `fs/nfsd/nfssvc.c:601,664` prende i byte di RAM gestita esclusa highmem, divisi per 4096 e arrotondati alla potenza di due inferiore, con estremi 8 KiB e 1 MiB. Con pagine da 4096 B l'obiettivo in byte equivale al numero delle pagine gestite non highmem, indipendentemente da MemAvailable. Da 256 MiB inclusi a meno di 512 MiB gestiti il massimo automatico è 64 KiB. `nfsctl.c:895` limita 1024..1048576 B e arrotonda a multipli di 1024 B. Restituisce EBUSY se esiste il servizio del namespace, anche se non ha thread. Il solo inserimento di un listener può crearlo. In p1 `rpc.nfsd` SHA-256 `313f28ec615d9b398d1c3ec0e1b0f71b5b8d16cf159af4c35d2d17d317dc40b0` non espone un setter nella sua sintassi. `nfs3proc.c:756` usa il massimo di trasporto per rtmax, rtpref, wtmax, wtpref e dtpref su ext4.

In `net/sunrpc/svc.c:556,699` la dotazione iniziale per worker vale payload più due pagine da 4 KiB. `svc_xprt.c:657` completa fino a payload più tre pagine per la ricezione. Con due worker, N64→N256 passa da 144 a 528 KiB all'inizializzazione e da 152 a 536 KiB per il vettore rifornito, quindi **384 KiB aggiuntivi**. Sono due fasi della stessa risorsa. Non sommarle. Sono stime dal codice, escluse cache, pagine trattenute da TCP, allocazioni di trasporto e metadati. `svc_rqst_replace_page` usa già il rilascio aggregato dei folio e prende riferimenti alle pagine del file. Il consumo globale va misurato separatamente.

## Riproduzione

Eseguire `python3 -B /percorso/test_native.py` da un checkout contenente il commit base. Il test estrae i tratti di script firmati, applica il delta in una directory temporanea, sostituisce le operazioni di servizio e i file kernel con oggetti sintetici e verifica anche la patch inversa. Nove casi per shell disponibile, inclusi errore di scrittura su /dev/full, mancata rilettura coerente e fallimento successivo all'avvio. Il caso utente attivo simula il rifiuto preliminare. L'errore effettivo sulla scrittura a NFSD attivo richiede il guest ARM926. I test sintetici non attestano un nuovo avvio del firmware né l'identità delle prestazioni sul Kirkwood.
