# OPT-04 · controllo passivo SAT16

Da radice, eseguire `sh tools/opt-04/passive/test.sh`. Per aggiungere la
verifica statica ARM926 del decodificatore usare anche `ARM_CC` e `QEMU`
dal laboratorio. [mock.c](mock.c) sostituisce tutte le operazioni sul
dispositivo e su sysfs. Si usa solo un file di esclusione temporaneo,
un memfd e processi locali. L'uscita in caso di timeout viene anticipata
nel mock. La prova copre anche perdita del genitore, TERM, lock occupato,
descrittori ereditati, cambi di identità e risposte malformate.

Il riferimento per smartmontools 7.4 è il materiale SYS-01 in
`sys-01/web-storage-77/sat-adapter`, archivio sorgente `e9a61f64`.
atacmds.cpp 503–505 chiede Sector Count. scsiata.cpp 279–381 compone
il comando non-data SAT16 con CK_COND. ataprint.cpp 3362–3411 e il
classificatore di health.c determinano standby per 00/01 e spinning
per 41, 80–83 e FF. Errori, 40 e altre risposte restano incerti.
L'implementazione per H3 ammette il sottoinsieme positivo documentato da
libata. In particolare non tenta SG_IO v4, un secondo invio, né la
tolleranza per sense anomalo di scsiata.cpp 413.

Linux 6.12.119 in drivers/ata/libata-scsi.c 241–297, 968 e 1850–1855
restituisce il descrittore ATA quando è presente il taskfile. Nella
risposta attesa il descrittore inizia a 8, Error è a 11, Sector Count
a 13 e Status a 21. In drivers/scsi/scsi_ioctl.c 386–395 CHECK CONDITION
comporta `driver_status=8` e `info=1`. Il percorso HDIO_DRIVE_CMD usato
da storage-identify rimane distinto, con timeout 10 × HZ, cinque retry
e classificazione dei modi più ristretta.

Il kernel limita inferiormente SG_IO a 7 × HZ, secondo
drivers/scsi/scsi_ioctl.c 366–372 e include/linux/blkdev.h 786.
Il timeout del trasporto è 60 s come in smartmontools. Il limite
applicativo 4 + 1 s è imposto dal genitore. Un figlio bloccato nel kernel
può restare vivo dopo SIGKILL. Il lock dedicato esclude altri worker
nativi fino al suo rilascio, senza trattenere i file di staging o i lock
8 e 9. Questa esclusione non copre altri programmi. Le prove non dimostrano
la durata reale dell'errore nel kernel, il comportamento sul controller
7042, l'assenza di risvegli o la convenienza sul silicio.
