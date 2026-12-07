# Efficienza SFTP e HTTPS su Revival RC25

Audit del sorgente pubblico `fc4ebbe` e dell'immagine RC25 finale, SHA-256 `180c135901021e5848d1d0a953a2bca73971012cbdd599741244b203b75d83a5`. Le prove in emulazione usano gli ELF di quella root. Le misure fisiche sono attribuite ai listener e ai carichi descritti nelle rispettive sezioni. [Digest della release](../v1.0-rc25/reference-digests.json) · [Prestazioni documentate](../../../wiki/docs/testing/performance.md)

## Percorsi effettivi

| Percorso | Trasporto, accesso e I/O |
| --- | --- |
| SSH/SFTP amministrativo | Dropbear accetta l'identità amministrativa a chiave sulla porta attiva mostrata da `revivalctl remote status`. Dropbear gestisce cifratura e MAC SSH in software con LibTomCrypt. Per SFTP avvia il sottosistema esterno OpenSSH `/usr/libexec/sftp-server`, che esegue le operazioni sui file. |
| SFTP dati | OpenSSH 10.6p2, processo `sshd-session` con `internal-sftp`. Parte spento. Con account e concessioni validi, ascolta sull'indirizzo LAN e sulla porta dedicata, 2223 per default. Il launcher confina l'account nel proprio chroot e monta i percorsi concessi con gli attributi per lettura o scrittura. Il client deve confermare la porta attiva con `revivalctl sftp get` e la chiave host dedicata. |
| HTTPS amministrativo | Lighttpd 1.4.81 usa `mod_openssl` e OpenSSL 3.5.9. I listener con sessione nativa e mTLS derivano dallo stesso template. TLS 1.2 è il minimo e la policy preferisce ChaCha20-Poly1305 mantenendo AES-GCM. I listener servono gli asset della dashboard e le CGI ammesse. |
| File via HTTPS | `GET /api/files` restituisce un elenco JSON. Le richieste POST previste operano su spostamento, rinomina, creazione di directory e cancellazione. Il sorgente RC25 non espone un download generico dei file del RAID su questa route o nel document root. Un benchmark sostenuto può qualificare Lighttpd e le sue librerie con una fixture statica mTLS dedicata. ReadyMedia HTTP è un percorso distinto. |

[Accesso remoto e SFTP](../../../buildroot/full-system/remote-access/README.md) · [Launcher SFTP dati](../../../buildroot/full-system/remote-access/sftp-data.c) · [Template HTTPS](../../../buildroot/package/revival-lan-observer/lighttpd.conf) · [Route Esplora file](../../../buildroot/package/revival-lan-observer/web-files-cgi.c)

Il pacchetto SFTP compila OpenSSH senza OpenSSL e zlib. Il generatore del servizio dati lascia la scelta dei cifrari alla configurazione predefinita del binario e alla negoziazione SSH. Nel binario archiviato la lista inizia con ChaCha20-Poly1305 e contiene le alternative AES-128/192/256-CTR software. La disponibilità di AES-GCM nell'OpenSSL del sistema non la rende disponibile a questo listener. In SSH la proposta del client è quindi rilevante. Il confronto deve registrare suite e MAC nei due versi. In HTTPS le primitive dei record di questa build sono software, già verificate con entrambe le famiglie di suite. [Ricetta OpenSSH](../../../buildroot/package/revival-sftp/revival-sftp.mk) · [Selezione dei cifrari nel sorgente OpenSSH 10.6p2](https://github.com/openssh/openssh-portable/blob/V_10_6_P2/cipher.c) · [Algoritmi negoziati](https://github.com/openssh/openssh-portable/blob/V_10_6_P2/myproposal.h)

## Evidenze

| Banco | Esito | Perimetro |
| --- | --- | --- |
| Dropbear SFTP amministrativo su Feroceon | **4,06 → 8,56 MiB/s**, AES-128-CTR/HMAC-SHA2-256 → ChaCha20-Poly1305 | Tre GET da 32 MiB in RAM per suite, sessione inclusa, cifrario e SHA-256 verificati. |
| Dropbear SFTP amministrativo su Feroceon, osservazione precedente | **7,03 e 7,59 MiB/s** su due intervalli da 256 MiB | Campioni con attività RAID, circa 183 e 256 MiB effettivi letti dal RAID. CPU occupata circa 97 e 99%. Suite non registrata. |
| Lighttpd mTLS, Feroceon, file statico da 8 MiB in RAM | AES-128-GCM **7,76 MiB/s**, AES-256-GCM **6,61 MiB/s**, ChaCha20-Poly1305 **24,08 MiB/s** | Tre prove per suite TLS 1.3 sul listener temporaneo. Digest verificati e assenza di certificato client respinta. I dati sono del GET sulla connessione già aperta. |
| OpenSSH dati, RC25 finale, QEMU ARM926 | ChaCha20-Poly1305 e AES-128-CTR/HMAC-SHA2-256-EtM negoziati in entrambi i versi. `reput` e `reget` hanno ricomposto correttamente **8.224.768 B** | RAID1 virtuale. Concessioni e isolamento già presenti nella fixture pubblica. Il delta di prova verifica ripresa upload con prefisso da 69.117 B e download da 83.081 B. SHA-256 indipendente. |
| Lighttpd mTLS, RC25 finale, QEMU ARM926 user-mode | TLS 1.3 ChaCha20-Poly1305, rifiuto del client senza certificato, due risposte **206** con intervalli esatti, file finale da **8.388.608 B** con SHA-256 corretto | Loopback del PC con il binario e le librerie ARM estratti dall'immagine finale, file sintetico in RAM e ripresa da 390.113 B con curl. |

