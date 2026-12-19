# Ripetere le letture SMB della serie U

Questo strumento misura un singolo download dal client. Il coordinatore del banco prepara i file, controlla il volume, applica il carico concorrente e raccoglie i contatori del NAS. Il monitor non avvia né interrompe manutenzioni. Conservare separatamente i risultati delle diverse implementazioni client, dei profili server e dei carichi.

## Preparazione

Usare una share di laboratorio in sola lettura con credenziali effimere. Per il confronto con la qualifica preparare `smb-data` da 805306368 byte interamente a zero e un altro file per NFS. Usare un disco locale abbastanza veloce e capiente come `TMPDIR`. Verificare in anticipo configurazione del server, protezioni, stato del RAID, spazio disponibile e identità del volume. Le prove fisiche richiedono anche i contatori disco. La sola dimensione del file non dimostra l'assenza di dati in cache.

## smbclient

Impostare `SHARE` nel formato `//host/share` e `AUTH` sul percorso di un file di autenticazione di smbclient di proprietà dell'operatore, con permessi `0600`. Eseguire i comandi dalla directory di questo documento. Con `--client` si può indicare il percorso dell'eseguibile.

```sh
python3 -B -m unittest -v test_monitor_smb
smbclient --version
python3 -B monitor_smb.py --share "$SHARE" --auth "$AUTH" \
    --fixture smb-data --bytes 805306368 --zero --seconds 65 >> finestre.jsonl
python3 -B monitor_smb.py --share "$SHARE" --auth "$AUTH" \
    --fixture smb-data --bytes 805306368 --zero --seconds 360 >> copie.jsonl
```

Le due invocazioni esemplificano una finestra di 65 secondi e una copia intera isolata, da eseguire separatamente con RAID inattivo. Il limite di 360 secondi riguarda il banco. La riga di comando di smbclient non imposta il timeout del protocollo né `iosize`. Ogni tentativo apre una nuova sessione, richiede cifratura e imposta SMB 3.1.1 come minimo. I test unitari non richiedono rete o account.

Conservare il JSON anche per uscite diverse da zero. Soltanto `complete` produce codice zero e richiede uscita regolare, dimensione osservata entro la scadenza e SHA-256 integrale corretto. `bench_cutoff` indica la scadenza del banco, `interrupted` l'interruzione tramite segnale e `protocol_timeout` un'uscita in errore con diagnostica di timeout. La causa lato server richiede verifiche separate. Con `--zero` si verifica anche il prefisso locale dopo l'arresto. Con `--sha256` al posto di `--zero` il digest atteso vale solo per il file intero e un prefisso resta senza verifica.

- `progress` contiene le sole crescite del file locale osservate ogni 100 ms con orologio monotono. `first_progress_s` misura il tempo dall'avvio al primo incremento osservato. Il primo byte sulla rete e l'istante del primo READ restano distinti.
- `max_between_progress_s` considera esclusivamente intervalli fra incrementi. Vale `null` con meno di due incrementi. `pauses_over_s` applica soglie strette oltre 2, 5 e 10 secondi. `per_active_minute` usa il tempo osservato del processo.
- `terminal_s` misura il tratto dall'ultimo avanzamento alla fine dell'osservazione, oppure l'intera durata senza incrementi. `post_exit_s` è il tempo residuo fino alla scadenza pianificata quando il processo è già uscito.
- `delivered_bytes` esclude gli incrementi osservati dopo la scadenza. `local_bytes` indica quanti byte sono rimasti dopo l'arresto. `mib_s` usa la durata osservata del processo. `window_mib_s` divide per la durata pianificata e serve per confrontare finestre di pari durata.

## Linux CIFS nativo

Usare un client dedicato con kernel Linux e `cifs-utils`, un punto di mount vuoto e una destinazione locale nuova. Per il mount usare un file temporaneo `CIFS_AUTH` nel formato di mount.cifs, con campi `username=` e `password=`, accessibile al solo operatore. Evitare di pubblicare l'output grezzo del mount. Lo script seguente controlla il dialetto, la cifratura e la sola lettura senza stampare identità o indirizzi. Eseguirlo con le autorizzazioni necessarie per il mount sul client di laboratorio.

