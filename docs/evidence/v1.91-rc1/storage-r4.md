# Qualificazione storage di Revival OS 1.91-rc1 r4

La r4 conserva la versione firmware `1.91-rc1` e aggiunge le personalità RAID previste, la manutenzione per volume e le due correzioni MD. La profondità fissa di quattro riguarda esclusivamente il check nativo ARM32. Conserva Linux 6.12.119, CESA, le regole di ammissione delle manutenzioni, il massimo SMB READ di 8 MiB e i limiti MD nativi di velocità. La ricerca su Ethernet, TCP e memoria prosegue sul ramo dedicato. [Catalogo kernel](../../../kernel/README.md) · [Manutenzione per volume](storage-volume-maintenance.md) · [Risultati della profondità 4](storage-md-depth4.md)

## Ricostruzione e immagini

Il sorgente originale di Linux 6.12.119 è stato verificato rispetto allo SHA-256 fissato nel manifest. Il controllo ha applicato in ordine le nove patch TS-419P+ senza fuzz e ha provato anche la patch Device Tree di primo avvio. Il kit ha ricostruito dal medesimo archivio zImage, configurazione, uImage e moduli del profilo servizi. L’uImage locale misura 1.651.276 byte, lasciando 445.876 byte nello slot da 2 MiB. Ha SHA-256 `7db55d7cef1b7440da1dcb4c0864bd551e907f31430997e449ac3a61a0d83867` e i 13 moduli della chiusura RAID hanno passato l’audit. Il NAS usa il kernel LCD già in NOR. La nuova root USB consegna il modulo MD ricompilato per il suo ABI.

| Immagine | SHA-256 root ext4 |
| --- | --- |
| r3 di recupero | `413d575b91b29f64b27ed91e7b89fe8dea033c3cdaa856d5dc831cda0cc590e6` |
| A · r4 con il modulo originale | `175a0e7144ca572f5d9d2b2e6fba5da0f36ba9ce9549335591169054c28b9921` |
| D · r4 con sola correzione contabile | `7161e2b766923b3560c635ac8452aa6700630197987afe210072f24eb858df89` |
| B · r4 con correzione contabile e profondità 4 | `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc` |

La differenza fra A, D e B è il modulo `md-mod.ko` delle due ABI LCD e i suoi metadati ext4. Il kit verifica le dipendenze, gli import e gli export. Da sorgente fissato si possono ripetere la compilazione e la generazione delle immagini. Le immagini di questa prova includono il provisioning del banco e rimangono nel suo archivio privato.

## ARM926

Le tre root esatte hanno superato la verifica SWUpdate, l’installazione e il ripristino della r3 da soccorso in emulazione. La rilettura ha confermato la root prevista, la partizione di stato e la GPT. Dopo ciascun recupero l’intero disco virtuale risultava identico alla r3 di partenza. La sequenza di boot funzionale B → r3 → B usa una root B adattata con i moduli ARM926 (`070f73900b2213e2089fede1d93c9412143508b8aff484d9695adda7b140cc6e`) e un kernel guest con MD e RAID1 incorporati. Registro, journal primario e sentinella RAID1 si sono conservati. Il percorso per volumi nel guest ha concluso i check RAID1 e RAID5 con zero discrepanze. Sul RAID0 coesistente sono disponibili le manutenzioni dei membri.

### Effetto separato della contabilità e della profondità

Sul kernel ARM926 completo, il passaggio per il primo tick zero lascia 85 e 75 richieste residue sul modulo originale in due repliche. D e B riportano sempre zero, dopo 20.480 letture dirette per replica. Tutti i contenuti verificati corrispondono. Questa prova usa il clock virtuale accelerato. [Prova di contabilità e riproduttore](storage-md-accounting.md)

La prova prestazionale ha usato clock normale, tre avvii di controllo senza lettore e sei terne con RAID1, letture dirette da 64 KiB e lo stesso lavoro di sincronizzazione. La contabilità era abilitata sull’array e sui due membri prima e dopo ogni prova. I 21 check hanno prodotto `passed 0` e hanno superato le verifiche di integrità. Le finestre sono terminate entro 27,38 secondi dall’avvio, prima del primo wrap.

| Mediana dei sei avvii con lettore | A · modulo originale | D · sola contabilità | B · contabilità e profondità 4 |
| --- | ---: | ---: | ---: |
| Lettura utile, MiB/s | 1,12 | 1,09 | 3,15 |
| p95 letture, ms | 80,12 | 80,55 | 58,02 |
| p99 letture, ms | 88,16 | 94,02 | 60,21 |
| Durata check, s | 8,25 | 8,25 | 8,78 |

