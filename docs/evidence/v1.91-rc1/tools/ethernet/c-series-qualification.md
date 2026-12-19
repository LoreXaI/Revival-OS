# Serie C, condizioni per la prova fisica

Il [rapporto del banco fisico](../../kernel-mv643xx-c-series-results.md) riporta l'avvio e i confronti completati sul TS-419P+. Le condizioni sotto descrivono la preparazione e i limiti delle prove.

**Stato offline.** Sono disponibili il rientro storico r4 e quattro immagini ricostruite per il confronto. L'identità dopo l'avvio resta da verificare sul dispositivo. L'esecuzione della matrice su NOR comporta più cicli di riprogrammazione. Il soccorso in RAM usa il kernel già in flash, con Ethernet incorporata. Un avvio volatile da console richiede ancora la verifica sul dispositivo. [Sessione fisica, limiti e recovery](../../kernel-mv643xx-physical.md#recovery-e-abbinamento-con-la-usb-r4)

## Quale riferimento usare

La verifica delle copie locali identifica **due kernel r4 diversi**. Il kernel ripristinato ha zImage da 1.652.936 byte e SHA-256 di `.notes` con prefisso `d96df2bd`. Il controllo [stock-off ricostruito](../../smb-server-data/mv643xx-lab-builds.tsv) ha 1.653.264 byte e prefisso `04cb150c`. Confrontare prima il comportamento del controllo con la r4 operativa. Per attribuire un costo a C0 occorrono OFF e base della stessa ricostruzione. Usare lo stesso archivio Linux 6.12.119 verificato, patch di scheda, configurazione LCD Lab, toolchain, identità Kbuild, DTB e RootFS1. Registrare hash completi di sorgenti, patch, opzioni effettive, oggetto, zImage, wrapper e `.notes`. Il solo uname non discrimina le build.

| Gruppo | Differenza da isolare | Condizione per procedere |
| --- | --- | --- |
| r4 OFF | Controllo stock ricostruito, con il [guardiano aggiornato](guard/README.md) | Identità di boot, interfacce e compatibilità della root verificate. Distinguere le 40 statistiche legacy da eventuali estensioni. |
| r4 con C0 base | Costo dei contatori rispetto a OFF | Verificare lo stesso schema C0 su tutte le build strumentate e zero snapshot MMIO. La [serie C0 estesa](c0/README.md) aggiunge 28 nomi per un totale di 68. Il prototipo storico ne aggiungeva 27. |
| C1 con C0 base | Credito TX rispetto a r4 con C0 | Provare tutti i ritorni dal poll, compresi budget zero, credito esaurito e conferma a ring vuoto. |
| C1 e C2 con C0 base | Credito refill rispetto a C1 con C0 | Confermare la topologia RX prima della prova. Limitare la prima qualifica a coda singola e registrare refill finale, successo, OOM e scarti. |
| Candidata selezionata OFF | Effetto netto rispetto a r4 OFF | Ripetere integrità e prestazioni senza il costo C0. |

C3 richiede una decisione separata. Il confronto con le quattro letture MMIO aggiuntive per azione si esegue a parte. [Lavoro per callback e limiti dei modelli](compare-poll-work.md)

## Ricostruzione verificata

Quattro build complete LCD Lab ottenute con `W=1 zImage` dal [preparatore del ramo](../../../../../kernel/scripts/prepare-mv643xx-lab.sh), a parità di archivio, patch di scheda, configurazione, toolchain e identità Kbuild. Per il confronto strumentato, applicare [C0](c0/README.md) al sorgente dello stadio e costruire con `CFLAGS_mv643xx_eth.o=-DCONFIG_MV643XX_ETH_IRQ_DIAG`. Il kernel OFF coincide byte per byte con il controllo ricostruito storico.

| Build | zImage, byte | Wrapper, byte | SHA-256 zImage |
| --- | ---: | ---: | --- |
| r4 OFF | 1.653.264 | 1.665.020 | `58fe7dd5eb837bd23ace00593e7da98313b056f8d6b993fd4469dba8e6d54039` |
| r4 con C0 base | 1.653.584 | 1.665.340 | `895de219240efd194aef1c1b337c2683ca135e7475121a0d4496639b694ff464` |
| C1 con C0 base | 1.654.064 | 1.665.820 | `828761e3bd77124ebf2bea3955eaf5d7d05024d633827500fb05ab7b602c5a72` |
| C1 e C2 con C0 base | 1.653.696 | 1.665.452 | `2df1393de4a8df2577603eecf9d02db97e45f8dbcae77aec8c599623cce6ed9b` |

Tutte le build mantengono configurazione ed export del riferimento. La verifica `depmod` sulla raccolta r4 ha restituito zero errori per tutte e quattro. I wrapper locali riusano il DTB della r4 ripristinata e passano CRC, indirizzi di carico e ingresso, limite di sette blocchi NOR e controllo di decompressione. Le impronte del wrapper e del DTB specifico del dispositivo sono conservate nel manifesto locale del banco. Il runner locale ha superato il dry run per le quattro impronte. L'avvio della sessione fisica richiede l'operatore per le verifiche di avvio e rientro.

## Cosa riusare prima dell'avvio

