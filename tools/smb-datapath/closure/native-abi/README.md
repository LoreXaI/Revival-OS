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

## Primo GET completo sul listener isolato

I sei controlli autonomi hanno verificato KAT, limite e messaggio pieno con entrambi i tetti. Sui messaggi pieni i quattro budget dei socket osservati nel collaudo autonomo erano tutti pari a 180.224 B. Il profilo H può quindi passare alle prove su Samba con entrambe le taglie. Ciascuna prova usa un'istanza nuova, un GET integro da 16 MiB con due richieste da 8 MiB e il controllo del processo durante il trasferimento. La traccia TX e le lunghezze sul filo concordano su due messaggi da 8.388.688 B, con altri 52 B di intestazione di trasformazione ciascuno. I 22 record aggiuntivi per istanza restano fuori dalle somme relative ai dati.

| Metrica | [H32](../sim06/closure-h-proof-32/manifest.json) | [H120](../sim06/closure-h-proof-120/manifest.json) |
|---|---:|---:|
| Messaggi dati sul percorso Marvell | 2/2 | 2/2 |
| Lotti CBC + ECB per messaggio | 257 + 257 | 69 + 69 |
| Chiamate di trasporto per messaggio | 2.064 | 560 |
| Byte per direzione AF_ALG per messaggio | 16.777.456 | 16.777.456 |
| Byte di lavoro privati per messaggio | 32.800 | 122.912 |
| CPU del thread nei due passaggi TX, ms | 548,864 | 456,312 |
| CPU del thread per MiB utile, ms | 34,304 | 28,520 |
| Durata totale dei due passaggi TX, ms | 2.423,787 | 1.521,506 |
| Durata TX meno CPU del thread, ms | 1.874,924 | 1.065,194 |
| Intervallo client con relay e controlli, ms | 8.321,375 | 7.920,224 |

Il numero di chiamate somma setup, accept, send, recv e close dai contatori interni. Ogni messaggio raccoglie 8.388.688 B e ne trasforma altrettanti sul posto. L'incremento dello spazio di lavoro di 88 KiB in H120 si accompagna a una diminuzione osservata di 92,552 ms di CPU del thread e di 902,281 ms di durata totale nei due messaggi. La differenza fra durata e CPU comprende attese e prelazioni. L'intervallo client comprende il controllo del worker e il trasferimento con proxy. Non è possibile attribuire una frazione precisa di questo intervallo a CESA. Un solo GET per tetto non misura la dispersione.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/native-abi/report.py" "$T"/sim06/closure-h-proof-*
```

Per lo screening a sonde spente il programma mantiene i due controlli O separati. Riporta lo scarto di ciascun profilo H da ognuno dei controlli, la deriva fra controlli e il margine per metrica. Il campo `outside_both` indica se entrambi gli scarti superano il margine nello stesso verso. Usare il segno con la metrica corrispondente. Una perdita NFS o un aumento di latenza oltre soglia limita l'interpretazione anche se SMB aumenta.

Il blocco di conferma `closure-h-compare-reverse` mantiene l'offerta NFS a 8 MiB/s e usa l'ordine O, H120, H32, O. Per il controllo pubblico occorre avere già validato i due GET e la prima serie nello stesso albero. Il secondo manifest collega per digest il piano, le ricevute e le quattro fasi della prima serie. La riduzione verifica la separazione temporale e ricostruisce i margini all'interno di ciascuna sessione.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/native-abi/report.py" "$T"/sim06/closure-h-compare*
```

## Copia consultabile offline

