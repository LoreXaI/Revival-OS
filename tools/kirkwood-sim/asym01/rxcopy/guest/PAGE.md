# RX-PAGE · prova di cessione NFSv3 a tmpfs

Prototipo da applicare con `patch -p1` in una copia indipendente di Linux 6.12.119. La verifica di applicabilità su sorgenti originali è distinta da compilazione e prove guest. Solo laboratorio ARM926 con pagine da 4 KiB, NFSD e tmpfs built-in, THP, MEMCG e NUMA disabilitati. Il banco previsto usa TCP in chiaro e AUTH_SYS, senza TLS, GSS, utenti mmap o altri consumatori. Nessuna installazione sul NAS.

Il delta non allinea il messaggio. Con ricezione nativa il contatore di ingressi può restare nullo. La prova positiva richiede RX-ALIGN o una geometria equivalente documentata che separi esattamente il prefisso. Il file deve avere posizioni libere nella cache. Un file esistente troncato e riscritto non è un controllo di sovrascrittura.

## Profili

Nel guest usare `/sys/module/nfsd/parameters/rxpage`, a servizi quieti fra i profili.

* 0 conserva le copie. Rimane il costo dell'involucro sperimentale, con ricerca anche a lista vuota su scritture shmem kvec. Tenere un confronto senza patch.
* 1 richiede prima una nuova pagina di ricezione GFP_NOWAIT fuori dalle riserve. Al fallimento conserva il percorso ordinario.
* 2 lascia NULL nello slot, affidando il reintegro a `svc_alloc_arg` prima della ricezione successiva. Può spostare latenza e pressione di memoria fuori dalla RPC. Includere il successivo reintegro e il tempo al prossimo servizio nel confronto. Non impiegarlo a memoria satura nel banco di servizio.

Acquisire i delta a richieste concluse sui parametri `rxpage_eligible` (pagine delle RPC ammesse), `rxpage_ok` (cessioni), `rxpage_cache` (slot cache già occupato), `rxpage_noslot` (ricambio fallito in 1) e `rxpage_error` (tentativo fallito, inclusa collisione). I veti a livello di singola pagina e le RPC interrotte possono lasciare un residuo fra gli ingressi e gli altri contatori. A 64 KiB allineati sono attese 16 pagine per RPC. Un MiB con 256 successi evita una copia di un MiB, lasciando intatta la copia TCP verso le pagine di ricezione. Il numero di allocazioni non si azzera.

## Garanzie da verificare

Il registro dura solo per la chiamata sincrona `vfs_iter_write` e associa task, file e iteratore. In `generic_perform_write` si tenta il trasferimento dopo le verifiche di segnale e accesso. L'originale `shmem_alloc_and_add_folio` conserva addebito, XArray, LRU e recupero errori. L'inserimento normale usa `shmem_write_end`, compresa la marcatura dei dati e la liberazione del riferimento di scrittura. Il ramo specializzato scavalca `shmem_write_begin` solo se mancano vincoli di scrittura (è ammesso il solo F_SEAL_SEAL), la pagina è intera, di ordine zero, privata, non mappata, priva di errori e lo slot di destinazione appare assente. Una collisione EEXIST conserva il riferimento aggiuntivo fino al ritorno della chiamata sincrona e ripiega sulle copie per il resto della RPC. Gli altri errori conservano la semantica di progresso parziale.

Il checksum della duplicate reply cache precede il dispatch della WRITE. L'argomento XDR non è più leggibile dopo la cessione. Prima di ogni estensione escludere nuovi lettori tardivi, tracce che dereferenziano il payload e revisionare le garanzie di allocazione. La forma 2 è possibile perché `svc_recv` invoca `svc_alloc_arg` prima del prossimo trasporto, il bulk allocator riempie gli slot NULL e `svc_release_buffer` li salta. Lo slot della risposta resta separato. La patch non si trasferisce a ext4 e non dimostra l'efficacia su H3 modulare.

Controprove minime con verifica byte per byte e log kernel:

* Prefisso allineato e file nuovo, poi vera sovrascrittura senza troncare, stesso contenuto e contenuto diverso. Nel secondo passaggio `ok` deve restare fermo.
* Ultima RPC parziale, offset file disallineato, ricezione ordinaria, due worker, operazioni brevi intercalate e rientro a modalità 0.
* Quota tmpfs esaurita prima e a metà RPC, ripresa dopo unlink, cancellazione e successiva scrittura. Verificare lunghezza, contenuto, errori, disponibilità e restituzione dello spazio.
* Escludere la promozione in presenza di anomalie di integrità, quote o riferimenti, o se il costo del reintegro e del registro assorbe il beneficio. Il ritorno integrale richiede rimuovere la patch e riavviare il guest originale.
