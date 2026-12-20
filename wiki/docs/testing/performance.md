# Prestazioni misurate

Le misure sono riferite al TS-419P+ con Kirkwood a 1,6 GHz e 512 MiB di RAM. Indicano il comportamento dei carichi provati. Le prove precedenti nel ciclo di sviluppo sono indicate accanto ai valori. MiB/s misura la velocità dei dati e Mb/s la velocità di rete.

## Rete, filesystem e servizi

| Banco | Misura | Condizioni |
| --- | ---: | --- |
| Ethernet TCP, RC7 | 902–910 Mb/s dal NAS al PC, 913–918 Mb/s nel verso opposto | `iperf3`, un flusso di 30 s su 1000BASE-T, due repliche per verso. |
| Lettura locale RAID1, RC7 | 103–110 MiB/s | Due intervalli da 512 MiB con `O_DIRECT`, letture al RAID confermate dai contatori. |
| NFSv3 da dischi, RC7 | 68,30 MiB/s | Lettura a cache fredda di circa 2,81 GiB in 42,10 s, con 12,59 ms CPU/MiB. Il carico supera la RAM disponibile. |
| ReadyMedia HTTP, NFSv3, SMB AES-CCM, banco Media 1.0.1 | 86,33 / 48,78 / 4,51 MiB/s | Stessi file e client, 117,88 MiB per condizione da dischi e integrità SHA-256 verificata. Un passaggio per protocollo in questa condizione. |
| SMB 3.1.1 firmato, qualifica CESA RC25 | 2,84 → 6,04 MiB/s in lettura | GMAC → CMAC, file di 8 MiB in RAM, mediana di tre prove per direzione. |
| SFTP amministrativo, qualifica CESA RC25 | 4,06 → 8,56 MiB/s in lettura | AES-128-CTR/HMAC-SHA2-256 → ChaCha20-Poly1305, Dropbear, tre copie da 32 MiB per suite. |
| HTTPS, qualifica CESA RC25 | 7,76 → 24,08 MiB/s | AES-128-GCM → ChaCha20-Poly1305, fixture Lighttpd mTLS con file da 8 MiB in RAM. |

