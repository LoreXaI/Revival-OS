# Recupero di un array Linux MD

## Operazioni e stato corrente

| Operazione | Effetto |
| --- | --- |
| Verifica RAID | Confronta le copie o la parità. L’esito della manutenzione segue le proprie regole di attribuzione. |
| Reintegro di un membro originale | Chiede a Linux MD di reinserire il componente già registrato nel suo slot, con il suo superblocco valido. L’array è già attivo e ha un solo membro mancante. |
| Montaggio e smontaggio | Gestiscono il filesystem del volume e i servizi associati. Lo smontaggio di un volume aggiuntivo degradato usa l’identità registrata dei membri superstiti e richiede un array inattivo sul piano della sincronizzazione. |
| Assemblaggio degradato dopo un arresto | Rivaluta i superblocchi dei superstiti e assembla l’array in sola lettura dopo conferma. Il filesystem rimane smontato. |
| Preparazione del ricambio | Crea una GPT e una partizione RAID sul disco selezionato dopo aver verificato che sia privo di firme e partizioni. |
| Sostituzione con disco nuovo | Riserva una partizione di ricambio verificata, registra l’intento e chiede a Linux MD di ricostruire il ruolo mancante. |
| Verifica sostituzione | Confronta l’intento con le identità e i ruoli effettivi. Può proseguire una ricostruzione già autorizzata o aggiornare il registro quando è completa. |
| Ricrea il RAID o formatta | Crea una nuova configurazione o un nuovo filesystem con la cancellazione dei dati indicati nell’anteprima. |

