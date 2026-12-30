# RAID1-READ-01 · Selezione per regione del volume

Prototipo RR-LBA spento all'avvio, candidata a6c926c, Metodo 1.1 main cde24dfb. Solo raid1.c dopo LDMIA-U. Riproduzione con Linux 6.12.119 dopo 0009 o 0011 e checkout candidato.

```sh
python3 -B verify.py "$LINUX" "$CANDIDATE" > replay.json
cmp replay.json static.json
python3 -B host.py "$LINUX" "$CANDIDATE" > replay.txt
cmp replay.txt host.txt
```

Controllo SHA, applicazione e ritorno, identità del sorgente tolto il punto di scelta. Host C estrae read_balance, raid1_region_disk, rdev_readable e rdev_in_recovery. 4.563 decisioni, primitive e selettori nativi simulati. Nessuna prova fisica o di concorrenza implicita.

raid1.c:714–891 conserva l'HDD sequenziale, riconosciuto da next_seq_sect in emissione oppure head_position al completamento. Solo Nonrot può cercare altro disco idle raggiunto l'ottimo positivo bdev_io_opt dalla seq_start. Altrimenti fuori sequenza preferisce pendenti minimi se zero o array con Nonrot, distanza minima su soli HDD occupati. [Li](https://github.com/torvalds/linux/commit/12cee5a8a29e7263e39953f1d941f723c617ca5f) riferisce oltre 30% su SSD, esempio ottimo 16 e richieste 32 KiB, nessun confronto HDD quantificato. [Correzione failfast](https://github.com/torvalds/linux/commit/257ac239ffcfd097a9a0732bf5095fb00164f334) ripristina la ricerca del disco idle penalizzando i pendenti, [riordino](https://github.com/torvalds/linux/commit/0091c5a269eca7ab0e057c3083804daed9997f08) separa gli helper. [Concorrenza head_position](https://github.com/torvalds/linux/commit/601d3c21b2e26b676cc67ae8804e991bbbcd4507) oltre la base congelata.

Solo md0 9:0, /sys/module/raid1/parameters/read_region_kb uint 0600, potenze di due 128..32768 KiB. Primo settore MD del BIO, nessun taglio salvo barriere native 64 MiB ed errori. Regione 128 con BIO regolari da 256 KiB a partire da zero concentra tutto sul primo disco. Con 1024 distribuzione pari, simultaneità da misurare.

Si preservano precedenza resync, retry anche divisi, badblock, WriteMostly, aggiornamento unico dei pendenti e rilascio barriera. active_io protegge invio e sospensione, RCU conta fino a tre membri. Il controllo dei flag è istantaneo, guasti successivi restano ai percorsi nativi. Possibile risveglio del secondo HDD anche per letture brevi. Drenare, riportare a zero e rileggere prima di riutilizzare md0. Verificare in guest errori, riaggiunta e check prima di qualunque promozione.
