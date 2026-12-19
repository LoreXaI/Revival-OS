# Convivenza di SMB, NFS e verifica RAID1

Il [confronto dei limiti MD](md-check-limits.md) aveva rilevato timeout SMB in una prova preliminare con NFS senza limite. La serie successiva aveva modificato sia la domanda NFS sia la finestra di richieste del client SMB. Per distinguere l’effetto della domanda NFS sono state introdotte condizioni con check inattivo, check nativo e check limitato, mantenendo la stessa configurazione del client SMB.

## Metodologia

| Condizione | Domanda NFS | Check RAID |
| --- | --- | --- |
| A | Libera | Inattivo |
| B | Libera | Limite nativo |
| C | Libera | Massimo di 8 MiB/s |
| D | 8 MiB/s | Limite nativo |
| E | 8 MiB/s | Massimo di 8 MiB/s |
| F | 4 MiB/s | Limite nativo |

Il TS-419P+ esegue il firmware 1.91-rc1 r3. Le finestre durano 65 secondi dopo 40 secondi di assestamento. Le condizioni A si eseguono prima e dopo il check. Le altre operano su un solo check sperimentale, con variazioni del solo massimo per array. SMB, NFS, DLNA e telemetria condividono la finestra. Il client SMB mantiene `iosize 65536`, timeout di richiesta di 25 secondi e cifratura attiva. Samba usa `iosize` per la finestra di richieste concorrenti. La dimensione effettiva dei singoli messaggi dipende anche dalla negoziazione. [Client Samba 4.23.6](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L367-L389) · [Manuale smbclient](https://www.samba.org/samba/docs/4.23/man-html/smbclient.1.html)

Per SMB si registra la crescita del file ricevuto, campionato ogni 100 ms. Per NFS si registrano i blocchi da 1 MiB completati con I/O diretto. La pausa massima comprende l’avvio e l’intervallo dall’ultimo avanzamento alla fine della finestra. Un timeout del client è distinto dalla chiusura volontaria a fine finestra. I byte SMB ricevuti sono verificati con un digest dopo la finestra. NFS confronta il digest di ogni blocco con quello della fixture. La prova misura trasferimenti in lettura avviati da un client LAN.

Il campionamento include CPU complessiva, CPU dei processi identificati agli estremi della finestra, IRQ, softirq, contatori a blocchi e avanzamento MD. Le quote per processo escludono le sessioni che iniziano e finiscono fra due campioni. In Linux 6.12.119 il contatore `sockets-enqueued` cresce prima del tentativo di risveglio del worker. Si usa come contatore di attività e non come prova di saturazione dei worker. [Linux SunRPC 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svc_xprt.c#L473-L495)

## Risultati A–F

Dodici finestre valide, due per condizione, nell’ordine A–B–E–C–F–D–F–D–C–E–B–A. Il banco ha registrato 264 risposte HTTPS, 96 aperture SMB, 944 MiB ricevuti via SMB, 10.832 MiB letti via NFS e 12 riproduzioni DLNA verificate. Tutte le copie osservate hanno progredito e superato i controlli d’integrità. I ritmi sono le mediane delle due prove. Le pause sono i massimi osservati per condizione.

| Condizione | SMB MiB/s | Pausa SMB s | NFS MiB/s | Pausa NFS s | Check MiB/s | HTTPS p95 / p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1,35 | 7,31 | 27,72 | 0,68 | — | 2.378 / 2.433 |
| B | 0,86 | 10,31 | 17,84 | 0,36 | 7,22 | 2.984 / 3.621 |
| C | 0,86 | 11,51 | 17,84 | 0,30 | 6,61 | 3.286 / 3.381 |
| D | 1,23 | 9,11 | 7,97 | 0,37 | 10,75 | 2.501 / 2.895 |
| E | 1,60 | 7,51 | 7,95 | 0,66 | 7,66 | 2.284 / 2.576 |
| F | 1,35 | 7,61 | 4,00 | 0,46 | 12,29 | 2.439 / 2.573 |

Con NFS libero, la copia SMB è rallentata del 36% durante il check nativo. Il massimo di 8 MiB/s non ha migliorato SMB in queste finestre, dove il check nativo avanzava già sotto 8 MiB/s. Limitare la domanda NFS lato client a 4 MiB/s ha recuperato il throughput SMB del riferimento e il check ha raggiunto 12,29 MiB/s. A domanda NFS di 8 MiB/s, il limite MD ha aumentato il throughput SMB di circa il 30% e ridotto l’avanzamento MD di circa il 29%.

Con il client di questa matrice i timeout SMB non si sono ripetuti. Le pause SMB sono durate fino a 11,51 secondi. La CPU attiva è rimasta fra 99,87% e 100%. I thread `nfsd` osservati occupavano circa il 19–20% del core con check e NFS libero, contro circa il 5% quando il client offriva 4 MiB/s. Il tempo dei worker Samba effimeri non è coperto da tutti i campioni. Questi risultati misurano la sensibilità al carico e non attribuiscono da soli il timeout originario a un singolo componente.

## Riproduzione mirata del timeout SMB

Quattro finestre da 45 secondi con check MD nativo, due offerte NFS e due impostazioni di `iosize`. Il timeout del client SMB è rimasto a 12 secondi, come nel banco preliminare. Una sola finestra per combinazione. Tutti i flussi DLNA sono stati verificati.

| Domanda NFS | `iosize` SMB | SMB MiB/s | Pausa SMB massima | Esito SMB |
| --- | ---: | ---: | ---: | --- |
| Libera | 0, predefinito Samba | 0,00 | 45,00 s | Timeout |
| Libera | 65.536 | 0,89 | 10,11 s | Progresso fino alla fine della finestra |
| 8 MiB/s | 0, predefinito Samba | 0,36 | 33,29 s | Timeout dopo avanzamento parziale |
| 8 MiB/s | 65.536 | 1,07 | 8,81 s | Progresso fino alla fine della finestra |

La pausa include il tratto senza progresso dopo l’uscita del client. Con lo stesso timeout, il problema si è riprodotto nelle due combinazioni con finestra di richieste predefinita. Con `iosize 65536` SMB ha avanzato anche con NFS libero. Nel client esaminato la finestra predefinita è di 16 MiB. Il codice consegna i dati al file locale in ordine, quindi la misura descrive i byte consegnati dal client. Le prove non misurano il punto preciso di attesa dentro Samba, TCP o storage. Prima di introdurre un controllo generale delle risorse è preferibile verificare il caso su altri client e con misure delle richieste negoziate. [Percorso delle letture parallele](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L323-L389)

## Costo di una limitazione temporanea

Nel banco precedente l’avanzamento è passato da 10,44 a 8,09 MiB/s. Una limitazione di mezz’ora a quel ritmo rinvia circa 4,13 GiB di lavoro. Se il check dopo la copia torna a circa 38 MiB/s, il recupero del progresso richiede circa 1 minuto e 51 secondi. Il valore di 38 MiB/s è una stima dall’ordine di grandezza di un turno fisico precedente. Il costo riguarda un’ipotesi a due fasi e dipende dal recupero effettivo della velocità. [Misure di avanzamento](md-check-limits.md#risultati-fisici-con-domanda-nfs-controllata)

## Prototipo temporaneo

Il prototipo di banco può applicare 8 MiB/s mentre avanzano sia la copia SMB sia il check, con CPU occupata almeno al 90% e due intervalli consecutivi di consegna SMB sotto l’80% del riferimento a check inattivo. Prima di applicare il limite verifica che il ritmo nativo superi 8 MiB/s. Confronta la generazione dell’array e dei due membri, verifica l’azione `check` già attribuita e conserva il minimo ereditato. Un campione ambiguo o la fine della pressione revocano la richiesta. Le soglie servono a provare la transizione e devono essere qualificate prima di un uso operativo.

Il supervisore temporaneo del banco impone un tetto di 30 secondi senza rinnovo, anche se il client smette di inviare comandi. Il ripristino verifica il valore originario e la sua provenienza, l’identità dell’array e i flag di sysfs. Un ritardo del lock o del rimontaggio può ritardare la conferma. La scadenza chiude il check di prova soltanto se l’osservatore ne conserva la titolarità. Il firmware conserva il limite nativo. [ABI del massimo per array](https://docs.kernel.org/6.12/admin-guide/md.html#md-devices-in-sysfs)

La prova sul TS-419P+ ha usato NFS offerto a 8 MiB/s e un riferimento SMB di 2,89 MiB/s a check inattivo. Con check attivo il controllore ha rilevato SMB a 1,68 MiB/s, CPU al 100% e check a circa 10,63 MiB/s. Ha applicato 8 MiB/s una volta e ha confermato il ripristino del valore ereditato al termine della propria finestra. I dati della copia SMB, delle letture NFS e della riproduzione DLNA sono stati verificati. La prova qualifica le transizioni di controllo e non stima il beneficio di un uso continuativo del prototipo.

La prova separata ha verificato sia il rilascio anticipato sia la scadenza senza altri comandi dal client. Il massimo ereditato era confermato tre secondi dopo la scadenza di 30 secondi. Il check di prova è tornato inattivo con checkpoint zero e flag di sysfs originali. Nel primo intervallo breve sotto limite il contatore MD è rimasto fermo. Dopo il rilascio è avanzato di 201.664 KiB in 7,16 secondi, circa 27,5 MiB/s. È una misura puntuale del recupero, quindi la proiezione a 38 MiB/s resta condizionata al carico reale.

## Prova di elaborazione remota

Con RAID inattivo, sei prove nella sequenza ABCCBA hanno lavorato sullo stesso file sintetico da 384 MiB. Il client è un Ryzen 7 5800X3D x86-64 usato come proxy. La sola lettura NFS separa il costo del trasferimento dal calcolo del digest sul client. I contatori MD hanno osservato 384 MiB letti in ciascuna prova. Le mediane del tempo CPU comprendono il lavoro complessivo del NAS nella finestra.

| Caso | Durata | Tempo CPU del NAS |
| --- | ---: | ---: |
| A · SHA-256 eseguito sul NAS | 31,67 s | 31,33 s |
| B · Sola lettura NFS dal client | 7,22 s | 6,98 s |
| C · Lettura NFS con SHA-256 sul client | 6,57 s | 6,17 s |

I digest coincidono in A e C. In B il client ha verificato il contenuto noto durante la lettura. Il calcolo sul client ha ridotto di circa l’80% il tempo CPU del NAS per questo lavoro. I valori di B e C si sovrappongono fra le repliche. Il banco qualifica il costo di un singolo job in lettura tramite i servizi già disponibili. Le prestazioni su i3 e l’offload di SMB, P2P, indicizzazione o sessioni applicative richiedono prove separate sui relativi contratti e carichi.

## Decisione per la candidata

La 1.91 conserva il limite MD nativo. Il primo approfondimento riguarda la riproducibilità dei timeout con altri client SMB. La limitazione MD resta una candidata per finestre brevi quando il check è attribuito, progredisce sopra il limite proposto e la copia mostra contesa. Il banco ha ripristinato il massimo `200000 (system)`, il minimo `1000 (system)` e le opzioni originarie di sysfs. RAID1 `[UU]`, check inattivo, checkpoint zero, zero discrepanze e zero errori ext4 verificati al termine. Dati di prova e accessi temporanei sono stati rimossi.
