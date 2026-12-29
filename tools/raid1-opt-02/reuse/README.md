# RAID1-OPT-02 · Come si comporta la scorta U se manca memoria?

Il test host ha verificato la restituzione degli oggetti dopo **4.482 guasti singoli di allocazione**. La [patch U](../U.patch) può iniziare con una scorta parziale. Se l'annullamento arriva durante la crescita, la prenotazione può comunque raggiungere 64 elementi. Questo limita ciò che si può garantire sulla latenza di arresto.

## Riproduzione

Usare Python 3, GNU patch e un compilatore host `cc` con GNU C11. Dalla radice del progetto indicare in `SRC` lo stesso albero Linux 6.12.119 preparato per H3/96 che si usa con [build.py](../build.py), prima di applicare le varianti sperimentali. Conservare le modifiche 0008 e 0009 della candidata. Il runner verifica le impronte dei quattro sorgenti e di U prima di applicarla senza tolleranza di contesto a una copia temporanea di `raid1.c`.

```sh
set -eu
cd tools/raid1-opt-02/reuse
out=$(mktemp)
trap 'rm -f "$out"' EXIT
LC_ALL=C python3 -B review.py --src "${SRC:?percorso assoluto dei sorgenti H3}" > "$out"
diff -u expected.txt "$out"
```

[Esito di riferimento](expected.txt) con SHA-256 `ad1dbd7a6042689ce411d42b63c9711acecfcff3c3356195179bf3cf3c277ef2`. La prima impronta nella stampa riguarda il sorgente C assemblato. L'eseguibile è temporaneo. Il test estrae le funzioni del pool da `mm/mempool.c`, gli aiutanti per le pagine da `drivers/md/raid1-10.c` e la gestione dei buffer dalla copia modificata. Il controllo di `drivers/md/md.c` fissa il percorso di chiamata da rivedere quando cambia il kernel. Non occorrono dispositivi a blocchi.

## Cosa copre

- Ogni buffer di check su due membri ha quattro slot, incluse due posizioni per sostituzioni. Le 70 allocazioni modellate sono un r1bio, un vettore resync_pages, quattro BIO e 64 pagine distinte. Con pagine da 4 KiB equivalgono a 256 KiB di dati, più metadati. Inizializzazione e crescita richiedono ciascuna un vettore e fino a 32 buffer, ossia 2.241 punti di guasto per fase.
- La prima fase fallisce con ENOMEM e restituisce anche le pagine parziali. Se manca il solo vettore della crescita resta il minimo 32. Se manca un oggetto aggiuntivo, `mempool_resize` può restituire zero con minimo 64 e soltanto 32–63 oggetti presenti. Il rilascio segue il numero reale. Si provano tutti i riempimenti, 40 prestiti prima delle restituzioni permutate e 128 reset per caso. I 40 prestiti sollecitano l'API indipendentemente dalla profondità reale delle richieste.
- Le 128 combinazioni dei sette flag, più sei esclusioni di architettura e topologia, controllano il predicato di U. Due pool distinti consentono di interrompere logicamente il primo con 31 oggetti prestati, drenarlo, chiuderlo e ripartire senza sottrarre oggetti al secondo.
- Due ipotetici prelevatori che leggessero entrambi 33 prima di accedere alla stessa scorta la porterebbero a 31. Nel percorso esaminato un solo thread `md_do_sync` per array preleva tramite `raid1_sync_request`. I rientri possono aumentare la scorta. L'uso di `READ_ONCE` non rende atomica la sequenza. La via nativa conserva il diritto di usare la riserva sotto 32 in caso di fallimento di un'allocazione fresca.
- In caso di errore di lettura su tutte le copie, `sync_request_write` chiama `md_done_sync` prima di `put_buf`. Il conteggio di lavoro attivo a zero da solo non prova il rientro. Nel codice esaminato `put_buf` restituisce l'oggetto prima di abbassare la barriera e `close_sync` attende le barriere prima di `mempool_exit`. Questo ordine richiede conferma nel kernel con guasti sintetici.

## Limiti e alternativa

I [sostituti host](mocks.h) usano riferimenti di pagina, flag simbolici, BIO ridotti e lock sequenziali. Le [prove](cases.c) esercitano l'ordine degli eventi. Non modellano l'esecuzione parallela, la coerenza DMA, l'I/O, le attese del kernel o il recupero di memoria. Un ingresso inatteso in attesa bloccherebbe la prova e viene trattato come errore. L'esito non misura le prestazioni e non dimostra l'attivazione sul NAS.

A scorta piena rimangono impegnati 16 MiB per array al posto di 8 MiB iniziali, oltre ai metadati. I prestiti con allocazione fresca possono aumentare il picco. Verificare assenza di bitmap, pressione, tempi di avvio e rilascio e conseguenze sui servizi secondo il [piano](../PLAN.md). La crescita con GFP_KERNEL può richiedere recupero diretto. Se il costo di ingresso diventasse discriminante, si potrebbe valutare separatamente un tentativo da 64 tramite `mempool_init_node` con `GFP_NOWAIT | __GFP_NOMEMALLOC`, ripiegando dopo rilascio sull'inizializzazione originale a 32. Si perderebbe l'uso delle scorte parziali, si potrebbe sostenere il costo di due inizializzazioni e risvegliare kswapd. Questa alternativa rimane fuori dalla composizione e dal replay di U.
