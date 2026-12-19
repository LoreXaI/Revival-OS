# S2 · Copie nelle risposte SMB cifrate della r4

**Il prototipo elimina due copie integrali nel livello vettoriale per un READ pieno.** La prova riguarda le librerie ARM della r4 in QEMU e dati sintetici. Il beneficio in CPU e latenza richiede il Kirkwood. Il codice resta confinato al listener privato del banco.

## Misure e limiti

[Contatori verificati](summary.csv) per 8.388.608 B utili e 80 B di intestazioni. Nel solo [eseguibile sintetico ARM](check-samba.c) un osservatore conta le chiamate a `memcpy` che leggono o scrivono un intero vettore della risposta e le dimensioni richieste a `gnutls_realloc`. L'osservatore è escluso dalla libreria caricata nel listener.

| Percorso TX | Raccolta e ridistribuzione | Spazio di lavoro osservato | Lotti logici | Chiamate encrypt |
| --- | ---: | ---: | ---: | ---: |
| GnuTLS r4 | 8.388.688 + 8.388.688 B | 8.388.736 B | — | — |
| Replica strumentata | 8.388.688 + 8.388.688 B | 8.388.736 B | — | 1 |
| Nettle 96 KiB | 0 B | 232 B | 86 | 88 |
| Nettle 128 KiB | 0 B | 232 B | 65 | 67 |
| Nettle 64 KiB | 0 B | 232 B | 129 | 131 |
| Nettle 32 KiB | 0 B | 232 B | 257 | 259 |

GnuTLS e la replica richiedono nell'ordine 32 B per i dati associati, 8.388.688 B per il messaggio e la crescita dello stesso temporaneo a 8.388.704 B per il tag. Il massimo logico somma il temporaneo finale e i 32 B ancora vivi. Le tre richieste non implicano tre allocazioni contemporanee. La contabilità esclude spostamenti interni di realloc, stack generale, handle, stato interno del provider GnuTLS e trasferimenti tra kernel e spazio utente. Per Nettle conta il contesto locale da 216 B e un blocco da 16 B. I numeri non misurano il picco RSS. Il percorso VFS e il successivo invio al socket restano invariati.

## Proprietà e durata

