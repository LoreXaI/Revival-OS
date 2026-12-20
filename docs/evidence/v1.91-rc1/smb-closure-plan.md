# Chiusura della qualifica SMB sul TS-419P+

Base immutabile `f5d0fb125865539cc2de4867d8305f29dbcf39e2`. Riferimento fisico r4, C2+C0, registri MMIO esclusi dalla sonda, coalescenza RX 250 µs e TX 0 µs, RAID1 inattivo. Il listener isolato mantiene SMB 3.1.1 con AES-128-CCM e firma obbligatorie. Si usano credenziali effimere, fixture sintetiche e client invariati. [Risultati di partenza](smb-8m-results.md)

## Ordine e profili preregistrati

Il [piano eseguibile](../../../tools/smb-datapath/closure/plan.py) congela ciascuna finestra da 60 secondi, l'offerta NFS e il verso di ogni coppia. O riproduce il profilo stock automatico a 8 MiB del listener ordinario. S usa il cursore software a 8 MiB. W e C usano 120 KiB rispettivamente in software e automatico. F è stock con software forzato a 8 MiB. T e D sono controlli a 128 e 256 KiB automatici. Ogni blocco chiude e apre con O a parità di carico. Le sessioni indipendenti ricreano listener, credenziali e file; una coppia osservata è un blocco diagnostico separato.

Prima si ripete la prova del provider con sei GET completi negoziati e si verifica il percorso S con due READ pieni ed esito integro. Si eseguono S/O in due sessioni a NFS 8 MiB/s con entrambi gli ordini e gli screening isolato e a NFS libero. Il confronto C/S usa due sessioni con entrambi gli ordini per ciascuna domanda. C/W, C/O e W/F a NFS 8 MiB/s distinguono provider, scelta complessiva e taglia. D è un controllo secondario osservato. P e H richiedono la prova tecnica dei rispettivi percorsi prima di un'aggiunta separata. Il lavoro a byte uguali e il collaudo con nuovi client hanno manifest separati dai blocchi a tempo.

A byte uguali si verificano due ordini C/S con 48 MiB per braccio, tre GET da 16 MiB avviati a +2, +22 e +42 s sullo stesso albero. Un GET da 49 MiB a +2 s verifica il residuo in un blocco separato. Gli estremi del worker, il digest per GET e le submission effettive accompagnano i contatori NFS. Gli intervalli fra appuntamenti dichiarati restano distinti dalle pause interne a un GET. [Procedura con due client e interruzione](../../../tools/smb-datapath/closure/P4.md)

## Soglie e arresti

Il margine deriva dai controlli O di entrambi gli estremi. I minimi della decisione sono 8 MiB di SMB verificato e 6 MiB di NFS per finestra da 60 s, 0,40 s per il p95 dashboard, 1,0 s per la pausa massima del file e 4 MiB per il massimo RSS osservato di un figlio. I margini sulla banda richiedono superamento stretto. Se la cadenza, i byte NFS o la residenza differiscono, si conserva la differenza e si limita l'attribuzione. Il campione delle pause usa esclusivamente finestre con copertura effettiva. PSS, quando disponibile, rappresenta la memoria del gruppo. RSS per figlio resta una misura distinta.

Il runner lascia tre secondi di stabilizzazione prima di ogni tentativo, apre una sessione nuova e controlla la residenza dei soli file di prova. Usa le soglie del guardiano esistente. Per ogni posizione è ammesso un tentativo. Integrità errata, pressione critica, problemi storage, perdita di controllo o indisponibilità dei servizi fermano il blocco, che conserva il tentativo e le posizioni non raggiunte. Un eventuale blocco di conferma si identifica separatamente, con ordine congelato prima di avviarlo. I lotti sono additivi in SIM-06 e vietano il fit. [Criteri di riferimento](smb-8m-campaign.md#risoluzione-e-decisione)