Confronta direttamente soltanto le configurazioni dello stesso banco. Lettura da HDD e da RAM, file piccoli e grandi, firma e cifratura hanno costi diversi. Il dato Dropbear riguarda SFTP amministrativo. Per OpenSSH SFTP dati sono disponibili le [prove funzionali e di isolamento](index.md#fixture-automatizzate). [Evidenze CESA e applicazioni](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/README.md#cesa-and-application-crypto)

## Audit dell'efficienza dei protocolli

L'audit ricostruisce i percorsi effettivi di Samba, OpenSSH SFTP dati e Lighttpd e verifica le implementazioni scalari presenti nella RC25. Il banco SMB senza firma e cifratura usa dati sintetici e una rete isolata in QEMU ARM926. Serve a confrontare il costo delle protezioni nel guest. Le velocità di quel banco dipendono dall'emulazione e dal PC. [Rapporto Samba](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/protocol-efficiency/samba.md)

| Nuovo banco fisico | GET, mediana MiB/s | CPU NAS, mediana ms/MiB | Carico |
| --- | ---: | ---: | --- |
| HTTPS AES-128-GCM → ChaCha20-Poly1305 | 6,35 → 14,67 | 156,78 → 68,28 | Lighttpd statico mTLS, file da 744,10 MiB su RAID1, due repliche per suite |
| OpenSSH SFTP AES-128-CTR/HMAC-SHA2-256-EtM → ChaCha20-Poly1305 | 3,61 → 6,58 | 284,27 → 161,46 | Listener OpenSSH effimero con `internal-sftp`, file sintetico da 48 MiB in RAM, due repliche per suite |

Un singolo GET OpenSSH da RAID con ChaCha20 ha raggiunto **7,31 MiB/s** e **136,33 ms CPU/MiB** su un file da 744,10 MiB. Per HTTPS e OpenSSH sono passate anche le prove di ripresa e di due letture concorrenti con digest indipendenti. Il banco HTTPS misura il trasporto statico TLS. La pagina Esplora file della dashboard gestisce le operazioni sui file. [Misure e perimetro dei listener](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/protocol-efficiency/sftp-https.md)

I template standard CMAC e CCM della Crypto API non accettano gli ECB e CBC del driver CESA come figli. La configurazione conserva CMAC per la firma e il backend già qualificato per AES-128-CCM. OpenSSL e glibc usano già routine scalari ARM sulle rispettive operazioni misurate. [Rapporto ARMv5](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/protocol-efficiency/armv5.md) · [Decisioni dell'audit](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/protocol-efficiency/README.md)

### Dimensione delle richieste Samba sul Kirkwood

!!! note "Soglia di offload AES-CCM di 128 KiB per messaggio"
    Il backend conta l'intero messaggio passato al transform, comprese le intestazioni SMB interne. Una richiesta con 128 KiB di dati del file può quindi superare la soglia e usare AES-CCM in software, con verifica del tag. Sul Kirkwood, 64 e 96 KiB di dati hanno usato CESA per tutti i PDU dati. A 192 KiB tutti i PDU dati hanno usato il fallback. [Misure sul filo e confine del backend](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/protocol-efficiency/samba.md#soglia-aes-ccm-di-128-kib)

| Protezione, 64 → 96 KiB effettivi | GET, mediana MiB/s | PUT, mediana MiB/s | CPU NAS GET / PUT, mediana ms/MiB |
| --- | ---: | ---: | ---: |
| CMAC | 7,99 → 7,78 | 7,35 → 8,22 | 137,50 → 142,92 / 148,33 → 134,17 |
| AES-128-CCM | 6,81 → 6,92 | 5,00 → 6,17 | 130,83 → 138,75 / 200,00 → 161,67 |

Il banco fisico ha usato file sintetici da 12 MiB in RAM e quattro repliche per direzione, protezione e taglia a 64 e 96 KiB. Le 46 copie, compreso il controllo a 192 KiB, hanno rispettato lo SHA-256 atteso. Il guadagno a 96 KiB riguarda la scrittura nel banco provato. In lettura è aumentata la CPU per MiB, quindi la RC25 conserva i limiti SMB attuali. [Rapporto con conteggi e metodo](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/protocol-efficiency/samba.md#confronto-fisico-delle-richieste-smb)

### Copie TX di Samba nella r4 sperimentale

Sul TS-419P+ sono state provate risposte cifrate per READ da 8 MiB con l’API CCM incrementale standard di Nettle. Il percorso di laboratorio elimina due copie integrali nel livello vettoriale. In tre coppie da 60 secondi con NFS libero, il picco di memoria residente del worker scende di 7,5–8,2 MiB. La copia SMB avanza di più in due coppie, resta uguale nella terza e verifica l’integrità in tutte. La CPU per MiB aggregato resta vicina al riferimento. CESA conserva il backend qualificato e il suo limite di 128 KiB sul messaggio completo. La gestione dei buffer resta sperimentale. [Prove fisiche e contatori separati](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-copy-qualification.md)

La [verifica K5 su host e ARM926](https://github.com/LoreXaI/Revival-OS/blob/a2649697ead8e0960382fa49431e84fac9a96312/docs/evidence/v1.91-rc1/tools/smb-datapath/tx-pairs/README.md) isola le copie mantenendo le stesse chiamate Nettle. Con 128 KiB di dati, 80 B di intestazioni e lotti da 96 KiB, l’ultima chiamata tratta 32.848 B. Il [controllo del kernel C2 e dei moduli r4](https://github.com/LoreXaI/Revival-OS/blob/5c2a8f0233afd295b907bd144f264e5bd1956ac9/docs/evidence/v1.91-rc1/tools/smb-datapath/provider/c2.md) conferma il limite per l’offload di un READ intero da 8 MiB. Le misure CPU in emulazione non stimano le prestazioni del NAS.

## Download Station e aMule

- **Recheck rTorrent con Samba AES-CCM in parallelo.** Nella qualifica del passaggio ad AF_ALG diretto sul Kirkwood, la mediana del recheck è passata da **23,13 a 27,22 MiB/s** su tre repliche bilanciate. Il caso con entrambe le applicazioni attive è ripreso nella [qualifica CESA RC25](rc25.md#cesa-sul-kirkwood).
- **Download BitTorrent con padding.** La [fixture fisica RC25](rc25.md#padding-virtuale-di-download-station) misura **26.918.912 B di payload ricevuto** per **54.735.763 B di dimensione logica**. I 13 file reali occupano 26.814.926 B di contenuto. I contatori di banda includono il padding dei blocchi misti.
- **Hash aMule.** Nel banco in RAM, il carico AICH + MD4 è passato da **26,44 a 41,49 MiB/s**, con CPU di processo da 33,23 a 11,38 ms/MiB. L'accelerazione riguarda le foglie AICH. La qualifica del pacchetto completo misura separatamente integrità e ciclo di vita. [Qualifica app](rc25.md#immagine-finale-e-aggiornamento-amule)

## Diagnostica storage e standby

La campagna fisica della **RC25 con rinnovo opportunistico** usa la root SHA-256 `edb7caf48a65d04d5d9a9634466f65dc568f60593f797cc2602dee4083ac21f3` su RAID1 a due membri. Salvo il confronto in quiete e il banco isolato, i valori qui sotto descrivono una raccolta passiva di 24 ore con 289 campioni validi, uno ogni 5 minuti.

| Indicatore | Esito osservato |
| --- | ---: |
| Standby stimato per ciascun disco | 19 h 25 min, circa 81% della finestra |
| Richieste SCSI per disco in 30 minuti di quiete a blocchi | 115 nella baseline → 54 nel collaudo con rinnovo opportunistico |
| Acquisizioni SMART complete durante quella prova di quiete | 0 |
| CPU media dell'intero NAS | 23,2% |
| CPU attribuita al campionatore nella raccolta di 24 ore | circa 3,45% del core, di cui 2,25% cache e policy, 1,16% controlli energetici e 0,03% acquisizioni SMART |
| Memoria disponibile mediana | circa 390 MiB |
| Scritture complessive sul supporto USB | circa 133 MiB |

Il banco isolato sullo stesso Kirkwood, svolto in una fase precedente della RC25 con 32 passaggi per variante, ha misurato **308 → 509 ms CPU** per campione dalla cache. A 30 secondi per ciclo, la differenza di 201 ms equivale a circa **0,67 punti percentuali di un core**. Questo è il costo aggiuntivo della modifica in quel banco. La tabella riporta invece il costo dell'intero campionatore e dell'intero sistema nella finestra osservata.

Il banco ha osservato entrambi i dischi entrare in standby con il timer nativo di 30 minuti, restarvi almeno 99 secondi e risvegliarsi con I/O ordinario. La raccolta comprende il normale uso del NAS e una prova programmata SMART breve su ciascun membro. La durata dello standby è stimata dai campioni. Le scritture USB riguardano il sistema complessivo e il consumo elettrico resta da misurare con uno strumento dedicato. Il ciclo fisico completo di standby e ventola sulla revisione RC25 finale ha una [qualifica distinta](rc25.md#perimetro-della-qualifica).

## Audit delle capacità native dello storage

L'inventario sul TS-419P+ in servizio ricostruisce il percorso da ext4 ai due membri del RAID1, compresa la coda SATA, il firmware ATA e le impostazioni di memoria. Le letture da procfs, sysfs e dalla cache SMART non generano nuove interrogazioni ATA. Il rapporto raccoglie la fotografia corrente, la finestra passiva e le precedenti misure fisiche con il rispettivo perimetro. [Rapporto consolidato](https://github.com/LoreXaI/Revival-OS/tree/main/docs/evidence/storage-native)

Due prove funzionali QEMU ARM926 hanno verificato il selettore dell'elevator sui membri di un RAID1 virtuale e la distinzione tra lettura buffered e `O_DIRECT` su uno specifico file ext4 con digest indipendente. Throughput, latenza e comportamento energetico del controller fisico richiedono misure sul NAS. Le evidenze disponibili sostengono la configurazione RC25 corrente. Le eventuali modifiche di scheduler o cache dipendono da una contesa riproducibile con dati sintetici e supporti dedicati. [Prova delle code](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/sata-block.md#misura-ripetibile) · [Prova della cache](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/filesystem-md.md#banco-cache-in-arm926)

### Cache, priorità I/O e distribuzione delle letture

L'approfondimento in ARM926 ha mostrato più pagine conservate e p50 di accesso più bassa dopo una scansione `mmap` con `POSIX_FADV_NOREUSE` sotto pressione sintetica. In un banco separato, la classe del thread è arrivata a tutte le 113 richieste osservate in `mq-deadline`. Il RAID1 ha mantenuto la lettura sequenziale su un membro e ha usato entrambi quando il backend virtuale ha mantenuto richieste concorrenti pendenti. Sono prove funzionali in emulazione. Sul TS-419P+ sono stati osservati 173 interrupt SATA durante 28,37 MiB di letture in una finestra passiva di 182 s. Le configurazioni in servizio restano la baseline. [Misure, limiti e condizioni per i prossimi confronti](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/followup.md)

Il [collaudo delle priorità I/O applicative](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/application-ioprio.md) ha riprodotto contesa sulla stessa coda in ARM926. Con fondo IDLE il lettore ordinario attende meno, mentre un lavoro di fondo della stessa dimensione può impiegare circa 2,7 volte il tempo sotto foreground continuo in quel banco. ReadyMedia separa già lo scanner dal servizio HTTP. Nel successivo collaudo fisico sul TS-419P+, la [matrice A–E](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/readymedia-ioprio-physical.md) ha misurato un vantaggio dipendente dal carico e una scansione più lenta con IDLE nel banco principale. La RC25 conserva le priorità attuali.

## Verifica RAID1 con servizi attivi

Sul TS-419P+ con **1.91-rc1 r3**, dieci finestre hanno confrontato il limite nativo di Linux MD con 32, 24, 16 e 8 MiB/s. Le finestre hanno combinato copie SMB cifrate, letture NFS, streaming DLNA e telemetria autenticata. Il banco ha verificato l’integrità dei dati trasferiti con SMB e NFS e di tutte le dieci riproduzioni della serie finale.

Con il limite nativo la copia SMB ha raggiunto **1,17 MiB/s** e il check **10,44 MiB/s**. Con il limite a 8 MiB/s la copia è salita a **1,54 MiB/s** e il check è sceso a **8,09 MiB/s**. I tre limiti intermedi erano sopra la velocità effettiva del check sotto il carico misurato. Il confronto riguarda due finestre brevi per limite e la parte iniziale dell’array. Revival usa il limite nativo come impostazione predefinita. [Metodo, risultati e ripristino](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/md-check-limits.md)

Nel banco successivo, con NFS senza limite lato client, SMB ha raggiunto **0,86 MiB/s** durante il check sia con il massimo nativo sia con 8 MiB/s. Il check avanzava già sotto 8 MiB/s. Con domanda NFS a 8 MiB/s, il limite MD ha aumentato SMB da **1,23 a 1,60 MiB/s**. La riproduzione separata del timeout ha evidenziato la sensibilità alla finestra di richieste del client SMB. [Matrice, pause e riproduzione del timeout](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/service-fairness.md)

### Continuità SMB con client ordinari

Sulla r3, `smbclient` senza override di timeout o dimensioni I/O ha progredito in sei finestre fisiche con NFS, DLNA e telemetria autenticata. Con NFS libero e check in corso, la pausa fra incrementi ha raggiunto **19,40 s**. Linux CIFS, da un guest x86-64 collegato al NAS vero, ha raggiunto **13,80 s** in una finestra analoga. Entrambi hanno completato la lettura isolata da 768 MiB con digest corretto. La misura del client indica la crescita del file ricevuto. I limiti dei messaggi SMB e la soglia del transform CCM da **128 KiB comprese le intestazioni** sono descritti nel rapporto. [Qualifica e dati grezzi](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/smb-server-qualification.md)

Il limite server di 256 KiB ha ridotto la pausa mediana fra incrementi da **14,10 a 0,75 s** con domanda NFS controllata. Con NFS libero e check in corso si sono osservati timeout a 256 KiB e, nello screening successivo, a **512 KiB, 1 MiB e 2 MiB**. Per la r3 si mantengono **8 MiB** come massimo READ e i limiti MD nativi. Le pause del file locale e i timeout descrivono l’esperienza del client. Per localizzare la contesa serve una misura separata delle risorse e delle richieste. [Confronti fisici](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/smb-server-qualification.md#confronti-successivi)

In un pilota a RAID inattivo, SMB è passato da **2,56 MiB/s** da solo a **1,28 MiB/s** con NFS su file distinti. Con entrambi i file residenti in RAM, la pausa SMB ha raggiunto **13,5 s** a CPU satura, con zero settori letti dall’array e dai membri. Il pilota usa una seconda istanza del binario r3 e una finestra di 25 s per carico. File residenti, file freddi e controlli locali hanno pressioni differenti. Questi risultati circoscrivono la contesa e lasciano aperta la causa dei timeout. [Metodo, controlli e dati](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/smb-server-qualification.md#pilota-fisico-con-samba-isolato)

Sul banco K5 con Ethernet C2 sperimentale, RAID1 inattivo e NFS libero, ridurre il massimo READ da 8 MiB a 256 KiB nel solo server isolato ha portato la pausa massima mediana del file da **14,0 a 2,7 s** e la velocità SMB da **1,07 a 1,20 MiB/s**. NFS è rimasto a circa 23,6 MiB/s. Le sei coppie con NFS limitato e libero sono state osservate per 60 secondi a braccio, con verifica dei prefissi ricevuti. La configurazione Samba pubblica usa il riferimento da 8 MiB. [Banco fisico K5, limiti e dati](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-k5-physical.md)

La riserva fisica per il simulatore ha ripetuto una coppia per offerta NFS con lo stesso NAS. A 256 KiB le pause SMB si sono accorciate in entrambe le coppie. Con NFS a 8 MiB/s, SMB è passato da 2,40 a 1,95 MiB/s e il p95 della dashboard è salito da 1,76 a 2,17 s. La riserva è stata raccolta a modello già congelato. [Protocollo, risultati e dati della riserva](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-k5-holdout.md)

A READ fisso di 120 KiB i GET diagnostici hanno confermato Nettle con il selettore software e CESA con AF_ALG. Per il GET hardware, CESA ha elaborato 136 messaggi pieni e una risposta residua. A READ di 128 KiB le risposte piene superano la soglia del backend e passano al software. Il percorso di produzione mantiene il limite da 8 MiB. [Verifica del provider sul TS-419P+](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-k5-cesa-provider.md)

A parità di 48 MiB SMB verificati per finestra, CESA ha ridotto la CPU mediana del worker da 146,9 a 64,4 ms/MiB. NFS ha mantenuto la stessa offerta, con 1–6 MiB effettivi in meno nei bracci CESA. Con NFS libero, tutti e tre i bracci CESA a 120 KiB hanno raggiunto il termine previsto. Il banco ha registrato un timeout software a 120 KiB e tre a 128 KiB. [Matrice, confronto a pari byte e diagnostica GnuTLS](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-k5-cesa-performance.md)

### CESA incrementale sul listener sperimentale r4

**H120 è il candidato per ulteriori prove sul TS-419P+.** Il servizio ordinario conserva il profilo stock con READ da 8 MiB. Anche il prototipo annuncia 8 MiB e divide il lavoro interno in lotti da 32 o 120 KiB. Due GET cifrati da 16 MiB hanno confermato il percorso Marvell sulle quattro risposte dati.

Con RAID1 inattivo e NFS offerto a 8 MiB/s, entrambi gli ordini di prova hanno dato **6,13 MiB/s SMB per H120, 5,07 per H32 e 2,13 per stock**. Le pause massime del file scendono da 9,7–11,7 s a 3,4–3,7 s con H120. H32 richiede 88 KiB in meno di spazio temporaneo per operazione. La conferma segue il ripristino delle librerie del client. È conservato il tentativo precedente, interrotto al login stock prima dei GET. [Misure e interruzioni in TSV](evidence/smb-cesa/r4/smb-h-r4.tsv) · [Origine, unità e verifica](evidence/smb-cesa/r4/manifest.json)

Con **READ limitata a 120 KiB**, il [riuso P1](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-close-ram.md) resta escluso dalla candidata. Nell'unica coppia completa con AF_ALG a parità di 48 MiB, i fault minori del worker scendono da 11.581 a 5.318, ma la CPU resta a 3,01 s e i tre GET richiedono in totale 1,85 s in più. Il risparmio netto non è dimostrato.

Il massimo ridotto ha penalizzato NFS libero rispetto a stream32. Il compromesso fra servizi è rinviato a SCHED-01. [Metodo, vincoli e ripristino](https://github.com/LoreXaI/Revival-OS/blob/experimental/smb-datapath/docs/evidence/v1.91-rc1/smb-closure-results.md)

### Qualifica storage e livelli RAID

La qualificazione funzionale usa dischi virtuali in ARM926 per le geometrie previste dal catalogo Revival. Le misure fisiche di concorrenza, latenza e comportamento dei dischi riguardano il RAID1 a due membri del TS-419P+. Linux MD consente di studiare separatamente velocità e profondità della sincronizzazione. La campagna confronta configurazioni prima di proporre impostazioni per la candidata. [Piano e perimetro di qualifica](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/storage-concurrency-plan.md)

In ARM926 sono passati tutti i **12 layout** sia con Linux 6.12.119 sia con Linux 6.18.68. Su RAID1 virtuale con 6.18.68, la profondità di sincronizzazione 4 ha ridotto il p95 del lettore in quattro blocchi su quattro. La variazione mediana fra blocchi è stata **−24,9%** per il p95 e **+3,9%** per la durata del check. La profondità 4 è una candidata di laboratorio. Sul TS-419P+ il riferimento continua a usare Linux 6.12.119 e i limiti MD nativi. [Geometrie, repliche e risultati](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/docs/evidence/v1.91-rc1/storage-concurrency-qualification.md)
