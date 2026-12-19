# Limite di velocità della verifica RAID1

La prova confronta cinque massimi di velocità del check sul TS-419P+, con Revival OS 1.91-rc1 r3. Il limite è impostato sul solo array di prova con `sync_speed_max`. Durante il check, Linux MD può già dare spazio agli altri accessi al disco. Il massimo impostato agisce sulla velocità media di MD e ammette variazioni sulle finestre brevi. Il parametro vale per l’intero array e può persistere dopo l’operazione, perciò il banco ripristina il valore e la sua provenienza prima di fermare il proprio check. [ABI Linux 6.12](https://docs.kernel.org/6.12/admin-guide/md.html) · [Regolazione Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L9230-L9382)

| Livello | Massimo in KiB/s | Origine durante la prova |
| --- | ---: | --- |
| A | 200.000 | Ereditato dal sistema |
| B | 32.768 | Per array |
| C | 24.576 | Per array |
| D | 16.384 | Per array |
| E | 8.192 | Per array |

Il minimo resta 1.000 KiB/s ereditato. Il banco esclude i casi in cui un minimo più alto confonderebbe il confronto con un massimo richiesto più basso. Nessuna modifica alle impostazioni globali, alla pianificazione SMART o RAID e al layout dello storage.

## Prova funzionale ARM926

Su Linux 6.12.119 con due dischi virtuali sono stati effettuati 15 check completi e cinque annullamenti. Tutti i check completi sono terminati nel kernel con zero discrepanze. L'osservatore ha attribuito 13 esiti positivi e ne ha lasciati due da verificare. Il minimo e i valori globali sono rimasti intatti. Il banco ha ripristinato il massimo per array, compresa la distinzione tra valore locale ed ereditato, in tutti e venti i casi. In una prova separata, un minimo locale di 32.768 KiB/s ha impedito di ottenere il rallentamento previsto anche se il valore richiesto di 8.192 KiB/s era visibile nell’attributo del massimo. Questi risultati qualificano il controllo Linux e il ripristino in emulazione.

## Metodo fisico

Il protocollo prevede due finestre per limite, da 65 secondi ciascuna dopo 40 secondi di assestamento. Le finestre usano un unico check sperimentale, con sequenza A–B–D–C–E–D–C–B–E–A per distribuire il riferimento nativo ai due estremi. La zona letta dal check e il lavoro di fondo del NAS cambiano nel tempo. Due repliche costituiscono un confronto esplorativo.

In ciascuna finestra il client legge lo stesso video DLNA da 65 secondi e confronta il digest dopo la decodifica, apre una directory SMB sintetica da 100 voci, scarica un file via SMB cifrato e ne legge un altro via NFS con I/O diretto. Verifica le copie SMB complete o parziali con SHA-256 e confronta ogni blocco NFS con il contenuto noto. Nella serie finale NFS offre fino a 8 MiB/s dal client e il client SMB imposta `iosize 65536`. La latenza di apertura della directory include la creazione della sessione SMB. La telemetria HTTPS include TLS e risposta autenticata, con un tentativo ogni tre secondi. Il p99 con questo numero di richieste è descrittivo e coincide spesso con il massimo osservato.

Il campionamento di quindici secondi legge CPU, IRQ, softirq, progresso MD, contatori dei membri e temperature già disponibili nella cache di salute. L’avanzamento usa i KiB riportati da `/proc/mdstat`. `sync_completed` rimane un checkpoint a granularità più grossa. Le stime di durata a velocità costante descrivono il carico della finestra e possono differire dal tempo di un turno completo.

## Prova preliminare con NFS senza limite lato client

Con i client concorrenti, A e B hanno raggiunto rispettivamente 8,87 e 8,75 MiB/s di avanzamento MD. NFS ha raggiunto 21,98 e 21,00 MiB/s. La CPU attiva era al 98,6% e 99,6%. La telemetria autenticata ha servito 22 richieste per finestra e lo streaming ha completato la riproduzione con digest corrispondente. Le aperture delle directory SMB sono riuscite mentre il download SMB ha avuto timeout. Il limite B di 32 MiB/s era ben sopra la velocità effettiva del check e il confronto A–B su questo carico non distingue l'effetto del limite.

All'uscita dalla prova il massimo nativo era di nuovo `200000 (system)`. Il banco ha rilevato che il superblock sysfs era rimasto scrivibile. La chiusura è stata ripresa con gli stessi lock, l’identità dell’array e l’osservatore del check ancora attivo. Sono stati confermati opzioni sysfs originali, check fermo, checkpoint zero, array sano e zero errori ext4. La successiva prova usa lo stesso insieme di dati, una dimensione di I/O SMB esplicita e una domanda NFS controllata per misurare anche SMB durante la concorrenza.

## Risultati fisici con domanda NFS controllata

Dieci finestre valide, con 220 risposte HTTPS autenticate, 80 aperture SMB, 776 MiB trasferiti via SMB, 5.186 MiB letti via NFS e dieci clip DLNA decodificate e verificate. Nessun errore di servizio nelle finestre utilizzate. La tabella riporta la mediana delle due osservazioni per livello. Le colonne delle latenze usano i percentili calcolati separatamente in ogni finestra.

| Limite | Check MiB/s | HTTPS p95 / p99 ms | Directory SMB p95 ms | SMB MiB/s | NFS MiB/s | Ore residue a ritmo costante |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A · nativo | 10,44 | 2.676 / 3.328 | 1.786 | 1,17 | 7,96 | 50,5 |
| B · 32 MiB/s | 9,80 | 2.637 / 2.750 | 1.167 | 1,05 | 7,98 | 53,9 |
| C · 24 MiB/s | 10,73 | 2.561 / 2.750 | 1.150 | 1,11 | 8,00 | 49,1 |
| D · 16 MiB/s | 10,25 | 3.052 / 3.291 | 1.222 | 1,11 | 8,00 | 51,5 |
| E · 8 MiB/s | 8,09 | 2.506 / 2.798 | 1.015 | 1,54 | 7,95 | 65,0 |

La CPU attiva è rimasta fra 99,8% e 100%. I campioni hanno registrato 901–1.055 IRQ/s e 1.218–1.511 softirq/s totali. Le quote CPU del softirq erano 5,3–7,6%. Il contatore del tempo IRQ è risultato zero, coerente con l’assenza di contabilizzazione dedicata nel kernel del banco. I due dischi hanno raggiunto al massimo 27 e 26 °C nelle misure fresche. Il SoC ha raggiunto 38,2 °C. Nessun ritardo DLNA superiore a un secondo rispetto al ritmo offerto dal client.

In entrambe le finestre a 8 MiB/s SMB ha trasferito più dati rispetto a ciascuna delle due finestre native, da 72–80 a 96–104 MiB in 65 secondi. Il guadagno sulle mediane è del 32%. L'effettivo avanzamento MD è sceso del 22%, proiettando circa 14,5 ore residue in più se lo stesso carico fosse mantenuto. Un precedente turno reale, con carico variabile, ha impiegato circa 13 h 50. Gli intervalli del p95 HTTPS delle due repliche si sovrappongono. La serie riguarda soltanto la parte iniziale del check e il throughput NFS riflette la domanda impostata sul client.

Il limite da 8 MiB/s è il solo che ha chiaramente vincolato il check nelle finestre con tutti i servizi attivi. È il candidato per un esperimento selettivo su trasferimenti SMB concorrenti, con una durata limitata e una verifica del recupero del progresso. I risultati lasciano il limite nativo come default e non qualificano tre profili operativi. Al termine sono stati confermati `200000 (system)`, le opzioni sysfs originali, l’array inattivo con checkpoint zero, RAID1 `[UU]` e zero errori ext4. Sono stati rimossi i dati, la condivisione e l’accesso temporanei.

Il seguito ha confrontato la domanda NFS, il massimo MD e il comportamento del client SMB durante i timeout. [Convivenza di SMB, NFS e verifica RAID1](service-fairness.md)
