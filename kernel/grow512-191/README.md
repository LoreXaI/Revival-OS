# H3 E256-M16 e ritorno G512

La [ricetta ordinaria](../../tools/grow512-191/build/README.md) applica prima [G512](grow512.patch), poi la [variante E256-M16](e256-m16.patch) che modifica il solo `mm/readahead.c` da `24098c65` a `bbdfa329a59a22837a0883a230870dbc50c900f33958b9ded2f003b8f7c1c269`. Per il ritorno usare la coppia G512 attestata. Il profilo storico resta riproducibile con `GROW_PROFILE=G512`.

La soglia rimane 16 MiB tra marcatori validi e MD rimane a 128 KiB. Al primo supplemento il kernel parte 32 pagine oltre il marcatore, poi 64. Richiede sempre 128 pagine e anticipa il marcatore lasciandone 64 asincrone. Il primo nuovo marcatore è a +96 pagine, i successivi a +128. Il margine EOF richiesto vale 192 pagine. Il credito 4128 identifica la coda larga. Quando il controllo del supplemento la ritira su un marcatore atteso con finestra e coda native da 32, corregge la posizione di 32 pagine prima dell'avanzamento ordinario. La struttura per apertura e i controlli di pressione restano invariati.

## Profilo storico G512

[Patch autonoma](grow512.patch) per il kernel ARM 6.12.119 di Revival 1.91 RC2. Il punto di partenza è il [modo 3 di READ-03B-C](../../wiki/docs/testing/raid1-read-03.md) del kit `1f98ffba`. La decisione del 2 gennaio 2027 valuta l'efficienza. Banda e qualità dei servizi vanno verificate nella composizione integrata.

## Chi può ricevere il supplemento?

Il controllo avviene nel kernel sul file e sul dispositivo, a prescindere dal nome del percorso. Vale per i file regolari di almeno 32 MiB del filesystem ext4 montato direttamente su **9:0** (md0), inclusi eventuali alias, bind mount e file privati. Occorre un RAID1 a due membri configurati, senza degrado o recupero MD in corso. La selezione segue il ruolo md0, senza vincoli su UUID o seriali. Un diverso RAID1 con gli stessi requisiti montato in quel ruolo riceverebbe lo stesso trattamento. Restano esclusi USB di sistema, partizioni SATA dirette, altri MD, filesystem di rete client, tmpfs e dispositivi a blocchi.

L'ingresso è un marcatore asincrono della page cache sull'apertura originale. Letture locali, splice, NFSD, SMB, HTTP e ReadyMedia possono raggiungerlo se usano tale percorso. O_DIRECT puro e richieste esplicite di prefetch seguono i propri percorsi. I fault mmap usano anch'essi l'ingresso asincrono, ma per crescere occorre anche la posizione precedente compatibile dell'apertura. La cache già piena può evitare del tutto l'ingresso. Un percorso applicativo specifico va dimostrato sul carico interessato.

La sintesi del commento `@async_size` mantiene l’header a 3827 righe come H3 e conserva i numeri di riga delle funzioni successive usati da `__LINE__`. Il credito vive nella descrizione aperta, in quattro byte di allineamento di `struct file_ra_state` su ARM EABI. Gli assert vincolano offset 20, `prev_pos` a 24 e dimensione complessiva 32. Una nuova apertura ricomincia da zero. I duplicati di un descrittore e gli utilizzatori della stessa apertura NFSD condividono il predittore. La regola sostituisce il titolare globale, l'inode fissato dallo sperimentatore e il consenso via procfs. Aperture indipendenti possono progredire simultaneamente. Non esiste un limite aggregato aggiuntivo per volume.

## Qual è la sequenza minima?

1. BDI e limite della singola apertura devono valere entrambi 32 pagine da 4 KiB. Servono un folio di ordine zero, richiesta da 1 a 32 pagine, finestra e coda native di 32 pagine, indice atteso e distanza di 0–32 pagine da `prev_pos`. Sono esclusi RANDOM, NOREUSE e aperture scrivibili.
2. Il primo marcatore valido accredita il successivo. Servono 128 intervalli validi, quindi il primo supplemento arriva al 129º marcatore, 16 MiB dopo il primo. La distanza dall'inizio della lettura dipende dalla fase. Un arresto a 16 MiB + 192 KiB può precedere la crescita.
3. Nel profilo storico G512, al marcatore `i` la coda corrente copre 32 pagine. Se l'EOF ammette altre 128 pagine complete, `do_page_cache_ra` prova a leggere da `i + 32` a `i + 159`. Il nuovo marcatore atteso cade a `i + 128`. Il valore di `ra->start` conserva tale indice. Restano 32 pagine di coda nel predittore e il credito satura a 4096. Il BDI rimane MD128.
4. Si riparte da zero dopo miss sincrono, marcatore inatteso, congestione, writeback del marcatore, consiglio passato a `generic_fadvise` o mancata idoneità osservata. RANDOM e SEQUENTIAL seguono la politica nativa. La riduzione del limite dopo EIO impedisce il supplemento. I controlli MD, degli scrittori, delle mappature scrivibili, del margine EOF e della pressione si eseguono quando il credito consentirebbe di crescere.

## Quali sono i limiti?

Il credito descrive i marcatori osservati. Un salto interamente in cache, o un accesso concorrente sulla stessa apertura, può sfuggire alla ricostruzione. Le euristiche di `f_ra` non serializzano lettori e scrittori. Lo stato MD e la dimensione sono istantanee. Il mount mantiene in vita il dispositivo e il relativo `mddev`, senza seguire puntatori ai membri. Restano attive le regole ordinarie di invalidazione, troncamento e gestione degli errori. La funzione nativa ricontrolla la dimensione prima dell'allocazione. Se manca un folio anticipato la lettura richiesta può recuperarlo con il normale percorso sincrono.

La crescita si arresta se le pagine libere scendono sotto la riserva più 256 pagine **e** la cache file inattiva scende sotto un trentaduesimo della RAM più pagine sporche e in scrittura. È una precauzione euristica. Rimangono attivi i flag GFP standard, incluso il reclaim diretto quando ammesso. La modifica 03C resta fuori. Un supplemento può trovare pagine già presenti, incontrare pressione, oppure risultare inutilizzato. Le richieste ai dischi per byte utile, la latenza, i settori eccedenti e il comportamento dei concorrenti distinguono questi effetti sul banco.

## Applicazione e rientro della sola base G512

Nella radice di una copia isolata delle sorgenti H3, dopo verifica degli ingressi, usare `git apply --check "$PATCH"`, quindi `git apply "$PATCH"`. Sullo stesso albero pulito la sola inversione sorgente è `git apply -R "$PATCH"`. Il rientro fisico richiede la coppia H3 attestata e la procedura presidiata. Il comando Git riguarda solo il sorgente.

| File | SHA-256 prima | SHA-256 dopo |
|---|---|---|
| `include/linux/fs.h` | `67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5` | `961818f1216936343ee675d9c4d6514828357bc71218dc832d805eaa5f0ebe40` |
| `mm/fadvise.c` | `f05ef1386bb5d24b6fcb59bf2bf3dd7fe78e449df05e6266f9d704463b4aa2eb` | `c7faa9480f0beb53566a127362ba4900e7bf77d40fd09da08eee0717ea027f01` |
| `mm/readahead.c` | `415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147` | `24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def` |
