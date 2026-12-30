# OPT-03 · Percorso di recupero dei servizi

Esperimento offline sulla 1.91 N256. Quattro delta separati, applicabili a una copia con `patch -p1 --fuzz=0` e reversibili con `-R`. La verifica parte dai sorgenti esatti in [files.json](files.json). Nessun cambiamento a `revival-supervise`, alla cadenza, a Discovery o alle comunicazioni. Vedi [criteri del confronto](../SUPERVISION.md).

## Quale lavoro si evita?

| Wrapper | Riduzione attesa per un giro sano | Verifiche conservate |
|---|---:|---|
| [SMB](smb.patch) | 1 | Lock, stato LAN, proprietà del PID, eseguibile e indirizzo |
| [NFS](nfs.patch) | 3 | Lock, stato LAN, titolarità export, numero di thread, vita di rpcbind e rpc.mountd |
| [rTorrent](rt.patch) | 2 | Proprietà e modo della directory, lock, prova storage corrente, PID e generazione |
| [Observer](observer.patch) | 1 | Lock di gestione bloccante e tentativo sul lock del worker |

- Il solo `recover` evita `mkdir -p` se la directory esiste già e non è un link. In caso contrario rimane la gestione nativa. SMB e NFS eseguono il comando originale anche sui link. rTorrent e Observer li rifiutano prima. Restano tutti gli accessi ai lock. Il controllo della directory non certifica la stabilità del percorso in presenza di rinomine concorrenti.
- NFS legge il file testuale dei thread fino alla fine da un unico descrittore nella shell e mantiene il confronto numerico di BusyBox. Linux 6.12.119 in `fs/nfsd/nfsctl.c`, funzioni `nfsctl_transaction_read` e `write_threads`, prepara il numero decimale su prima lettura. `simple_transaction_read` in `fs/libfs.c` serve lo stesso risultato a blocchi. Restano da verificare sul kernel integrato eventuali errori di lettura e il costo delle chiamate più piccole.
- rTorrent usa direttamente la generazione già estratta dalla funzione `proc_start` in quel giro. Mantiene l'esclusione degli zombie e tutti i controlli del record. Gli altri percorsi continuano a ricevere lo stesso valore stampato.
- Si conservano i timeout, la semantica dei tentativi, i controlli esistenti sui listener e i percorsi di avvio e arresto. Nessun PID, indirizzo o esito di un giro è memorizzato per quello successivo.

## Come riprodurre le verifiche?

Da questo checkout Linux con Python 3, patch, BusyBox in `/bin/busybox` e flock eseguire dalla radice con utente ordinario e temporanei locali. Il [replay](replay.py) riusa la [fixture di supervisione](../supervision/fixture.py). Il [delta del mock](nfs-fixture.patch) adegua esclusivamente la funzione usata dal test di cambio indirizzo.

```sh
python3 -B tools/opt-03/recover/replay.py
```

Per ogni profilo i 74 casi del replay confrontano i codici di uscita attesi conservando lock e file sintetici. Il dispatcher è troncato prima di operazioni reali. Il codice 99 indica il raggiungimento del confine della simulazione. Il codice 3 comprende sia il caso sano sia rinvii previsti. Per distinguere i due si toglie anche il riferimento al proprietario prima di provocare i veti. Un controllo separato verifica l'attesa dell'Observer quando il lock di gestione è occupato. Le 78 prove di cambio indirizzo e gestione dei tentativi per profilo sono su host, con effetti di servizio simulati. Il numero di processi è misurato separatamente nella fixture di supervisione.

Facoltativamente fornire percorsi locali espliciti. Servono un'immagine ext4 già disponibile per la sola verifica `debugfs`, oppure qemu-arm e una radice con le librerie abbinate per ripetere i 74 casi nella shell ARM. Le due opzioni sono indipendenti. Nessuna compilazione. Si usano processi simulati per demoni, indirizzi, stato ed errori. Il lock usa flock host. QEMU user non riproduce il kernel o le latenze del dispositivo.

```sh
python3 -B tools/opt-03/recover/replay.py \
    --p1 "$P1_FILE" --qemu-arm "$QEMU_ARM" \
    --arm-root "$ARM_ROOT" --arm-busybox "$ARM_BUSYBOX" \
    --export "$NEW_PRIVATE_OUTPUT"
```

L'opzione facoltativa `--export` crea una nuova cartella privata con copie locali dei sette nomi di avvio, distinte in `ref` e `ram`, e il manifesto `pins.json`. Il basename seleziona il comportamento di SMB e NFS e distingue il gestore S53 dal worker rTorrent. L'export non installa nulla. Non sostituire i link originali. Nel simulatore il ritorno verifica i byte ricostruiti da ogni diff inverso. Il recupero dopo guasti del trasporto e l'invarianza del sistema in servizio richiedono riscontri indipendenti. I conteggi per giro restano distinti da una misura di CPU, banda o latenza sul NAS.