- [verify-lab.sh](verify-lab.sh) verifica il controllo stock, le configurazioni, gli export e le dipendenze. Il ciclo delle patch e il simbolo di diagnostica sono specifici di ETH-00–04. Per la serie C usare alberi nuovi, con le sole modifiche previste per ciascun gruppo. Verificare le immagini complete con `W=1`, i 6.301 export del riferimento e il confronto di `Module.symvers` su 7.362 righe, quindi le dipendenze e il caricamento effettivo. La copia USB p1 locale coincide con la collezione di 49 moduli e 14 indici. La RootFS1 mantenuta contiene la sequenza verificata dei 12 moduli per l'avvio USB.
- [check-wrappers.py](check-wrappers.py) fornisce i controlli CRC, intervalli RAM e decompressione. Cambiare l'elenco fisso delle varianti e l'attesa di due chiamate all'orologio per la vecchia diagnostica. Per il dispositivo verificare il DTB privato, le due porte e MPP20–23. I wrapper con indirizzi sintetici restano fixture.
- Il runner misto della serie C usa le impronte delle quattro nuove build. Acquisisce `rx_discard`, `rx_overrun` e i contatori C0 agli estremi e salva i delta per finestra. Il [controllo dello schema](c0/endpoint.py) rifiuta serie troncate, duplicati, regressioni dei contatori e snapshot attivi. Il test locale del monitor di soccorso ha verificato la soglia IRQ, l'osservazione della prima variazione di `unhandled` e quella di `last_unhandled` a conteggio invariato. Il percorso di soccorso usa questa guardia anche con i dischi rimossi.

## Sequenza e criteri

1. Confermare operatore, finestra, spegnimento ordinato e disponibilità del recupero indipendente. A macchina spenta rimuovere USB e vassoi prima del recupero vendor. Il Live CD, l'immagine ufficiale da 16 MiB e la copia USB p1 corrispondono alle impronte registrate. Nell'ultima sessione archiviata le due catture QTS concordano e le due riletture finali coincidono con la ricostruzione. La uImage da 1.664.692 byte ha CRC validi, DTB e `.notes` del dispositivo. Nel prefisso da sette blocchi seguono 170.316 byte a zero. Il riempimento `0xff` del preflight generico darebbe un hash differente. Acquisire di nuovo mappa MTD e coppie di letture per ogni sessione. Verificare preservazione delle altre regioni e dell'ultimo blocco del kernel rispetto alla baseline di quella sessione.
2. In soccorso verificare root RAM, identità, temperature, link e porte, poi quiete, TX e RX separati da 4 MiB con SHA-256. Prima del carico con supporti verificare avvio USB, stato p2, MD completo e inattivo, ext4 sano in lettura-scrittura, servizi, listener isolato e assenza di manutenzione. Journal pendente o risincronizzazione sospendono il banco. La pulizia della fixture non attesta lo smontaggio del volume.
3. Ripetere il [riferimento misto](../../smb-server-data/r4-eth05-reference.tsv) con SMB 3.1.1 cifrato, file distinti da 768 MiB e sei finestre da 60 s per gruppo. Le offerte NFS sono 8 MiB/s, libera, libera, 8, 8, libera. Quattro gruppi iniziali danno 24 finestre e 24 minuti di carico nominale. Per bilanciare l'ordine ripetere a gruppi invertiti quando è disponibile un avvio reversibile verificato. Un singolo passaggio sequenziale lascia aperto l'effetto dell'ordine.
4. Tenere fissi carico, cache iniziale, link, code, coalescenza, impostazioni NAPI/GRO, osservatori e telemetria HTTPS. Registrare latenza degli heartbeat, durata dei prelievi e costo a riposo del monitor su OFF. Misurare separatamente il costo marginale del sondaggio dashboard a guardia invariata. Il costo assoluto del guardiano sotto carico resta incluso nelle misure. Non disabilitare le protezioni per stimarlo.
5. Confrontare per offerta le repliche individuali, mediane e dispersione di CPU e softirq in ms/MiB utile verificato, IRQ del vettore/MiB, avanzamento SMB e NFS, primo byte, pausa massima inclusa la coda, timeout, p95 dashboard, errori, settori MD e scarti. Evidenziare le differenze fra estremi del client, del server e delle statistiche Ethernet. Un timeout di protocollo resta un'anomalia anche quando il vecchio riduttore conserva la finestra. Separarlo dall'arresto programmato con prefisso integro. La perdita del monitor, una violazione della guardia o un digest errato interrompono il gruppo.
6. Richiedere un beneficio ripetibile a parità di carico senza compromettere la reattività dei servizi. Fissare prima del confronto le tolleranze usando le repliche OFF aggiornate. Le sei righe storiche non stabiliscono soglie di accettazione. A fine gruppo verificare rimozione della fixture e rientro operativo di kernel, root, storage e servizi.

## Durata del poll

C0 base conta i poll arrivati al punto di registrazione. Un lavoro massimo espresso in descrittori e una riduzione dei poll non misurano il tempo trascorso. Il risultato booleano del completamento e il riarmo effettivo richiedono rilevazioni distinte. Usare il progresso dei client indipendente dal poll come riscontro continuo, anche in caso di callback bloccata.

Dopo il confronto OFF/base, una prova temporizzata separata può usare lo stesso orologio monotono e gli stessi punti di misura su ciascun gruppo. Distinguere il tratto fino alla richiesta di completamento dalla durata dell'intera callback. Per quest'ultima predisporre un punto di misura esterno alla callback con durata degli oggetti verificata. Conservare numero di campioni, distribuzione, massimo per finestra e campioni persi, separando budget zero, ripoll e percorso di completamento. Calibrare il costo delle letture temporali e confrontare ciascuna build temporizzata con la propria base. HZ=100 non definisce da solo la risoluzione di questo orologio. I tracepoint richiesti non sono attivi nel profilo LCD. [Audit del completamento](irq-lifecycle/napi-audit.md)