Il reintegro usa `mdadm --re-add`. Disponibilità del pulsante, esito positivo del comando e recupero della ridondanza sono tre osservazioni distinte. Si vedono l’array e il suo UUID, il membro e lo slot nel piano, poi lo stato della ricostruzione riportato dal kernel. La conferma è legata all’inventario, alla generazione del device, alla configurazione del volume, al membro e ai ruoli osservati. Controlli ripetuti subito prima della richiesta verificano che il piano sia ancora applicabile. [Linux MD](https://docs.kernel.org/6.12/admin-guide/md.html#md-devices-in-sysfs) · [mdadm](https://man7.org/linux/man-pages/man8/mdadm.8.html#MANAGE_MODE) · [Operazioni MD in OpenMediaVault](https://docs.openmediavault.org/en/8.x/plugins/available/md.html)

La candidata cerca il membro originale solo quando l’amministratore apre il piano. I volumi registrati usano PARTUUID e hash del seriale. Il RAID1 primario usa i seriali registrati e la partizione dati numero 3 già prevista dalla sua policy. L’identità del componente viene confrontata anche con UUID MD, metadati, geometria e ruolo del membro. Il piano scade se cambiano inventario o evidenze. I metadati nativi e il kernel mantengono lo stato di avanzamento. Con eventi arretrati e senza bitmap, la modalità si ferma prima di richiedere il reintegro. Con una bitmap, Linux MD stabilisce se può usare le regioni che ha ancora registrato. Il percorso ammette un mount ext4 verificato nel punto registrato o un array già attivo e smontato. Un altro mount o un alias nel namespace amministrativo rende il piano indisponibile. [Risolutore del reintegro](../../../buildroot/full-system/storage-layout/storage-raid-rejoin) · [Piano e conferma](../../../buildroot/full-system/storage-layout/storage-layout.c)

## Copertura per livello

| Livello gestito | Assemblaggio a freddo | Sostituzione o reintegro |
| --- | --- | --- |
| RAID1 | Almeno una copia pulita identificata. Vale per il primario a due membri con metadata 1.0 e per i volumi registrati a due, tre o quattro membri. | Un ruolo mancante. |
| RAID5 | Tre o quattro membri previsti, un ruolo mancante e metadati puliti concordi. | Un ruolo mancante. |
| RAID6 | Quattro membri previsti, uno o due ruoli mancanti e metadati puliti concordi. | Un ruolo mancante per la modalità attuale. |
| RAID10 | Quattro membri con layout `near=2` e un ruolo mancante. | Un ruolo mancante. |
| RAID0 | Recupero dei dati da una copia esterna. | Il livello è privo di ridondanza. |

Il numero di membri assenti da solo è insufficiente per dedurre l’avviabilità di un RAID10 con geometrie differenti. Un RAID5 o RAID6 simultaneamente sporco e degradato dopo un arresto presenta un rischio di corruzione silenziosa e viene rifiutato. I metadati esterni e i layout con journal o PPL richiedono le rispettive procedure. L’assemblaggio usa `mdadm --assemble --readonly --run` dopo la verifica della topologia, con elenco esplicito dei membri. Il controllo finale comprende UUID, generazione, ruoli, filesystem smontato e stato in sola lettura. [Controllo dei ruoli in mdadm 4.4](https://github.com/md-raid-utilities/mdadm/blob/mdadm-4.4/util.c#L486-L545) · [Assemblaggio con parità in Linux](https://docs.kernel.org/6.12/admin-guide/md.html#boot-time-assembly-of-degraded-dirty-arrays)

## Review del percorso esistente

- I volumi aggiuntivi verificano i membri registrati e la loro generazione. Uno stato di degrado illeggibile sui livelli ridondanti blocca montaggio e formattazione. Per RAID0 vale il controllo dell’insieme esatto dei membri. I controlli precedono la registrazione di un nuovo intervento sul filesystem.
- Se un montaggio fallisce, l’array appena assemblato viene fermato soltanto quando il worker può ancora attribuirsi l’assemblaggio e verificare identità, assenza di mount e stato dell’array.
- Un volume aggiuntivo già attivo si può smontare con membri assenti se tutti i superstiti registrati sono in sync e la sincronizzazione MD è inattiva. Per un volume con tutti i membri presenti il kernel decide se può fermare l’array. Il flusso del primario conserva il proprio vincolo sui due membri per salvare lo stato di smontaggio.

## Identità persistente e ripresa

La preparazione controlla generazione, firme, utilizzo, capacità e settori logici. Il primario richiede la partizione dati numero 3. I volumi aggiuntivi usano PARTUUID e identità del disco registrata. La preparazione di un disco senza partizioni crea la GPT senza formattare ext4. L’adesione al RAID segue un piano separato con `mdadm --add-spare`, dopo aver identificato l’unico ruolo mancante. [Comandi di gestione mdadm](https://man7.org/linux/man-pages/man8/mdadm.8.html#MANAGE_MODE)

Prima dell’adesione, Revival salva sulla partizione di stato le identità vecchie e nuove, i superstiti, il ruolo atteso e gli UUID MD ed ext4. Dopo un’interruzione può ritirare un intento rimasto allo stadio iniziale se il candidato è ancora identificato e privo di firme e le policy sono integralmente quelle precedenti. Se il kernel ha già ammesso il candidato, il gestore confronta i superblocchi con l’intento e riprende la stessa ricostruzione solo con evidenza sufficiente. Il candidato entra nel registro alla fine, con il ruolo atteso, i membri in sync e il filesystem verificato. L’intento consente anche di completare un aggiornamento interrotto tra le scritture delle due policy del primario. [Sostituzione e riconciliazione](../../../buildroot/full-system/storage-layout/storage-raid-replace)

Un array assemblato per il recupero resta smontato durante la ricostruzione. Un volume già montato continua a usare le sue autorizzazioni e protezioni. Il ripristino di un volume smontato segue la normale procedura di montaggio dopo la riconciliazione. Gli stati ambigui mantengono l’intento da verificare. [Assemblaggio degradato](../../../buildroot/full-system/storage-layout/storage-raid-assemble) · [Opzioni ext4](https://docs.kernel.org/6.12/admin-guide/ext4.html#mount-options) · [Avvio e ripristino](power-recovery-policy.md)

## Evidenze di qualificazione

Il banco nativo ARM926 usa dischi virtuali per prove di degradazione, ricostruzione e rilettura a freddo con verifica dei digest. La fixture del reintegro esercita il percorso dedicato al membro originale e distingue il rifiuto di un piano obsoleto dalla restituzione effettiva del RAID. I test della dashboard simulano lo stato osservato durante la ricostruzione. [Matrice Linux MD](../../../buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py) · [Fixture reintegro](../../../buildroot/full-system/storage-layout/test-raid-rejoin-qemu.py) · [Fixture interfaccia](../../../ui/phase4/test-settings.py)

| Banco ARM926 o locale | Risultato |
| --- | --- |
| Reintegro sul RAID1 primario | Piano e conferma, rifiuto della conferma obsoleta, scrittura mentre il membro mancava, digest sul membro reintegrato letto da solo, verifica ext4 e riassemblaggio in sola lettura. Una fixture riproduce il passaggio da `spare` a `in_sync` fra le due letture di stato. |
| RAID1 aggiuntivo, tre e quattro membri | Piano e conferma, reintegro con bitmap interna, digest dopo rimontaggio e identità del volume invariate. |
| RAID5 a tre e quattro membri, RAID6 e RAID10 a quattro membri | Stesso percorso del RAID1 aggiuntivo con un ruolo mancante. La prova Linux MD separata ha anche ricostruito RAID6 dopo la rimozione di due membri. |
| RAID0 | Creazione, registrazione e mount del profilo di prova. Richiesta di reintegro rifiutata. |
| Ciclo del volume aggiuntivo | Smontaggio degradato, rifiuto di mount e format con stato MD congelato o illeggibile, pulizia dopo UUID ext4 divergente, ripristino al boot e isolamento dal primario. |
| Assemblaggio degradato a freddo | RAID1 primario con un superstite, RAID5 con due membri su tre e tre su quattro, RAID6 con due su quattro, RAID10 `near=2` con tre su quattro. Array in sola lettura, filesystem smontato, digest ext4 verificato in un mount diagnostico e immagini dei superstiti identiche dopo lo stop. |
| Sostituzione RAID1 primario | Tre avvii ARM926 con disco assente e ricambio vuoto. Assemblaggio in sola lettura, rifiuto di un disco in uso, preparazione GPT, ricostruzione e rilettura SHA-256 a freddo dopo l’aggiornamento delle policy. |
| Sostituzione nei volumi aggiuntivi | RAID5 a tre membri, RAID6 a quattro membri e RAID10 `near=2` a quattro membri. Preparazione del disco, ricostruzione, rimontaggio, registrazione del solo ricambio e verifica SHA-256 dopo un altro avvio a freddo. |
| Interruzioni durante la sostituzione del primario | Intento senza ammissione del ricambio, ricostruzione sospesa, ripresa offline e ripristino dopo una sola delle due scritture di policy. SHA-256 del contenuto confermato al boot finale. |
| Firefox | Recupero contestuale per array assente e durante la ricostruzione, preparazione del disco, conferma delle operazioni, verifica dell’intento, layout a 390 px e conservazione del focus. |

Tutte queste prove usano fixture locali o emulazione. Il collaudo funzionale di una personalità MD ha un perimetro più ampio della singola operazione pubblicata in dashboard. [Fixture di assemblaggio degradato](../../../buildroot/full-system/storage-layout/test-raid-assemble-qemu.py) · [Fixture di sostituzione e interruzioni](../../../buildroot/full-system/storage-layout/test-raid-replacement-qemu.py) · [Gestore dei volumi nel banco ARM926](../../../buildroot/full-system/storage-layout/test-storage-volume-writer-qemu.py) · [Ciclo dei volumi aggiuntivi](../../../buildroot/full-system/storage-layout/test-storage-volumes-qemu.py)