- [AIO](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_aio.c#L351-L435) alloca il buffer privato con `data_blob_talloc` per la lunghezza richiesta e attende il completamento del pread. [Il percorso sincrono](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L597-L687) usa una propria allocazione. La risposta conserva i byte effettivamente letti e trasferisce il buffer alla richiesta con `talloc_steal`. Il cursore lavora sulla memoria di risposta scrivibile, senza mappare pagine della cache.
- Samba possiede intestazione SMB2 da 64 B, corpo da 16 B, dati e transform da 52 B. [Il server](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L3660-L3903) prepara nonce e crediti prima della cifratura e accoda la memoria della richiesta dopo il successo. [La funzione originale](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c#L656-L788) valida la chiave, inizializza il proprio handle, imposta dimensione e flag, passa il nonce di 11 B e i 32 B associati e copia il tag di 16 B solo al successo.
- [L'interposizione](tx.c) è specifica di questa build. Usa la definizione estratta dall'[header Samba](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.h), controlli statici ARM e simboli versionati. Il puntatore alla chiamata attiva è locale al thread e ripristinato al ritorno sincrono. Ogni operazione crea il proprio contesto Nettle e lo cancella con `explicit_bzero`. Non esiste una tabella persistente delle chiavi. Un aggiornamento della build richiede nuova verifica dell'ABI.
- La variante ammette solo AES-128-CCM fuori dalla modalità FIPS, handle e vettori della stessa chiamata, una risposta READ riuscita senza padding né sovrapposizioni e oltre 131.072 B di messaggio. Massimo 8 MiB di dati. Controlli, forme diverse, transform con più risposte e risposte piccole seguono GnuTLS. Il filtro considera la forma del transform che riceve, inclusi i READ ritardati che Samba emette come risposta separata. RX e firma rimangono nel codice originale.
- [Il cursore](stream.h) usa l'API incrementale standard verificata [con i vettori RFC](../provider/README.md). Imposta una sola lunghezza totale, aggiorna i dati associati una volta, cifra sul posto e produce un solo tag. Divide i lotti ai confini dei vettori, da cui due chiamate in più per le intestazioni. Solo un blocco a cavallo di vettori richiede un passaggio nel temporaneo da 16 B. Nella forma ammessa entrambe le intestazioni sono multiple di 16 B.
- Dopo la validazione le funzioni CCM di Nettle sono sincrone e senza codice di errore. I guasti simulati interrompono il cursore prima del lotto indicato. Dopo un errore il messaggio può contenere dati parzialmente trasformati. Il codice propaga l'errore senza ripresa né fallback. Samba esce prima dell'accodamento e [il chiamante termina la connessione](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L175-L182). I test di libreria verificano l'errore e il tag intatto. Disconnessione sulla rete e riconnessione richiedono il banco.

## Riproduzione offline

Impostare percorsi assoluti. Usare una directory nuova senza spazi per `O`. Il test apre l'immagine in sola lettura. Non pubblicare la directory prodotta, che contiene anche librerie estratte. La build verificata usa GCC 13.3.0 ARM EABI soft-float, QEMU 10.2.1 ARM926, GCC host 15.2.0 e gli header Ubuntu di Nettle 3.10.2 e GnuTLS 3.8.12 per le API pubbliche comuni. Le librerie ARM effettive sono quelle della r4. [build.sh](build.sh) ne controlla i digest.

```sh
sha256sum -c SHA256SUMS
export R4_ROOT="$r4/candidate.ext4" O="$out/tx-replay"
export SMB_HEADER="$samba42211/libcli/smb/smb2_signing.h"
export HEADERS="$headers/usr/include" CC="$toolchain/bin/arm-linux-gcc"
export QEMU="$qemu/bin/qemu-arm"
bash verify.sh
cmp summary.csv "$O/summary.csv"
(cd "$O" && sha256sum tx-buffers.arm.so)
```

SHA-256 di `tx-buffers.arm.so` usata per il banco e ricostruita con [verify.sh](verify.sh) è `c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd`.

[Host con ASan e UBSan](check.c) verifica 88 casi con puntatori disallineati, vettori vuoti e blocchi spezzati, estremi intorno a 0 e 16 B, 32/64/96/128 KiB, 8 MiB e 8 MiB + 80 B. Verifica anche due thread, fork tra operazioni, forme escluse e guasti al primo, intermedio e ultimo lotto. [ARM](check-samba.c) usa le vere funzioni TX e RX Samba, confronta testo cifrato e tag con GnuTLS e controlla il rifiuto di tag e dati alterati. L'eseguibile separato con guasti forza tre errori in Samba e poi completa le operazioni successive. La libreria del banco esclude il codice di iniezione. QEMU non usa AF_ALG.

## Interfaccia del listener privato

Verificare immagine, eseguibile e dipendenze come in `verify.sh` e `build.sh`. Limitare l'ambiente al figlio del supervisore del banco. Impostare `LD_PRELOAD` nell'ordine `aead-timing.so:tx-buffers.so` con percorsi assoluti per comporre la sonda esterna. Per il confronto pulito caricare solo la seconda libreria e omettere entrambi i log. Nessun cambio globale.

- `REVIVAL_SMB_TX=stock` delega alla r4. `gather` replica il [ramo CCM di GnuTLS 3.8.13](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1603-L1710) e usa il suo provider reale. Misura raccolta, provider e ridistribuzione separatamente. La prima fase include allocazioni e crescita, l'ultima include il rilascio.
- `stream96`, `stream128`, `stream64` e `stream32` usano Nettle software. Il confronto include il diverso ingresso nel provider e la preparazione del contesto. La sola differenza di tempo totale non identifica il costo delle copie.
- `REVIVAL_SMB_TX_LOG` opzionale indica un file regolare precreato dal supervisore con permessi 0600. CSV senza intestazione con percorso o motivo di delega, limite in byte, byte del messaggio, risultato, byte copiati, richieste di allocazione, spazio logico, lotti, chiamate encrypt, inizio monotono e tre durate per ciascun orologio, prima trascorso poi CPU del thread. Tutti i tempi sono in ns. Solo `gather` separa le tre fasi. Per le deleghe e `stock` il tempo del provider comprende l'intera chiamata originale e i contatori interni a zero indicano dati non osservati. [Il riepilogo offline](summary.csv) usa invece le asserzioni dell'osservatore sul percorso stock.
