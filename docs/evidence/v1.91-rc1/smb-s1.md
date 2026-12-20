# S1 per Samba nella serie RC-INT-01

**Esito G1 offline al 20 dicembre 2026.** Il pacchetto sperimentale aggiunge il percorso TX a porzioni interne di 120 KiB sul TS-419P+. Un READ da 8 MiB conserva una risposta autenticata. I due eseguibili S0 restano disponibili. Il replay ARM926 verifica i binari e il ripiego su software. Per attribuire l’accelerazione a Marvell su questa specifica immagine servono ancora le rilevazioni fisiche di B0.

[Verifica nella wiki](../../../wiki/docs/testing/smb-s1.md) · [Installatore](../../../buildroot/full-system/samba-s1/install.py) · [Replay](../../../tools/smb-s1/replay.sh) · [Risultati completi](smb-s1/results.sha256)

## Distinta per A0 e B0

La base di integrazione è `candidate/1.91` a `71e19781e4201df817714b7ea17e2b5a3f271e82`. Il riferimento documentale su main è `8791b53a3867d55b9c648b61bcb85d4208e19049`. La [storia del prototipo](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/docs/evidence/v1.91-rc1/smb-close-backend.md) distingue gli esiti r4 dalla qualifica della nuova serie. In particolare il limite del vecchio adattatore conta le intestazioni interne. Il GET da 8 MiB passato a S0 raggiunge 8.388.688 B prima dell’intestazione di trasformazione.

| Identità | Ruolo |
|---|---|
| `138d4fc84636ec1a53ae347e3f36a475d4835ae0` | Riferimento del laboratorio. Riutilizzati il nucleo in `backend-close/native`, il contratto di `closure/native-abi`, i vettori e i test. Nessun import dell’intero ramo |
| `3e385350c6c4752915f14213835db377798b1e11` | Unico commit del pacchetto. Build, installazione, due script residenti e sorgenti TX |
| `c7b46611518fed490837a84053aefbe78ee3766e` | Prove offline e controllo della root assemblata. Nessuna installazione di questi file |
| `48097b28ac2c99a0235a6b77abfc74c9e09e283bdfa04b58df4385eb1fbf0272` | SHA-256 della p1 S0 usata dal replay |
| `1cce02efa5ba7a1230fbe6efb1fbc4b4a3f8d7028183176a0d14dfef0cb9bc3d` | SHA-256 della p1 S1 consegnata da A e riletta con [image.py](../../../tools/smb-s1/image.py) |
| `a4f420c7e3842a96b9db3d700e4e980910779640ab1e95e4d382f20739f5959a` | SHA-256 della [distinta dei cinque file](smb-s1/overlay.sha256) |

I cinque file occupano 124.127 B complessivi, con un incremento netto di 99.958 B sui contenuti dei file rispetto a S0. Sono esclusi directory e arrotondamento ext4. L’installazione richiede proprietario e gruppo root. Il manifesto aggiuntivo ha modo 0644. Gli altri quattro file hanno modo 0755.

| File sotto la root | Impiego |
|---|---|
| `usr/libexec/revival/samba-s1/smbd` | Copia privata del demone CESA, 79.728 B. Caricamento obbligatorio della DSO privata prima di GnuTLS tramite `DT_NEEDED` assoluto |
| `usr/lib/revival/samba-s1/tx.so` | DSO ARMv5TE, 17.740 B. Solo due simboli di funzione esportati, alle versioni Samba e GnuTLS verificate |
| `usr/share/revival/samba-s1/SHA256SUMS` | Vincola anche gli eseguibili S0, GnuTLS privata, Nettle e le due DSO private Samba interessate |
| `usr/sbin/revival-smb-read-only` | Selettore all’avvio, riconoscimento del processo e delle librerie mappate. Condiviso con il collegamento per la modalità scrittura |
| `usr/sbin/revival-discovery` | Ammette anche il terzo eseguibile nel controllo di proprietà della socket del servizio |

Restano invariati negoziazione, firma, RX e verifica del tag, generazione di chiavi e nonce, permessi, configurazione di condivisione, massimo READ e formato sul filo. Fuori dalla serie restano i selettori del prototipo, il caricamento tramite `LD_PRELOAD`, P1, stream32, il limite esterno di 120 KiB, i provider di prova e i cambi a Ethernet, kernel, moduli, storage o scheduler. Le funzioni condizionate da `OFFLINE_CHECKS` sono compilate soltanto nelle fixture. Non si aggiungono librerie di terze parti.

## Contratto di integrazione

Il [ponte](../../../buildroot/full-system/samba-s1/bridge.c) segue l’ABI privata di Samba 4.22.11 e GnuTLS 3.8.13. La definizione della chiave proviene da `libcli/smb/smb2_signing.h` con SHA-256 `e767f4fa213ed0409e46434920bb78ee34bb66baebd921145a2f8c25aed8ccca`. La build verifica gli offset ARM. Il carico richiede Nettle 3.10 e i simboli versionati di quella coppia. Una variazione di ABI richiede nuova review e nuova qualifica. L’installatore rifiuta input diversi dalle impronte fissate. I nomi delle librerie e il verso di ogni collegamento sono verificabili nelle [cinque risoluzioni del loader](smb-s1/bindings.txt).

