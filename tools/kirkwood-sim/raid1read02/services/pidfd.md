# Si può consigliare un file già aperto da un altro processo?

**Solo nel modello cooperativo controllato su dati sintetici.** Un duplicato riferisce la stessa apertura. Il consiglio diretto nel produttore consenziente evita trasferimento di privilegi, corse sul numero di fd e un ciclo di acquisizione. Nessun accesso a processi operativi, scansione di fd o estensione dei privilegi. Questo percorso non raggiunge l'apertura kernel mantenuta da NFSD.

## Riferimenti statici

[Verifica ELF](elf.json) eseguita sulla build H3 e sulla base ARM926 conservata, distinta dal kernel con sonde READ-02. Il controllo legge i puntatori della tabella syscall nell'ELF ARM32 little endian e confronta i simboli di System.map. Per ripeterlo in locale sulle due build conservate, ciascuna con vmlinux, System.map e .config:

```sh
python3 -B check_elf.py OGGETTI_H3 OGGETTI_ARM926_BASE | cmp - elf.json
```

Entrambe instradano i numeri ARM 270 arm_fadvise64_64, 434 pidfd_open e 438 pidfd_getfd. Le note ELF di H3 coincidono con l'impronta ae6beb31 del riscontro sul NAS. La libc Buildroot 2.39 di p1 809b8018, SHA-256 e30f3a0e7476f722a283f638ecdbf8d40d1e822db6651d0bc8e1e10f30522a25, esporta i due pidfd in GLIBC_2.36 e posix_fadvise e posix_fadvise64 in GLIBC_2.4. Riscontro separato con readelf -Ws sul file /lib/libc.so.6 estratto in RAM dall'immagine locale. Verificare anche la libc effettivamente linkata nel test. Su ARM usare offset a 64 bit. posix_fadvise restituisce direttamente il codice di errore.

## Cosa garantisce la chiamata?

In [kernel/pid.c:668–768](https://github.com/gregkh/linux/blob/v6.12.119/kernel/pid.c#L668-L768), la verifica PTRACE_MODE_ATTACH_REALCREDS avviene al prelievo. Contano identità reali del chiamante, identità reali, effettive e salvate del destinatario, stato dumpable, namespace, capacità consentite e controlli di ricezione del file. Vedere kernel/ptrace.c, security/commoncap.c e fs/file.c. CONFIG_SECURITY disabilitato sulle due build non elimina i controlli comuni. Seccomp è compilato e una politica del processo può vietare la chiamata. Apertura del pidfd e presenza dei simboli non provano il permesso di duplicazione. Conservare il rifiuto e fermarsi.

- Solo figlio sintetico consenziente, senza client, lock o file estranei. Il pidfd stabilizza l'identità ottenuta, non riserva lo slot. Il figlio comunica l'apertura, attende il riscontro senza chiudere, duplicare, sostituire o fare exec. Verificare sul duplicato tipo regolare, sola lettura, dispositivo, inode e generazione logica concordata. fstat non distingue una riapertura dello stesso inode. Rifiutare i casi non dimostrabili e chiudere su ogni uscita, anche dopo timeout.
- Il duplicato è CLOEXEC ma trattiene l'oggetto e i relativi diritti. Condivide posizione, flag e stato f_ra. Non consumare dati né alterare la posizione. Anche un esito positivo non garantisce I/O. Un altro open dello stesso inode ha stato separato e cache condivisa.
- Lock POSIX classici legati al proprietario della tabella dei file. Il close può rilasciare quelli del ricevente sullo stesso inode, senza automaticamente eliminare quelli del figlio distinto. Lock OFD e flock possono durare più a lungo per effetto del riferimento aggiuntivo. Chiusura e flush possono avere effetti ulteriori (fs/open.c:1522–1547).
- Un mapping può sopravvivere al fd. La VMA conserva riferimenti, flag propri e fault, il consiglio sul file non equivale a madvise sulla VMA. Distinguere accesso mappato, read sul duplicato e nuova apertura con identica pagina già in cache.
- Su ext4 ordinario, mm/fadvise.c imposta SEQUENTIAL a due volte il limite BDI, senza comporre raddoppi. MD128 dà 256 KiB e MD512 dà 1.024 KiB. NORMAL riprende il BDI attuale, cancella RANDOM e NOREUSE e non azzera la storia. Non è un ripristino arbitrario dello stato precedente. Anche il solo test di ritorno richiede controllo della finestra effettiva.

Una connessione NFSv3 non riceve un descrittore del file server. Il worker usa nf_file direttamente. Su Lighttpd e client a pezzi una modifica potrebbe interessare altri consumatori. ReadyMedia può decidere sul proprio fd senza intermediari. Nessuna giustificazione per un supervisore che intervenga dall'esterno.

Nella replica guest READ-02 ammessa, MD512, le sei fasi riportano per fd_pages 128, 256, 128, 128, 256, 32 pagine. In fase 3 NORMAL ripristina il limite di 128 pagine ma il massimo osservato resta 256. La prova su mmap riguarda un mapping sintetico con la stessa apertura. Il controllo finale cambia inode. Non discrimina il riuso dello stesso slot sul medesimo inode e non autorizza un intervento su altri processi.