La mediana dei cambiamenti appaiati D/A è −3,1% sul throughput, +1,6% sulla latenza p95 e +0,02% sulla durata del check. Il p99 cresce in quattro coppie su sei, con code brevi da interpretare entro il banco. B/D migliora del 173,7% il throughput e riduce p95 e p99 del 29,7% e del 36,0%, con il check più lungo del 5,9%. Questi quattro effetti hanno lo stesso segno in tutte le sei terne. In questo carico il guadagno osservato arriva dall’aggiunta del rilevatore e della soglia 4. [Misure per avvio](storage-concurrency-data/arm926-accounting.tsv) · [Tracce e ricalcolo offline](storage-concurrency-data/arm926-accounting-raw.tar.gz) · [SHA-256](storage-concurrency-data/arm926-accounting.sha256)

## TS-419P+ · confronto delle tre immagini

Il banco fisico usa nell’ordine A, D e B sulla stessa coppia RAID1. Prima di ogni misura legge l’impronta dell’intera root avviata e confronta l’identificativo del modulo MD caricato con quello del modulo contenuto nella root. Durante le transizioni SWUpdate verifica firma, immagine corrente e recupero firmato. Il controllo della GPT confronta l’USB con il piano firmato.

Il carico usa tre file sintetici con copie SSH e NFS e un video DLNA decodificato dal client. I file dei trasferimenti sono da 640 MiB e 768 MiB. La telemetria usa il CGI residente attraverso SSH e include il costo di quel percorso. Per ogni immagine si esegue un controllo con RAID inattivo e quattro finestre con check attivo, due con NFS richiesto a 8 MiB/s e due senza quel limite sul client. Ogni finestra misura 40 secondi dopo 12 secondi di assestamento. Le letture rilevate sono controllate rispetto al contenuto atteso, comprese le copie di dati interrotte allo scadere della finestra. Il limite di gruppi del NAS ha impedito la creazione della condivisione SMB sintetica. Il banco ha quindi misurato SSH e NFS senza modificare la configurazione Samba.

I check fisici sono finestre di lavoro controllate, chiuse dopo aver misurato il progresso. Le prove del completamento di un intero check e delle geometrie ulteriori appartengono al banco ARM926.

| Mediana di due finestre per immagine | A · modulo originale | D · sola contabilità | B · r4 completa |
| --- | ---: | ---: | ---: |
| SSH con NFS limitato, MiB/s | 2,46 | 2,53 | 2,44 |
| NFS con limite sul client, MiB/s | 7,95 | 7,98 | 7,98 |
| Avanzamento check con NFS limitato, MiB/s | 10,51 | 11,44 | 11,38 |
| SSH con NFS libero, MiB/s | 1,72 | 1,69 | 1,72 |
| NFS libero, MiB/s | 18,15 | 17,39 | 18,43 |
| Avanzamento check con NFS libero, MiB/s | 7,01 | 6,97 | 7,50 |

Tutte le 15 finestre hanno superato le verifiche di integrità, con riproduzione DLNA completata, zero errori negli elenchi delle directory di prova, zero timeout NFS/SSH e nessun errore della telemetria del banco. I campioni hanno rilevato una CPU vicina alla saturazione durante i carichi misti. Il p95 del percorso di telemetria via SSH nel carico limitato è passato da 2,74 s con A a 2,49 s con B. Con NFS libero è passato da 3,12 a 3,24 s. Il risultato fisico mostra continuità dei servizi e progresso della verifica in entrambi i regimi, con throughput dei trasferimenti simili tra A e B. Le due repliche e il carico CPU rendono incerta la dimensione di un eventuale beneficio fisico di latenza. [Risultati fisici per finestra](storage-concurrency-data/r4-kirkwood-windows.tsv)

La r4 B è rimasta in servizio sul TS-419P+, con build ID del modulo MD caricato `133475e14c3f775e228d4a4454b2cf53eee07e99`, RAID1 `[UU]`, check inattivo, zero discrepanze osservate e zero errori ext4. La GPT corrispondeva prima e dopo gli aggiornamenti. Il controllo finale ha verificato l’assenza dei file sintetici e della loro voce DLNA. Il ritorno alla r3 è disponibile come bundle privato firmato e la riscrittura di recupero è stata collaudata in emulazione.
