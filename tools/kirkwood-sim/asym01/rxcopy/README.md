# RX-COPY · Quale copia si può evitare in NFSv3 WRITE?

**Linux 6.12.119, H3/96, candidata 1.91 N256. Laboratorio isolato.** Il socket può scrivere in pagine fornite dal chiamante. Il momento utile per conferire la proprietà al file è successivo al completamento e ai controlli della RPC. RX-ALIGN conserva l'argomento privato. RX-PAGE fa adottare le sole pagine intere per buchi tmpfs a scrittura già ammessa. Il vantaggio strutturale cade sui file preallocati e già popolati della prova NFS-04. Nessuna patch è destinata all'immagine operativa.

- [Trasporto e copie condizionali](mac.md), [ordine RPC e filesystem](inverse.md), [risoluzione ELF](asm/README.md), [ipotesi geometriche](asm/GEOMETRY.md).
- [Prova RAM per B](ram/README.md) e [condizioni di proprietà](guest/PAGE.md). Il kit ARM richiede un'ammissione separata. Il processore ARM926 emulato non esercita le cache del Feroceon.
- [Evidenze v2](../../../../wiki/docs/testing/evidence/asym01-rx/v2/) e [bilancio](../../../../wiki/docs/testing/asym01-rx.md).

## Cosa si può riusare?

Il ricevitore del client in `net/sunrpc/xprtsock.c:507` e `rpc_prepare_reply_pages` in `clnt.c:1378` conoscono in anticipo la geometria di una risposta. `xdr_inline_pages` e `xdr_align_pages` in `xdr.c:431,1760` distinguono vettori, pagine e coda. Il riallineamento successivo può spostare dati. Il server RDMA assembla un singolo Read chunk separato in `svc_rdma_recvfrom.c:800` perché il trasporto lo descrive. Nel server TCP il marker indica la lunghezza del frammento. Nome, gruppi, autenticazione, filehandle, count e padding incidono sul confine. La lunghezza modulo 4096 è solo una previsione di layout.

1. `RX-ALIGN.patch` seleziona il primo frammento finale, header ipotizzato 84–512 B, payload a pagine, NFSv3 WRITE AUTH_SYS con verificatore nullo, lunghezze e offset coerenti. La modalità 1 legge prima il prefisso. La 2 riduce il primo BVEC nella stessa ricezione. Se manca la corrispondenza ricompatta i byte già ricevuti. Un prefisso corto riprende nel layout normale. Lo scarto fisico resta per socket fra chiamate e non entra nella lunghezza XDR. Restano decoder, autenticazione, controllo dei duplicati, verifica del file e controllo VFS. Nessuna prenotazione su file durante l'attesa TCP.
2. `RX-PAGE.patch` opera in una scrittura sincrona con iteratore KVEC. La modalità 1 alloca subito il ricambio, la 2 lascia uno slot vuoto a `svc_alloc_arg` e `alloc_pages_bulk_array`. `svc_rqst_replace_page` in `svc.c:969` muove la frontiera della risposta, quindi non sostituisce questo reintegro. Restano un'allocazione per pagina ceduta, i riferimenti, il lock del registro sperimentale, il controllo dell'indice, l'addebito, il flush D-cache e la pubblicazione sotto i vincoli di shmem. Il fallback conserva la normale copia. Con NFSD modulare come su H3 il percorso di cessione non viene compilato.
3. `RX-COUNT.patch` aggiunge esclusivamente al guest UP non preemptible una misura dei due siti memcpy dell'iteratore. Due slot per due nfsd. Le letture di `/proc/rxcopy` circondano l'invio, prima delle verifiche. La prima misura include altri corpi RPC nella finestra, esclude marker, operazioni interne al client e l'eventuale compattazione. La seconda riguarda soltanto l'iteratore WRITE durante la chiamata VFS. `holes` conta slot NULL osservati prima della ricarica anche per cause ordinarie. Non è un contatore dell'allocatore.

`filemap_add_folio` e `replace_page_cache_folio` (mm/filemap.c 949,802) non sostituiscono le regole del filesystem. Il primo non tratta per conto di shmem gli addebiti, il secondo presuppone una pagina da rimpiazzare. Il prototipo usa il percorso specifico di `shmem_add_to_page_cache`. Il precedente `shmem_mfill_atomic_pte` (mm/shmem.c 3005) riguarda fault e PTE. In ext4 `ext4_da_write_begin` e `ext4_block_write_begin` (fs/ext4/inode.c 2926,1025) gestiscono anche blocchi, prenotazioni e stato della folio. Una sostituzione in `generic_perform_write` prima di `copy_folio_from_iter_atomic` non garantirebbe questi effetti. L'estensione ext4 è sospesa.

