# RAID1-READ-01 · quali confronti reggono sulla 1.91?

**Nel check sono transitati 153,08 MiB/s sui due membri insieme. Nelle sei letture locali ordinarie tutti i settori sono arrivati dal primo membro.** Le finestre appartengono a prove diverse. Non si può sottrarre la seconda velocità dalla prima per stimare capacità sfruttabile. Manca una misura della lettura NFS lunga a cache fredda su entrambi i dischi con la stessa geometria di domanda. Vedi la [scheda per B](protocol.md).

## Riproduzione

Dalla cartella di questo file, in un clone con gli oggetti Git dei riferimenti elencati in [physical.json](../../../../wiki/docs/testing/evidence/raid1-read-01/v1/physical.json), compresi i tag archivistici:

```sh
python3 -B reduce.py | cmp - ../../../../wiki/docs/testing/evidence/raid1-read-01/v1/physical.json
```

Solo libreria standard e Git locale. Il riduttore include il manifest SHA-256 per coppia commit e percorso. Per i rami archiviati usare anche i riferimenti stabili archive/191-02/experimental/{raid1-opt-01,raid1-opt-02,r-ml-01,r-ml-02}. Per aprire una fonte usare `git show COMMIT:PERCORSO`. Il confronto integrale rileva anche modifiche alle fonti narrative. I prefissi sotto riportati sono univoci nel manifest. Le impronte QNAP sono riferimenti privati. Con i depositi originali disponibili, aggiungere `--qnap PERCORSO/consegna` per ricontrollare rapporti, estratti, script e funzione. Nessun recupero automatico di immagini, contenuti utente o sorgenti vendor. I turni sono ridotti dagli estratti ammessi senza una nuova validazione dei turni esclusi.

## Quali numeri sono osservati?

| Fonte | Ricostruzione e limite |
|---|---|
| RAID1-OPT-02, 11f62d7, v6 | REF 34,77 MiB/s. U-02 LDMIA-U, nove campioni e otto intervalli contigui, 3.783,0625 MiB logici in 49,40 s, 76,58 MiB/s. Settori da 512 B per membro 7.743.872, ossia 76,54 MiB/s ciascuno, 17.837 e 17.843 letture da 217,07 e 217,00 KiB medi. CPU 12,85 ms/MiB, 4.862/4.939 tick occupati (98,44%) oppure 48,62/49,40 s (98,42%), iowait nullo. Il check confronta due copie dello stesso contenuto. Non misura due flussi applicativi indipendenti né i massimi individuali. |
| OPT-02-PHY, a6c926c, v3 | RA-02, stesso file locale di 128 MiB, assente dalla page cache a ogni riapertura, con verifica dei byte nel lettore. AAABBA con A=128 e B=256 KiB su MD. Velocità 86,03 / 71,55 / 52,51 / 78,66 / 86,92 / 69,27 MiB/s. Ogni volta 262.144 settori su MD e rd0, zero su rd1. Ai bordi 3→4 e 5→6 le letture sul membro e gli IRQ 7042 passano insieme da 1.024 a 512 o viceversa. Dose 2 descrittiva, tre scritture MD e cinque su ciascun membro, 1.032 IRQ. CPU di sistema sull'inviluppo più lungo del lettore, i costi si sovrappongono. I quantili a rango superiore includono il primo MiB. |
| NFS-04, a6c926c, v6 | Un solo export temporaneo in RAM, 32 MiB per passaggio, ordini opposti con 512/128/64 READ secondo profilo. N64 103,68 e 96,97 MiB/s, N256 110,99 e 108,85, N512 110,80 e 110,77. Velocità fino all'ultima consegna, primo MiB separato dagli altri 31 intervalli. Confronto delle impronte del client. Lo stesso avvio prima dell'installazione N256 non misura il volume. |
| Avvio documentato, a6c926c, v7 | p1 809b8018 al posto di f831bdda, nuova sessione, GPT preservata, p2 montata. FDT 5864b79f, impronte delle note di kernel e moduli e dei sette file in boot_v7. Due membri del 7042 sincronizzati, MD128. Script distribuito verificato contro Git, NFSv3 TCP, due worker, massimo 262.144 B. Non implica identica dimensione di ogni RPC. Nessuna osservazione in diretta. |
| ETH-06 84a e ASYM-01, 2875512 | Tempi utili TCP TX da RAM, GE0 112,15 e GE1 112,32 MiB/s su 256 MiB, insieme 152,90 su 512 MiB. Il doppio TX non stima la capacità di un client NFS. Riusare il controllo del verificatore, conservare H3. |
| PHY-01, 2875512, resume-v1 | Sulla 96, MD e membri a 128 KiB, massimo 1.280 KiB, 128 segmenti da 65.536 B, settori logici 512 B, fisici 4.096 B. Membri mq-deadline, profondità 31. Controllare ancora i valori attivi, v7 conferma soltanto l'anticipo del volume. |

