# H · Ponte TX fra Samba r4 e il prototipo incrementale

Solo per il listener sperimentale, con profilo ordinario a 8 MiB e protezioni SMB invariate. [L'adattatore nativo](../../backend-close/native/tx.h) resta proprietario di una singola operazione. Il ponte consegna i tre vettori dei dati e copia nel contesto locale l'intestazione di trasformazione da 52 B. Non genera nonce o chiavi e non intercetta la decifratura. La validità del puntatore della chiave, la durata sincrona della chiamata e la proprietà esclusiva dei vettori di risposta dipendono da questa specifica ABI.

## Riproduzione

Usare le [variabili di build storiche](../../../../docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers/README.md), con `REPLAY` la directory già verificata contenente `root` e `smb2_signing.h`. Il percorso di output deve essere assoluto, nuovo e privato.

```sh
T=tools/smb-datapath/closure/native-abi
O="$out/native-abi" bash "$T/verify.sh"
(cd "$out/native-abi" && sha256sum -c listener.sha256)
```

La build controlla i sorgenti storici e gli hash delle dipendenze r4. Il generatore riusa la delimitazione sincrona, la selezione dei simboli versionati, i controlli IV, handle, FIPS, layout, lunghezza, intervalli e il supervisore isolato. Imposta i due soli profili `native32` e `native120` in luogo del selettore del vecchio cursore. Il lavoro effettivo è delegato a `tx_read`. Il kernel e la libreria di Samba rimangono invariati.

- Assenza del selettore, controllo SMB, vettori composti, padding e risposte piccole mantengono il comportamento di Samba e GnuTLS. Il ponte non richiede un provider specifico per queste risposte.
- Su una READ ammessa il ritorno `DECLINE` consente la delega soltanto prima della prima operazione, con dati ancora intatti. Una simile delega su READ grande interrompe la qualifica del profilo H anche se il client ha ottenuto il file corretto.
- Solo `SEALED` e stato `PUBLISHED` dopo il ritorno permettono di copiare i 16 B nella destinazione del tag di Samba. `DISCARD` propaga l'errore, senza ritentare la risposta su un percorso alternativo. La pulizia di vettori modificati e spazio di lavoro avviene nel backend.
- Il collaudo QEMU usa una DSO distinta compilata con `OFFLINE_CHECKS` e provider Nettle su ARM. Comprende un fallimento di allocazione simulato prima del primo lotto e una cancellazione cooperativa dopo la modifica del primo lotto di dati. Quest'ultima verifica esito Samba negativo, tag intatto e azzeramento dei tre vettori. Non prova l'interruzione di una ricezione bloccante né la disconnessione di un client reale.

## Condizioni per il banco

B0 conserva l'esclusiva. Ogni tetto richiede prima il successo del corrispondente collaudo autonomo Marvell su r4 e il confronto ABI offline. Un tetto fallito o mai provato rimane fuori dal listener. Il manifest `listener.sha256` elenca i soli artefatti ammessi. La DSO di laboratorio `tx-native.arm.so` va installata come `tx-native.so` nella directory isolata del supervisore. La DSO `tx-fixture.arm.so` resta sul PC. Il launcher richiede l'istanza privata già predisposta e protetta. Imposta `REVIVAL_CCM_LAB=afalg`, la sola DSO TX e `REVIVAL_SMB_TX` col tetto scelto. L'originale a 8 MiB rimane separato.

Le versioni `serve-native-32-diag` e `serve-native-120-diag` creano un log esclusivo `state/native.csv` con permessi 0600. Il nome del profilo deve coincidere con il mapping della DSO nel worker e con la prova di negoziazione. Per il primo GET completo usare una sola connessione dati, il digest indipendente e il confronto fra la firma della sessione protetta, la traccia client e il log server. Il parser `evidence.verify_get(path, batch, lengths)` richiede il tetto in byte e la lista delle lunghezze dati di tutte le READ completate. Controlla copertura, numero di lotti, estremi, byte, apertura e chiusura dei socket e pulizia. Gli istanti di ingresso, durata e CPU del thread descrivono il confine TX. Gli intervalli escludono la scrittura del log stesso. Il contatore di copie riguarda la raccolta esplicita del messaggio e non include l'intestazione di trasformazione, il tag, il kernel o la memoria privata delle librerie.

Le versioni senza suffisso non attivano il log. Le prestazioni a sonde spente richiedono un nuovo listener e profilo invariato. La selezione effettiva per singolo messaggio resta ignota. In caso di errore, assenza di prova, blocco o scarto si conserva il tentativo e si applica il recupero del banco. Per il ripristino terminare l'istanza isolata, verificare la chiusura del gruppo, rimuovere soltanto i file temporanei propri e ricontrollare il servizio ordinario. La validazione funzionale non abilita la distribuzione del prototipo.

## Risultati ARM

Due build indipendenti in directory vuote producono gli stessi cinque [digest dei binari](listener.sha256). La DSO per il listener esporta solo `smb2_signing_encrypt_pdu` e `gnutls_aead_cipher_encryptv2`. Il compilatore ARM riporta 48 e 1.000 B rispettivamente nei due frame statici del ponte. Il dato esclude le chiamate interne. La DSO non esegue le quattro letture di budget `getsockopt` del collaudo autonomo, che si riferiscono ai socket di quest'ultimo.

Ogni replay completa cinque serie di 14 confronti integrali con decifratura e tre errori di allocazione nel fallback. La prima serie usa la DSO del listener con selettore assente. Le altre quattro usano il ponte di prova su Nettle, su ciascuno dei tetti 32 e 120 KiB sia nel caso ordinario sia con allocazione negata prima dell'avvio. Per ciascun tetto una prova ulteriore interrompe la trasformazione dopo il primo lotto. Samba restituisce errore, i dati modificati sono ritirati e il tag rimane intatto. Il test di coerenza del log rifiuta lotti mancanti, eccessivi o con contatori alterati. Queste prove qualificano l'interfaccia con Samba senza misurare il comportamento di Marvell sul NAS.

## Esportazione H

Le [ricevute del collaudo autonomo](probe.sha256) identificano i sei casi r4 KAT, limite e messaggio pieno con i due tetti interni. Il riduttore richiede tutti gli hash del collaudo chiuso, il manifest dei cinque artefatti ammessi, le prove precedenti e la corrispondenza fra i log del worker e le lunghezze osservate sul filo. Nelle prove complete `cesa_ops` conta i messaggi dati interi. `native_messages` ne specifica i singoli lotti, i byte della raccolta, le chiamate, l'azzeramento e le durate del ponte. `explicit_copy_bytes` somma la raccolta esplicita per i dati. `scratch_peak_bytes` è lo spazio di lavoro privato aggiunto per un messaggio, esclusi stack, risposta e kernel.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/native-abi/test_evidence.py"
python3 -B "$T/native-abi/export_h.py" "$dest/$batch" --create "$batch" --source "$closed"
python3 -B "$T/native-abi/export_h.py" "$dest/$batch"
```

Per una ricostruzione integra usare directory sorelle, prima `closure-h-proof-32`, poi `closure-h-proof-120`. Il successivo `closure-h-compare` richiede entrambe le prove valide e le referenzia per digest. Ordine O, H32, H120, O con NFS offerto a 8 MiB/s. È uno screening senza coppie bilanciate, escluso dalle mediane C/S. Non sono ammesse tarature. In caso di interruzione rimane il record del tentativo con la sua copertura disponibile.
