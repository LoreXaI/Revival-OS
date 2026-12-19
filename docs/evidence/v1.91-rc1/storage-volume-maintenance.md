# Manutenzione dei volumi gestiti nella candidata r3

La candidata parte dalla root della r3 (`413d575b91b29f64b27ed91e7b89fe8dea033c3cdaa856d5dc831cda0cc590e6`). Estende il catalogo dei livelli MD e applica il calendario esistente ai volumi registrati. I limiti di velocità MD rimangono quelli del kernel. [Piano e prove precedenti](storage-concurrency-plan.md)

## Comportamento della candidata

| Configurazione | Manutenzione ammessa |
| --- | --- |
| RAID1 primario | SMART sui membri ATA e check della coppia gestita |
| RAID1 a 2–4 membri, RAID10 n2 a 4, RAID5 a 3–4, RAID6 a 4 | SMART sui membri ATA ammessi e check dell’array ridondante montato in scrittura, quando le protezioni permettono l’avvio |
| RAID0 a 2–4 membri | SMART sui membri ATA ammessi |
| Disco singolo ext4 | Preparazione e formattazione. Il catalogo corrente non registra un montaggio di volume singolo da affidare allo scheduler |

Il gestore pubblica una prova del montaggio con ID del mount, UUID, generazione del dispositivo MD, membri del registro e generazioni dei dispositivi. Il controllo periodico la confronta con registro, mountinfo e sysfs. Un mount esterno o un cambio d’identità richiede un nuovo montaggio gestito. Un alias sospende l’ammissione finché permane. Per rileggere il registro il sistema verifica la partizione di stato. L’acquisizione periodica della topologia evita accessi ai dischi dati. [Gestore dei volumi](../../../buildroot/full-system/storage-layout/storage-volumes)

Lo stesso tick gestisce i volumi. La pianificazione usa i parametri esistenti, con storico, ritardi e avanzamento distinti per volume. Una verifica RAID richiede un array ridondante sano e disponibile. Le operazioni usano i lock già condivisi con il gestore storage e verificano l’identità prima dei comandi. L’osservatore conserva l’esito verificabile e le transizioni incerte. La dashboard mostra le righe per volume a partire dal campione esistente. [Scheduler](../../../buildroot/full-system/storage-maintenance/revival-storage-maintenance) · [Dashboard](../../../ui/phase4/view-storage-maintenance.js)

## Perimetro delle prove

Il controllo sul TS-419P+ ha eseguito in sola lettura il codice di rilevamento della candidata sul sistema r3 attualmente avviato, Linux `6.12.119-lcd-lab-revival-direct-services`. Sono stati verificati il mount ext4 in scrittura, l’owner del RAID, due membri ATA distinti, `[UU]`, `idle`, zero mismatch e zero errori ext4. I limiti nativi osservati erano `1000 (system)` e `200000 (system)` KiB/s. Il controllo legge mountinfo, sysfs e lo stato delle protezioni. L’aggiornamento della root fisica e il collaudo del nuovo scheduler in esecuzione sul NAS costituiscono una prova successiva.

Per gli altri layout il banco ARM926 usa dischi virtuali e il codice residente. L’adattatore di laboratorio serve a predisporre i membri SCSI virtuali, mantenendo il rifiuto di tali dispositivi esposto dal binario di produzione. Le prove funzionali non rappresentano le prestazioni, la gestione energetica o il comportamento meccanico dei dischi fisici.

| Prova | Risultato |
| --- | --- |
| Ciclo di vita ARM926, root `61a87423…` | 12 configurazioni su due avvii. Verifiche SHA-256, filesystem e p1 invariata. Sette check ridondanti e sette reintegri del membro rimosso nella fixture. Tre RAID0 con reintegro e check indisponibili. Il disco singolo esercita la formattazione indipendente |
| Scheduler ARM926, root `d2db5738…` | Dieci configurazioni registrate. Sette turni arretrati sono passati da ammissione a esito nativo `passed 0` e al piano aggiornato. In RAID0 risultano solo i job SMART. Su tre array con WWN virtuali espliciti la copertura dell’ultimo successo è confermata |
| Correzioni di review, root ARM926 `8111ed13…` | Ritorno dalla candidata alla r3 e nuova partenza della candidata con la stessa p2, registro e journal v1. Rifiuto dello smontaggio con check Linux MD ancora attivo dopo la perdita del marker su RAID1 e RAID5. [Prove finali mirate](storage-concurrency-data/volume-revision-arm926.tsv) |
| Immagini esatte con soccorso ARM926 | Aggiornamento dalla r3 e rollback firmati con chiavi di prova, con hash p1 riletti, p2 e GPT invariati. Passati anche la preparazione SWUpdate e il rifiuto della scrittura su partizione ancora montata |
| Regressioni host | Scheduler primario e per volume, observer, health, registro eventi e spegnimento ordinato. Dashboard Firefox e 54 test del client residente del Manager |

Nel banco dello scheduler, clock, protezioni e risposte ATA sono simulati. Array, mount, observer e letture del filesystem sono del kernel guest. ARM926 ha usato `6.12.119-arm926-md-lab`, con moduli in una directory ABI dedicata. [Ciclo di vita](storage-concurrency-data/volume-lifecycle-arm926.tsv) · [Scheduler](storage-concurrency-data/volume-scope-arm926.tsv) · [Copertura con WWN](storage-concurrency-data/volume-coverage-wwn-arm926.tsv)

La root fisica assemblata per LCD Lab e LCD Net ha SHA-256 `175a0e7144ca572f5d9d2b2e6fba5da0f36ba9ce9549335591169054c28b9921`. La root della regressione ARM926 ha SHA-256 `8111ed131b56185096a74712fd91a863a75bf841030b74c167b55cbb61e43c64`. I controlli ext4 sono riusciti su entrambe le immagini. Il confronto dei pacchetti verifica la chiusura delle dipendenze MD e rilegge dall’immagine tutti i moduli dei due ABI. [Costruzione e verifica dei moduli RAID](storage-raid-modules.md)
