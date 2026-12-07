# Samba SMB 3.1.1 e composizioni Crypto API

L'audit usa i sorgenti della RC25 pubblica e recupera le misure fisiche pertinenti già archiviate per il TS-419P+. Le prove del ciclo RC25 e quelle sul PC o in QEMU hanno ambienti distinti. I risultati qui sotto non richiedono modifiche al driver CESA. [Qualificazione RC25](../v1.0-rc25/README.md#cesa-and-application-crypto) · [Configurazione Samba](../../../buildroot/full-system/smb-read-only.conf)

## Percorsi effettivi

La RC25 usa Samba 4.22.11, GnuTLS 3.8.13 e Nettle 3.10.1. Il server impone SMB 3.1.1 e la firma, offre CMAC prima di GMAC e mantiene HMAC-SHA256 nella lista. La cifratura dipende dalla condivisione e dalla suite negoziata. All'avvio del servizio, il wrapper seleziona la libreria dedicata dopo aver verificato il manifesto, la disponibilità di `algif_skcipher` per il kernel in uso e i due driver AES. Controlla inoltre il mapping effettivo della libreria. [Configurazione Samba](../../../buildroot/full-system/smb-read-only.conf) · [Selezione del processo](../../../buildroot/full-system/revival-smb-read-only) · [Integrazione CESA](../../../cesa/README.md)

Il controllo sul NAS dopo le prove ha identificato il processo Samba dedicato e il mapping di `/usr/lib/revival/samba-cesa/libgnutls.so.30`. Il mapping attesta la libreria selezionata. L'esecuzione di una particolare richiesta sul silicio dipende dalla suite e dalle condizioni di fallback, come mostrano i contatori IRQ del banco fisico.

| Percorso | Dove lavora la CPU |
| --- | --- |
| Lettura SMB | Samba crea gli iovec, programma la lettura VFS asincrona se ammessa o usa il percorso di lettura ordinario. La risposta attraversa la coda dei socket TCP. Il ramo `sendfile` rifiuta esplicitamente le richieste firmate o cifrate. Anche senza tali protezioni richiede un file regolare e una richiesta non composta, dopo il tentativo AIO. |
| Scrittura SMB | Il server riceve, autentica o decifra il PDU, controlla il framing e consegna il buffer al VFS. Il costo include copia TCP, validazione SMB e pagina del filesystem, anche con file in tmpfs. |
| Firma CMAC | Samba usa l'API MAC GnuTLS, che alimenta Nettle a partire dagli iovec. Il CMAC software applica AES in catena a ogni blocco. Il backend privato seleziona soltanto AES-128-CCM e lascia invariata la firma. |
| Firma GMAC | Samba invia gli iovec come AAD attraverso l'API AEAD AES-GCM di GnuTLS. Il percorso usa GHASH sul messaggio e AES per mascherare il tag. Il costo AES per il singolo tag resta piccolo rispetto a GHASH nel banco ARM926. |
| Cifratura CCM | Samba usa il transform SMB e le API GnuTLS AEAD v2 in-place. Per AES-128-CCM GnuTLS raccoglie AAD e payload in buffer contigui, riserva spazio per il tag e copia il risultato negli iovec. La libreria privata ottimizza la composizione CCM con due richieste `skcipher` per messaggio, `mv-cbc-aes` per il MAC e `mv-ecb-aes` per i blocchi contatore. |