```sh
set -eu
uname -r
mount.cifs -V
test ! -e "$DEST"
mount.cifs "$SHARE" "$MOUNT" -o "ro,vers=3.1.1,seal,credentials=$CIFS_AUTH"
trap 'umount "$MOUNT"' EXIT
findmnt --mountpoint "$MOUNT" -nr -t cifs -o OPTIONS |
    awk '{ s="," $0 ","; if (s ~ /,vers=3[.]1[.]1,/ && s ~ /,seal,/ && s ~ /,ro,/) ok=1 }
         END { exit !ok }'
cp "$MOUNT/smb-data" "$DEST"
test "$(stat -c %s "$DEST")" = 805306368
test "$(sha256sum "$DEST" | cut -d' ' -f1)" = \
     "$(head -c 805306368 /dev/zero | sha256sum | cut -d' ' -f1)"
```

Per le finestre a tempo avviare il campionamento del file di destinazione insieme al processo `cp`. Applicare le stesse definizioni di avanzamento e scadenza e verificare separatamente il prefisso. Misurare il mount prima della copia. In una VM tenere separati anche avvio del guest, durata del trasferimento e finestra comune sul banco. La procedura di copia intera qui sopra verifica interoperabilità e contenuto. Per la stabilità durante check servono anche il carico concorrente e la sorveglianza del NAS.

### Contare i READ effettivi nel client CIFS

Su un client dedicato con una sola share e un solo lettore, acquisire la differenza di `Reads`, letture fallite e `Bytes read` in `/proc/fs/cifs/Stats` prima e dopo la copia. Leggere a mount già stabilito. Conservare il numero di rinnovi della sessione e l’eventuale interruzione, che possono invalidare l'attribuzione. Le statistiche globali restano intatte.

Per misurare anche le dimensioni, usare una replica diagnostica in un guest effimero con tracefs. Verificare i formati del kernel guest e abilitare solo gli eventi `cifs/smb3_read_enter`, `smb3_read_done`, `smb3_read_err` e gli equivalenti `smb3_cmd_*` con filtro `cmd == 8`. Conservare timestamp, dimensioni e coppie richiesta-risposta, scartando identificativi della sessione dal rapporto. Controllare perdite del buffer e richieste ancora in corso alla fine della finestra. Ripetere infine la misura prestazionale senza tracing.

Su un guest Linux 7.0.0-48 senza NIC, una copia CIFS cifrata da 8 MiB verso un server ksmbd su loopback ha registrato cinque READ con integrità verificata e un solo incremento osservato di `cp`. C’erano fino a due richieste in corso, per 6 MiB logici richiesti. Questa prova verifica l’osservabilità del client Linux. I dati non misurano il TS-419P+, `smbclient` o il piano dei crediti SMB.

## Misura fisica con il client CIFS in VM

Il [registro CIFS della r3](../smb-server-data/physical-cifs-r3.json) riguarda il TS-419P+ sulla LAN. Il client è Linux x86-64 7.0.0-48-generic, `cifs-utils` 7.4 e `cp` di BusyBox in una VM QEMU/KVM 10.2.1 con due CPU virtuali, 2560 MiB di RAM e rete SLIRP. Ogni tentativo parte con un guest nuovo. Le credenziali sintetiche transitano nella RAM del guest. La procedura verifica `ro`, `vers=3.1.1` e `seal` nel mount effettivo. Gli elenchi concorrenti usano sessioni separate di smbclient 4.23.6. I dati del guest non descrivono Windows o un client Linux installato direttamente sul PC.

Nel JSON, `boot_s` e `mount_s` precedono la copia e `copy_start_s` misura il tempo dall'avvio della VM all'inizio di `cp`. Un osservatore nel guest campiona la dimensione in RAM ogni 100 ms con `CLOCK_MONOTONIC`. Il tempo `first_progress_s` e le pause fra incrementi sono riferiti alla copia. `first_host_progress_s` include anche l'avvio del guest e il mount. I valori di `attempts` si riferiscono alla finestra di copia del guest, mentre `smb_bytes` e `smb_mib_s` usano soltanto gli incrementi osservati sul PC nei 65 secondi comuni agli altri servizi. I due conteggi possono differire. Il digest riguarda l'intero contenuto locale dopo l'arresto. La durata del campionamento disco e RAID è indicata separatamente da `sampled_s`.

Il primo avvio del coordinatore HTTPS con Python 3.14.4 si è fermato alla verifica del certificato per assenza di Authority Key Identifier, prima del mount e di qualunque tentativo SMB. Il banco ha poi usato Python 3.12.14, come la serie smbclient, con la stessa CA e verifica TLS attiva.
