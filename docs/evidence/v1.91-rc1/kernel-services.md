# Appendice D–E · Dal READ al file sul client

**Misurato sul NAS e sul client.** Nel [pilota, seconda esecuzione](smb-server-qualification.md#pilota-fisico-con-samba-isolato) la copia cifrata usa il listener Samba isolato, NFS quello nativo. Il [JSON di H](smb-server-data/physical-idle-controls.json#L1053-L1300) riporta 44 IRQ CESA, due thread NFS stabili con 6,46 s di sistema, copertura ignota dei worker Samba e 24 MiB consegnati in tre incrementi. I gradini da 8 MiB sono compatibili anche con più READ piccoli per gradino. **Ignoto** il numero di risposte elaborate in hardware.

In entrambi i diagrammi i percorsi sono **verificati nel codice**, le frecce indicano dipendenze, non durate né un cambio obbligatorio di task. Il punto interrogativo indica una scelta **ignota** per la singola operazione. I riferimenti Linux sono a 6.12.119 nel tree locale `out/md-personalities/kit/source`, i simboli al contenuto archiviato in `out/smb-191-release/r3`, gli altri file Revival al commit delle evidenze `0ea0fb6`.

**Verificato negli artefatti.** Confronto SHA-256 per file tra l'archivio e la lettura con `debugfs -R "cat /percorso"` di `out/1.91-rc1-r3.zwbXAu/candidate.ext4`. Coincidono le librerie private Samba `libcli-smb-common` e `libsmbd-base`, GnuTLS dedicata (SHA-256 `6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4`) e i moduli LCD Lab algif_skcipher, marvell-cesa, sunrpc e nfsd. La corrispondenza conferma il codice distribuito. Resta distinto il ramo scelto a runtime.

## SMB 3.1.1 cifrato

```mermaid
flowchart TD
    A["smbclient 4.23.6 · chunk per offset, attesa crediti"] --> B["TCP RX sul NAS · IRQ, NAPI, socket"]
    B --> C["smbd 4.22.11 · risveglio, validazione e decifratura, READ"]
    C --> D{"VFS asincrono?"}
    D -->|ammesso| E["Richiesta AIO · attesa completamento"]
    D -->|retry| F["smbd · controllo lock e read_file"]
    E --> G["ext4 e page cache → copia nel buffer della richiesta"]
    F --> G
    G --> H["smbd · iovec, GnuTLS raccoglie il messaggio CCM"]
    H --> I{"Forma ammessa e risorse disponibili?"}
    I -->|sì| J["AF_ALG · copia, coda CESA, attesa recv, thread IRQ"]
    I -->|no| K["Nettle · lavoro software nel processo"]
    J -->|errore di trasporto| K
    J --> L["Risultato negli iovec · coda Samba"]
    K --> L
    L --> M["sendmsg · copia in TCP o attesa di scrivibilità"]
    M --> N["Driver TX, DMA e reclaim · TCP trattiene dati fino ad ACK"]
    N --> O["Client · ricezione, verifica tag, completamento e ordine dei chunk"]
    O --> P["Scrittura locale · crescita rilevata dal banco"]
```

**Verificato nel codice.** Alla dimensione massima negoziata di 8 MiB, la finestra ordinaria da 16 MiB consente due chunk. Il client allinea il massimo, calcola il numero di chunk arrotondando in alto fra 1 e 256, poi riduce la singola richiesta in base ai crediti disponibili. Un READ intero da 8 MiB costerebbe 128 unità da 64 KiB. Gli 8.192 crediti configurati non misurano quelli concessi. Se arriva un solo risultato completo il client trattiene il buffer della sottorichiesta. Se ne arrivano diversi alloca il chunk, copia le parti e riprende dalla posizione raggiunta. Solo la testa completa passa al destinatario, salvo la gestione di EOF. [Client Samba 4.23.6, righe 367–389](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L367-L389), [ordine e crediti, 465–549](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L465-L549), [ricomposizione, 576–648](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L576-L648) e [negoziazione del banco](smb-server-qualification.md).

**Verificato nel codice.** Il server controlla massimo e costo in crediti. Sul file ordinario tenta `schedule_smb2_aio_read`. Se accettata, la lettura prosegue mediante callback. Un errore reale fallisce, il retry passa al controllo lock e al percorso sincrono. La firma o cifratura esclude `sendfile`. Sul ramo ordinario il blob richiesto può valere 8 MiB prima della lettura, la risposta prende i byte letti. Il trasferimento di proprietà via talloc evita una copia a quel confine. Restano fault e copia dalla cache al buffer privato, necessario qui per preparare una risposta trasformabile senza alterare la cache condivisa. [Samba 4.22.11, ingresso](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L43-L93), [esclusione](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L339-L364) e [dispatch e risultato](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L552-L633).

**Verificato nel codice.** [Il server cifra prima dell'inserimento in coda](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L3816-L3902). [La trasformazione](https://github.com/samba-team/samba/blob/samba-4.22.11/libcli/smb/smb2_signing.c#L666-L781) usa AEAD. `readelf --dyn-syms -W` su `usr/lib/samba/libcli-smb-common-private-samba.so` mostra `smb2_signing_encrypt_pdu` e l'import di `gnutls_aead_cipher_encryptv2`. La libreria privata lo esporta. Per CCM l'interfaccia vettoriale usa [GnuTLS 3.8.13, raccolta e ridistribuzione](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1603-L1702) e [selezione](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1823-L1843). Oltre al buffer Samba può vivere temporaneamente un altro messaggio contiguo più tag, circa altri 8 MiB per una risposta piena. Questo costo per byte dipende dall'implementazione. L'autenticazione è necessaria, la negoziazione CMAC da sola non prova un secondo passaggio CMAC su ogni risposta CCM. [Audit del backend](../protocol-efficiency/samba.md).

**Verificato nel codice.** [La coda usa sendmsg](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L4905-L4941) e riprova al [successivo evento di scrivibilità](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L5208-L5219) se il socket accetta solo parte dei vettori o rinvia. I dati ancora da inviare rimangono lato Samba. TCP conserva le proprie copie indipendentemente dal rilascio del buffer utente. Il ritorno positivo della syscall non prova la consegna locale. **Inferito** che un ritardo nella prima risposta possa trattenere due chunk. **Controesempio** con la prima già consegnata e la seconda ancora in produzione, lo stesso vuoto locale non richiede alcun riordino. Per distinguere servono offset, taglia, istante di completamento e consegna sul client insieme ai progressi TCP.

### CESA e contabilità

- **Verificato nel codice.** Il [generatore Revival](../../../cesa/smb-ccm-transform-lab/prepare.py#L140-L228) accetta il contesto AES-128-CCM abilitato con nonce 11 B, AAD 32 B, tag 16 B e messaggio fino a 131.072 B incluse le intestazioni interne. Il [nucleo del backend](../../../cesa/src/ccm-batch-fixture.c#L14-L90) usa socket con chiave riutilizzati, operazioni separate per CBC ed ECB, `accept4`, `sendmsg` reso non bloccante dal generatore e `recv(MSG_WAITALL)`. Restano composizione, contatori e XOR in userspace. [Contesa locale](../../../cesa/smb-ccm-transform-lab/prepare.py#L253-L306), forma, driver assente o errore di trasporto possono portare al software. Un tag invalido va rifiutato. Le stringhe `mv-cbc-aes`, `shape-fallback` ed `encrypt-busy-fallback` sono presenti in `usr/lib/revival/samba-cesa/libgnutls.so.30`.
- **Misurato sul NAS, altro banco.** A 64 e 96 KiB tutti i PDU dati osservati usavano CESA, a 192 KiB tutti andavano in software in entrambi i versi. [Trace RC25](../protocol-efficiency/samba.md#soglia-aes-ccm-di-128-kib). **Inferito** che un GET pieno da 8 MiB con gli stessi 80 B interni richiederebbe 8.388.688 B, fuori soglia. Piccoli PDU di controllo rimangono idonei. **Ignoto** il volume per ramo in H. Servirebbero lunghezze ed esiti per PDU dati e tempi di attesa, separando i controlli.
- **Verificato nel codice e negli artefatti.** Anche se la config `lcd-lab` disabilita `CRYPTO_USER_API_SKCIPHER`, la root r3 per questa release contiene `extra/revival/algif_skcipher.ko` con vermagic ARMv5 corrispondente e simbolo `skcipher_recvmsg`. Il percorso normale copia l'ingresso in pagine del kernel e prepara le destinazioni in scatterlist, poi il chiamante sincrono può dormire su `crypto_wait_req`. [af_alg.c 913–1071](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c#L913-L1071) e [algif_skcipher.c 47–190](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_skcipher.c#L47-L190).
- **Verificato nel codice.** Nel tree Revival `drivers/crypto/marvell/cesa/cipher.c:474` accoda la richiesta. `cesa.c:95–169,275–305,544` associa Kirkwood con TDMA e gestisce i completamenti in un thread IRQ, con callback fra `local_bh_disable/enable`. Il modulo contiene `mv_cesa_int` e `devm_request_threaded_irq`. Distinguere CPU di preparazione, syscall, attesa senza CPU, thread IRQ e softirq di rete. Una IRQ può accompagnare più passaggi o completamenti. [Modifiche locali CESA](../../cesa-backports.md). **Misurato sul NAS** il PUT isolato di 768 MiB a 4,31 MiB/s nel [banco gestito](smb-server-qualification.md). In quel verso arrivano dati da TCP, occorre verificare il tag prima della consegna e si scrive nel filesystem. Non è un controllo simmetrico di H.

## NFSv3 su TCP

```mermaid
flowchart TD
    A["Client · lettura diretta, più RPC"] --> B["NAS · IRQ e NAPI, TCP, risveglio nfsd"]
    B --> C["nfsd · SUNRPC, autenticazione, handle, permessi, ext4"]
    C --> D{"splice_read disponibile e protezione compatibile?"}
    D -->|sì| E["Cache → pipe → riferimenti alle pagine nella risposta XDR"]
    D -->|no| F["vfs_iter_read · copia in pagine di servizio"]
    E --> G["nfsd · attesa mutex del trasporto, marker RPC e bvec"]
    F --> G
    G --> H{"TCP consente SG sulla route?"}
    H -->|sì| I["skb con riferimenti alle pagine"]
    H -->|no| J["Copia in buffer TCP"]
    I --> K["TX e DMA · rilascio riferimenti del driver al reclaim"]
    J --> K
    K --> L["Client NFS · completamento RPC e lettura verificata"]
    G --> M["Dopo invio SUNRPC rilascia le proprie pagine"]
    I --> N["TCP conserva riferimenti per ritrasmissione fino ad ACK o chiusura"]
```

**Misurato sul NAS e sul client.** H registra 995 letture locali verificate da 1 MiB e 15.936 operazioni READ NFS, altrettante trasmissioni, nessun major timeout. A 65.536 B per RPC piena sarebbero 996 MiB, coerenti con i [996 MiB del server](smb-server-data/kernel-rates.csv). Il lettore termina la verifica anche oltre scadenza ma non conteggia una lettura che ritorna dopo la finestra. Questo può spiegare lo scarto di 1 MiB. `O_DIRECT` riguarda il client. **Ignoto** il flavor RPC dal JSON, che espone versione, trasporto e taglie.

**Review indipendente sui dati grezzi.** Nel registro locale `out/smb-191-diagnosis/run-jmm2_4gj/phases.jsonl`, H si chiude per scadenza. Da `diagnose.py:247–265,289–295,423–430` e `out/smb-191-intermediates/smb_measure.py:57–101`, il tempo zero SMB si ricava sottraendo la durata alla scadenza condivisa sul client. Un secondo conteggio diretto, prima dell’arrotondamento in microsecondi, conferma 472 ritorni di `preadv` da 1 MiB poi verificati in (11,400086 s, 24,900094 s], con intervallo massimo di 128,653 ms inclusi i bordi. Si contano i ritorni, anche se la prima operazione era già iniziata. Questo esclude una sospensione continua di entrambi i servizi per tutti i 13,5 s. L'istante di `stat` campionato ogni 100 ms non è quello dell'ultimo ACK.

**Verificato nel codice.** `CONFIG_NFSD=m` senza v2/v4, `SUNRPC=m`. Nella root r3 i moduli contengono `nfsd_splice_read`, `nfsd_iter_read` e `svc_tcp_sendto`. [nfsd3_proc_read](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfs3proc.c#L204-L239) limita la risposta. [nfsd_read](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/vfs.c#L1253-L1301) acquisisce il file in lettura e rilascia il riferimento dopo la preparazione. [ext4](https://github.com/gregkh/linux/blob/v6.12.119/fs/ext4/file.c#L150-L158) offre il percorso page cache. Se manca il metodo o se il servizio è Kerberos con integrità o privacy, si usa [l'iteratore verso i kvec](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/vfs.c#L1090-L1118). Altrimenti [l'attore splice](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/vfs.c#L979-L1004) passa le pagine alla risposta.

**Verificato nel codice.** Anche nel caso favorevole [svc_alloc_arg](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svc_xprt.c#L658-L689) riempie gli slot liberi fino a una dimensione derivata da `sv_max_mesg`, a pagine singole in batch `GFP_KERNEL`, con possibilità di reclaim e attesa senza progresso. [svc_rqst_replace_page e release_pages](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svc.c#L969-L1009) contabilizzano la sostituzione, prendono un riferimento e rilasciano quelli della risposta a [fine servizio](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svc_xprt.c#L554). **Inferito** un ordine di 16 slot per payload pieno allineato, ossia circa 255 mila passaggi di pagina per 15.936 RPC piene, senza contare header. Non sono altrettante allocazioni misurate o pagine simultanee. Questo lavoro può restare anche con zero settori letti.

**Verificato nel codice.** [svc_tcp_sendto](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svcsock.c#L1326-L1406) serializza la risposta sul singolo trasporto, copia il marker in un frammento `GFP_KERNEL`, costruisce i bvec e invia con `MSG_SPLICE_PAGES`. Può attendere spazio. Un invio corto comporta chiusura differita. [tcp_sendmsg_locked](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1083-L1085) richiede SG sulla route per usare i riferimenti. Restano possibili copie più a valle. **Ignoto** il ramo reale dei singoli skb. Anche nell'ipotesi favorevole l'ACK, il rilascio SUNRPC e il completamento DMA hanno durate distinte.

## Competizione sul core

**Verificato nel codice.** Per task ordinari risvegliati, `kernel/sched/core.c:3679,4153,5986–6024,6691–6705` distingue attivazione, selezione e descheduling. `kernel/sched/fair.c:926,5683,8947,8987` seleziona entità eleggibili con EEVDF. La selezione riguarda task pronti. IRQ e softirq nel ritorno da interrupt consumano tempo anche fuori da tale confronto. Il lavoro rinviato a ksoftirqd torna a concorrere come task. Nessuna garanzia di un terzo del core per processo.

**Inferito.** Un worker R osservato ripetutamente con pochi tick, socket scarico e nfsd attivo rende plausibile la contesa CPU. Negli stati di sonno `S` o `D` va distinto il canale d'attesa, in particolare completamento file, memoria, lock, socket o AF_ALG. Il loop eventi può dormire in attesa di scrivibilità senza essere fermo dentro `sendmsg`. Il solo leader può dormire mentre un thread lavora. **Ignoto** il tempo pronto in H, con `CONFIG_SCHEDSTATS` disattivato. Stato, wchan se leggibile, cambio di contesto e tick per TID sono campioni, insufficienti per ricostruire la durata esatta o la causa di ogni sonno.

## Controlli applicativi

Percorsi **verificati nel codice o negli audit indicati**, frequenza ed eventuale simultaneità in H **ignote**. Il verso è quello del NAS. Sono riferimenti architetturali di RC25, senza attribuzione automatica alla build r3.

| Servizio e fonte | Uscita dal NAS | Ingresso sul NAS |
| --- | --- | --- |
| [rTorrent 0.9.8 e libtorrent 0.13.8](../storage-native/application-ioprio.md#rtorrent), checkout locale `out/rtorrent-ioprio-*/upstream-libtorrent/src` | `protocol/peer_connection_base.cc:682–743` invia dal chunk o da un buffer di cifratura dedicato. Il primo evita uno staging applicativo, il socket continua a copiare. Fault sul file mappato e preload sono distinti dall'invio. | `data/socket_file.cc:150` mappa il file. `peer_connection_base.cc:502,520,569–580` legge dal socket direttamente nel chunk oppure copia dal buffer di protocollo. Le pagine condivise diventano dirty, poi writeback o sync. La verifica SHA-1 del pezzo passa alla coda del thread disco, con possibile AF_ALG. |
| [aMule 3.2.7 su engine 3.2.0, 0db738e](../storage-native/application-ioprio.md#amule) | `UploadDiskIOThread.cpp:494–545,729` e `PartFile.cpp:4075–4097` coordinano letture, quattro worker del pool con vincolo per chiave di storage, handle del completo o mutex sul parziale, poi pacchetti e throttler. | `PartFile.cpp:3554–3727,4382–4389` e `PartFileWriteThread.cpp:181–193` separano buffer, writer, verifica delle parti e metadata. Il mutex dello stesso handle può serializzare lettore, writer e hash. Ricerca fonti, controllo peer e payload hanno contatori diversi. |
| [ReadyMedia 1.3.3](../storage-native/application-ioprio.md), `upnphttp.c:1338–1385,1544,1627,1760–1763` | GET Range nel figlio HTTP, sendfile Linux se ammesso, fallback lettura e socket. HEAD senza corpo e scanner separato. | Nessun PUT di file corrispondente nel percorso esaminato. |
| [SFTP dati OpenSSH 10.6p2](../protocol-efficiency/sftp-https.md#openssh-sftp-sul-ts-419p) | Lettura file, buffer e cifratura SSH software, socket. Separare internal-sftp da Dropbear amministrativo. | Ricezione, verifica e decifratura, scrittura tramite servizio SFTP. Il banco GET in RAM non determina il costo del writeback. |

**Inferito.** Per confronto LAN a parità di byte, verso, residenza, peer, rate realmente servito e durata, HTTP Range e NFS delimitano il costo dei percorsi con pagine condivisibili. SFTP dati e SMB confrontano letture protette con copie e cifratura userspace. Il delta include framing, dimensioni e finestre, non isola AES. Nei P2P distinguere CPU per MiB utile, gestione per peer e risvegli per evento, separando verifica, fonti, controllo e traffico di fondo. Un tasso Internet maggiore non quantifica il risparmio di CPU su questi percorsi.

[Torna al rapporto sulla r3](kernel-preliminary.md)
