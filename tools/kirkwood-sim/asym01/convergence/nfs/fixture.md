# Quale prova NFS può distinguere copia e cessione?

Piano per A e B, subordinato alla verifica di integrità. Conservare
NFS-04 come controllo di riscrittura. Iniziare dal solo prefisso sul client
già autorizzato nel prossimo turno. Su mount nuovo, NFSv3 TCP AUTH_SYS,
N256 e due worker, isolare una WRITE completa con offset zero. Richiedere
una sola operazione, una sola trasmissione, zero timeout, 262.144 B utili
e nessuna altra scrittura. Verificare il formato del client. Con un marker
di quattro byte incluso nei byte inviati da mountstats, nessun padding e
nessun altro corpo, sottrarre 262.148 B. L'ipotesi XDR 128 B predice
262.276 B. In mancanza di queste condizioni conservare solo la media.
Per la conferma diretta contare nel guest o firmware diagnostico dedicato
l'offset effettivo dopo la decodifica riuscita, senza registrare i dati.
Mai usare la previsione per autorizzare la scrittura.

Dopo consenso operativo, riutilizzare la custodia di NFS-04, peer unico,
export temporaneo isolato, sync, secure, all_squash, radice 0550, niente
CREATE remoto. Usare file sintetici 0600 del solo UID previsto. Preparare
localmente a client smontato. Dosi uguali da 16 MiB + 37 B o maggiori solo
se sostenibili. Usare pattern distinti, stessi buffer e percorso. Per ogni
fase registrare occupazione prima e dopo, byte, trasmissioni, COMMIT,
fsync, close, CPU globale e per worker, code, latenza e cessione per RPC.

| Stato iniziale | Operazione e discriminante |
|---|---|
| Inode nuovo | File locale di taglia zero, prima WRITE remota |
| Troncato | Stesso inode dopo smontaggio e troncamento a zero |
| Estensione | Prefisso persistito di 256 KiB, append a offset esplicito |
| Sovrascritto | Intera dose preallocata e popolata come NFS-04 |
| Sparso | Dimensione logica completa, nessuna pagina popolata |
| Misto | Prima pagina di ogni RPC presente, 63 successive assenti |
| Disallineato | Offset 1, sentinelle integre ai lati e coda corta |
| Interrotto | Fermarsi dopo prefisso confermato, chiudere, rimontare, riprendere |

Il limite EOF di ext4 esclude buchi interni e sovrascritture anche dopo
evizione. Distinguere le pagine assenti da quelle effettivamente nuove
nel filesystem. Separare primo invio da regime. Confrontare prima REF,
20, 21, 22 e 23 su tmpfs, poi 20 e 25 su ext4 in un lotto indipendente
solo dopo le prove di guasto. Invertire l'ordine e conservare la
dispersione A/A. Scartare il beneficio se il costo ricompare a fsync,
nel reintegro, in writeback o nel servizio concorrente. Controllare i
dati attraverso letture indipendenti dopo smontaggio e rimontaggio.
Stop al primo errore inatteso, conservare gli esiti indipendenti,
ritirare export temporaneo e ripristinare servizio e limiti originari.

Prima di qualsiasi prova con dati persistenti richiedere su immagini
sacrificabili collisione reale, reader e mmap concorrenti, truncate,
quota e spazio esauriti, errore di journal e writeback, fallimento
dell'allocazione di riserva, write_end negativo e corto, riavvio e
controllo post-recovery. Nessuna di queste prove si esegue sul NAS operativo.
