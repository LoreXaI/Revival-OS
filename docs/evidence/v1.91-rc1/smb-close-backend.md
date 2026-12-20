# B1 · Un solo CCM incrementale su Kirkwood

**Esito 1 per la sonda autonoma su r4.** I due driver Marvell già esposti sul Kirkwood hanno completato un singolo CCM da 8.388.688 B con entrambe le taglie interne, 32 e 120 KiB. Il confronto con Nettle ha verificato ogni byte, il tag e il digest. Per richiesta servono una risposta privata già disponibile e un'allocazione di 32.800 oppure 122.912 B, oltre a stack e risorse del kernel. L'[estensione sperimentale TX](#secondo-ciclo-prototipo-tx-offline) riusa il formato aggregato Revival e rimane codice di laboratorio. La [prova fisica autonoma](#risultato-fisico-della-sonda-autonoma) non decide le prestazioni Samba. H resta escluso dalla candidata e dal confronto C/S. C a 120 KiB e S software a 8 MiB conservano i rispettivi percorsi.

[Previsione](smb-close-b1-prior.md) · [Piano storico](smb-8m-campaign.md) · [Risultati storici](smb-8m-results.md) · [Qualifica](smb-8m-qualification.md). Base pulita separata `f5d0fb125865539cc2de4867d8305f29dbcf39e2`. Secondo ciclo da `d47f101b444f719cf9c4f3be2644c04575f8cb99`, prima offline e poi con la sola sonda autonoma eseguita da B0 sul ferro. Nessun modulo, algoritmo o cambio di configurazione. Banco fisico in esclusiva a B0.

| Via | Interfaccia disponibile | Prima prova discriminante ed esito |
|---|---|---|
| I0, r4 | GnuTLS privata e adattatore Revival per due driver skcipher | Il predicato ammette 122.960 B ma respinge 131.152 e 8.388.688 B prima degli invii. Successi dati confermati sul ferro solo entro soglia nelle prove riportate sotto |
| I1, librerie | Nettle 3.10.1 offre CCM generico a lunghezza totale nota. GnuTLS 3.8.13 offre encryptv2, OpenSSL 3.5.9 espone CCM | Vettore pubblico e confronto integrale ARM riusciti in software. Nessun collegamento CESA qualificato tramite questa API di callback |
| I2, Linux 6.12.119 | AF_ALG skcipher presente. algif_aead, CTR e CCM assenti | Anche abilitandoli, i template richiedono tipi diversi da quelli registrati da CESA. L'input AEAD sarebbe trattenuto fino alla fine |
| I3, evoluzione | Manca una API mantenuta che accetti porzioni, restituisca esiti e conservi una sola operazione a memoria limitata con provider identificabile | Serve un progetto separato con il manutentore. Non basta una ricompilazione con opzioni diverse |
| Estensione privata di I0 | Due scansioni degli stessi vettori e operazioni skcipher sincrone da massimo 32, 64, 96, 120 o 128 KiB | Da 130 a 514 lotti osservati su AF_ALG host a 8 MiB. Su ARM926 emulato eseguita la sola variante Nettle. Sonda Marvell su r4 riuscita a 32 e 120 KiB |

## I0 · Attribuzione e interfaccia effettiva

Per il READ singolo riuscito senza padding, il [server Samba 4.22.11](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c) possiede la risposta scrivibile. [smb2_signing_encrypt_pdu](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c) calcola la lunghezza prima della chiamata sincrona. Per D byte di file il messaggio M vale 64 + 16 + D. Il transform di 52 B resta distinto, con 32 B autenticati dall'offset 20, nonce di 11 B e tag di 16 B. L'handle appartiene alla chiave. Si pubblica il tag solo al successo, poi la coda TCP conserva i vettori fino al completamento delle scritture. Le risposte pendenti possono essere più di una.

I simboli verificati sono `SAMBA_4.22.11_PRIVATE_SAMBA`, `gnutls_aead_cipher_encryptv2@GNUTLS_3_6_10` e `NETTLE_8`. Nel [fallback vettoriale GnuTLS](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c) il worker raccoglie AAD e dati, estende lo spazio del tag, invoca la funzione sul temporaneo contiguo e ridistribuisce i dati. Il lock del provider è successivo alla raccolta. La [rigenerazione](../../../tools/smb-datapath/provider-8m/verify.py) delle dodici varianti del [generatore](../../../cesa/smb-ccm-transform-lab/prepare.py) conferma l'unica corrispondenza archiviata, con `--hardware-only --guard-contention --optimized-ccm`, SHA-256 `94c712926e56fb6327ff4b25bae0eeb37a94cd67f7b8b8bdf0fcb15f0282252c`. Il controllo delle impronte ELF è distinto da quello dei sorgenti. Non si presume una rebuild binariamente identica.

Fuori da FIPS, nel listener privato `REVIVAL_CCM_LAB=afalg` abilita la selezione automatica. Per chiave si aprono i socket sui nomi specifici `mv-ecb-aes` e `mv-cbc-aes`. La forma, la capacità e il trylock precedono `seal`. Su successo, due operazioni seriali usano ciascuna accept4, sendmsg non bloccante, recv con MSG_WAITALL e close. Il codice impiega aree private e modifica l'output TX solo dopo entrambi i successi. In assenza di driver, con forma esclusa, contesa o errore di trasporto il TX può usare l'originale ancora integro con Nettle. Il socket operativo va chiuso anche su invio corto, i socket della chiave alla sostituzione o distruzione. RX conserva la verifica prima del rilascio del plaintext.

### Nuovo preflight fisico B0 · sei GET verificati da 16 MiB

| Caso e profilo | Risposte dati, lunghezze M in byte | Attribuzione |
|---|---|---|
| 01 automatico 120 KiB | 136 × 122.960 e 1 × 65.616 | 137 successi CESA |
| 02 automatico 128 KiB | 128 × 131.152 | 128 fallback a Nettle |
| 03 automatico 8 MiB | 2 × 8.388.688 | 2 fallback a Nettle |
| 04 software 120 KiB | 136 × 122.960 e 1 × 65.616 | Nettle inferito |
| 05 software 8 MiB | 2 × 8.388.688 | Nettle inferito |
| 06 automatico 256 KiB | 64 × 262.224 | 64 fallback a Nettle |

[Impronte delle sei prove locali](../../../tools/smb-datapath/backend-close/preflight.sha256) · [P0 storico separato](smb-server-data/k6-8m/p0-provider.json) · [Censimento storico dei driver registrati](tools/smb-datapath/provider/README.md) · [Predicato ripetuto offline](../../../tools/smb-datapath/provider-8m/shape.csv). Nei quattro casi automatici corrispondono eventi del backend e framing, negli altri due sono verificati ambiente, binari e framing senza eventi interni. Riconciliare verso, lunghezze e numero degli eventi `encrypt` con i dati esclusi i controlli. `shape-fallback` può provenire anche da RX. In caso di ambiguità conservare ignoto. Con sonde spente l'attribuzione dai profili verificati prima e dopo è inferita. IRQ e mapping da soli non classificano una risposta.

## I1 · Che cosa delega realmente Nettle

Il [cursore r4](tools/smb-datapath/tx-buffers/stream.h) invoca le funzioni specializzate `ccm_aes128_*`. L'[API generica della stessa versione](https://github.com/gnutls/nettle/blob/nettle_3.10.1_release_20241230/ccm.h) consente di specificare un contesto e [nettle_cipher_func](https://github.com/gnutls/nettle/blob/nettle_3.10.1_release_20241230/nettle-types.h) nelle chiamate set_nonce, update, encrypt e digest. Lo stato è locale alla richiesta. Servono le lunghezze totali all'inizio, porzioni intermedie multiple di 16 B e un unico digest finale. Non serve cambiare il formato.

[Prova minima](../../../tools/smb-datapath/backend-close/callback.c) · [ARM926](../../../tools/smb-datapath/backend-close/arm.csv) · [Host con ASan e UBSan](../../../tools/smb-datapath/backend-close/host.csv). Il callback conta lunghezze e alias poi chiama direttamente aes128_encrypt di Nettle. Il [vettore 1 RFC 3610 §8](https://www.rfc-editor.org/rfc/rfc3610#section-8) verifica il risultato con nonce di 13 B e tag di 8 B. I cinque casi aggiuntivi usano parametri SMB e confrontano tutto l'output, tag incluso, con GnuTLS software. GnuTLS condivide Nettle. I due buffer interi sono del test. Si riproducono i confini logici di 64 + 16 + D su memoria contigua, senza avviare Samba. Le taglie piccole sono controlli di API, anche dove il listener delegherebbe allo stock.

| M, B | Suddivisione | Chiamate ccm_encrypt | Callback da 16 B | Multiblocco | Totale callback |
|---:|---|---:|---:|---:|---:|
| 122.960 | 32 KiB, header separati | 6 | 7.691 | 242 | 7.933 |
| 131.152 | 32 KiB, header separati | 7 | 8.203 | 258 | 8.461 |
| 8.388.688 | 32 KiB, header separati | 259 | 524.299 | 16.386 | 540.685 |
| 8.388.688 | 128 KiB, header separati | 67 | 524.299 | 16.386 | 540.685 |
| 8.388.688 | un solo aggiornamento contiguo | 1 | 524.298 | 16.385 | 540.683 |

Il conteggio comprende l'intera operazione. Tutte le callback hanno src uguale a dst e massimo 512 B nei cinque casi. [ccm.c](https://github.com/gnutls/nettle/blob/nettle_3.10.1_release_20241230/ccm.c) consuma subito il risultato di ogni aggiornamento dipendente. [ctr.c](https://github.com/gnutls/nettle/blob/nettle_3.10.1_release_20241230/ctr.c) e [ctr16.c](https://github.com/gnutls/nettle/blob/nettle_3.10.1_release_20241230/ctr16.c) limitano i lotti in-place secondo [CTR_BUFFER_LIMIT](https://github.com/gnutls/nettle/blob/nettle_3.10.1_release_20241230/ctr-internal.h). Con output separato e idoneamente allineato quella fase può aggregare di più. Restano le chiamate singole dipendenti e occorre spazio per l'output. I 232 B espliciti del cursore coprono contesto e blocco ausiliario, esclusi i temporanei interni della libreria.

**Stima di interfaccia, senza misure di tempo.** Per un adattatore che eseguisse ogni callback con una coppia sincrona invio/ricezione sul socket operativo riusato si avrebbero 1.081.370 chiamate di sistema sul READ grande. Replicare anche accept4 e close per callback porterebbe il conto a 2.162.740. Limitarsi alle callback multiple lascerebbe 524.299 chiamate singole in software e 32.772 chiamate di sistema nel primo modello. I conteggi non sono syscall osservate, IRQ o una previsione di velocità. Il profilo C già in uso raggruppa diversamente, con appena due invii per risposta idonea.

La firma `void` impone un risultato valido al ritorno. Non offre direttamente segnalazione di invio corto, errore, annullamento o completamento differito. Un provider sincrono che garantisse il risultato in ogni caso potrebbe soddisfare questo contratto. Nessuno dei provider verificati offre tale integrazione AF_ALG. Trattenere i puntatori dopo il ritorno o cumulare lavoro in attesa di richieste future violerebbe la vita dei buffer e l'ordine di consumo. L'iniezione di una funzione è possibile, l'aggregazione trasparente fra callback dipendenti no.

### Altri percorsi verificati

* I [registratori GnuTLS](https://github.com/gnutls/gnutls/blob/3.8.13/lib/includes/gnutls/crypto.h) presenti nell'ELF sono deprecati. Quello AEAD riceve un'operazione completa. Registrare un cifrario ordinario non sostituisce le chiamate interne dirette di Nettle.
* Il [backend AF_ALG upstream di GnuTLS 3.8.13](https://github.com/gnutls/gnutls/blob/3.8.13/lib/accelerated/afalg.c) con ENABLE_AFALG e libkcapi conosce `ccm(aes)`. TX consegna AAD e testo intero a `kcapi_aead_stream_update_last`, poi invoca `kcapi_aead_stream_op`. Nessun DT_NEEDED libkcapi o import kcapi nella GnuTLS privata verificata. Anche la [API stream di libkcapi 1.5.0](https://github.com/smuellerDD/libkcapi/blob/v1.5.0/lib/kcapi.h) dipende dal comportamento del socket I2.
* La root contiene libcrypto.so.3 OpenSSL 3.5.9, con EVP_aes_128_ccm. Nel [percorso CCM](https://github.com/openssl/openssl/blob/openssl-3.5.9/crypto/modes/ccm128.c) la chiamata dati richiede la lunghezza totale. Anche la variante ccm64 richiede quella lunghezza e una funzione specializzata. Il [precedente AF_ALG](https://github.com/openssl/openssl/blob/openssl-3.5.9/engines/e_afalg.c) seleziona AES-CBC. Nessuna dimostrazione di CCM su CESA da quei simboli.

## Estensione del percorso aggregato storico · verifica indipendente da I1

**Il conteggio delle callback di Nettle descrive un'altra interfaccia.** Le 540.685 chiamate del profilo I1 non predicono il numero di invii del percorso aggregato. Il primo ciclo ha ricostruito separatamente i contratti disponibili.

| Livello | Chi mantiene lo stato e fino a quando | Limite osservabile |
|---|---|---|
| [Fixture storica](../../../cesa/src/ccm-batch-fixture.c) e [generatore](../../../cesa/smb-ccm-transform-lab/prepare.py) | Il codice privato di `seal`, `ccm_mac` e `ccm_stream` gestisce l'intero messaggio. `cipher_pair` nella build hardware conserva i due descrittori con chiave. Ogni `encrypt_blocks` accetta e chiude un nuovo socket operativo | Due richieste AES aggregate a successo. Nessun contesto CCM continuabile fra chiamate a `seal`. Ripeterla su porzioni cambierebbe la semantica del messaggio |
| [API skcipher](https://github.com/gregkh/linux/blob/v6.12.119/include/crypto/skcipher.h) e [AF_ALG](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_skcipher.c) | Il socket operativo può mantenere la continuità di **uno** skcipher su blocchi completi. Il kernel distingue IV e stato esportabile. NOTFINAL e CONT riguardano quella richiesta | Nessun contratto comune ai due socket per AAD, lunghezza totale, tag o esito autenticato. Il percorso generato chiude il socket dopo ciascun lotto |
| [Modulo Marvell](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cipher.c) | I due skcipher gestiscono multipli di 16 B. ECB non ha IV, CBC ha IV di 16 B che `mv_cesa_skcipher_complete` riporta nella richiesta. Entrambi lasciano statesize a zero. Il [core](https://github.com/gregkh/linux/blob/v6.12.119/crypto/skcipher.c) assegna import/export senza dati | Da sorgente esiste continuità dell'IV CBC sullo stesso contesto operativo. La sonda usa un nuovo socket operativo per lotto, quindi non prova la continuità sullo stesso socket. La catena TDMA interna non fornisce uno stato AEAD al chiamante |
| [Template CCM Linux](https://github.com/gregkh/linux/blob/v6.12.119/crypto/ccm.c) | `crypto_ccm_create_common` verifica i figli anche per `ccm_base`. Richiede cbcmac come hash sincrono con digest di 16 B e ctr come skcipher con IV di 16 B e blocksize 1, con lo stesso cifrario di base | CBC asincrono è uno skcipher, ECB ha blocksize 16 e IV assente. I driver registrati non soddisfano i ruoli richiesti. La priorità dei driver non corregge questa incompatibilità |

**Dove si arresta una modifica limitata agli helper.** Con i soli invii piccoli rimarrebbero la raccolta GnuTLS di M + 48 B e i due array TX dipendenti dalla forma intera. Il limite corrente di 131.072 B appartiene all'adattatore. I budget socket e la disponibilità di pagine sono limiti di trasporto. I 1.920 B riguardano la singola porzione SRAM. Nessuno dei tre stabilisce la lunghezza massima CCM del silicio. L'addendum ha autorizzato l'adattamento sperimentale del percorso privato a monte della raccolta.

**Errore e proprietà.** Nel TX attuale il dato visibile al chiamante rimane integro fino al successo dei due invii. Un cursore che modificasse i vettori man mano perderebbe questa precondizione del fallback. Conservare una copia intera per tornare indietro ripristinerebbe il costo proporzionale a M. Servono un proprietario per richiesta, esito finale prima dell'accodamento, ritiro delle operazioni pendenti e pulizia anche in caso di disconnessione. A stato incerto si scarta la risposta senza ripetere sul buffer parziale. RX resta invariato.

Un precedente di sola API è [Mbed TLS 3.6.4](https://github.com/Mbed-TLS/mbedtls/blob/mbedtls-3.6.4/include/mbedtls/ccm.h), con lunghezze iniziali, aggiornamenti e chiusura. Il [sorgente generico](https://github.com/Mbed-TLS/mbedtls/blob/mbedtls-3.6.4/library/ccm.c) usa chiamate cifrario da 16 B. Nessun collegamento aggregato Marvell dimostrato con Mbed TLS.

## Secondo ciclo, prototipo TX offline

Replay separato di `6c7d911` con il controllo di pubblicazione corretto in `bcad4f7`, prima della [matrice](../../../tools/smb-datapath/backend-close/native/matrix.csv) prodotta dal codice `798259e`. I cinque tetti interni sono parametri per richiesta e lasciano invariato il massimo READ SMB di 8 MiB.

L'[adattatore](../../../tools/smb-datapath/backend-close/native/tx.c) e il suo [contratto](../../../tools/smb-datapath/backend-close/native/tx.h) sono separati dal generatore GnuTLS e dal servizio. L'[estrattore](../../../tools/smb-datapath/backend-close/native/extract.py) verifica l'impronta della fixture storica, ne usa il prefisso CCM per il messaggio intero e conserva il ciclo di generazione dei contatori con indice assoluto. Questa prova adotta la versione di base della fixture, senza la preparazione ottimizzata a parole di r4. Il ramo Marvell richiede la stessa coppia di skcipher di I0. L'incrementalità riguarda i lotti interni alla singola chiamata sincrona. Occorrono tutti i vettori della risposta disponibili e stabili per due scansioni. Il coordinamento del formato storico rimane codice privato di applicazione. Nettle e Linux forniscono le primitive consolidate. Nello stack esaminato manca un'API CCM incrementale upstream con aggregazione CESA.

1. Il chiamante possiede in esclusiva il transform di 52 B e tre vettori disgiunti e scrivibili di 64, 16 e D byte. L'ingresso `tx_read` controlla somma, sovrapposizioni, successo, comando READ singolo e lunghezza annunciata. Ammette 131.072 < M ≤ 8.388.688. I READ da 120 KiB e le code fino a 130.992 B di file sono esclusi. La negoziazione resta invariata.
2. Nella prima scansione il messaggio ha un solo prefisso da 64 B con la lunghezza totale e gli stessi 32 B autenticati. Solo l'ultima porzione può richiedere riempimento. A ogni lotto completo segue il riporto dell'ultimo blocco CBC come IV esplicito del successivo mediante [ALG_SET_IV](https://docs.kernel.org/6.12/crypto/userspace-if.html). La seconda scansione usa una sola sequenza di contatori e applica il flusso direttamente ai vettori con Nettle. Il blocco iniziale serve una sola volta per il tag. Non si invoca `seal` su messaggi distinti.
3. Ogni richiesta ha spazio di lavoro e coppia di socket propri. Ogni lotto apre un socket operativo, richiede invio e ricezione esatti e lo chiude prima del successivo. Nessuna dipendenza da MSG_MORE o da uno stato conservato fra socket. Il modo simulato invoca `cbc_aes128_encrypt` e `aes128_encrypt` di Nettle. I due modi Linux chiedono esplicitamente le coppie AES-NI oppure Marvell indicate nel sorgente, senza nomi generici.
4. Solo il ritorno `SEALED` autorizza l'accodamento. `DECLINE` segnala che l'ingresso è intatto e permette lo stock prima di iniziare. Non viene eseguito il fallback Samba nel test. Dopo l'avvio un errore impone `DISCARD`, tag originale intatto, azzeramento di tutti i vettori e nessuna ripetizione. I vettori possono quindi essere **già modificati** durante la chiamata. Occorre impedirne la visibilità fino al ritorno. Il chiamante resta responsabile del rilascio, inclusi i casi di cancellazione prima dell'allocazione che possono lasciare il testo originario intatto. La coppia e lo spazio di lavoro sono ripuliti con `explicit_bzero`.
5. `tx_cancel` compete atomicamente con la decisione finale. È cooperativo, con verifica ai confini dei lotti. `DECIDED` chiude la gara con l'annullamento. Solo dopo aver copiato il tag e ripulito l'area privata si espone `PUBLISHED`, esclusivamente per `SEALED`. Attendere comunque il ritorno o il join prima di chiudere, liberare o accodare. Il proprietario può ancora scartare una risposta se il client è uscito. Sono fuori prova l'interruzione di una recv bloccata, la cancellazione asincrona del thread, un fork attivo e una vera disconnessione Samba.

### Verifiche e limiti

[Test](../../../tools/smb-datapath/backend-close/native/test.c) · [Nettle host](../../../tools/smb-datapath/backend-close/native/host.csv) · [Nettle ARM926](../../../tools/smb-datapath/backend-close/native/arm.csv) · [AF_ALG host](../../../tools/smb-datapath/backend-close/native/afalg.csv) · [conteggi strace](../../../tools/smb-datapath/backend-close/native/syscalls.csv). Il percorso AF_ALG host ha usato Linux 7.0.0-48-generic, `cbc-aes-aesni` e `ecb-aes-aesni`. Il percorso ARM926 ha usato QEMU 10.2.1 e la Nettle della root r4. Il ramo che chiede `mv-cbc-aes` e `mv-ecb-aes` è stato soltanto compilato in questa fase offline. Nessuno dei tre risultati misura CESA.

Per ciascun percorso eseguito sono passati il [vettore CCM CAVS](https://github.com/gregkh/linux/blob/v6.12.119/crypto/testmgr.h#L22192-L22213) compatibile con le taglie SMB e i primi due blocchi CBC di [NIST SP 800-38A F.2.1](https://doi.org/10.6028/NIST.SP.800-38A) su operazioni separate. Cifrato e tag coincidono integralmente con `ccm_aes128_encrypt_message` in 21 casi per taglia, compresi i confini dei due lotti, 131.071, 131.072, 131.073, 8.388.687 e 8.388.688 B. Le righe `core` provano prima il rifiuto della forma piccola e poi direttamente il nucleo. Le righe `read` passano da `tx_read`. Per 32, 64, 96 e 120 KiB sono 16 e cinque prove per taglia. A 128 KiB sono 15 e sei. In questo ultimo caso i tre confini del lotto coincidono con quelli di I0 e vengono ripetuti con fixture distinte. A 131.073 B Nettle accetta l'apertura corretta e respinge le quattro variazioni di nonce, AAD, dati e tag. Nessuna modifica RX.

Altri 16 controlli per taglia verificano esclusioni, alias, forme incoerenti, tetti non ammessi, provider assente ed errore simulato di allocazione. Sei aborti comprendono invii e ricezioni ridotti deliberatamente nei due passaggi e cancellazione prima dell'avvio o dopo l'ultimo completamento. Le quantità accorciate dal test riproducono il controllo di ritorno, senza attestare un errore spontaneo del driver. Due thread con richieste da 8.388.687 e 8.388.688 B si fermano insieme al completamento del secondo lotto ECB, quando i vettori sono già parzialmente trasformati. L'annullamento della prima causa lo scarto della risposta e la pulizia. La seconda coincide con il riferimento. Il [riepilogo delle 15 esecuzioni](../../../tools/smb-datapath/backend-close/native/checks.csv) quantifica i byte già trasformati prima dell'annullamento. Un controllo prima della copia del tag verifica che il campo sia ancora intatto, lo stato sia `DECIDED` e la cancellazione tardiva sia respinta. Al ritorno si verifica `PUBLISHED`.

Dettaglio della configurazione interna da 32 KiB.

| M in byte | Lotti CBC + ECB | Byte CBC + ECB per verso API | Byte raccolti dal messaggio | Byte trasformati in posto |
|---:|---:|---:|---:|---:|
| 122.960, solo nucleo | 4 + 4 | 123.024 + 122.976 | 122.960 | 122.960 |
| 131.073 | 5 + 5 | 131.152 + 131.104 | 131.073 | 131.073 |
| 8.388.688 | 257 + 257 | 8.388.752 + 8.388.704 | 8.388.688 | 8.388.688 |

**Contatori con porzioni da 32 KiB.** Con il READ pieno si osserva una copia cumulativa di M per la raccolta CBC a porzioni, nessuna ridistribuzione da un temporaneo intero, più la lettura e riscrittura in posto di M. I conteggi della tabella escludono costruzione dei contatori, prefisso, trasferimenti di IV, tag e azzeramenti. AF_ALG host trasferisce 16.777.456 B in ciascun verso API. La [controprova separata](../../../tools/smb-datapath/backend-close/native/trace.c) con `strace -c` su una sola risposta conferma 514 accept4, 514 sendmsg, 514 recvfrom e due ciascuno di socket, bind e setsockopt. L'adattatore conta 516 close inclusi i due descrittori con chiave, 2.064 chiamate totali per il trasporto. Il processo completo registra 519 close, tre esterni a quel conteggio. Le righe simulate non effettuano chiamate di trasporto. Questi dati non misurano IRQ, copie interne del kernel, tempo o vantaggi CPU.

### Matrice offline a READ costante

La porzione B è il tetto della **richiesta skcipher intera**, espresso in byte nel campo `batch` di `struct tx`. Non si aggiungono overhead oltre B. Per il primo trasferimento CBC il messaggio contribuisce B − 64 B, per il primo ECB B − 16 B. Per conoscere i byte di file nella prima porzione vanno tolti anche 80 B di header e corpo READ. I trasferimenti intermedi sono di B byte. Il [controllo incrociato](../../../tools/smb-datapath/backend-close/native/audit.py) ricostruisce i totali dai lotti e dai residui, confronta Nettle host e ARM926 e riconcilia la prova AF_ALG host con il conteggio esterno delle chiamate. M vale sempre 8.388.688 B.

| Tetto KiB | Primo contributo M CBC / ECB, B | Ultima richiesta CBC / ECB, B | Lotti CBC + ECB | Invii host AF_ALG | Chiamate trasporto host | Heap singolo / doppio, B | Pagine TX / RX stimate |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 32 | 32.704 / 32.752 | 144 / 96 | 257 + 257 | 514 | 2.064 | 32.800 / 65.600 | 8 / 8–9 |
| 64 | 65.472 / 65.520 | 144 / 96 | 129 + 129 | 258 | 1.040 | 65.568 / 131.136 | 16 / 16–17 |
| 96 | 98.240 / 98.288 | 32.912 / 32.864 | 86 + 86 | 172 | 696 | 98.336 / 196.672 | 24 / 24–25 |
| 120 | 122.816 / 122.864 | 32.912 / 32.864 | 69 + 69 | 138 | 560 | 122.912 / 245.824 | 30 / 30–31 |
| 128 | 131.008 / 131.056 | 144 / 96 | 65 + 65 | 130 | 528 | 131.104 / 262.208 | 32 / 32–33 |

Il simulatore Nettle esegue esattamente gli stessi lotti con zero invii e ricezioni su socket. In ogni configurazione si raccolgono M byte per CBC e si trasformano M byte direttamente nei vettori. In AF_ALG ogni invio ha una ricezione, un accept4 e un close. Al totale si aggiungono otto chiamate per aprire, configurare e chiudere la coppia con chiave. `strace -c` sul processo host registra inoltre tre close esterni in entrambe le modalità.

**Limiti osservati.** La [prova di trasporto](../../../tools/smb-datapath/backend-close/native/capacity.c) separata dal CCM interroga i socket operativi senza cambiare i budget. Su entrambi i [driver host](../../../tools/smb-datapath/backend-close/native/capacity.csv), SO_SNDBUF e SO_RCVBUF sono 212.992 B. A 212.976 e 212.992 B i risultati coincidono integralmente con Nettle. A 213.008 B l'invio restituisce 212.992 B senza errore di sistema e viene scartato. Il valore −1 nella colonna recv indica qui che il test ha chiuso senza ricevere. Il vincolo di invio non determina il limite indipendente della ricezione. Il valore non si trasferisce a r4.

A 128 KiB **interni** il primo invio resta 131.072 B compreso il prefisso. Nella [forma storica](../../../tools/smb-datapath/provider-8m/shape.csv), 128 KiB di **file** portano invece a M = 131.152 B e vengono esclusi prima di inviare. Al massimo M ammesso da I0, 131.072 B, [CBC ed ECB richiedono](tools/smb-datapath/provider/lengths.csv) 131.136 e 131.088 B. Il test di solo trasporto li verifica entrambi sul PC. Il generatore r4 e il suo limite restano intatti.

**Scelta prima del ferro.** Si propongono 32 e 120 KiB per misurare il contrasto fra memoria privata e numero di attraversamenti nel campo di dimensioni già raggiunte dai due invii di C sul NAS. A 128 KiB si risparmierebbero altri otto invii per READ rispetto a 120, richiedendo 8 KiB di heap in più per richiesta e superando la taglia dei due invii fisici di C. Nessuna previsione di velocità sul Kirkwood.

**Memoria.** Una sola allocazione per richiesta, di 32.800 B nella variante minima, copre il lotto da 32 KiB più 16 B di riporto e 16 B di tag. La colonna `workspace_wipe_B` misura la sola pulizia di questa allocazione. Due operazioni sovrapposte richiedono 65.600 B di capacità logica. La coppia locale di 184 B è già inclusa nei frame compilati. Con `-O2 -fstack-usage` i frame propri di `tx_read` e `encrypt_blocks` sommano 448 B su [ARM](../../../tools/smb-datapath/backend-close/native/arm.stack) e 624 B su [host](../../../tools/smb-datapath/backend-close/native/host.stack). Restano fuori chiamante, descrittori della richiesta, risposta già posseduta, allocator, stack di librerie e kernel. Il test possiede separatamente la copia di confronto e il riferimento integrale. La stima Linux per lotto pieno da 32 KiB e pagine da 4 KiB, alle condizioni di I2, è 8 pagine TX e 8–9 pagine utente RX vincolabili, 16 e 16–18 per due richieste. Memoria kernel effettiva, pin, residenza e pressione su Kirkwood restano ignoti.

### Riprodurre il secondo ciclo

Usare gli stessi percorsi assoluti HEADERS, CC, QEMU e REPLAY indicati nella riproduzione di I1. Host con GCC 15.2.0, Nettle 3.10 e sanitizzatori, cross GCC 13.3.0. Il programma di prova è compilato con `OFFLINE_CHECKS`. La controprova su un READ pieno per taglia e la misura statica dei frame impiegano gli oggetti compilati separatamente senza questi agganci. Le librerie esterne usano i binari ordinari. Per la sola variante AF_ALG host sono necessari i due driver AES-NI nominati e strace. Il [runner](../../../tools/smb-datapath/backend-close/native/verify.sh) la esegue soltanto su richiesta. Nessun accesso al NAS.

```sh
D=tools/smb-datapath/backend-close/native
(cd "$D" && sha256sum -c SHA256SUMS)
r=$(mktemp -d)
CHECK_HOST_AFALG=1 bash "$D/verify.sh" "$r"
for f in arm host afalg matrix checks; do cmp "$r/$f.csv" "$D/$f.csv"; done
```

In assenza del trasporto locale omettere `CHECK_HOST_AFALG=1` e confrontare solo arm e host. I file .su grezzi includono il percorso del checkout. I file .stack conservano solo i nomi relativi e i valori del compilatore. Il totale dei close di processo può variare con il caricatore.

### Prova autonoma ARM prima di qualsiasi listener

Il [programma](../../../tools/smb-datapath/backend-close/native/probe.c) riceve esplicitamente il provider, la porzione 32 o 120 e uno stadio. Ogni processo genera una sola fixture pubblica. Lo stadio `kat` esegue il vettore CAVS con il nucleo `seal`, senza il filtro SMB. `edge` e `full` invocano `tx_read` su M = 131.073 oppure 8.388.688 B. Il massimo viene verificato con i tre vettori adiacenti e disgiunti della fixture. La versione ARM consente solo `nettle` o `marvell`, quella host solo `nettle` o `host-aesni`. Nessun cambio automatico di provider.

Per un passaggio sul ferro l'operatore del banco deve verificare separatamente il binario, la Nettle di r4 e i provider registrati. Sul primo socket operativo di ciascun descrittore con chiave si leggono SO_SNDBUF e SO_RCVBUF. Entrambi devono coprire la porzione selezionata. Le quattro getsockopt sono aggiuntive rispetto ai conteggi della matrice. Si richiedono i nomi letterali dei driver e il successo delle singole operazioni. Un IRQ da solo non qualifica una risposta. Dopo la cifratura Nettle rigenera il testo di prova a porzioni da 4 KiB, confronta tutti i byte, il tag e il digest SHA-256 di cifrato più tag. Il programma registra solo gli esiti e le misure.

La durata monotona e la CPU del thread coprono una chiamata con setup, controlli di budget, chiusure e pulizia. User, system, fault e massimi RSS provengono da `getrusage` del processo singolo. Il picco è cumulativo, anche una differenza nulla non misura l'heap. L'intervallo di verifica comprende contabilità successiva e confronto. La generazione iniziale, la verifica e la stampa sono esterne al tempo TX. Il programma non rileva il numero di IRQ né i pin reali. L'uso di una coppia di socket nuova a ogni richiesta differisce dal riuso per chiave di C.

Richiedere uscita zero e un record JSON completo per ogni stadio. Il [controllo locale](../../../tools/smb-datapath/backend-close/native/check-probe.py) richiede nome, budget, volume dei due passaggi, numero esatto di operazioni e confronti riusciti. Fermarsi in caso di risultato assente, errore, watchdog, SIGALRM a 45 s, identità incerta o anomalia del sistema. Non accedere al servizio se la prova autonoma non passa. Il successo autorizza solo la valutazione tecnica dell'aggancio in un listener isolato dopo review indipendente. Non dimostra comportamento, prestazioni o affidabilità Samba.

### Riprodurre il controllo offline della sonda

Con lo stesso ambiente del secondo ciclo, [compilare la sonda](../../../tools/smb-datapath/backend-close/native/build-probe.sh) separatamente. La procedura non trasferisce il binario e non attiva Marvell. Su `8429622` hanno superato la verifica 18 combinazioni di due taglie, tre stadi e tre percorsi, ovvero Nettle host e ARM926 emulato, più AF_ALG AES-NI host. I test host sono compilati con ASan e UBSan. Il binario ARM v5TEJ usa libnettle.so.8, libc.so.6 e ld-linux.so.3 della root r4. La verifica locale richiede l'impronta di Nettle prima della compilazione.

```sh
D=tools/smb-datapath/backend-close/native
r=$(mktemp -d)
CHECK_HOST_AFALG=1 bash "$D/build-probe.sh" "$r"
(cd "$r" && echo 'a468865bae611936af866fb0f206cc5d8bcfe2103cb7a2b1e24e752ec62009eb  native-probe.arm' | sha256sum -c -)
```

Per controllare a parte un record esistente basta specificare le tre coordinate, ad esempio `python3 -B "$D/check-probe.py" marvell 32 edge < "$report"`. Il processo di acquisizione deve verificare separatamente il codice di uscita e la provenienza del record.

### Risultato fisico della sonda autonoma

B0 ha eseguito sei processi sul NAS senza client del listener, nell'ordine della tabella. B1 ha ricontrollato tutti e sei i report locali contro la revisione fissata di `check-probe.py`, il piano, le ricevute e la chiusura del banco. **Sei successi su sei, nessuna interruzione.** I bind nominativi sono riusciti per `mv-cbc-aes` e `mv-ecb-aes`. Gli invii e le ricezioni hanno restituito esattamente i volumi richiesti. Per ciascuna risposta coincidono i dati, il tag e SHA-256 di cifrato più tag. La combinazione della selezione esplicita, dei completamenti e dei confronti attribuisce il percorso ai due driver. Restano ignoti i dettagli interni di esecuzione per porzione DMA.

| Stadio | Tetto KiB | M, B | Invii CBC + ECB | TX ms | CPU thread ms | User ms | System ms | Fault minori |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CAVS | 32 | 32 | 1 + 1 | 2,161 | 0,716 | 0,693 | 0,000 | 11 |
| CAVS | 120 | 32 | 1 + 1 | 1,193 | 0,984 | 0,000 | 0,971 | 32 |
| Soglia | 32 | 131.073 | 5 + 5 | 8,810 | 4,482 | 0,000 | 4,483 | 11 |
| Soglia | 120 | 131.073 | 2 + 2 | 15,883 | 4,722 | 0,000 | 4,699 | 32 |
| Pieno | 32 | 8.388.688 | 257 + 257 | 787,192 | 247,356 | 92,846 | 154,512 | 10 |
| Pieno | 120 | 8.388.688 | 69 + 69 | 885,351 | 225,697 | 67,078 | 158,622 | 32 |

Le quattro letture dei budget di ogni processo valgono tutte 180.224 B. Il margine rispetto al tetto è 147.456 B a 32 KiB e 57.344 B a 120 KiB. Non è stato cercato il massimo sul NAS. Per M pieno i contatori del programma rilevano 16.777.456 B per verso e rispettivamente 2.068 e 564 chiamate al trasporto inclusi i controlli del budget. Sul NAS non è stato eseguito strace. I massimi RSS prima e dopo TX sono 9.388 e 9.548 KiB per il primo caso pieno, 9.252 e 9.500 KiB per il secondo. Nessun major fault nei sei intervalli TX.

Il tempo di verifica separato per i due messaggi pieni è 2.342,043 e 3.939,930 ms, la rispettiva CPU di verifica 1.560,937 e 1.564,040 ms. Questo intervallo include la rigenerazione della fixture, la cifratura Nettle e il confronto con digest. La diversa durata a CPU quasi uguale invita alla cautela anche sui tempi TX. User e system sono letture di processo con perimetro leggermente diverso dal clock del thread. Non si sommano alla CPU del thread e non rappresentano l'intero costo di sistema. C'è una sola osservazione per cella, a ordine fisso. Non si deduce un vincitore tra le taglie, né una banda SMB.

### Scambio SIM-06 della sonda

[Manifest](../../../tools/smb-datapath/closure/sim06/closure-native-probe/manifest.json) · [osservazioni](../../../tools/smb-datapath/closure/sim06/closure-native-probe/windows.jsonl) · [riduttore](../../../tools/smb-datapath/closure/native_probe.py). Lotto additivo `closure-native-probe`, senza addestramento né confronto temporale di servizi. Gli hash delle ricevute, dell'acquisizione, del binario e del verificatore sono distinti dai riferimenti ai moduli archiviati di r4. Il piano rinvia alle otto prove di configurazione di B0. Non è stato eseguito un nuovo hash dei moduli caricati. MD risultava inattivo alla chiusura. I clock monotoni del NAS per TX e del PC per il tentativo restano separati e senza calibrazione. L'unità di `cesa_ops` è il messaggio CCM verificato. `probe_measurement` conserva separatamente operazioni CBC/ECB, volumi, CPU, RSS e intervallo di verifica. I campi di servizio non pertinenti sono nulli con motivo, lo scambio TCP è vuoto. Una prova interrotta conserva l'identità del tentativo senza inventare misure. Gli stadi mai avviati sono contati a parte.

Il primo comando usa soltanto dati pubblici. I successivi richiedono l'archivio privato e ricostruiscono il lotto in una directory nuova, senza contattare il NAS.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/test_native_probe.py"
r=$(mktemp -d)
python3 -B "$T/native_probe.py" "$source_batch" "$r/export"
diff -r "$T/sim06/closure-native-probe" "$r/export"
```

## I2 · Interfaccia Linux, selezione, costi

[AF_ALG 6.12](https://docs.kernel.org/6.12/crypto/userspace-if.html) · [API AEAD della revisione](https://github.com/gregkh/linux/blob/v6.12.119/Documentation/crypto/api-aead.rst) · [Dichiarazioni](https://github.com/gregkh/linux/blob/v6.12.119/include/crypto/aead.h) · [Impronte del sorgente C2](../../../tools/smb-datapath/backend-close/kernel.sha256).

* [Configurazione e moduli ricontrollati](tools/smb-datapath/provider/check-c2.sh). C2 ha CRYPTO_DEV_MARVELL_CESA e USER_API modulari. USER_API_SKCIPHER è spento ma LCD Lab porta `extra/revival/algif_skcipher.ko` dipendente da af_alg. Mancano algif_aead e ccm nell'indice. Le [patch Revival 0002–0007](../../../buildroot/board/ts419/patches/linux/) toccano hash, HMAC e relativo supporto. Non aggiungono un cifrario. Il modulo Marvell importa registrazioni skcipher e ahash, coerenti con [cesa.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cesa.c) e [cipher.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cipher.c).
* Secondo [Kconfig](https://github.com/gregkh/linux/blob/v6.12.119/crypto/Kconfig), per una prova **software** su altra build servirebbero NET, CRYPTO_USER_API_AEAD con AEAD, SKCIPHER e USER_API, CRYPTO_CCM con CTR, HASH, AEAD e MANAGER, più un provider AES come CRYPTO_AES. Quest'ultimo è spento su C2, CRYPTO_LIB_AES=m è una dipendenza del driver. [ccm.c](https://github.com/gregkh/linux/blob/v6.12.119/crypto/ccm.c) richiede cbcmac(aes) via hash e ctr(aes) via skcipher. I template generici cbcmac e [ctr](https://github.com/gregkh/linux/blob/v6.12.119/crypto/ctr.c) consumano un crypto_cipher. I due skcipher CESA ecb(aes) e cbc(aes) non corrispondono né a quei nomi e ruoli né a quel tipo base. Una build diversa richiederebbe verifica delle registrazioni e della scelta concreta dei figli. Non è stato compilato un kernel che risponderebbe solo alla domanda software.
* [algif_skcipher](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_skcipher.c) può processare blocchi prima della fine e attende il completamento sincrono sotto lock del socket. L'eventuale stato di continuazione riguarda lo skcipher. [algif_aead](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_aead.c) attende invece la fine di MSG_MORE. Accodare più porzioni prima di recv mantiene l'input pendente. Se il budget RX o il buffer è insufficiente, la quantità passata alla singola operazione può essere ridotta o rifiutata. Leggere a porzioni non espone lo stato CCM. Anche un completamento asincrono del kernel riguarda una richiesta AEAD intera.

### Contabilità per richiesta

Le cifre seguenti sono **dimensionamenti da sorgente** verificati anche da B2. Le misure dirette di memoria del kernel, pin, attese e picchi concorrenti sono ignote. La nuova sonda autonoma è riportata a parte. Separare le [misure storiche del worker](smb-8m-memory.md) da questi conti.

* **Worker.** Stock richiede M + 16 B e 32 B per AAD, quindi 123.008 B a 120 KiB e 8.388.736 B a 8 MiB, esclusi i movimenti interni di realloc, la risposta Samba e la coda. I tre array statici r4 valgono 131.136 + 131.088 + 131.072 = 393.296 B per processo, escluso padding. Il terzo serve a RX. Con due worker distinti a 120 KiB si hanno 246.016 B logici transitori e 786.592 B di capacità statica. La residenza non è garantita.
* **C a 120 KiB.** Arrotondato M a blocchi di 16 B, i due invii aggiungono rispettivamente 64 e 16 B. Risultano 123.024 e 122.976 B, quindi 246.000 B a ogni direzione API. [Al limite M = 131.072 B](tools/smb-datapath/provider/lengths.csv) salgono a 131.136 e 131.088 B. Il limite è dell'adattatore. La [capacità del socket](https://github.com/gregkh/linux/blob/v6.12.119/include/crypto/if_alg.h) dipende da sk_sndbuf arrotondato alla pagina, minimo una pagina, meno i byte pendenti. Il valore storico di wmem_default e wmem_max era 180.224 B, 44 pagine da 4 KiB. I valori SO_SNDBUF e SO_RCVBUF dei socket storici di C restano ignoti. Quelli della sonda autonoma sono riportati sopra.
* **Pagine e DMA.** Per invio ordinario [af_alg.c](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c) alloca pagine TX e copia l'input. Le pagine RX dell'utente possono essere vincolate fino al completamento. Con buffer contiguo, budget sufficiente e ricezione intera, a 120 KiB ciascuna fase richiede 31 pagine TX e copre 31–32 pagine utente RX secondo allineamento. Le fasi sono seriali, quindi non sommare i picchi. Due processi in parallelo possono impegnare 62 pagine TX e 62–64 pagine RX. Sullo stesso processo il lock porta la contesa al software. Esclusi socket, liste scatter/gather e descrittori. La [SRAM Kirkwood](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood.dtsi) da 2.048 B, meno 128 B di [offset](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cesa.h), lascia 1.920 B per porzione. Servono almeno 65 porzioni dati TDMA per invio a 120 KiB. Mappatura DMA delle liste, accodamento, attesa e rilascio hanno costi propri. Numero esatto di descrittori, IRQ e tempo restano ignoti.
* **I2 ipotetico a 8 MiB.** Già l'ingresso AAD + M richiederebbe 8.388.720 B cumulativi prima della ricezione intera. Con budget adeguati, un invio ordinario contiguo e una ricezione contigua da 8.388.736 B comporterebbero 2.049 pagine TX aggiuntive e 2.049–2.050 pagine RX del chiamante. Per due richieste indipendenti, 4.098 TX e 4.098–4.100 RX. I pin non costituiscono una seconda copia privata. Vettori separati cambiano la geometria. Il caso esclude metadati e non presuppone che il socket attuale accetti la richiesta. Più invii non riducono la quantità da conservare. Nessuna stima di CPU grande viene derivata da C.

## I3 · Decisione e manutenzione

La [documentazione Linux corrente](https://docs.kernel.org/crypto/userspace-if.html) dichiara AF_ALG deprecato e rimosso l'accesso agli acceleratori. Da Linux 7.3 sono inoltre documentate restrizioni predefinite sugli algoritmi. Il risultato locale con le istruzioni della CPU AES-NI su Linux 7.0 non prova la disponibilità di acceleratori esterni. Per il NAS resta specifica la combinazione 6.12.119 e moduli r4. Nessuna modifica alle restrizioni di sistema. Per C occorrono riqualifica su ogni immagine, selezione esplicita compatibile con le policy, verifica del provider e del fallback su indisponibilità e contesa, review della modifica privata GnuTLS e prove concorrenti con rollback a software. La negoziazione del massimo riguarda anche gli altri client. Nessun cambio durante una sessione o passaggio automatico dal listener di laboratorio al servizio ordinario.

Il secondo ciclo dimostra che è possibile sperimentare con i contratti skcipher disponibili senza esigere una nuova API CCM del kernel. Rimane a carico del progetto la manutenzione dell'adattatore privato. Per passare dalla sonda autonoma a H occorrono una campagna separata autorizzata su Kirkwood e una revisione del percorso completo. L'aggancio sperimentale di B3 precede la raccolta di GnuTLS, conservando i controlli su ambito, handle, chiave, policy FIPS, vettori, proprietà e coda già descritti per B3. Stima di pianificazione di 2–4 giorni persona per integrazione e vettori nel listener privato, 3–5 per guasti, concorrenza, memoria e attribuzione sul ferro, più riqualifica a ogni aggiornamento. Esclusi manutenzione futura e supporto upstream.

La verifica autonoma ha coperto il confronto di dati e tag su due tetti interni fino a 8.388.688 B. Restano da misurare i pin al crescere di M e da provare due richieste simultanee sul ferro con provider identificato. Verificare cancellazione, chiusura in corso, esaurimento memoria, contesa, ritiri e pulizia. Usare fallback solo con input integro e prima di effetti incerti. Dopo trasformazione parziale senza recupero garantito scartare tutto, impedire accodamento e rilascio anticipato, attendere il ritiro delle operazioni. Nessun riavvio cieco, tag intermedio o nuova costruzione.

## Review incrociata di B3

Esito statico favorevole per il solo listener isolato della revisione B3 `929d8c1`, subordinato alla prova autonoma Marvell della stessa taglia. Le impronte di `tx.c`, `tx.h` ed `extract.py` concordano con il codice della matrice. Il ponte riusa il filtro storico, preserva i controlli su handle, chiave e FIPS e passa i tre vettori a `tx_read`. Una volta tornato, solo `SEALED` insieme a `PUBLISHED` consente la copia del tag. `DECLINE` permette la delega e invalida l'attribuzione Marvell su quella READ. `DISCARD` propaga errore senza ripetere sul buffer modificato. La DSO del listener non include le quattro getsockopt della sonda. Richiedere corrispondenza fra mapping, negoziazione protetta, richieste effettive, digest indipendente e log per ciascun GET diagnostico. In assenza di log l'attribuzione diretta per risposta resta ignota.

Esaminati `closure/shapes.c`, `verify.sh` e P4 della revisione B3 `3b4db06` insieme a [tx.c](tools/smb-datapath/tx-buffers/tx.c), [build.sh](tools/smb-datapath/tx-buffers/build.sh) e al cursore. Esito favorevole per il laboratorio. Il perimetro sincrono conserva l'handle e la chiave Samba originali, ripristina lo scope esterno e lascia passare fuori filtro le altre forme. I tre vettori disgiunti validi sono header, corpo e dati. Oltre 131.072 B di messaggio il test distingue il cursore dal percorso stock. Il caso pieno a 32 KiB richiede 257 lotti e 259 chiamate, coerenti con la prova generica. Le fixture di padding, controllo, split e compound verificano l'interfaccia di cifratura, senza convalidare scambi completi sul filo.

L'iniezione di tre errori del riallocatore riguarda lo stock a 120 KiB, anche in modalità stream32. La verifica di tag e dati intatti vale prima della trasformazione. Il cursore in-place può aver modificato i vettori in errore e in quel caso l'intera risposta va scartata. P4 è necessaria per interruzione, recupero e altri client. Il test non prova la cancellazione asincrona. L'interposizione e la struttura privata di Samba richiedono le impronte verificate. Il valore 232 B nel log copre le sole aree esplicite del cursore. Nessun via libera alla distribuzione automatica.

## Riproduzione

Dalla radice del checkout servono una sorgente Linux C2 con le patch applicate, l'archivio C2, un [replay TX verificato](tools/smb-datapath/tx-buffers/README.md), gli header comuni di sviluppo GnuTLS 3.8.12 e Nettle 3.10.2, i sorgenti di GnuTLS 3.8.13 e il cipher.c privato archiviato. Usare percorsi assoluti. Il [controllo](../../../tools/smb-datapath/backend-close/verify.sh) verifica prima [impronte](../../../tools/smb-datapath/backend-close/SHA256SUMS), header, sorgenti e ABI. Richiede GCC host, binutils, Python 3 e Bash. Usati GCC ARM 13.3.0 e QEMU ARM926. ASan e UBSan strumentano il programma host. Le librerie esterne usano i binari ordinari. Il caricatore ARM deve risolvere la GnuTLS privata e la Nettle r4. Nessuna chiamata a dispositivi o socket del NAS.

```sh
export K="$linux_c2_source" C2="$archive/images/c2-c0-base" REPLAY="$out/tx-replay"
export CC="$toolchain/bin/arm-linux-gcc" QEMU="$qemu/bin/qemu-arm" HEADERS="$headers/usr/include"
D=tools/smb-datapath/backend-close
bash "$D/verify.sh" "$gnutls_source/lib/nettle/cipher.c" "$archive_r4/cipher.c" "$gnutls_source/lib/crypto-api.c"
```

Per controllare a parte le sei prove fisiche, con accesso all'archivio privato di B0, eseguire dalla radice `checks="$PWD/tools/smb-datapath/backend-close/preflight.sha256"` e poi `(cd "$preflight" && sha256sum -c "$checks")`. Per ogni proof.json leggere solo le quantità in proof.data_parts, il profilo e i campi di verifica. I dati grezzi restano locali.