Il demone originale continua a predisporre trasformazione e tag. Il ponte osserva la sola chiamata sincrona a `smb2_signing_encrypt_pdu`. Ammette solo la sua specifica `gnutls_aead_cipher_encryptv2` con handle corrispondente, AES-128-CCM, FIPS disattivato, profilo CESA già attivo, AAD e trasformazione della forma attesa. Richiede tre vettori dati disgiunti, intestazione da 64 B, corpo da 16 B e dati del singolo READ riuscito. L'intervallo ammesso è 131.072 < M ≤ 8.388.688 B. Il tag separato deve essere scrivibile e disgiunto. Le altre forme seguono GnuTLS. Il ponte si affida alla durata e alla validità dei buffer del chiamante con l’ABI fissata.

Il [nucleo](../../../buildroot/full-system/samba-s1/tx.c) conserva le due scansioni del prototipo. Il formato in [format.h](../../../buildroot/full-system/samba-s1/format.h) coincide, salvo le due righe iniziali di attribuzione, con l’estrazione storica da `cesa/src/ccm-batch-fixture.c`. È un adattamento applicativo del formato CCM già impiegato da Revival. Non esiste qui una nuova API CCM incrementale di GnuTLS. La produzione usa le primitive `mv-cbc-aes` e `mv-ecb-aes` via AF_ALG skcipher e l’operazione XOR di Nettle. Il percorso richiede il trasporto già incluso nella p1. Il selettore conserva i controlli del manifesto originale di S0, inclusi i percorsi per le tre release kernel supportate.

- **Ripiego.** Prima del primo lotto, vettori non idonei, memoria privata indisponibile o mancata predisposizione del provider possono produrre `DECLINE`. Il testo è ancora integro e GnuTLS gestisce la richiesta originale con le protezioni previste.
- **Scarto.** Un esito corto o fallito dopo l’avvio ritira la risposta, azzera i vettori coinvolti e lo spazio privato, chiude le socket e restituisce errore. Nessun secondo tentativo su una risposta parziale.
- **Consegna.** Il tag viene scritto dopo il successo di entrambi i passaggi e la chiusura del trasporto. Lo stato `PUBLISHED` segue l’azzeramento e il rilascio del buffer. Samba può usare il risultato al ritorno della chiamata.
- **Durata.** Un mutex serializza i TX S1 all’interno del processo nella parte che possiede risorse. Un fork ordinario da un altro thread attende il rilascio. Il figlio e il padre sbloccano il mutex nei gestori della libc qualificata. Sono esclusi fork rientranti, fork in un gestore di segnale, vfork, chiamate dirette al kernel e cancellazione asincrona. La cancellazione differita pthread resta disabilitata fino alla pulizia. La richiesta cooperativa di annullamento è disponibile nelle sole prove. Se una ricezione sincrona rimane bloccata non vi è garanzia di abort hardware o di rilascio entro un termine.

Lo spazio privato di heap è 122.912 B per operazione attiva. Le due socket di trasformazione e l’unica socket di operazione sono **tre descrittori incrementali**. La GnuTLS originale può già trattenere due descrittori per handle accelerato fino alla sua chiusura. Il limite S1 esclude tali handle, la risposta Samba, il kernel, altre sessioni e l’eventuale descrittore della traccia. La [stima del compilatore ARM](smb-s1/stack.tsv) riporta i singoli frame statici, fra cui 640 B nel ponte AEAD e 112 B in `tx_read`. Nessuna deduzione automatica del picco RSS.

## Riproduzione

Per la ricetta ordinaria usare `bash kit/build-preview-template.sh --samba-s1 PREPARED_BUILD_INPUTS NEW_TEMPLATE_EXT4`, che inoltra `REVIVAL_SAMBA_S1=1` al [generatore](../../../buildroot/full-system/build-ext4-root.sh). L’opzione è disabilitata in assenza del parametro. Richiede gli input verificati di Samba CESA e discovery, il compilatore ARM della build con gli header di sviluppo e `patchelf` compatibile con la ricetta Buildroot. I controlli si eseguono dopo la normalizzazione dei metadati ELF. Il percorso provato qui parte dalla root S0 preparata e verifica l’installatore sia diretto sia con `--overlay`. La generazione di un intero template dagli archivi Buildroot, l’avvio di sistema e l’aggiornamento restano verifiche separate di A.

Il replay richiede Linux x86-64 con AF_ALG AES-NI e Nettle 3.10, GCC con ASan e UBSan, `debugfs`, `readelf`, Python 3.11 o successivo e i seguenti input verificati. `CC` indica il compilatore ARM926 soft-float GCC 13.3.0, `QEMU` indica `qemu-arm` 10.2.1, `HEADERS` contiene gli [header attestati](../../../tools/smb-s1/headers.sha256) e `PATCHELF` è il binario host 0.13. L’archivio della ricetta Buildroot ha SHA-256 `4c7ed4bcfc1a114d6286e4a0d3c1a90db147a4c3adda1814ee0eee0f9ee917ed`. Usare percorsi assoluti semplici e una destinazione nuova. Le immagini restano private.

