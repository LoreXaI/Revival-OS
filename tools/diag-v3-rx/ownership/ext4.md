# Chi possiede il folio dopo la WRITE NFS?

**DIAG-V3-RX, revisione statica indipendente, Linux 6.12.119.** Nel
`stage.sh` letto su experimental/diag-v3-rx, base `1fb35a12`, figurano
RX-ALIGN, RX-PAGE e RX-MISS. Il trasferimento a ext4 richiede in aggiunta
RX-EXT4. Con i soli tre delta il percorso di adozione è limitato a shmem.
Escludere il profilo ext4 dalle prove su dati persistenti. La revisione
indica dove verificare la proprietà e non certifica l'integrità del kernel.

Sorgente dei delta in experimental/kirkwood-sim
`258e5d8422b94901dc077da18a8e95a4d0bef497`, sotto
`tools/kirkwood-sim/asym01/`. Riferimenti in `rxcopy/guest/`
(RX-ALIGN `4a405f24`, RX-PAGE `962febef`) e `convergence/nfs/`
(RX-MISS `71d58f8a`, RX-EXT4 `004bb43f`, prefissi SHA-256).
Riutilizzare `fixture.md`, `guest-fault.patch` e la riduzione
[ASYM-01](https://github.com/LoreXaI/Revival-OS/blob/258e5d8422b94901dc077da18a8e95a4d0bef497/wiki/docs/testing/asym01-selezione.md).
Nessuna nuova esecuzione o misura in questa verifica.

## Confine comune

In `fs/nfsd/vfs.c` l'offerta sullo stack dura attraverso la sola
`vfs_iter_write` sincrona. Verificare task, file e iteratore, WRITE
NFSv3 TCP AUTH_SYS, vettore di pagine intere, base e posizione allineate,
coda assente, confine esatto con `rq_respages`. Ogni donatore deve essere
privato, ordinario, di ordine zero, non mappato e coincidere col kvec.
Una copia TCP verso le pagine RPC rimane. Il vettore è un alias, senza
un riferimento proprio. Dopo la cessione vietare riletture del corpo
XDR anche da tracing, verifiche tardive e ripetizioni locali. Il conteggio
iniziale dei riferimenti da solo non esclude un alias.

## Estensione ext4, solo modalità 5

1. `ext4_buffered_write_iter` mantiene il lock inode, aspetta il DIO
   e verifica i limiti. Solo `generic_perform_write` arma l'offerta per
   EOF esatto, una pagina su blocco da 4096 B. `ext4_da_write_begin`
   esclude ripiego senza delalloc, inline, retry, cifratura, verity,
   DAX, journal dati e mapping osservato. Un buco interno o una
   sovrascrittura anche a cache fredda richiedono la copia ordinaria.
   La riserva privata si alloca prima della WRITE. Se manca, nessuna
   cessione. Se inutilizzata viene rilasciata al ritiro dell'offerta.
2. Su hit si usa il folio esistente. Su miss `rxext_get_folio` prende
   il riferimento di scrittura con `folio_get`. La pagina RPC resta nello
   slot fino al successo di `filemap_add_folio`. In caso di errore il
   chiamante restituisce il riferimento aggiunto. Su EEXIST ripete la
   ricerca nativa, sugli altri errori propaga il risultato. A inserimento
   riuscito la cache possiede il proprio riferimento, il folio è bloccato,
   lo slot diventa NULL e il riferimento RPC passa a `held`.
3. Il blocco intero impedisce letture e azzeramenti dei margini.
   Se la preparazione fallisce, `ext4_rx_restore` copia prima di
   `folio_zero_new_buffers`, scarica la cache della riserva, rimappa kvec
   e slot sulla riserva e rilascia `held`. Seguono unlock, put,
   troncamento e decisione nativa sul retry. La riserva consumata vieta
   altre cessioni nella RPC. Qualunque nuovo percorso che modifichi i
   byte prima del salvataggio invalida questo ragionamento.
4. Su successo, solo l'identità fra folio bloccato e `held` autorizza
   il rilascio del riferimento RPC e l'avanzamento senza copia.
   Restano flush, `write_end`, unlock e put ordinari. Su ritorno corto o
   errore dopo cessione, interrompere e correggere solo il cursore,
   senza riusare i byte. Un ritorno nullo diventa EIO. Preservare il
   progresso precedente. `ext4_da_do_write_end` può fallire avviando il
   journal dopo l'aggiornamento della dimensione e lo sblocco. Un errore
   non garantisce il ripristino dell'inode iniziale.

## tmpfs e reintegro

Nei modi 3 e 4 `shmem_rx_donor` interviene su miss nativo, conserva
il riferimento RPC in `held`, svuota lo slot e dà un secondo riferimento
a `shmem_alloc_and_add_folio`. Su errore di addebito dopo inserimento,
shmem rimuove il folio dalla cache prima di unlock e put. Su EEXIST
si ripete la ricerca senza donatore. Il kvec resta leggibile fino al
ritiro per la copia di ripiego. Su successo si conserva il percorso
`shmem_write_end` con dimensione, uptodate, dirty, unlock e put.
Il modo 4 interrompe le offerte dopo il primo hit. I modi 1 e 2 usano
un percorso separato con ricerca preliminare, ricambio immediato in 1
e slot NULL in 2. `svc_alloc_arg` riempie gli slot mancanti prima della
ricezione successiva. Includere il tempo del reintegro e la possibilità
di arresto sotto pressione di memoria.

## Criteri per riaprire

Le 4031 e 3966 adozioni su 4096 di guard1, la riscrittura a zero e il
retry ENOSPC forzato con controllo dopo rimontaggio in fault2 coprono
rami distinti. Il contatore di adozioni precede `write_end`. Richiedere
separatamente esito RPC, verificatore, COMMIT quando previsto, fsync,
close e rilettura indipendente. Su immagini sacrificabili restano
collisione concorrente reale, mmap e lettore tardivo, truncate, ricambio
negato, quota o capacità esaurita, write_end corto e negativo, journal,
writeback e riavvio. Verificare riferimenti e contabilità a riposo,
pattern distinti per pagina, offset e giro, prefisso confermato e coda
intatta. Al primo scarto fermarsi. Il modo zero conserva l'involucro
sperimentale. Per il ritorno integrale serve la build originale.