[Samba 4.22.11, lettura](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c) · [Scrittura](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_write.c) · [Formazione e invio delle risposte](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c) · [Firma e transform](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c) · [GnuTLS 3.8.13](https://gitlab.com/gnutls/gnutls/-/blob/3.8.13/lib/crypto-api.c)

Nell'offload CCM i due socket con chiave sono riusati e i socket operativi sono creati e chiusi per PDU. Ogni richiesta comprende `accept4`, `sendmsg`, `recv` e `close`. Sul lato TX AF_ALG copia l'ingresso in pagine del kernel. Il CBC calcola tutti i blocchi e li restituisce anche se il MAC usa soltanto l'ultimo. La preparazione del contatore, lo XOR e parte delle copie rimangono in userspace. In decifratura il plaintext rimane nello scratch fino alla verifica del tag. Forma del PDU fuori profilo, errore di trasporto o contesa possono attivare il percorso software. Il limite di 128 KiB vale per il messaggio passato al backend, incluse le intestazioni interne SMB. [Generatore GnuTLS](../../../cesa/smb-ccm-transform-lab/prepare.py) · [Composizione CCM](../../../cesa/src/ccm-batch-fixture.c) · [AF_ALG Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c) · [Socket skcipher](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_skcipher.c)

## Evidenze fisiche già disponibili

Tre repliche per modalità e verso, file sintetico da 8 MiB in RAM, limite delle richieste a 64 KiB, stesso client e SHA-256 indipendente. I tempi comprendono la connessione e l'autenticazione. Il costo CPU è quello complessivo del NAS da `/proc/stat`, esclusi idle e iowait. Include servizi concorrenti e monitoraggio SSH. La misura di occupazione prima del banco era del 44% e non viene sottratta. [Evidenze pubbliche RC25](../v1.0-rc25/README.md#cesa-and-application-crypto)

| Protezione | GET / PUT, MiB/s | CPU NAS GET / PUT, ms/MiB | IRQ CESA GET / PUT |
| --- | ---: | ---: | ---: |
| GMAC | 2,84 / 2,85 | 261,25 / 256,25 | 0 / 0 |
| CMAC | 6,04 / 5,28 | 147,50 / 150,00 | 0 / 0 |
| AES-128-CCM | 4,58 / 3,62 | 165,00 / 232,50 | 544 / 540 |

Il banco concorrente da 48 MiB, con recheck rTorrent, ha misurato 2,70 MiB/s in lettura con GMAC e 4,19 con CMAC. Ha verificato integrità e sovrapposizione nelle sei copie, con dispersione che limita la precisione prestazionale. Un altro banco concorrente da 48 MiB ha osservato la cifratura hardware e la verifica indipendente della copia in CCM. Il banco Media 1.0.1 ha riportato 4,51 MiB/s con CCM, 48,78 con NFSv3 e 86,33 con ReadyMedia HTTP su 117,88 MiB da disco per protocollo. Le differenze di programma e il singolo passaggio per protocollo non permettono di ripartire il costo fra Samba, VFS e TCP. [Qualificazione RC25](../v1.0-rc25/README.md#cesa-and-application-crypto) · [Prestazioni documentate](../../../wiki/docs/testing/performance.md)

Il microprofiling della precedente immagine RC25 con SHA-256 `2524e9…` riproduce la sola firma calda in QEMU ARM926 su vettori da 64 KiB. La firma usa 60,54 ms CPU/MiB in GMAC e 17,53 in CMAC. GHASH isolato usa 60,89, una copia bulk 0,149. L'interposizione ha contato 76 B copiati per PDU GMAC e 128 per CMAC, inclusa la preparazione del banco, senza osservare copie da 64 KiB o allocazioni nel gruppo `malloc`, `calloc`, `realloc`. Restano fuori copie inline, allocator privati, Samba VFS e TCP. Il costo simile fra GHASH isolato e GMAC identifica GHASH come candidato principale per quella firma software. I millisecondi di QEMU non stimano quelli del Feroceon.

La variante storica dello XOR Nettle anche in decifratura ha migliorato il PUT isolato in RAM del 18,2%, ma il recheck concorrente ha perso il 9,0% nella mediana, con lo stesso segno in tutte e quattro le coppie. La configurazione stabile ha conservato il percorso già qualificato. Il confronto riguarda la RC8 del medesimo target e orienta la decisione, mentre una riadozione richiederebbe evidenza sulla RC25 effettiva.

## Composizioni native

| Algoritmo | Evidenza e decisione |
| --- | --- |
| `cmac(aes)` | Su Linux 6.12 il template SHASH richiede un `crypto_cipher` AES sincrono a blocco singolo. Marvell CESA registra AES come due `skcipher` asincroni ECB e CBC, incompatibili con quel figlio. Escluso come via nativa per accelerare la firma CMAC con questo driver. |
| `ccm(aes)` | Il template standard combina `ctr(aes)` e `cbcmac(aes)`. I template generici di entrambi dipendono da un `crypto_cipher`; il ramo `ccm_base` accetta figli già registrati dei tipi previsti, senza trasformare `mv-ecb-aes` o `mv-cbc-aes` in quei modi. In ARM926 la suite ha usato `ccm_base(ctr(aes-generic),cbcmac(aes-generic))`. Nessun provider CCM CESA è stato dimostrato sul Kirkwood. |
| `gcm(aes)` e firma GMAC | Il catalogo Kirkwood della qualifica registra ECB/CBC per AES e nessun provider hardware GHASH. Il costo GHASH già misurato rende marginale l'ipotesi di scaricare solo il blocco AES del tag. GMAC resta disponibile per compatibilità. |

[CMAC Linux 6.12](https://github.com/torvalds/linux/blob/v6.12/crypto/cmac.c) · [CCM e CBC-MAC](https://github.com/torvalds/linux/blob/v6.12/crypto/ccm.c) · [CTR](https://github.com/torvalds/linux/blob/v6.12/crypto/ctr.c) · [ECB/CBC Marvell](https://github.com/torvalds/linux/blob/v6.12/drivers/crypto/marvell/cesa/cipher.c)

Una prova host Linux 7.0 ha verificato il CMAC AF_ALG con il vettore RFC 4493 e il CCM AF_ALG in entrambi i versi contro AESCCM di Python cryptography. CCM ha respinto un tag alterato. Nella stessa sessione `/proc/crypto` ha registrato `cmac(aes-lib)` e `ccm_base(ctr-aes-vaes-avx2,cbcmac(aes-lib))`. Sono prove di correttezza e identificazione del provider host. La combinazione VAES dipende dalla macchina x86 e non è applicabile al Kirkwood. Il nome standard dell'algoritmo può risolversi in composizioni molto diverse. [RFC 4493](https://www.rfc-editor.org/rfc/rfc4493.html)


Sul TS-419P+ avviato con Linux 6.12.119 Revival, i bind AF_ALG per `mv-ecb-aes` e `mv-cbc-aes` sono riusciti. I bind per `ctr(aes)`, `cmac(aes)`, `ccm(aes)` e `gcm(aes)` hanno restituito `ENOENT`. Il catalogo registrato dopo la prova conteneva ECB e CBC CESA di tipo `skcipher` a priorità 300. Il riscontro descrive gli algoritmi utilizzabili tramite AF_ALG su questa configurazione e va letto insieme ai vincoli dei template sopra.

## Nuova misura del percorso senza protezione in QEMU ARM926

Il banco usa Linux 6.12.119 `versatilepb`, un solo core ARM926, 256 MiB e la root del profilo servizi compilato dai sorgenti pubblici. Server e client Samba 4.22.11 eseguono in emulazione. Il server usa GnuTLS stock e un passdb effimero con autenticazione. Il solo ingresso host è un forward vincolato a loopback, con rete QEMU in modalità `restrict=on`. Passdb, stato e file sintetico da 8 MiB risiedono in tmpfs. La prova senza firma e cifratura riguarda soltanto questo laboratorio. Per ciascuna configurazione ci sono tre GET e tre PUT, con rotazione dell'ordine. Il tempo include connessione e autenticazione. I contatori `/proc/stat` riportano CPU complessiva del guest senza idle o iowait, con tick da 10 ms. La cattura di rete resta attiva in tutte le prove.

| Protezione nel guest | 64 KiB GET / PUT, MiB/s | 64 KiB CPU GET / PUT, ms/MiB | 96 KiB GET / PUT, MiB/s | 96 KiB CPU GET / PUT, ms/MiB |
| --- | ---: | ---: | ---: | ---: |
| Senza firma e cifratura | 12,01 / 12,34 | 70,00 / 63,75 | 14,48 / 13,29 | 53,75 / 60,00 |
| CMAC software | 7,66 / 7,40 | 95,00 / 100,00 | 8,24 / 7,88 | 87,50 / 86,25 |
| GMAC software | 3,16 / 3,16 | 227,50 / 227,50 | 3,39 / 3,29 | 218,75 / 225,00 |
| AES-128-CCM software | 5,83 / 5,69 | 123,75 / 125,00 | 6,27 / 5,84 | 112,50 / 121,25 |

Tutte le 48 copie hanno passato SHA-256. Il riassemblaggio TCP della cattura ha verificato il dialetto SMB 3.1.1, le suite selezionate e, nelle tre modalità in chiaro, 128 PDU dati da 64 KiB per copia nel primo ciclo. Il secondo ciclo ha riusato lo stesso file e trasmesso 85 PDU dati da 96 KiB e un PDU finale da 32 KiB. Il flag di firma era rispettivamente assente o presente come previsto. Il banco cifrato ha mostrato transform SMB in entrambe le direzioni e la selezione AES-128-CCM. La differenza fra modalità quantifica il costo addizionale della protezione nel banco. Le due taglie sono state provate in avvii separati. La misura a 96 KiB orienta il banco fisico, con maggiore variabilità nella lettura senza protezione. Il percorso di base comprende VFS, allocazioni, emulazione della rete e TCP. La ripartizione esatta fra gli stadi e il limite fisico del NAS restano distinti da questo banco. Il [confronto fisico](#confronto-fisico-delle-richieste-smb) misura il delta di dimensione e il comportamento del backend CESA.

Il controllo a 32 KiB, con la sola firma CMAC e lo stesso file, ha verificato 256 PDU dati firmati da 32 KiB per copia e sei SHA-256 corretti. Le mediane GET e PUT sono 6,52 e 6,19 MiB/s, entrambe con 120 ms CPU guest/MiB. Nel banco, l'aumento della richiesta riduce il costo per MiB per lo stesso algoritmo. Il confronto fisico qui sotto riguarda soltanto le taglie effettive da 64 e 96 KiB e il caso CCM sopra soglia.

Un controllo isolato ha confrontato `use sendfile = no` con `yes` in lettura, con `aio read size = 0` in entrambi i casi per raggiungere il ramo interessato. Stesso file sintetico, GET da 8 MiB, 64 KiB per PDU, passdb autenticato e dati privi di firma o cifratura esclusivamente nel guest. Tre coppie alternate hanno passato SHA-256 e verifica del traffico. L'interposizione sulla libc del guest ha contato 0 chiamate riuscite con `no` e 128 chiamate riuscite, per 8 MiB complessivi, con `yes` in ciascuna replica. La mediana strumentata di lettura è 13,96 → 15,22 MiB/s, con 52,50 ms CPU guest/MiB in entrambi i casi. La dispersione e il costo aggiunto dalla traccia limitano il significato della differenza. L'esito dimostra che `sendfile` è raggiungibile nel controllo isolato. Per le letture SMB firmate o cifrate, resta il percorso VFS con buffer utente. [Condizioni del ramo `sendfile` in Samba](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c)

## Confronto fisico delle richieste SMB

Il banco sul TS-419P+ usa Samba 4.22.11 e la GnuTLS dedicata della RC25, un client LAN nativo Samba 4.23.6 e un file sintetico da 12 MiB in tmpfs. Lo stesso listener di prova viene riavviato fra i gruppi per cambiare il limite SMB2 annunciato. Firma obbligatoria, autenticazione, profilo AIO e `use sendfile = no` sono comuni; la condivisione CCM richiede anche la cifratura. Ogni trasferimento è verificato con SHA-256. [Limiti SMB2 di lettura e scrittura](https://www.samba.org/samba/docs/4.22/man-html/smb.conf.5.html#SMB2MAXREAD)

La verifica separata dei frame Direct TCP conferma il dialetto SMB 3.1.1, le suite e la dimensione effettiva dei PDU. Per CCM, la lunghezza dichiarata nel transform si confronta con gli eventi del backend, registrati in un namespace di mount privato. Le misure di velocità e CPU usano poi connessioni dirette dal client LAN con il trace disattivato. La CPU totale è quella del NAS da `/proc/stat` e include l'attività di fondo nella finestra.

### Soglia AES-CCM di 128 KiB

**Il backend GnuTLS della RC25 ammette all'offload messaggi fino a 128 KiB (131.072 B), comprese le intestazioni SMB interne al messaggio cifrato.** Sopra la soglia la verifica in `ccm_lab_shape()` seleziona il percorso AES-CCM software, con verifica del tag in ricezione. La dimensione effettiva da confrontare è quella del messaggio passato al transform. [Definizione di `MAX_PAYLOAD`](../../../cesa/src/ccm-batch-fixture.c) · [Controllo della forma del messaggio](../../../cesa/smb-ccm-transform-lab/prepare.py)

| Dati del file per PDU | Messaggio CCM GET / PUT, B | PDU dati per copia | Esito in entrambi i versi |
| --- | ---: | ---: | --- |
| 64 KiB | 65.616 / 65.648 | 192 | CESA per tutti i PDU dati |
| 96 KiB | 98.384 / 98.416 | 128 | CESA per tutti i PDU dati |
| 192 KiB | 196.688 / 196.720 | 64 | Fallback software `shape-fallback` per tutti i PDU dati |

Con le intestazioni osservate nel banco, 128 KiB di dati del file produrrebbero 131.152 B in GET e 131.184 B in PUT, entrambi oltre soglia. È un calcolo a partire dalle dimensioni osservate. Le prove fisiche hanno usato 64, 96 e 192 KiB. I PDU di controllo, fuori dal conteggio dei dati, possono conservare l'offload anche quando i PDU dati passano al software. CMAC ha firmato tutti i PDU dati a 64 e 96 KiB nelle rispettive copie di verifica.

### Prestazioni e decisione sui default

Le misure temporizzate alternano 64–96–96–64 e 96–64–64–96 KiB, con quattro repliche per modalità, taglia e direzione. Seguono due GET e due PUT CCM da 192 KiB come controllo separato. Tutte le 36 copie temporizzate e le 10 copie di verifica hanno passato SHA-256. La finestra CPU comprende il campionamento via SSH e il carico di fondo, misurato al 37,4% prima della serie. La RAM disponibile ai confini dei trasferimenti è rimasta fra 362 e 377 MiB. I contatori RAID hanno registrato al più 0,53 MiB letti in una singola finestra e zero scritture.

| Protezione e taglia | GET / PUT, mediana MiB/s | CPU NAS GET / PUT, mediana ms/MiB | IRQ CESA GET / PUT, mediana |
| --- | ---: | ---: | ---: |
| CMAC, 64 KiB | 7,99 / 7,35 | 137,50 / 148,33 | 0 / 0 |
| CMAC, 96 KiB | 7,78 / 8,22 | 142,92 / 134,17 | 0 / 0 |
| AES-128-CCM, 64 KiB | 6,81 / 5,00 | 130,83 / 200,00 | 801 / 797 |
| AES-128-CCM, 96 KiB | 6,92 / 6,17 | 138,75 / 161,67 | 544 / 540 |
| AES-128-CCM, 192 KiB | 4,77 / 4,61 | 221,25 / 232,08 | 160 / 157 |

A 96 KiB la scrittura è risultata più veloce in tre coppie su quattro con entrambe le protezioni. Le mediane del throughput PUT crescono dell'11,8% con CMAC e del 23,4% con CCM. Le mediane di CPU per MiB scendono del 9,6% e del 19,2%. Le letture sono più veloci a 96 KiB in una sola coppia su quattro per ciascuna protezione. Le mediane cambiano del −2,7% con CMAC e del +1,6% con CCM, con CPU per MiB più alta rispettivamente del 3,9% e del 6,1%. Il vantaggio di scrittura riguarda il client e il carico in RAM misurati. Il confronto CCM tra 96 e 192 KiB combina l'aumento della dimensione dei PDU con il passaggio a software. La RC25 conserva i default SMB. Il listener di prova e i suoi file temporanei sono stati rimossi. Al controllo finale Samba produttivo ascoltava, RAID1 era `[UU]` e gli errori ext4 erano zero.

## Decisioni

- **Conservare CMAC come preferenza già qualificata e GMAC per interoperabilità.** Un eventuale GHASH alternativo richiede proprietà equivalenti rispetto ai canali laterali. [Audit ARMv5](armv5.md)
- **Conservare CCM con il backend GnuTLS dedicato.** I template Linux disponibili non sostituiscono il percorso CESA qualificato. Differire un nuovo backend e l'ottimizzazione dello XOR di decifratura fino a un beneficio end-to-end con carichi concorrenti.
- **Conservare i limiti SMB della RC25.** Il confronto fisico trova un beneficio in scrittura a 96 KiB e un costo CPU maggiore in lettura. Il limite annunciato dal server è un'impostazione globale e la dimensione usata dipende dal client. I 96 KiB restano un riferimento per carichi mirati di scrittura. [Documentazione Samba 4.22](https://www.samba.org/samba/docs/4.22/man-html/smb.conf.5.html#SMB2MAXREAD)
- **Escludere `sendfile` come intervento per le condivisioni protette.** Il ramo nativo osservato in QEMU riguarda il controllo isolato con protezione del payload disabilitata. Per attribuire il costo della firma e della cifratura nel banco fisico, usare lo stesso profilo AIO e `use sendfile = no` in tutte le modalità.
- **Misurare il limite fisico senza protezione solo in laboratorio isolato.** Usare file sintetici in tmpfs, autenticazione con passdb temporaneo, listener separato accessibile solo da loopback, stesso client e stessa rete di prova per ogni modalità. In caso di tunnel SSH, misurare anche il costo del tunnel e documentare che il limite osservato lo include. Il confronto del costo TCP del NAS richiede una rete di laboratorio isolata dalla LAN di produzione, con client dedicato. Il contenuto va verificato con SHA-256 indipendente e la protezione effettiva sul filo va distinta dalla sola configurazione richiesta.
