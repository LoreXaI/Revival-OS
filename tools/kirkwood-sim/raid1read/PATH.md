# RAID1-READ-01 · Quale precedente giustifica il confronto?

**Linux 6.12.119 su ARMv5TE.** Il confine utile è la domanda già presente.
Un selettore di replica può distribuire BIO disponibili, ma per anticipare dati
oltre il fronte serve il mapping del file. La prova locale usa il VFS su un
file sintetico e conserva la cache ordinaria.

## Dove si forma la richiesta?

- All'apertura `file_ra_state_init` copia le pagine del BDI. Con
  `POSIX_FADV_NORMAL` si può rileggere il limite del BDI,
  `SEQUENTIAL` lo raddoppia per il file aperto. Su NFSD il riuso della
  struttura file richiede attenzione. Il kit ferma i worker, avvia un
  nuovo servizio e rimonta fra profili.
- [mm/readahead.c](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c)
  distingue l'anticipo ordinario dal forzato. La richiesta ordinaria
  superiore a ra_pages può allargare il limite fino al minore fra la
  domanda e io_pages se quest'ultimo è maggiore della finestra. Una finestra
  già più grande di io_pages può produrre più BIO. Su file idonei il
  WILLNEED di [mm/fadvise.c](https://github.com/gregkh/linux/blob/v6.12.119/mm/fadvise.c)
  arriva a force_page_cache_ra, che limita ciascuna chiamata al maggiore
  fra io_pages e ra_pages e procede a pezzi di massimo 2 MiB.
  La disponibilità asincrona delle pagine resta da verificare.
- La READ di 256 KiB non impone quella taglia a filemap.
  [NFSD](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/vfs.c)
  può usare splice con pipe interna da 16 pagine. Il client può formare
  altre READ prima del completamento dell'applicazione. Due worker, accessi
  interlacciati, cache e discontinuità fisiche possono perdere la consecutività
  vista da MD. Una ripartizione non ne identifica da sola la causa.
- [ext4](https://github.com/gregkh/linux/blob/v6.12.119/fs/ext4/readpage.c)
  forma BIO su blocchi mappati, salta i buchi e chiude le discontinuità.
  Plug e fusioni possono cambiare il numero delle richieste. RAID1 usa
  `mddev_stack_rdev_limits` e `queue_limits_set`. In
  [blk_apply_bdi_limits](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-settings.c)
  il minimo di ra_pages è il massimo fra valore preesistente, due volte
  io_opt in pagine e minimo di sistema. io_pages deriva da max_sectors.
  La configurazione di anticipo del BDI sottostante non si somma a quella
  di md0. Il clone inviato al membro con submit_bio_noacct non riapre un file.
- Il limite di 64 MiB della barriera MD resta invariato. Ogni decisione
  riguarda un BIO già formato. Segmenti e limiti di richiesta, scheduler
  di blocco effettivo, SCSI, libata e
  [sata_mv](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c)
  intervengono successivamente. Una richiesta contabilizzata non prova
  un comando NCQ, una transazione PCIe o una IRQ. Il guest usa SCSI emulato.
  Sulla piattaforma fisica vanno rilevati scheduler attivo e contatori del
  7042, senza dedurli dal guest.

## Perché due regioni adiacenti possono essere una cattiva scelta?

[Linux MD, 2012](https://github.com/torvalds/linux/commit/12cee5a8a29e7263e39953f1d941f723c617ca5f)
documenta un incremento superiore al 30% su SSD e conserva l'aggregazione
su rotazionali. Non fornisce una curva HDD per regioni di parecchi MiB.
La [correzione 2024](https://github.com/torvalds/linux/commit/257ac239ffcfd097a9a0732bf5095fb00164f334)
recupera la scelta del disco inattivo persa con failfast. La
[fattorizzazione](https://github.com/torvalds/linux/commit/0091c5a269eca7ab0e057c3083804daed9997f08)
distingue la preferenza sequenziale dalle distanze e dal carico.
La [proposta successiva per dischi non rotazionali](https://lists.openwall.net/linux-kernel/2026/08/18/450)
riguarda anche i pareggi. Non si può applicarne automaticamente il risultato
a HDD né considerarla parte del kernel provato.

Il [round robin Btrfs](https://github.com/torvalds/linux/commit/6d7a9154955e50c0b991063c65f86ab24796754e)
propone 256 KiB di default. Cambiare dopo un volume letto e selezionare
sul primo LBA del BIO sono operazioni diverse. I
[benchmark Btrfs](https://gist.github.com/kakra/ce99896e5915f9b26d13c5637f56ff37)
mescolano profondità e parallelismi diversi. Le tabelle generate non
contribuiscono alla calibrazione. Il
[controesempio gmirror](https://lists.freebsd.org/pipermail/freebsd-stable/2006-October/030061.html)
motiva un controllo di domanda insufficiente. La
[discussione TrueNAS](https://forums.truenas.com/t/bad-smb-write-read-performance-with-4-drives-in-2x-mirror-configuration-raid10/14223?page=5)
non è un confronto appaiato sulla nostra topologia.

In [OpenZFS 2.3.4](https://github.com/openzfs/zfs/blob/zfs-2.3.4/module/zfs/vdev_mirror.c)
il carico parte da vdev_queue_length e dall'ultimo offset. Per HDD,
il caso consecutivo aggiunge zero, una distanza non nulla sotto 1 MiB
aggiunge la metà intera di 5, altrimenti 5. Per SSD le penalità sono
0 o 1. I pending di MD non sono la stessa unità. In
[zfetch](https://github.com/openzfs/zfs/blob/zfs-2.3.4/module/zfs/dmu_zfetch.c)
la distanza cresce dalla domanda, raddoppia nella prima fase e aumenta
di un ottavo su ulteriore necessità, entro il massimo. Il limite
di circa 1/16 della capacità ARC frena la crescita rapida in presenza
di molte anticipazioni attive. Non è una quota da riservare in Linux.
La simulazione usa solo ipotesi indipendenti. Nessun codice CDDL
è importato nel modulo GPL.