Le impronte dei manifesti v3/v6/v7 coincidono con i depositi A verificati. U-02 coincide con la riduzione originale ad993117. L'osservazione successiva di circa 5 GB a 76 MiB/s con CPU inferiore all'80% è testimonianza senza misura appaiata, protocollo, cache e percorso per membro da dimostrare.

## Che cosa trasferire dalle campagne?

- SIM-07/B e C, ETH-06 F6, MEM-01 e MEM-04. Separare avanzamento, pause, disponibilità del produttore e costi delle copie dalle sole medie di banda. I tempi delle sonde, i conteggi di oggetti e gli eventi TCP non attribuiscono una pausa a MD.
- MEM-04C, SATA-MV, PHY-01 e OPT-02. Verificare la richiesta che arriva davvero a filemap. La domanda buffered ampia può superare la finestra nominale. Le interruzioni del 7042, i comandi e i BIO hanno cardinalità proprie. Nei test ARM926 OPT-02 due lettori separati hanno già mostrato un aumento delle letture inutilizzate da 320 a 832 KiB. Non è un costo misurato sugli HDD.
- SIM-08, RAID1-OPT-01/02, R-ML-01/02 e R-ML-03 (cde24df, consolidamento-02). Il credito, la disponibilità dei buffer e i drenaggi modificano la distribuzione temporale del check. Le medie 282,03 e 202,56 KiB di R e R-U provengono da regioni e velocità diverse. Nessun trasferimento automatico alla lettura ordinaria.
- SCHED-01, d3b533e. Separare domanda già pronta, attese dipendenti e concorrenza per risorse comuni. Restituire finestre per servizio, domanda utile e anticipo scartato, senza modificare la manutenzione.

## QTS ricostruito

I rapporti privati di A e B sono distinti dai reperti firmware. D019 e D039 documentano QTS 4.3.3, Linux ARM 3.4.6, ext4 su md0 sano. Mancano build esatta, anticipo attivo e override per quel boot. Il NOR 4.0.1 senza array attivi è un altro riferimento.

- [GPL QTS 4.3.x del 2016](https://sourceforge.net/projects/qosgpl/files/QNAP%20NAS%20GPL%20Source/QTS%204.3.3/GPL_QTS-4.3.x-20161219_Kernel.tar.gz/download), SHA-256 cc72e6debc6741c41d84e7021952ee60262a74179f9d89e60c8deb06f4565b79. Il manifesto MD archiviato distingue raid1.c modificato (ba0843f7fdfd56aa835c2f2b4bb2986b3aa2b74dfb25ee4a0688fc7482c6e185) da read_balance invariato, righe GPL 517–652. L'estratto di confronto 481–616 nel deposito di A riproduce il digest della funzione. Il confronto aggiuntivo dei file della serie 3.4.23 resta separato. Non estendere l'equivalenza alle gestioni di errore o sincronizzazione.
- TS-419, libuLinux_Storage. QTS 4.2.5 chiama _adjust_md a 0x242b8 e 0x2468c, _adjust_read_ahead a 0x1d034. Anche 4.3.3.2784 build 20240619 ha i due richiami a 0x24390 e 0x24764, scelta Storage/RAID1_READ_AHEAD a 0x1d0f8 e helper a 0x1d10c. Default 1.024 KiB sul BDI MD, ripiego hdparm in settori col raddoppio a 0x1cf24.
- mountall, righe 335 e 329 rispettivamente, tenta hdparm -a 8192 su sda…sdh, equivalenti a 4.096 KiB per disco. Errori ignorati. I rami successivi per TS-269H e TS-X31 non provano override sul TS-419. Un BIO inviato da MD non apre un file sul disco, quindi non applica automaticamente una seconda anticipazione. Il parametro Linux è distinto dalla cache interna HDD.
- Limite software ordinario iniziale 512 KiB, CFQ di riferimento, NCQ fino a 31 e otto thread richiesti da nfs alla riga 284 della 4.3.3 sono fattori separati. Non riprodurli sulla 1.91 per simulare il firmware.
