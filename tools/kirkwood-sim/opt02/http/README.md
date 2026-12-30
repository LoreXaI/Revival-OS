# HTTP-ALIGN · Lighttpd e ReadyMedia

Il prototipo modifica soltanto il budget del primo turno Linux di Lighttpd 1.4.81. Su 4 MiB la lettura del file parte con 258.048 byte dopo 253 di intestazioni. Il resto del turno è ceduto. I 15 turni successivi trasferiscono 262.144 byte ciascuno, l’ultimo 4.096 byte. Controllo e variante effettuano entrambi 17 sendfile positivi e 16 epoll_wait fra il primo e l’ultimo. Il costo CPU sul Kirkwood resta ignoto. Conservare il riferimento per la distribuzione.

## Che cosa cambia?

Il limite corrente vale 262.144 byte per turno. Nel [ciclo Linux](https://github.com/lighttpd/lighttpd1.4/blob/lighttpd-1.4.81/src/network_write.c) un semplice taglio della singola sendfile consentirebbe di spendere subito il residuo in un’altra chiamata. HTTP-ALIGN accorcia invece il budget prima di percorrere la coda. La contabilità usa i byte effettivamente inviati. Il [chiamante](https://github.com/lighttpd/lighttpd1.4/blob/lighttpd-1.4.81/src/connections.c) conserva gestione della scrivibilità e limiti di traffico.

Vincoli della prova su Kirkwood con pagine da 4 KiB e MAX_WRITE_LIMIT potenza di due. Occorrono budget pieno, un blocco memoria iniziale da 1–4095 B e un singolo blocco file finale, permanente, da almeno 1 MiB, entrambi con offset zero. Si conserva il comportamento originale quando la riduzione richiederebbe un ulteriore turno a consumatore ideale. La selezione riguarda la forma della coda. Può includere un intervallo da offset zero. HTTPS e le configurazioni della dashboard sono fuori prova. Per il ritorno omettere la patch.

## Misure e modello

QEMU user ARM926 con syscall tracciate e socket TCP locale. Il binario P1 in 8c18797 è identico al controllo storico P4, SHA-256 4cfff76c5b639a36b73c002f2215ddd9ec814dfecb983293c7bfb8b8bd75cbf3. REF e ALT sono compilazioni minimali appaiate con GCC Bootlin, senza TLS, distinte dalla build installata. Ripetizione in due directory di compilazione con ELF differenti. L'estratto conserva la seconda esecuzione, con le build principali usate per la consegna guest e i due eseguibili diagnostici con fault.c ricompilati separatamente. Le tracce integrali restano private, con digest in report.json. Il tempo dei processi sotto osservazione non misura il servizio.

| GET da 4 MiB | Riferimenti a pagine | P16 | P32 | P64 | P128 | Chiamate minime al socket |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| REF e P1 | 1040 | 80 | 48 | 32 | 17 | 80 |
| ALT | 1024 | 65 | 33 | 17 | 17 | 65 |
| Primo invio limitato a 8191 B, REF e ALT | 1040 | 80 | 48 | 32 | 17 | 80 |

La tabella applica la geometria di Linux 6.12.119 alla sequenza delle lunghezze restituite. Per ciascuna syscall si contano le pagine coinvolte, includendo la frazione iniziale, e si arrotonda in alto per gli slot della pipe o i 16 vettori di splice_to_socket. Valori minimi condizionati a riferimenti da 4 KiB e passaggi pieni per file regolari senza buchi. Nessuna osservazione del kernel guest o delle richieste SATA da questa tabella. Non usare il modello dei vettori TCP per l'attore NFSD.

Superati 8 controlli per ognuno dei 3 ELF ordinari, più 4 per ciascuna build appaiata collegata al solo iniettore diagnostico. Confronto byte per byte, file intero e dispari, oggetto da 2067 B assorbito in writev, coda da 4 MiB meno 1024 B con 16 invii in entrambe, Range 206 con offset 123, due GET sulla stessa connessione, lettore ritardato di 40 ms, chiusura dopo 4096 B verificati e seconda richiesta. Iniezioni alla prima chiamata tramite --wrap in eseguibili di test separati. EINVAL osserva preadv e write da 16 KiB, poi ritorna a sendfile. EAGAIN ed EINTR ripartono con un turno intero. Il risultato corto di 8191 B annulla il vantaggio geometrico. La prova non garantisce il riallineamento dopo blocco reale. Due tentativi preliminari esclusi prima delle serie complete per copia di P1 non eseguibile e assunzione errata di sendfile per un oggetto piccolo.

ReadyMedia 1.3.3, riuso del [test MC-13](https://github.com/LoreXaI/Revival-OS/tree/e98548be4e43eae0ed06e000da2d0bc001abbd37/tools/opt-01/c/media) su upnphttp.c SHA-256 18475d6bcd5e60193722a0751395f4d4817658e6e8a2a453c0e4d36812c6bcb7. Riprodotte 16 righe identiche comprese le 8 del riferimento. Il ciclo originale send_file usa fino a 2147483647 B, con ripiego da 65536 B su EOVERFLOW o EINVAL. Un solo invio positivo nel caso intero da 4 MiB. Test del corpo originale su socket locale, secondo lettore, Range, seek, interruzione e EINVAL. Non copre selezione dei chiamanti del demone e scanner SQLite. Il prototipo MC-13 resta escluso.

## Riproduzione

Dalla cartella dell'estratto, con PATHS uguale a wiki/docs/testing/evidence/eth06/paths-88-v1/paths.json sul ramo simulatore, revisione 8e61ed1.

~~~sh
sha256sum -c SHA256SUMS
python3 -B geometry.py "$PATHS" report.json stream.txt | cmp - summary.json
python3 -B policy_test.py
~~~

policy_test.py compila con il compilatore locale il frammento di budget estratto dalla patch. Verifica gli importi inferiori al limite e tutte le possibili code per sette lunghezze di intestazioni su file di 16 GiB. La prova delle code riguarda soltanto consumatori ideali.

Per la rigenerazione facoltativa usare una cartella nuova SCRATCH, CC assoluto arm-linux-gcc, QEMU assoluto qemu-arm e ROOT sysroot ARM contenente il binario P1 eseguibile, il loader e le librerie abbinate. Esportare CC. Preparare l'archivio lighttpd-1.4.81.tar.xz nella nuova cartella per lavorare offline. Se assente, build.sh recupera la sorgente ufficiale e ne verifica l'impronta Buildroot 2025.02.20.

~~~sh
cp build.sh HTTP-ALIGN.patch fault.c "$SCRATCH/"
(cd "$SCRATCH" && bash build.sh)
python3 -B check.py "$ROOT" "$QEMU" "$SCRATCH" "$SCRATCH/traces"
python3 -B geometry.py "$PATHS" "$SCRATCH/traces/report.json" stream.txt
~~~

Il listener isolato su loopback viene ritirato dopo ogni caso. Pin degli ELF e delle tracce, lunghezze delle intestazioni e conteggio degli eventi dipendono anche da directory di build, metadati dei file, ambiente e tempi. La riduzione richiede la forma attesa nelle prove ideali e mantiene i controesempi separati.