```sh
export CC HEADERS QEMU PATCHELF
bash tools/smb-s1/replay.sh "$S0_EXT4" "$NEW"
python3 -B tools/smb-s1/image.py "$NEW" "$S1_EXT4" 1cce02efa5ba7a1230fbe6efb1fbc4b4a3f8d7028183176a0d14dfef0cb9bc3d
(cd "$NEW" && sha256sum -c results.sha256)
cmp "$NEW/results.sha256" docs/evidence/v1.91-rc1/smb-s1/results.sha256
```

Per ripetere soltanto l’installazione su una staging S0 immutata, usare il comando seguente con la directory già estratta. L’output contiene esattamente i cinque file. A0 controlla proprietà e permessi dopo l’assemblaggio della p1.

```sh
python3 -B buildroot/full-system/samba-s1/install.py "$S0_ROOT" "$CC" "$PATCHELF" \
    --headers "$HEADERS" --overlay "$NEW_OVERLAY"
```

La consultazione dei risultati già ridotti è autonoma. I file sono le uscite testuali integrali del replay da archivio pulito. Le ultime due colonne di `checks.csv` distinguono lo spazio privato dalla struttura della coppia nella build di prova, che contiene anche un contesto Nettle. I file `regular.csv`, `fixture.csv`, `nomem.csv` e `abort.csv` usano l’ordine di colonne della [scheda dati](../../../wiki/docs/testing/evidence/smb-s1/rc-int-01/manifest.json).

```sh
D=docs/evidence/v1.91-rc1/smb-s1
(cd "$D" && sha256sum -c results.sha256)
python3 -B tools/smb-s1/check.py "$D"
```

## Verifiche e limiti

Per ciascuna delle tre esecuzioni del [nucleo](smb-s1/checks.csv), due vettori noti, 30 confronti integrali, 19 rifiuti prima dell’avvio, sei interruzioni e due richieste concorrenti. Su 16 lunghezze fino a 131.072 B si verifica prima il rifiuto del filtro e poi direttamente il nucleo. Le altre 14 sono READ idonei. ASan e UBSan coprono l’host con Nettle e AF_ALG AES-NI. I risultati del provider Nettle su ARM926 emulato coincidono con quelli host. Nessuna equivalenza di costo con il Kirkwood.

Il replay incrocia cinque serie di 17 risposte con decifratura e tre errori di allocazione per serie. Usa S0 e la DSO S1 con registrazione disattivata, la DSO integrata con provider Marvell assente e due esecuzioni con la DSO di sola prova, una Nettle e una con allocazione negata. Copre anche GCM, AES-256-CCM, messaggi composti, vettori spezzati, controllo, padding e una lunghezza oltre il massimo. Una prova aggiuntiva provoca un errore dopo 122.864 B già trasformati. [Samba riceve errore](smb-s1/abort.csv), il tag resta intatto e i vettori vengono azzerati. Il [test del selettore](smb-s1/service.txt) usa file sintetici separati. Le tre invocazioni ARM S0 → S1 → S0 caricano i binari reali con `--version`. L’identità del processo in ascolto e la riconnessione su rete restano da stabilire in una sessione di servizio.

## Selezione e ritorno

Il comando ordinario rimane `revival-smb-read-only` oppure `revival-smb-read-write` secondo l’accesso già autorizzato. Il passaggio richiede servizio fermo e lock di gestione. Con CESA già abilitato e verificato usare, nello stesso modo di accesso, `stop`, `s1-enable`, `start`, `status`. Per rientrare usare `stop`, `s1-disable`, `start`, `status`. Il selettore risiede in `/run` e scade al riavvio. Non modifica la politica persistente. Se manca il pacchetto S1 valido si conserva S0. Se mancano anche i requisiti del pacchetto CESA, il percorso ordinario utilizza l’eseguibile di sistema. Un’anomalia di caricamento o avvio richiede ripristino esplicito, non una conferma implicita di disponibilità.

Per il solo listener isolato F2 si possono abilitare `REVIVAL_SMB_S1_TRACE=1` e la traccia storica GnuTLS. Il file `/run/revival-smb/s1.csv` va predisposto prima dell’avvio, di proprietà del lanciatore, modo 0600, singolo collegamento, identità verificata fino alla raccolta. Una riga `marvell` con esito zero deve corrispondere al messaggio osservato sul filo e ai byte dei due passaggi. Una riga delegata richiede la prova separata del provider GnuTLS. Il servizio ordinario elimina entrambe le variabili di traccia. Le prove F3 devono confermare identità, assenza di diagnostica, firma, cifratura e integrità a parità di client e configurazione.

La pubblicazione o integrazione è di competenza di B0 e A0 sui rami concordati. Il trasferimento dei risultati consolidati alle pagine di main sui servizi e sui collaudi è subordinato alla review del ramo di destinazione.
