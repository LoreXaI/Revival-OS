# Qualifica SMB a 8 MiB sul TS-419P+

Base sorgente `9131d2989d3b01e17fb86486ccf0ddc3f273c942`. Banco r4, C2+C0, MMIO disattivati, RX/TX 250/0 µs, RAID1 inattivo. Il listener di laboratorio usa SMB 3.1.1 su Samba 4.22.11, con AES-128-CCM e firma obbligatorie. I client, i timeout e la configurazione di produzione appartengono alla r4. Il massimo READ del confronto principale e della produzione è 8 MiB.

## Sequenza fissata prima delle prove

| Blocco | Bracci e ordine | Uso dei dati |
|---|---|---|
| P0, attribuzione | GET completi da 16 MiB con 120 KiB software e AF_ALG, 128 KiB AF_ALG, 8 MiB AF_ALG e software | Verifica dello stesso worker, digest, dimensioni dei transform, trace esistente. Relay usato solo per la diagnosi |
| P0, riferimento corrente | Apertura e chiusura a 8 MiB automatico, tre coppie software/AF_ALG a 120 KiB e NFS offerto a 8 MiB/s, ordine AB BA AB, 60 s a braccio | Controllo di deriva del banco. Tracce provider e timeline READ spente, guardia e campioni TCP e dashboard identici. I limiti si verificano in negoziazione. Primo READ, intervalli fra READ e provider del singolo messaggio appartengono alle prove diagnostiche |
| B1, memoria | GET persistente con 48 MiB totali, controllo inattivo e confronto fra 1, 3 e 12 GET, inizialmente a 120 KiB e offerta NFS 8 MiB/s | Misura del worker con identità e tick verificati. La traccia provider serve all'attribuzione. Le osservazioni dei fault e il costo delle sonde restano separati |
| P1, modifiche RAM | Un intervento per volta solo dopo verifica di possesso, limiti, rilascio, errori e replay | Qualifica candidata. La memoria trattenuta e il costo trasferito al kernel contano nel risultato |
| P2, READ da 8 MiB | Riferimento automatico e software forzato. Confronto separato con il cursore software a copie ridotte, se passa la review. I bracci hardware richiedono un provider compatibile sull'immagine effettiva | Distinguere il costo per byte dell'intera operazione da scelte di granularità e percorso |
| P3 e P4 | Confronto con 120 e 256 KiB e controllo 128 KiB solo dopo una candidata valida. Client e sessioni nuovi, uso misto e concorrenza. Check RAID solo in finestra autorizzata già attiva | Generalizzazione e decisione per la stabile |

Prima del banco si verifica l'identità della r4, la configurazione effettiva, spazio, integrità e servizi. Si usa il lock e la guardia del banco precedente, senza cambiare le soglie. Digest errati, errori storage, anomalie IRQ, indisponibilità dei servizi, OOM o perdita di telemetria interrompono il carico. Le risorse del banco sono limitate al listener e ai suoi file temporanei. Gli arresti conservano gli estremi disponibili e il motivo. Ogni lotto dichiara configurazione, ampiezza osservata e dati assenti.

## Risoluzione e decisione

Il [controllo storico a 120 KiB](smb-k5-cesa-performance.md#repliche-a-domanda-smb-libera) a NFS offerto a 8 MiB/s ha osservato un guadagno SMB da +1,863 a +2,291 MiB/s tra le tre coppie. La variazione del p95 dashboard va da −0,235 a +0,377 s. Sono riferimenti storici per il controllo di deriva. A 8 MiB i controlli locali aperti e chiusi fissano una prima risoluzione. Se la dispersione comprende l'effetto, una sessione indipendente deve confermarlo. Tre coppie per combinazione prioritaria fanno screening. Compromessi osservati sotto un solo tipo di domanda vanno circoscritti a quel carico.

Per proporre una modifica servono digest completi, provider attribuito, progresso dei servizi, tempo al primo READ, pause contigue, memoria e CPU per lavoro utile confrontabile. Rifiutare regressioni di integrità, blocchi o errori riproducibili. Rigettare un vantaggio inferiore alla deriva dei controlli, o associato a una riduzione dei byte NFS non contabilizzata, RAM trattenuta oltre il budget o peggioramento ripetuto delle pause. Il risultato diagnostico resta distinto da quello con sonde spente. Soglie di sicurezza del NAS invarianti. I dati della riserva K5 restano esclusi dai confronti e dalla selezione.

L'interfaccia AF_ALG distingue il tipo AEAD dai cipher a blocchi. La decisione sul candidato hardware dipende dalle capacità verificate del kernel e del backend r4, con una sola operazione autenticata per messaggio. [API utenti Linux 6.12](https://docs.kernel.org/6.12/crypto/userspace-if.html#aead-cipher-api)

## P0 · Verifica fisica del provider

Cinque GET da 16 MiB, digest verificati. Il relay inoltra i payload invariati con blocchi di transito al massimo di 64 KiB e legge soltanto le intestazioni per calcolare le lunghezze. La verifica del worker ferma brevemente il primo frame dati durante questo controllo. Il relay e la verifica non appartengono alle prove di prestazione.

| READ | Selettore | Risposte dati | Provider osservato |
|---|---|---|---|
| 120 KiB | Software | 136 × 122.960 B e 1 × 65.616 B | Nettle per configurazione e binario verificati |
| 120 KiB | AF_ALG | 136 × 122.960 B e 1 × 65.616 B | 137 successi CESA |
| 128 KiB | AF_ALG | 128 × 131.152 B | 128 fallback a Nettle |
| 8 MiB | AF_ALG | 2 × 8.388.688 B | 2 fallback a Nettle |
| 8 MiB | Software | 2 × 8.388.688 B | Nettle per configurazione e binario verificati |

Il percorso automatico a 8 MiB ha continuato a usare l'hardware per messaggi piccoli della stessa sessione. Le tracce del provider e le lunghezze dei frame distinguono quei messaggi dai due READ pieni. Il controllo finale conferma la rimozione dei file, del listener e del database temporanei. [Istogrammi e conteggi](smb-server-data/k6-8m/p0-provider.json)