La [tabella TSV della wiki](../../../../wiki/docs/testing/evidence/smb-cesa/r4/smb-h-r4.tsv) deriva dai lotti H, incluso il tentativo interrotto. Si rigenera dai manifest, dalle finestre e dai delta TCP anonimi inclusi in Git. Ogni riga conserva l'identificativo della sessione, del tentativo e il digest del relativo manifest. I campi vuoti indicano misure assenti o non applicabili. La colonna `unstarted_in_session` riguarda l'intero lotto. Le sonde interne sono spente e il provider effettivo per risposta rimane ignoto. I confronti temporali non includono i GET di attribuzione. Per ricostruire il materiale a monte dei manifest occorre invece l'archivio privato delle sessioni concluse.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/native-abi/wiki_tsv.py" | cmp - wiki/docs/testing/evidence/smb-cesa/r4/smb-h-r4.tsv
python3 -B "$T/native-abi/wiki_tsv.py" --manifest | cmp - wiki/docs/testing/evidence/smb-cesa/r4/manifest.json
sha256sum wiki/docs/testing/evidence/smb-cesa/r4/*
```

SHA-256 dell'estratto `508528d21389260547e0aa8676b76bf83fb92eb10de1d2f1d96420aebd5a1be5`. La prima sessione completa quattro finestre. Con O a 2,133 MiB/s in apertura e in chiusura, H32 migliora SMB di 2,933 MiB/s e H120 di 4,000. Il primo progresso e la riduzione della pausa massima descrivono aspetti distinti. H32 mostra il primo progresso a 3,00 s e la pausa massima di 4,60 s. Per H120 entrambi i valori sono 3,70 s. I controlli O registrano pause di 10,40 e 9,70 s. I p95 dashboard derivano da 20 campioni validi per finestra. Nel primo blocco di conferma si interrompe il login iniziale di O prima della fase dati. Nessuna osservazione H da questo tentativo.

### Conferma dopo il ripristino del client

Il [nuovo lotto](../sim06/closure-h-compare-retry/manifest.json) è subordinato alla conservazione dell'[interruzione stock](../sim06/closure-h-compare-reverse/manifest.json), al login di controllo riuscito e al confronto del binario client originale con quello dei pacchetti ripristinati. Il riduttore verifica hash dei sei pacchetti e della provenienza, 82 librerie dell'ambiente privato osservate sia al login sia nel GET e separazione dagli altri lotti. I controlli delle librerie sono specifici di questa conferma. La loro lettura sul PC può incidere sul tempo misurato e non è stata isolata con una coppia dedicata.

La nuova serie O, H120, H32, O riproduce 128, 368, 304, 128 MiB SMB. I primi progressi arrivano a 11,00, 2,10, 3,10 e 5,60 s. Le pause massime sono 11,00, 3,40, 4,40 e 11,70 s. I p95 dashboard valgono 1,889, 1,886, 1,600 e 2,101 s su 20 osservazioni valide per finestra. Si contano 476 MiB NFS nella prima finestra e 477 nelle altre. CPU di sistema occupata 62,59, 61,22, 60,16 e 62,50 s sui rispettivi intervalli di contatori. Il lavoro SMB consegnato è diverso, perciò questi tempi non identificano il guadagno CPU a byte uguali.

**H120 è il candidato tecnico per ulteriori verifiche sul carico provato.** In entrambi gli ordini supera H32 di 64 MiB su 60 s e accorcia la pausa massima da 4,60 a 3,70 s e da 4,40 a 3,40 s. Per la pausa, gli scarti fra i due H restano entro la risoluzione di 1 s. Rispetto ai riferimenti O, entrambi migliorano la banda SMB e le pause oltre i margini. H32 conserva il vantaggio di 88 KiB di spazio temporaneo in meno e registra più tempo inattivo in entrambi i confronti. Nessun giudizio per NFS libero, altri client o più worker. Il servizio distribuito conserva O.

Il [manifesto offline](../../../../wiki/docs/testing/evidence/smb-cesa/r4/manifest.json) ha SHA-256 `e8d6523362f0c65e6e8b7c446b5e0460c4da7a5889fa2df90be151d728bc988b`. Il riferimento di confronto della wiki stabile è `8791b53a3867d55b9c648b61bcb85d4208e19049`. Alla futura integrazione spetta al responsabile del ramo conciliare le evidenze confermate e negative con la sezione su Samba in `wiki/docs/testing/performance.md` di main.
