# Linux MD 6.12.119 con profondità 4 per il check RAID

L’esperimento verifica se la r3 può recuperare la regolazione dell’I/O di sincronizzazione introdotta da Linux 6.16. Usa la [variante circoscritta a Linux 6.12.119](../../../buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch) e il [confronto sorgente con Linux 6.18.68](storage-md-upstream.md). Le build della r3 e della candidata per più volumi conservano il comportamento MD precedente. Il guest ARM926 prova MD integrato nel kernel. Per i profili LCD si è verificata staticamente la ricompilazione di `md-mod.ko`.

## Perimetro dell’adattamento

Il cambiamento è limitato a `drivers/md/md.c` e si attiva per un `check` esplicito su un array MD nativo ARM32. Conserva i limiti di velocità, le attese e lo stesso percorso di recovery, resync, repair e reshape. Il numero 4 è fissato a compilazione. L’array continua a esporre le stesse interfacce sysfs e sysctl.

La soglia è 512 settori per RAID1 e RAID10 e 32 settori per RAID4, RAID5 e RAID6, equivalenti a 256 KiB e 16 KiB di lavoro di sincronizzazione in corso. RAID0 resta privo di verifica MD. Il rilevatore sotto la soglia mantiene la sua ultima osservazione. Al raggiungimento confronta settori ordinari completati e I/O pendente sul volume MD e controlla la contesa su altre partizioni dello stesso disco. Le soglie governano la rivalutazione sotto contesa. La profondità della coda SATA e le barriere delle singole personalità restano quelle esistenti. [Commit sync_io_depth](https://github.com/torvalds/linux/commit/03720d82d730d49f517b7ae04a4a4b6a90f5082a) · [Rilevatore upstream](https://github.com/torvalds/linux/commit/e5797ae7033f39ae5fea49223337762c84ea08a0) · [Contatori per CPU](https://github.com/torvalds/linux/commit/c007062188d8e402c294117db53a24b2bed2b83f)

La variante legge i contatori bio-based già presenti in 6.12 e mantiene separate letture e scritture nel calcolo dell’I/O pendente. Evita così di importare nuovi simboli e strutture del block layer. Su contatori controllati, le funzioni estratte dal prototipo e da 6.18.68 hanno restituito 500.000 esiti uguali. Altre 14 verifiche confermano la delega al percorso originale fuori ambito. L’affidabilità del campionamento dipende dalla contabilità I/O. La build sperimentale comprende anche la correzione del timestamp zero, che si applica a tutti i cloni MD indipendentemente dal check. [Correzione autonoma del timestamp zero](storage-md-accounting.md)

## Build e compatibilità

Le due build ARM926 di 6.12.119 condividono la configurazione, `Module.symvers` e i moduli delle personalità. Per LCD Lab e Net le ricompilazioni del modulo base coincidono byte per byte con i corrispondenti moduli originali. Il prototipo cambia solo `md-mod.ko`, mantiene vermagic, 193 import, 53 export, indici delle dipendenze e albero dei moduli verificato con `depmod`. I profili LCD hanno `CONFIG_MODVERSIONS` e `CONFIG_MODULE_UNLOAD` disabilitati. Questa verifica è statica. La ricostruzione LCD Lab ha un build ID diverso da quello osservato sul NAS e il modulo sperimentale richiede ancora un avvio fisico dedicato.

| Artefatto ricompilato | SHA-256 |
| --- | --- |
| `zImage` ARM926 6.12.119 base | `efaf7e9a2b9d159f773bfdc5039c050b07a38ae1abac5b47510e4d6cb670b156` |
| `zImage` ARM926 6.12.119 con entrambe le patch | `9df8d371a99a92b29b12442b09bb51b9b609cd8fb315a143783d7252ed364541` |
| `md-mod.ko` LCD Lab sperimentale | `49d31b9489efe34fa69d70c2446d51f668d745d18bfd0eda290f3286a409247f` |
| `md-mod.ko` LCD Net sperimentale | `1cabb0891cdc4b00979b3e32eff8a17cdd383b35e37c844aa521cb2ade30c53b` |

## Prove funzionali delle geometrie

Sono passati 12 avvii ARM926 con immagini temporanee. La matrice copre ext4 singolo, RAID0 a 2/3/4 membri, RAID1 con metadata 1.0 a due e 1.2 a 2/3/4, RAID10 n2 a quattro, RAID5 a 3/4 e RAID6 a quattro. Sui livelli ridondanti ha verificato check, repair, guasto, reintegro e nuovo check con zero discrepanze. Tutti i banchi verificano ext4 e il digest del test dopo il rimontaggio in lettura. Il [rapporto della candidata per volumi](storage-volume-maintenance.md) descrive separatamente ammissione, identità e pianificazione.

Su RAID1 metadata 1.0 senza bitmap, sia 6.12.119 base sia la variante hanno completato un rebuild su un terzo membro vergine. In entrambi i guest è stato osservato `recover 3968 / 62336` seguito da `[UU]`, check con zero discrepanze, `e2fsck -fn` e lettura verificata dello stesso file di 4 MiB assemblando il solo membro ricostruito in lettura. I limiti temporanei usati per osservare il progresso del rebuild sono stati ripristinati.

## Confronto prestazionale ARM926

Il confronto riguarda la convivenza di un check RAID1 completo con letture concorrenti di un file sintetico sulla stessa coppia di membri virtuali. A è Linux 6.12.119 base. B applica entrambe le patch nello stesso kernel e con la stessa configurazione. C è Linux 6.18.68 con profondità impostata a 4 tramite l’interfaccia nativa. Il confronto B/A misura il delta combinato. Il confronto con C comprende le differenze di versione e configurazione. Nessuna prova espone il carico TCP, Samba, NFS o i costi fisici del controller SATA.

Il banco esegue un lettore `O_DIRECT` con richieste da 64 KiB, una alla volta, e una pausa minima di 2 ms. Valida ogni risposta e misura la latenza della sola `pread()`. Tutte le prove partono da un avvio indipendente e completano prima del primo passaggio di jiffies per zero. La campagna usa sei blocchi con tutti gli ordini possibili e tre controlli senza lettore. I dati primari sono calcolati nel guest, su un ARM926 virtuale single-core con due dischi SCSI da 256 MiB limitati separatamente a 32 MiB/s. Le immagini sono nuove e prive di bitmap. La durata del check va dal comando al ritorno a idle rilevato dal campionatore.

| Mediana dei sei avvii sotto carico | A · 6.12.119 base | B · 6.12.119 con le patch | C · 6.18.68 a profondità 4 |
| --- | ---: | ---: | ---: |
| Lettura utile, MiB/s | 1,14 | 3,15 | 2,94 |
| Latenza lettura p95, ms | 77,66 | 57,96 | 58,56 |
| Latenza lettura p99, ms | 88,02 | 60,40 | 60,35 |
| Durata check, s | 8,25 | 8,77 | 8,70 |
| Durata check isolato, s (una prova per kernel) | 8,06 | 8,02 | 8,04 |

La mediana dei cambiamenti appaiati B/A è +174,0% di throughput, −26,0% al p95, −31,6% al p99 e +5,4% di durata del check. La durata cresce fra il 5,2% e il 6,6% e il lettore migliora in tutti e sei i blocchi. Per C/A le variazioni corrispondenti sono +165,6%, −24,3%, −31,5% e +5,5%. B e C mostrano un compromesso simile in questo banco e il loro ordinamento dipende dalla metrica e dal blocco. Un solo controllo senza lettore per kernel serve come riferimento e lascia aperta la stima della variabilità in quiete.

Tutti i 21 check hanno esito attribuito, zero discrepanze, `e2fsck` e SHA-256 corretti. I tempi misurati finiscono entro 28,02 s dall’avvio del guest. I contatori `md0/stat` riportano I/O ordinario pendente in tutte le prove concorrenti e zero nei controlli. `queue/iostats` e le singole decisioni interne al regolatore non sono state tracciate. Il p99 per avvio deriva da code brevi, con almeno 135 letture valide in finestra. [Misure per avvio](storage-concurrency-data/arm926-check-depth.tsv) · [Identità degli artefatti](storage-concurrency-data/arm926-check-inputs.tsv) · [Tracce e ricalcolo offline](storage-concurrency-data/arm926-check-depth-raw.tar.gz) · [SHA-256](storage-concurrency-data/arm926-check-depth.sha256)

Per ricalcolare le misure estrarre l’archivio ed eseguire `python3 verify.py` dalla directory estratta. La verifica indipendente ha ricalcolato i 21 log e le differenze appaiate. I diff del dossier si possono applicare con `patch --fuzz=0 -p1` partendo da 6.12.119 originale, prima la contabilità e poi la profondità. I due file risultanti coincidono byte per byte con quelli della variante B compilata.

## Decisione per Revival

La profondità 4 è la variante selezionata per il confronto fisico su RAID1 della r4. Il confronto deve mantenere versione e configurazione del kernel, politiche SMB/NFS e limiti di velocità MD identici fra i due casi e includere dati sintetici più grandi della RAM, la bitmap effettiva, lettura e scrittura, streaming e carichi concorrenti. Il criterio è migliorare la latenza e le pause sotto contesa con avanzamento verificabile del check, integrità e capacità di recupero. La qualifica funzionale in ARM926 sostiene il supporto delle altre geometrie. Le prestazioni per quelle geometrie restano da misurare sul relativo hardware. Il profilo produttivo usa ancora i limiti MD nativi.

Il [rapporto r4](storage-r4.md) riporta i risultati separati della contabilità e il confronto delle tre immagini sul TS-419P+.
