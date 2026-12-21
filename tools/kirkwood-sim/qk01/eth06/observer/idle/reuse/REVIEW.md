# Riuso dei membri ATA per kernel-check

Verdetto di revisione su e08fad155df79cfed2047ac12942c120c614b9e2, F ee2409f e candidate/1.91 e7fc907. I tre riferimenti condividono i blob b42b6c0 di revival-storage-events e 216362f di storage-topology.sh. Il riuso senza rivalidazione cambia la semantica osservabile. Conservare una nuova verifica per ruolo immediatamente prima dei contatori.

## Motivazione

In buildroot/full-system/storage-events/revival-storage-events, FD8 serializza il campionatore degli eventi e lo stop (31,70–82), FD9 delimita la parte che usa l'identità di array e mount (96–108). storage-protection/storage-protection.c 1290–1307 e 1326–1327 chiama try_lock in generation.h 11–15, esclusivo non bloccante. Il lock RAID coordina i partecipanti come revival-raid-startup 20, revival-raid-read-write 278 e il campionatore della salute. Il monitor mdadm parte senza FD8 e FD9 (119–122). Un lock su un file in /run non congela lo stato MD, gli alias sysfs, diskseq o i nodi dev. Il diskseq dell'array identifica l'array e non sostituisce la coppia ruolo e generazione del disco.

Le linee 248–259 censiscono i dischi e scartano il secondo membro duplicato. Seguono identificazioni, lettura SMART dalla cache con ricontrollo diskseq condizionale 207–212, notifiche, aggiornamento delle tendenze e contatore ext4. Solo a scadenza, 285–295 ricostruiscono ciascun ruolo, anche se assente in precedenza. storage-policy/storage-topology.sh 86–116 controlla in_sync, link canonico del ruolo, SATA e non USB, nome e partizione primaria 3, rotational, alias sys/block, nodo a blocchi non symlink. Conservare soltanto diskseq non rileva una riassegnazione con il vecchio disco ancora presente. Conservare soltanto il percorso non rileva una sostituzione sullo stesso percorso. Il campione dei timeout viene associato al nome e a diskseq da changed_counter 169–186. Una chiave errata può produrre un incremento spurio o consumare una variazione. La linea 296 avanza il marcatore anche in assenza del ruolo. Il periodo configurabile è 1–60 minuti, predefinito 1 (storage-policy/maintenance.json e defaults.tsv). L'effetto osservato riguarda la telemetria dei timeout. Non è dimostrato un errore delle azioni di protezione o dei dati.

## Soluzione minima

Preservare la seconda risoluzione e sostituire la pipeline di validazione nome 95 con un case equivalente per i nomi kernel su LC_ALL=C. Il vantaggio atteso è l'eliminazione della pipeline e del grep per ogni percorso valido, senza stima di CPU. Un intervento condiviso richiede provare anche revival-storage-health 753–754 e storage-maintenance/revival-storage-maintenance 347, compreso il ramo registered e le partizioni non primarie. Se si limita il delta a events, si può mantenere ata_member e leggere direttamente diskseq e iotmo_cnt con IFS= read -r, gestendo esplicitamente apertura fallita, riga incompleta o valore invalido e mantenendo counter_value. La seconda risoluzione attuale lascia già una finestra di gara fra identità e lettura del contatore. Per rafforzarla valutare verifica finale di ruolo e diskseq prima di changed_counter e scarto in caso di divergenza. Questa modifica va qualificata separatamente.

## Riproduzione

Dalla radice con i due file originali e D impostata sulla directory di questa nota e DATA sulla directory degli allegati fix-v1.

    python3 -B "$D/mock.py" buildroot/full-system | cmp - "$DATA/report.tsv"
    python3 -B "$D/mock.py" buildroot/full-system busybox ash | cmp - "$DATA/report.tsv"

La prova usa solo file normali e symlink sotto una directory effimera accanto allo script. Estrae il corpo effettivo delle righe 156–167, 248–259 e 285–295 e usa la topologia con sostituzione di -b in -f come in test-storage-events.py. Il registratore sostituisce changed_counter e salva la tripla metrica, generazione, valore. Due lock esclusivi per istanza, con verifica del rifiuto di un'apertura concorrente. Le modifiche sintetiche sono interposte in modo deterministico. Sullo stabile e nelle 11 modifiche il case coincide col riferimento. Il riuso cieco diverge in tutte le modifiche, incluso 77:19 invece di 150:19 dopo sostituzione. Questa prova non misura la frequenza delle gare, non riproduce un vero hotplug e non dimostra atomicità.
