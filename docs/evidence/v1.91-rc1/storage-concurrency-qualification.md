# Linux MD e geometrie storage · Qualifica ARM926 dopo la r3

| Configurazione di laboratorio | Geometrie | SHA-256 | e2fsck | Riassemblaggi in sola lettura | Check senza discrepanze |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linux 6.12.119 | 12/12 | 36/36 | 12/12 | 11/11 | 8/8 |
| Linux 6.18.68 | 12/12 | 36/36 | 12/12 | 11/11 | 16/16 |

Il banco copre le undici configurazioni previste dal catalogo Revival, più la coppia RAID1 con metadata 1.0 usata sul volume primario. Sono stati provati disco singolo, RAID0 a due, tre e quattro membri, RAID1 a due, tre e quattro, RAID10 n2 a quattro, RAID5 a tre e quattro e RAID6 a quattro. Su ogni geometria si sono verificati scrittura, riscrittura, rilettura e integrità del filesystem. Gli array MD sono stati smontati e riassemblati in sola lettura. Su disco singolo e RAID0 l’interfaccia di check ridondante è risultata assente. [Risultati 6.12.119](storage-concurrency-data/arm926-6.12.119.tsv) · [Risultati 6.18.68](storage-concurrency-data/arm926-6.18.68.tsv)

## Condizioni e copertura

La macchina è QEMU Versatile PB con ARM926 e immagini dati effimere. La root del guest e gli strumenti utente restano gli stessi. Il kernel 6.12.119 carica i moduli di laboratorio corrispondenti al proprio ABI dove necessari. Il 6.18.68 include tutte le personalità nel binario di prova. Per i casi ridondanti si attende la conclusione dell’inizializzazione prima di confrontare i dati. Le transizioni `resync` o `recover` osservate all’inizio dipendono dalla creazione degli array di prova. La rimozione o la sostituzione di un disco è coperta da fixture separata sul kernel 6.12.119. [Regressioni di recupero](../storage-native/raid-recovery.md)

Su 6.18.68 i casi ridondanti hanno verificato `32 (system)`, passaggio a 16 e 8 locali, rifiuto di zero con `EINVAL`, check completo a 8 e ripristino di `32 (system)`. Minimo e massimo sono rimasti ereditati. La presenza dell’attributo è distinta dal suo effetto sulle code sotto contesa. Per il confronto fra versioni il read-ahead dei membri virtuali differisce, 128 KiB sul 6.12.119 e 8.192 KiB sul 6.18.68. I risultati della matrice sono funzionali. I tassi fisici e il comportamento energetico si misurano sul RAID1 reale. [ABI e meccanismo](storage-md-upstream.md)