Il replay OpenSSH usa [la fixture SFTP dati per ARM926](../../../buildroot/full-system/remote-access/test-sftp-data-qemu.py) e aggiunge le due suite e le prove di ripresa dopo il round-trip standard. Le velocità di QEMU dipendono dal PC. Le misure fisiche Dropbear e HTTPS in RAM precedono le nuove prove fisiche. I dati Dropbear non qualificano le prestazioni di OpenSSH dati. [Registro RC25](../v1.0-rc25/README.md) · [Istruzioni OpenSSH per la ripresa](https://man.openbsd.org/sftp) · [RFC 9110, richieste per intervallo](https://www.rfc-editor.org/rfc/rfc9110#name-range-requests)

## HTTPS da RAID sul TS-419P+

Lighttpd e `mod_openssl` del NAS hanno servito un solo file da 780.241.934 B, 744,10 MiB, da un bind mount privato in sola lettura. Il NAS aveva 502,55 MiB di RAM utilizzabile e il volume RAID1 era integro. Il listener temporaneo ha richiesto il certificato client e ha verificato la CA. Il client LAN curl 8.18.0 ha richiesto TLS 1.3 su HTTP/1.1 con suite esplicita, senza tunnel. Le quattro letture complete in ordine ChaCha20, AES-GCM, AES-GCM, ChaCha20 hanno rispettato lo SHA-256 di riferimento.

| TLS 1.3 | GET, mediana MiB/s | CPU NAS, mediana ms/MiB | Delta letture del volume durante il GET |
| --- | ---: | ---: | ---: |
| ChaCha20-Poly1305 | 14,67 | 68,28 | 748,79–751,25 MiB |
| AES-128-GCM | 6,35 | 156,78 | 757,57–760,41 MiB |

ChaCha20 ha trasferito **2,31 volte** più dati al secondo con **il 56% in meno di CPU per MiB**. I contatori del volume non hanno registrato scritture nelle quattro finestre. La memoria disponibile ai confini dei trasferimenti è rimasta fra circa 394 e 395 MiB e il picco RSS del listener è stato di 6,90 MiB. La CPU totale include il carico di fondo. Il dato vale per il trasferimento statico protetto e per questo client, mentre `/api/files` mantiene il suo contratto di gestione.

La ripresa HTTPS dall'offset di 128 MiB sul file da 744,10 MiB ha restituito HTTP 206 su entrambe le richieste e ha ricomposto il file con lo SHA-256 atteso. Due client concorrenti hanno letto 32 MiB ciascuno con ChaCha20, per **15,23 MiB/s aggregati** e **67,66 ms CPU/MiB**, con digest validi. Questa finestra comprende anche la verifica lato client. I settori letti dal RAID equivalevano a 0,18 MiB, quindi il confronto concorrente riguarda intervalli quasi interamente in cache. Il listener e i file temporanei sono stati rimossi alla fine.

## OpenSSH SFTP sul TS-419P+

Il listener dati produttivo era disabilitato. La prova fisica ha usato gli stessi eseguibili OpenSSH con `internal-sftp`, in un listener temporaneo distinto con chroot, accesso in sola lettura e chiavi di prova. Il client LAN OpenSSH ha usato buffer da 32 KiB e 64 richieste in volo. I quattro GET del file sintetico da 48 MiB in RAM hanno usato l'ordine ChaCha20, AES-CTR, AES-CTR, ChaCha20 e hanno verificato cifrario e MAC nei due versi e SHA-256.

| Suite SSH | GET, mediana MiB/s | CPU NAS, mediana ms/MiB |
| --- | ---: | ---: |
| ChaCha20-Poly1305 | 6,58 | 161,46 |
| AES-128-CTR e HMAC-SHA2-256-EtM | 3,61 | 284,27 |

Con due repliche per suite e carico di fondo incluso, ChaCha20 ha misurato 5,32–7,85 MiB/s e AES-CTR 3,23–4,00 MiB/s. La direzione del confronto è coerente fra i campioni. La ripresa con `reget` da 16 MiB ha completato la copia da 48 MiB con digest valido. L'uso di chiavi di prova qualifica il trasporto dati e l'I/O di `internal-sftp`. La configurazione e le concessioni del launcher produttivo sono coperte dalla prova QEMU descritta sopra.

Due connessioni SFTP concorrenti con ChaCha20 hanno trasferito 48 MiB ciascuna a **7,95 MiB/s aggregati** e **129,17 ms CPU/MiB**, con digest validi. La finestra concorrente comprende la creazione delle sessioni e la verifica lato client. Nelle quattro letture singole il delta dei contatori RAID è stato di 0,29–1,93 MiB letti dal sistema, con zero scritture.

Un GET aggiuntivo con ChaCha20 ha trasferito il file RAID da 744,10 MiB a **7,31 MiB/s** e **136,33 ms CPU/MiB**, con **690,57 MiB letti dal volume**, zero scritture e SHA-256 corretto. Questo passaggio verifica I/O e integrità da RAID per ChaCha20. Il confronto con AES-CTR resta quello in RAM. La memoria disponibile ai confini del GET era circa 347 MiB, con la fixture sintetica ancora in tmpfs. Tre campioni durante il GET sommano circa 9,30 MiB di RSS fra il listener e tre discendenti, con possibili pagine condivise contate più volte. Gli SHA-256 di `sshd`, `lighttpd` e `mod_openssl` sul NAS coincidevano con gli ELF della root RC25 documentata. I listener temporanei sono stati rimossi. Al controllo finale RAID1 era `[UU]`, gli errori ext4 erano zero e il listener dati produttivo era ancora disattivato.

## Protocollo di misura sul dispositivo

1. **Riferimento.** Fissare SHA-256 della root avviata e, quando identificabili, binari e librerie mappati, versione del client, modalità del listener e cifrario negoziato. Misurare separatamente il costo dell'apertura di una connessione e il trasferimento sostenuto.
2. **File e cache.** Usare lo stesso file di prova immutato per le suite, con SHA-256 da un riferimento indipendente. Il carico RAM è indicativo del costo del trasporto. Quello RAID usa un file regolare più grande della RAM utilizzabile, con contatori dei settori letti dal volume per quantificare la quota effettivamente da disco. Il solo superamento della RAM non dimostra l'assenza di cache. Acquisire il digest prima o dopo la finestra misurata.
3. **SFTP dati.** Con un listener dati già abilitato e una concessione valida, misurare la porta effettiva con un client reale. In alternativa usare un endpoint OpenSSH effimero con chiave host verificata, chroot root-owned, solo il file previsto esposto in sola lettura e un solo client autorizzato. Questa seconda prova qualifica il trasporto e l'I/O di `internal-sftp`, con provisioning e autenticazione della fixture. Confrontare `chacha20-poly1305@openssh.com` e `aes128-ctr` con `hmac-sha2-256-etm@openssh.com`. Partire da 32 KiB e 64 richieste in volo. Valutare i parametri client soltanto se throughput e CPU indicano un margine. Per `reget` seminare il prefisso da una copia nota e verificare il digest completo dopo la ripresa. [Parametri client](https://man.openbsd.org/sftp)
4. **HTTPS.** Usare il Lighttpd della build e un document root isolato con un solo file autorizzato in sola lettura, listener temporaneo e CA mTLS di prova. Registrare TLS 1.3 ChaCha20-Poly1305 e AES-GCM forzati dal client senza cambiare la policy produttiva. Per il download ripreso, verificare lo stato HTTP 206, `Content-Range` e il digest completo. Confrontare anche il comportamento con una suite non imposta, che verifica la negoziazione del client. Un secondo collegamento SSH cifrato per tunnel altererebbe CPU e throughput. Per i risultati LAN usare il client esterno autorizzato con un collegamento diretto alla fixture.
5. **Misura.** Alternare A–B–B–A, con almeno due campioni validi per condizione. Registrare tempo, payload, CPU di sistema in ms/MiB, CPU dei processi, memoria, I/O e byte di rete nella stessa finestra. Per la CPU totale sommare i delta user, nice, system, irq e softirq di `/proc/stat`, convertire i tick con `CLK_TCK` e dividere per i MiB trasferiti. Riportare `iowait` e carico a riposo separatamente. Ripetere una coppia con un carico concorrente controllato e la stessa integrità. Su RAID produttivo usare sole letture autorizzate. La prova fisica di upload richiede un supporto o volume di prova separato.

## Decisioni sui percorsi

- **Adottare i percorsi già presenti.** Conservare la preferenza HTTPS ChaCha20 con compatibilità AES-GCM e il comportamento predefinito OpenSSH. La qualifica funzionale della ripresa è disponibile sulla RC25 esatta in emulazione.
- **Escludere la sostituzione delle librerie o un nuovo backend per ora.** Non c'è un confronto applicativo che attribuisca un beneficio a questi interventi su SFTP dati o HTTPS. Il percorso HTTPS misurabile è quello di Lighttpd/OpenSSL, mentre OpenSSH dati incorpora le proprie primitive.
- **Differire modifiche al servizio o alle finestre di trasferimento.** Per cambiare buffering o numero di connessioni serve un confronto a carico costante in cui varia soltanto quel parametro. Una fixture HTTPS statica può motivare una decisione sulla configurazione esistente. Un servizio di download per i file gestiti avrebbe inoltre un contratto di autorizzazione proprio e resta fuori dall'audit.
