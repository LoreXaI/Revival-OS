# Ricezione TCP controllata per F1

`rx-sink.c` riceve una singola fixture su TCP. Serve a misurare il percorso RX senza includere la cifratura SSH nella finestra. Si usa solo nel banco isolato RC-INT-01 e resta fuori dall'immagine.

```sh
cc -O2 -Wall -Wextra -Werror -fstack-protector-strong \
  -D_FORTIFY_SOURCE=2 rx-sink.c -o /percorso/privato/rx-sink
```

Per ARM usa il compilatore della build in prova e registra l'impronta dell'eseguibile. B0 avvia il ricevitore in una nuova directory privata `0700` su tmpfs, con memoria disponibile verificata prima di riservare la fixture. La porta deve essere dedicata al banco. Gli argomenti sono IPv4 di destinazione sul NAS, IPv4 del client atteso, porta e numero intero di byte. L'endpoint accetta una sola connessione dal peer, entro 120 s. Conserva fino a 128 MiB di dati sintetici nel file esclusivo `received.bin`. Il file rimane nella directory del banco per la verifica e la pulizia da parte di B0.

Il ricevitore stampa `READY` dopo riserva e bind. Acquisisci gli estremi dei contatori dopo quel segnale e dopo la chiusura del trasferimento. Soltanto dopo gli estremi confronta SHA-256 lato client e NAS. `COMPLETE` certifica la lunghezza esatta dopo EOF. Una chiusura anticipata, dati oltre la lunghezza prevista o un arresto del guardiano rendono la finestra incompleta. Conserva stato e prefisso osservabile prima della pulizia. Misura il delta del contatore MAC per classe di frame nell'intervallo. La taglia delle scritture del client descrive il carico offerto.

La verifica offline ha compilato con `-Werror` su host e ARM. Su ARM926 emulato il trasferimento loopback con lunghezza corretta ha verificato il contenuto e le due prove con lunghezza inferiore e superiore hanno restituito errore. Il bench usa i suoi carichi e le sue soglie sul TS-419P+.