L’immagine 6.18.68 è stata compilata da sorgente verificato con il checksum pubblicato da kernel.org, usando il cross-compilatore ARM GCC 13.3.0 già disponibile. La prima compilazione si è interrotta nella generazione di Kconfig perché Bison cercava M4 in un percorso assente. La ripresa ha usato il binario M4 del banco e ha prodotto zImage e DTB con ABI `6.18.68-md-lab`. SHA-256 dell’archivio sorgente `9d7f704852de64d324b3583de3c639762895dfb4a00ef788a7109ac6591e340b`, dello zImage `4b4cc6eeb9be37085c56090c7136573d08b4920062d40e65f2a171d44debef7b`. [Versione Linux di laboratorio](https://github.com/gregkh/linux/tree/v6.18.68)

Il guest usa mdadm 4.3. La 6.18.68 ha segnalato che il percorso storico `legacy_async_del_gendisk` sarà rimosso e indica mdadm 4.5 o successivo. Gli array hanno passato i controlli previsti. Per un eventuale cambio di kernel si deve verificare congiuntamente la versione di mdadm prevista per il firmware. [Avviso del kernel](https://github.com/gregkh/linux/blob/v6.18.68/drivers/md/md.c#L6331-L6332)

## Concorrenza RAID1 e profondità sullo stesso kernel

| Sequenza, Linux 6.18.68 | Letture temporizzate | p95 della lettura | Lettura concorrente | Tasso medio del check | Avvio → idle |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 ereditata | 146 | 73,53 ms | 1,152 MiB/s | 30,56 MiB/s | 8,343 s |
| 4 locale | 310 | 60,10 ms | 2,349 MiB/s | 29,43 MiB/s | 8,663 s |
| 1 locale | 191 | 60,72 ms | 1,486 MiB/s | 30,16 MiB/s | 8,452 s |
| 32 ripristinata | 142 | 76,72 ms | 1,121 MiB/s | 30,56 MiB/s | 8,343 s |

Confronto esplorativo su RAID1 virtuale con dischi SCSI limitati a 32 MiB/s per membro e file su ext4 rimontato `ro,noload`. Il lettore esegue un `pread` diretto alla volta da 64 KiB, con ordine riproducibile e controllo del contenuto di ogni blocco. Le quattro finestre hanno campionato il check a circa 9,09 Hz. Il conteggio comprende 921 letture verificate, di cui 789 temporizzate nell’intervallo misurato. Il tasso check usa l’estensione logica verificata e il tempo da avvio a idle. Il tracciato del checkpoint può terminare prima dell’ultimo settore.

Il valore 4 ha ridotto il p95 di circa il 20% rispetto alla media dei due riferimenti e aumentato il throughput del singolo lettore, con un check più lungo di circa 0,32 s. Il risultato riguarda una sola replica per ciascuna profondità locale. La misura osserva il risultato dell’intero percorso, senza contare quante volte il kernel è entrato nel ramo di attesa che usa la soglia. Il log registra zero scritture sul dispositivo MD e 15–16 settori scritti per membro nelle finestre del check. Sono stati confermati quattro esiti attribuiti, zero mismatch, limite MD nativo, ritorno a `system`, digest dopo rimontaggio e arresto ordinato. Un primo pilota con ext4 scrivibile aveva registrato scritture anche sul dispositivo MD. I due banchi restano separati. [Dati con mount in sola lettura](storage-concurrency-data/arm926-depth-ro.json) · [Pilota con mount scrivibile](storage-concurrency-data/arm926-depth-pilot-rw.json)

### Repliche bilanciate

| Profondità | Check attribuiti | Lettore MiB/s | p95 lettore | p99 lettore | Durata check | Check MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 ereditata | 8/8 | 1,10 | 80,01 ms | 90,05 ms | 8,343 s | 30,56 |
| 4 locale | 4/4 | 2,77 | 60,01 ms | 62,88 ms | 8,672 s | 29,40 |
| 1 locale | 4/4 | 1,48 | 60,56 ms | 64,92 ms | 8,447 s | 30,18 |

Mediane per profondità su quattro avvii. Le sequenze sono ABCA, BAAC, CAAB e ACBA, con A a 32, B a 4 e C a 1. ABCA è la sequenza sopra. La tabella bilanciata la include una sola volta. Per ogni posizione compaiono due condizioni A, una B e una C. La mediana dei confronti di 4 con il riferimento medio dello stesso blocco è **+154,0% di throughput del lettore, −24,9% di p95 e +3,9% di durata del check**. Per profondità 1 i valori corrispondenti sono +35,7%, −24,3% e +1,2%.

Tutti i 16 check sono stati attribuiti e ripristinati. Sono state verificate 3.855 letture da 64 KiB, di cui 3.320 incluse negli intervalli misurati. I 1.184 campioni registrano zero settori scritti su MD e 242 su ciascun membro nell’insieme delle finestre. Le prove usano un solo lettore diretto su un array con limitazione I/O per dischi virtuali. [Dati e impronte dei tracciati per prova](storage-concurrency-data/arm926-depth-balanced.tsv)

La profondità 4 è la prima da portare in un banco più rappresentativo. Il confronto non qualifica una nuova impostazione sul TS-419P+ e non collega il miglioramento SMB osservato con 256 KiB al nuovo regolatore MD. Un confronto incrociato richiede un avvio fisico con kernel e recupero qualificati.

## Perimetro della candidata

La matrice dimostra le operazioni MD native e l’integrità sulle geometrie di prova. Per esporle nel prodotto è necessario verificare il caricamento delle personalità nella root finale e percorrere il normale gestore di Revival, l’assemblaggio a freddo e il recupero. Lo scheduler preventivo r3 riguarda il RAID1 a due membri. L’estensione alle altre configurazioni richiede una gestione del lavoro identificata per array e per membri. La qualificazione funzionale su ARM926 copre i layout senza banco fisico. Il TS-419P+ resta il riferimento fisico per il RAID1 a due membri. [Proposta e controlli della candidata](storage-concurrency-plan.md#contratto-della-futura-candidata)