Il [precedente DAFS, §6](https://www.usenix.org/legacy/publications/library/proceedings/usenix02/magoutis/magoutis.pdf#page=8) separava header e pagine su un percorso NFS con UDP e supporto specifico. TCP non offre quei confini. `fuse_try_move_page` (fs/fuse/dev.c 841) è storico. La [successiva rimozione upstream del trasferimento generico dai buffer pipe](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/%2B/256fc12b1c95dae30109697efdc9d5bacf1a0aa5) rafforza la scelta di partire da una pagina privata a proprietà nota. Non cambia la versione 6.12.119 qui studiata.

## Replay senza guest

Dalla directory corrente. La geometria richiede il file pubblico v6 o il commit candidato nel clone. Il test C estrae dalla patch le funzioni reali di selezione e compattazione con socket e pagine simulati. Usare la patch verificata dal repository.

```sh
set -eu
e=../../../../wiki/docs/testing/evidence/asym01-rx/v2
(cd "$e"; sha256sum -c SHA256SUMS.txt)
python3 -B guest/reduce.py "$e/observations.json" | cmp - "$e/guest.json"
python3 -B guest/opportunity.py "$e/guest.json" | cmp - "$e/opportunity.json"
python3 -B ram/reduce.py --verify "$e/ram.json"
python3 -B asm/test_geometry.py
python3 -B asm/geometry.py | cmp - "$e/geometry.json"
python3 -B guest/test_split.py guest/RX-ALIGN.patch --sanitize
```

Per una nuova estrazione dai log privati usare `python3 -B guest/reduce.py "$ARCHIVE" --extract`. Il riduttore riconosce le immagini congelate e i nomi del deposito originale. Il documento `observations.json` conserva solo righe selezionate e digest. `pair` e `count` usano profili KiB:align:page. I vettori `tcp` e `file` di guest.json riportano ingressi, tratti positivi, byte, tratti da 4096 B, tratti fino a 512 B, tratti con entrambi gli indirizzi allineati rispettivamente a 4/8/32 B e tratti con sorgente e destinazione a inizio pagina come due conteggi separati. Le distribuzioni a tutti i resti sono sintetiche in geometry.json.

## Riproduzione nel laboratorio ARM926

Riutilizzare il deposito RAID1-OPT-01/02 del simulatore, senza modificare gli ingressi. Occorrono `R` radice principale e `G` directory tools/raid1-opt-02/guest del commit `11f62d77d875f4bd9d5f309120771cd2bef9480f`. Usare un albero di build indipendente, una directory nuova per ogni lancio e le variabili del build.sh archiviato. Preparare KERNEL con i soli livelli necessari. Esempio per count.

```bash
set -eu
export R G
lab="$R/out"
kit="$PWD/guest"
tmp=$(mktemp -d)
cp -a "$lab/lab-results/raid1-opt-01/c/build/linux-6.12.119" "$tmp/linux"
(
  cd "$tmp/linux"
  source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
  for delta in ALIGN PAGE COUNT; do
    patch --fuzz=0 -p1 < "$kit/RX-$delta.patch"
  done
  nice -n 19 make -s -j3 zImage
)
python3 -B guest/stage.py count "$tmp/run" "$tmp/linux/arch/arm/boot/zImage"
(cd "$tmp/run"; nice -n 19 python3 -B guest.py run:d16:up:write)
```

`d16` indica la posizione dell'immagine nel lanciatore OPT-02 riutilizzato. Nessun cambio di pipe o driver. `pair` richiede ALIGN e PAGE senza COUNT. `reset` usa tutti e tre i livelli e prova ENOSPC. `native` senza zImage seleziona il kernel intatto tramite `run:native:up:write`. `same` identifica la procedura esclusa di reset esterno sul kernel intatto. Il lanciatore esige gli ingressi privati fissati. Usare solo il guest senza NIC e con dischi sintetici. Il codice shell generato è interno al guest. Per il ritorno chiudere QEMU e ripartire con il kernel originale. Nessuno stato del NAS partecipa alla prova.

Il primo tentativo di cessione respingeva anche F_SEAL_SEAL ordinario. La versione provata consente quel solo bit e vieta le restrizioni di scrittura. La revisione indipendente ha fatto ripristinare il tracepoint del prefisso nel percorso 1 prima dei lanci finali. I casi `original`, `off`, `same` e `separated` sono esclusi. I primi tre riusano lo stesso inode dopo ENOSPC e reset esterno. Il quarto separa gli inode e completa i controlli funzionali, ma scade all'arresto. Il controllo finale conserva lo stesso inode fra errore e ripresa, libera spazio, richiede O_TRUNC e fsync dal client e verifica dimensione zero dopo lo smontaggio. Restano da qualificare RPC interrotte reali, duplicati, autenticazione diversa, mmap e truncate concorrenti, memoria sotto pressione, guasti di writeback, lock e durabilità su disco. La prova di spazio esaurito riguarda il limite tmpfs, non esaurisce la RAM del kernel.

## Cosa suggeriscono le controprove?

In opportunity.json ogni scenario riguarda una RPC intera. I valori 0, 1, 2 mantengono tutti i tentativi o li interrompono dopo una o due posizioni occupate consecutive. Si omette soltanto il tentativo di cessione aggiuntivo. Restano le ricerche native di shmem e i controlli VFS. I casi misti sono sintetici. Il modello include le somme delle finestre prima scrittura e riscrittura, escludendo controlli e intervalli fra le due. Non è il tempo di un flusso continuo. Il conteggio CALGN riguarda solo le coppie di tratti indicate e l'ELF H3/96, senza simulazione delle linee residenti o del tempo di esecuzione.
