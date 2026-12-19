# Qualifica SMB lato server per Revival OS 1.91

| TS-419P+, lettura SMB cifrata | r3, READ 8 MiB | Variante, READ 256 KiB | Esito |
| --- | --- | --- | --- |
| `smbclient`, B con NFS libero e check | 0 timeout su 2, mediana pause 18,25 s, 0,74 MiB/s, HTTPS p95 3.193 ms, check 6,94 MiB/s | 2 timeout su 2, di cui 1 su 1 con DLNA attivo. Nella replica valida 29,5 MiB integri, 0,45 MiB/s, p95 3.002 ms e check 7,63 MiB/s | Limite escluso |
| `smbclient`, D con NFS offerto a 8 MiB/s e check | 0 timeout su 2, mediana pause 14,10 s, 1,11 MiB/s | 0 timeout su 2, mediana pause 0,75 s, 1,21 MiB/s | Beneficio limitato alla condizione provata |
| `smbclient`, I 768 MiB | 1 copia integra, 4,42 MiB/s | 1 copia integra, 4,22 MiB/s | Costo lettura del 4,4% nella coppia |
| `smbclient`, scrittura isolata 768 MiB | 1 copia integra, 4,31 MiB/s | Differita dopo il rifiuto del limite | Scrittura r3 verificata |
| Linux CIFS, I e A/B/D | 1 copia integra, 3 prefissi integri, 0 errori di copia osservati su 4 | Differito dopo il rifiuto del limite | Compatibilità r3 osservata |

Decisione SMB **mantenere la r3**. Con il limite si sono osservate pause inferiori in D e due timeout in B. I riferimenti r3 sono stati misurati prima dei blocchi sperimentali. La ripetizione del timeout con DLNA attivo rende il limite inadatto all’adozione. La sequenza e il numero di repliche lasciano aperta l’attribuzione causale. Linux MD conserva i limiti nativi. La qualifica del firmware resta quella della 1.91-rc1 r3, con limiti dichiarati per carico misto prolungato e client Windows nativo.

## Decisioni e criteri fissati prima delle misure

Il riferimento è `candidate/1.91` a `99b4aa2`, con la root r3 già installata sul TS-419P+. I confronti mantengono SMB 3.1.1, le regole di firma e cifratura delle share, i permessi e il comportamento nativo di Linux MD. Il confronto storico con timeout di 12 secondi resta separato da quello con client a impostazioni ordinarie. [Equità fra servizi sulla r3](service-fairness.md)

| Vincolo | Criterio di adozione |
| --- | --- |
| Sicurezza e integrità | Nessuna perdita di dati, errore ext4, revoca inefficace, regressione delle protezioni o esito di manutenzione attribuito erroneamente |
| Continuità | Nessun timeout o interruzione imputabile al NAS nelle prove ordinarie e prolungate. Le copie parziali pianificate sono distinte dalle copie complete e dai timeout |
| Beneficio | Eliminazione di un guasto riproducibile con client ordinari oppure riduzione di almeno il 20% della mediana delle pause massime. Per l’adozione servono almeno quattro repliche per condizione critica e client, con risultato coerente |
| Costo ordinario | Perdita obiettivo entro il 5% sul throughput SMB isolato, in lettura e in scrittura, misurate separatamente |
| Equità | Analizzare separatamente peggioramenti superiori al 10% per NFS, p95 della telemetria o avanzamento MD |
| Disponibilità a riposo | Nessun processo, timer o accesso periodico aggiuntivo. Verificare anche la quiete del NAS |

Il limite alla dimensione di un READ e il budget di crediti sono variabili diverse. Lo screening inizia dal solo `smb2 max read` a 1 MiB, 256 KiB e 64 KiB, se inferiori al riferimento, mantenendo scrittura, transazioni e crediti. Una prova con client o workload mancante non qualifica quel percorso. I risultati numerici delle finestre brevi sono esplorativi. [Manuale Samba 4.22](https://www.samba.org/samba/docs/4.22/man-html/smb.conf.5.html)

## Identificazione del banco

| Dato | Valore |
| --- | --- |
| Revisione del repository all’inizio delle misure | `99b4aa205787e1f21feee88a052f3276838c0548` |
| Sorgente usata per l’immagine r3 | `a0293d6` |
| Root r3 installata | SHA-256 `413d575b91b29f64b27ed91e7b89fe8dea033c3cdaa856d5dc831cda0cc590e6` |
| Kernel fisico | Linux 6.12.119, profilo LCD |
| Samba r3 | 4.22.11, configurazione runtime selezionata dal wrapper, modalità lettura/scrittura |
| Backend fisico | GnuTLS isolato, CESA disponibile per le forme supportate |
| Impostazioni SMB | SMB 3.1.1, firma obbligatoria, CCM primo fra i cifrari configurati |
| Impostazioni di negoziazione | Lettura, scrittura e transazione a 8 MiB, 8.192 crediti configurati |
| RAID1 | ext4, due membri con `mq-deadline`, minimo 1.000 e massimo 200.000 KiB/s ereditati |
| Piattaforma fisica | TS-419P+, link 1 Gbit/s in full duplex, RAM totale 514.616 KiB, 426.264 KiB disponibili prima del banco |
| Client Samba fisico | `smbclient` 4.23.6 su Linux x86-64, un client sullo stesso collegamento LAN |

Il wrapper prepara la configurazione runtime a partire dal template, applica le preferenze persistenti se presenti e chiede a `revival-access` di generare account e share. In lettura/scrittura verifica il mount e il proprietario del RAID. Durante un check sano le connessioni restano utilizzabili e le modifiche che richiedono un riavvio vengono rifiutate dalla pre-verifica. Il profilo di testo del firmware richiede la cifratura di `data`. Su questo NAS la policy primaria persistente la rende facoltativa. Il banco ha preservato tale scelta e ha usato una share sintetica separata con cifratura richiesta. [Template](../../../buildroot/full-system/smb-read-only.conf) · [Wrapper](../../../buildroot/full-system/revival-smb-read-only) · [Policy di accesso](../../../buildroot/full-system/access/revival-access.c)

## Interpretazione del percorso SMB

Samba 4.22.11 pubblica i massimi di lettura, scrittura e transazione in risposta a NEGOTIATE. La dimensione effettiva di ogni READ dipende anche dal client. Il server addebita crediti in unità da 64 KiB e un READ grande può usare più crediti. Ridurre il massimo di lettura può cambiare numero e dimensione delle richieste senza ridurre il totale di dati pendenti. Nel codice di `smbclient` 4.23.6 la consegna al file locale segue l’ordine delle letture. Una pausa della copia può includere l’attesa di una risposta precedente. [Sorgente server 4.22.11](https://github.com/samba-team/samba/tree/samba-4.22.11/source3/smbd) · [Letture parallele del client 4.23.6](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L323-L389)

Il backend CCM ha una soglia di **128 KiB sul messaggio passato al transform**, comprese le intestazioni SMB. Per esempio, un READ singolo di 64 KiB produce 65.616 byte di messaggio prima del transform. Un READ singolo di 128 KiB supera già la soglia per via delle intestazioni. Il limite di lettura incide sulla possibilità di rientrare nella soglia, mentre la selezione effettiva del backend dipende anche dal cifrario e dalla forma del messaggio. [Qualifica fisica del backend CCM](../protocol-efficiency/samba.md)

## Screening ARM926

Lo screening parte da una copia della root r3. Usa il wrapper e i binari di quella root. Sono passati **40 casi** fra configurazioni senza personalizzazioni, con impostazioni persistenti, con share generate e con entrambi i meccanismi, in modalità sola lettura e lettura/scrittura. Ogni variante è stata verificata con `testparm` e una nuova connessione di negoziazione. Il protocollo è rimasto SMB 3.1.1 con la firma obbligatoria. Il ramo con share generate ha verificato 10 download e cinque upload cifrati della fixture da 1.048.591 byte, con SHA-256 corrispondente e sessioni AES-128-CCM e AES-128-CMAC. La scrittura è ammessa solo nella modalità autorizzata.

| Sequenza, una copia per configurazione | READ negoziato | WRITE / TRANS | Primo avanzamento locale | Pausa fra incrementi | Download |
| --- | ---: | ---: | ---: | ---: | ---: |
| r3 | 8 MiB | 8 MiB / 8 MiB | 1,602 s | 1,301 s | 11,217 MiB/s |
| R1 | 1 MiB | 8 MiB / 8 MiB | 0,301 s | 0,500 s | 11,626 MiB/s |
| R2 | 256 KiB | 8 MiB / 8 MiB | 0,200 s | 0,200 s | 13,462 MiB/s |
| R3 | 64 KiB | 8 MiB / 8 MiB | 0,201 s | 0,701 s | 10,150 MiB/s |
| r3 ripristinata | 8 MiB | 8 MiB / 8 MiB | 1,402 s | 1,301 s | 11,625 MiB/s |

File sintetico da 128 MiB, copia completa in ogni prova e zero timeout su cinque. Il client è `smbclient` 4.23.6 con cifratura SMB attiva, I/O e timeout predefiniti. Il server emulato usa il backend software, la cache è calda e MD è inattivo. L’host eseguiva anche altri banchi. Lo screening conferma la negoziazione, la compatibilità e il ripristino. Le velocità ARM926 servono a scegliere l’ordine delle prove fisiche.

Per riprodurre le tre configurazioni di sola lettura massima, generare copie del template in una directory temporanea e usare il launcher o il banco Samba isolato. Ogni copia contiene una sola aggiunta nella sezione globale.

```sh
test_dir=$(mktemp -d)
for bytes in 1048576 262144 65536; do
    sed '/^\[global\]$/a\    smb2 max read = '"$bytes" \
        buildroot/full-system/smb-read-only.conf > "$test_dir/$bytes.conf"
done
```

Il parser della build accetta 1 o 8.192 crediti e ripristina il default di 8.192 per valori non positivi. In cinque copie ARM926 separate da 8 MiB, con il solo log temporaneo dei crediti e SHA-256 corretto, si osservano cariche compatibili con 1 × 128, 8 × 16, 32 × 4 e 128 × 1 crediti per la sequenza di richieste dati, in ordine da 8 MiB a 64 KiB. La somma resta uguale. Il rapporto associa la sequenza ai READ in base alla dimensione nota del file. Il log non misura il picco di byte realmente pendenti sul NAS.

Il sorgente di `smbclient` mostra perché `iosize 65536` nell’esperimento storico ha un effetto diverso. Con letture massime da 8 MiB riduce il client a una lettura potenziale per volta. Con la finestra ordinaria da 16 MiB, i limiti da 8 MiB, 1 MiB, 256 KiB e 64 KiB consentono rispettivamente fino a 2, 16, 64 e 256 letture della dimensione massima. Crediti, tempi di risposta e ordine di consegna determinano quante ne rimangono pendenti. Le copie fisiche restano cifrate. I contatori TCP sono stati raccolti sul riferimento `smbclient` e osservano il trasporto. Nei confronti fisici mancano conteggi di richieste e crediti simultanei e manca una traccia TCP per la variante. [Letture parallele](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L323-L545)

In ARM926 anche la ricarica mirata al PID del server ha aggiornato i massimi sulle nuove connessioni e ripristinato 8 MiB. I PID del server e del worker della sessione già aperta sono rimasti gli stessi. Cinque copie cifrate sulla connessione esistente e cinque su connessioni nuove sono state verificate. Il controllo svolto in ARM926 usa una fixture per la disponibilità termica. [Risultati ARM926](smb-server-data/arm-screen.json) · [Avanzamento delle copie](smb-server-data/arm-progress.json)

## Condizioni delle prove fisiche

| Finestra | RAID1 | NFS | Altri carichi |
| --- | --- | --- | --- |
| I | Inattivo | Assente | Una copia SMB intera |
| A | Inattivo | Domanda libera | Lettura SMB, elenco directory, DLNA e telemetria autenticata |
| B | Check, limiti nativi | Domanda libera | Come A |
| D | Check, limiti nativi | Domanda di 8 MiB/s offerta dal client di banco | Come A |

Per A–B–D si usano 40 s di assestamento e 65 s di misura. Il banco usa due file sintetici separati da 768 MiB su RAID1. Il video di prova è decodificato sul client e verificato tramite digest. Prima dei trasferimenti si richiede il rilascio delle pagine dei soli file di prova e si leggono i contatori del dispositivo. Per NFS si usa I/O diretto sul file di prova. Per SMB si osserva la crescita del file sul client con orologio monotono a 100 ms. L’integrità dei prefissi vale per i byte effettivamente ricevuti. Il tempo al primo avanzamento di `smbclient` include connessione, autenticazione e consegna locale. `bench_cutoff` distingue la scadenza pianificata della finestra dal timeout del protocollo. Le aperture directory hanno connessioni separate. [Procedura e strumento di replica](tools/README.md)

La CPU complessiva viene ricavata dagli incrementi dei contatori del kernel. CPU per MiB usa il traffico SMB e NFS osservato nell’intervallo coperto dai campioni. Include il lavoro concorrente del NAS in quell’intervallo. I campioni per processo possono perdere worker brevi. Il p95 riguarda le richieste HTTPS autenticate alla telemetria e gli elenchi SMB, con i rispettivi conteggi. L’avanzamento MD riguarda il tratto coperto dai campioni coerenti ed è distinto dai byte letti dai singoli dischi. La prova R storica con 12 secondi di timeout resta nella [riproduzione originale](service-fairness.md#riproduzione-mirata-del-timeout-smb).

### smbclient ordinario sulla r3

Ordine A–B–D–D–B–A. Con `smbclient` 4.23.6 le sei copie hanno progredito fino alla fine delle finestre, verificate su 400 MiB di dati ricevuti. Zero timeout su sei e sei riproduzioni DLNA verificate. Gli elenchi SMB e la telemetria hanno risposto senza errori. `smbstatus` ha confermato AES-128-CCM e AES-128-CMAC sulla share di prova. Il check sperimentale è stato fermato alla fine del proprio blocco.

| Finestra | SMB MiB/s | Primo avanzamento mediano | Pausa fra incrementi, mediana / massimo | Tratto finale mediano | NFS MiB/s | Check MiB/s | HTTPS / elenco SMB p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1,23 | 9,65 s | 12,80 / 13,90 s | 9,50 s | 27,15 | — | 2.543 / 1.214 ms |
| B | 0,74 | 14,85 s | 18,25 / 19,40 s | 14,15 s | 17,26 | 6,94 | 3.193 / 1.364 ms |
| D | 1,11 | 14,30 s | 14,10 / 14,50 s | 6,85 s | 7,98 | 10,63 | 2.735 / 1.315 ms |

Due finestre per riga. I throughput sono mediane, il p95 aggrega 44 risposte HTTPS e 16 elenchi per riga. Le pause fra incrementi oltre dieci secondi sono state sei in A, quattro in B e sette in D. La CPU è risultata occupata al 100% negli intervalli campionati. La memoria minima disponibile è rimasta sopra 366 MiB. Le letture SMART in cache hanno riportato 25–26 °C per i membri. L’osservazione fisica riguarda l’inizio dell’array.

In B, la finestra più sfavorevole ha mostrato una pausa locale di 19,40 s e un massimo di circa 10,35 s fra incrementi del contatore TCP della connessione di copia, campionato ogni secondo. Il contatore TCP include intestazioni e risposte. La misura colloca parte dell’attesa fra arrivo dei byte e consegna al file locale. Le finestre non mostrano un timeout con il client ordinario e il ritmo MD di B è già sotto 8 MiB/s. [Dati fisici r3](smb-server-data/physical-smbclient-r3.json)

In I, una lettura isolata da 768 MiB è terminata a **4,42 MiB/s** in 173,80 s, con SHA-256 integrale corretto. Il primo avanzamento è arrivato a 3,10 s e la pausa massima fra incrementi è stata di 6,30 s. La copia completa ha zero timeout su un tentativo.

La scrittura isolata a configurazione r3 ha concluso **768 MiB a 4,31 MiB/s** in 178,02 s. Il digest indipendente del file completo è stato calcolato sul NAS dopo l’intervallo misurato e ha confermato il contenuto. Solo la share effimera ha avuto permesso di scrittura per questa prova. [Copia e verifica finale](smb-server-data/physical-smbclient-r3.json)

### Linux CIFS con lo stesso server fisico

Client CIFS del kernel Linux 7.0.0-48-generic, `mount.cifs` 7.4, guest x86-64 KVM con SLIRP. Il mount usa SMB 3.1.1, cifratura e sola lettura della condivisione sintetica. Il copy loop usa le impostazioni del kernel. La rete del guest aggiunge un passaggio rispetto a `smbclient` sull’host, quindi i confronti fra implementazioni sono indicativi. La copia isolata da 768 MiB ha impiegato 171,60 s, **4,48 MiB/s**, montaggio in 89 ms, primo avanzamento della copia in 0,50 s e pausa massima di 4,20 s. Digest, chiusura del mount e controllo dello stato RAID sono passati.

| Finestra | SMB MiB/s nella finestra comune | Primo incremento da avvio copia | Pausa fra incrementi | NFS MiB/s | Check MiB/s | HTTPS / elenco SMB p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1,29 | 0,30 s | 11,40 s | 27,26 | — | 2.425 / 1.064 ms |
| B | 0,80 | 0,40 s | 13,80 s | 17,86 | 7,29 | 3.099 / 1.414 ms |
| D | 1,17 | 0,40 s | 10,20 s | 7,94 | 10,71 | 2.859 / 1.314 ms |

Una finestra per scenario, tutti i prefissi verificati, zero errori di copia osservati su tre e 24 elenchi SMB riusciti usando `smbclient` per il carico di metadati. Il banco CIFS osserva uscita e avanzamento di `cp`. Eventuali retry o timeout interni del protocollo CIFS non sono acquisiti. I tempi della copia CIFS iniziano dopo il mount, quindi la misura di primo avanzamento esclude boot e connessione. In B il primo incremento dalla partenza del guest è arrivato in 1,71 s. Tutte le riproduzioni DLNA sono risultate integre.

L’orchestratore ha inizialmente interrotto la prova prima di avviare il client perché la validazione X.509 predefinita in Python 3.14 ha segnalato l’assenza di Authority Key Identifier. Il banco ha ripetuto l’accesso HTTPS con l’ambiente Python 3.12 già utilizzato per la r3, mantenendo la verifica con il certificato della stessa autorità locale. La prima interruzione è separata dai tentativi SMB. [Dati CIFS](smb-server-data/physical-cifs-r3.json)

### Screening fisico del limite READ a 256 KiB

Lo screening conserva la root r3. A volume inattivo l’orchestratore verifica ownership del mount, salute, assenza di sessioni SMB preesistenti e valori effettivi. Sostituisce temporaneamente la configurazione runtime e invia la ricarica al solo processo gestito. Il confronto di `testparm` consente la sola differenza del massimo READ. Una nuova negoziazione verifica 256 KiB in lettura e 8 MiB per WRITE e TRANS. Il rollback ripristina la configurazione originale con una nuova negoziazione a 8 MiB. Il template rimane quello della r3.

La prima finestra B aveva una fixture DLNA locale mancante ed è esclusa dal confronto a parità di carico. L’uscita di `smbclient` resta nel registro. Ha consegnato 26 MiB verificati, con primo avanzamento a 1,20 s, pause fra incrementi fino a 0,80 s e timeout a 29,90 s. L’intervallo successivo all’uscita è stato 35,10 s. Il banco ha corretto la fixture prima della finestra D.

In D il limite da 256 KiB ha ridotto il primo avanzamento a 1,10 s e la pausa massima fra incrementi a 0,60 s. Il throughput SMB è stato 1,21 MiB/s, NFS 7,89 MiB/s e MD 10,79 MiB/s. La telemetria p95 ha raggiunto 2.635 ms. Prefisso, 22 risposte HTTPS, elenchi e riproduzione DLNA sono risultati corretti. È una prima osservazione valida in D, con la stessa domanda NFS usata nel riferimento.

La copia isolata ha verificato l’intero file a **4,22 MiB/s**, rispetto a 4,42 MiB/s della r3, una perdita del 4,4% in questa coppia. Il primo avanzamento è sceso da 3,10 a 0,60 s e la pausa fra incrementi da 6,30 a 2,40 s. Il ripristino osservato sulla connessione nuova ha confermato 8 MiB per tutte le operazioni. [Dati dello screening fisico](smb-server-data/physical-smbclient-read-256k-screen.json)

La ripetizione mirata B con DLNA verificato ha riprodotto il timeout dopo 34,70 s, con 29,5 MiB di prefisso corretto. Il primo incremento era avvenuto in 1,60 s e l’intervallo massimo fra incrementi era 0,60 s. L’uscita è avvenuta 0,40 s dopo l’ultimo incremento, lasciando 30,30 s di finestra senza copia. Anche nella prova iniziale il tratto prima dell’uscita era 0,40 s, seguito da 35,10 s senza copia. NFS ha continuato a 18,48 MiB/s, il check a 7,63 MiB/s e la telemetria p95 a 3.002 ms. Tutti i flussi concorrenti previsti erano attivi. Il riferimento aveva completato le due finestre senza timeout. Questo risultato esclude l’adozione del limite di lettura a 256 KiB come impostazione generale. [Ripetizione fisica](smb-server-data/physical-smbclient-read-256k-repeat.json)

In D il beneficio è stato osservato due volte. I primi incrementi sono entrambi arrivati in 1,10 s e le pause fra incrementi sono scese a 0,60 e 0,90 s. Le due finestre hanno dato 1,20–1,21 MiB/s a SMB, 7,89–7,95 MiB/s a NFS, 10,79–10,99 MiB/s al check e 2.553–2.635 ms di p95 autenticato. Per B si conservano entrambi i timeout, distinguendo la finestra con fixture DLNA assente e la replica valida. Il limite di 64 KiB ha soltanto lo screening ARM926. I crediti, WRITE e TRANS sono rimasti invariati nelle prove fisiche.

## Decisioni di adozione

1. **Samba.** Conservare il massimo di 8 MiB, 8.192 crediti configurati, SMB 3.1.1 e le politiche di accesso attuali. La continuità con impostazioni ordinarie è osservata per `smbclient` e Linux CIFS nelle finestre del banco. Le pause di B restano visibili nel rapporto, anche quando il trasferimento riesce.
2. **Linux MD.** Conservare i limiti ereditati. In B il check avanzava sotto 8 MiB/s e manca una modifica SMB adottabile su cui misurare il vantaggio aggiuntivo del tetto. I risultati storici sul tetto restano disponibili per la campagna storage separata. [Misure dei limiti MD](md-check-limits.md) · [Piano storage](storage-concurrency-plan.md)
3. **Revival OS 1.91.** Confermare la r3 come candidata. Nessuna nuova immagine deriva dallo screening SMB. Restano da qualificare Windows nativo e il carico misto prolungato con più client, scritture e servizi reali durante il check. Per rivalutare un limite server servono almeno quattro repliche per condizione critica e client, un carico misto di almeno 30 minuti e un turno completo attribuito. I check di prova di questa campagna sono stati fermati alla fine delle finestre.

Al termine sono state rimosse fixture, credenziali e configurazioni temporanee. Gli account e i gruppi nativi di prova sono stati ritirati dall’insieme attivo. Verificati la configurazione Samba identica a quella iniziale, il servizio SMB operativo, i due worker NFS, MD in `idle` con checkpoint zero e limiti originali ereditati, RAID1 senza degrado o discrepanze e zero errori ext4. [Ricevuta di chiusura](smb-server-data/physical-smbclient-r3.json)

## Confronti successivi

Il seguito fisico confronta i massimi READ da 1 MiB, 512 KiB e 2 MiB con una nuova replica a 8 MiB e un controllo a 256 KiB con MD inattivo. Il blocco A–B–D separa la contesa ad array inattivo, il check con NFS libero e il check con domanda NFS controllata. Le configurazioni sono state provate in sequenza, una finestra per condizione. Scrittura, transazioni, crediti e limiti MD sono rimasti invariati. Ogni blocco variante ha verificato il valore esposto in una nuova negoziazione. Lo studio incrociato con un kernel diverso richiede un banco in grado di avviare e recuperare quella variante con la stessa politica dei servizi. [Piano storage e predisposizione del banco](storage-concurrency-plan.md)

Con NFS libero e check in corso, tutte e tre le varianti intermedie sono andate in timeout. A 2 MiB il timeout si è verificato anche con NFS limitato lato client a 8 MiB/s. Nella replica a 8 MiB il client è rimasto attivo fino al termine pianificato nelle tre finestre. I quattro prefissi interrotti hanno superato la verifica SHA-256 e DLNA ha continuato a riprodurre la fixture. La decisione resta **8 MiB**.

| Massimo READ SMB | A, primo progresso / pausa fra incrementi | B, SMB su 65 s / esito | D, SMB su 65 s / esito |
| --- | ---: | --- | --- |
| 8 MiB | 11,90 / 13,60 s | 0,74 MiB/s, fine pianificata | 0,98 MiB/s, fine pianificata |
| 1 MiB | 4,50 / 3,10 s | 0,23 MiB/s, timeout dopo 28,80 s | 1,22 MiB/s, fine pianificata |
| 512 KiB | 1,90 / 1,50 s | 0,42 MiB/s, timeout dopo 35,60 s | 1,25 MiB/s, fine pianificata |
| 2 MiB | 9,00 / 4,60 s | 0,18 MiB/s, timeout dopo 25,80 s | 0,15 MiB/s, timeout dopo 20,90 s |
| 256 KiB | 1,00 / 2,40 s | — | — |

La pausa fra incrementi esclude l’avvio e il tratto finale. Nelle 13 finestre sono stati verificati i prefissi SMB e NFS e tutte le riproduzioni DLNA. Le finestre con timeout includono da 29,40 a 44,10 s senza la copia SMB dopo l’uscita del client. I tassi globali NFS, MD e CPU descrivono anche quel tratto. Ricalcolando B sui primi 25 s, le tre riproduzioni del timeout risultano tutte censurate. In quella porzione la r3 ha consegnato 16 MiB, contro 15, 22 e 12 MiB rispettivamente a 1 MiB, 512 KiB e 2 MiB. Il confronto esplorativo mostra che un prefisso più avanzato può precedere un timeout. [Dati e negoziazioni](smb-server-data/physical-smbclient-intermediates.json)

| Ipotesi | Osservazione che la mette alla prova |
| --- | --- |
| Dimensione dei READ | Limiti intermedi a crediti invariati. Separare le latenze dei singoli READ dal primo avanzamento e dalle pause del file locale |
| Concorrenza delle richieste | Misurare richieste contemporanee e byte richiesti in sospeso. I contatori e le tracepoint CIFS coprono il client Linux. Serve una misura specifica per `smbclient` e un’osservazione distinta dei crediti concessi |
| Saturazione delle risorse comuni | CPU per MiB, softirq, context switch, memoria e code fisiche durante carichi di riferimento e carichi sostitutivi con MD inattivo |

### Diagnosi separata a RAID inattivo

Il riferimento a 8 MiB ha mostrato pause anche in A, con MD inattivo. La CPU del NAS è arrivata al 100% durante la contesa misurata. L’origine della saturazione richiede confronti separati. Nel banco il NAS espone due thread `nfsd` e il client monta NFSv3 su TCP con `rsize` e `wsize` a 65.536 byte. Mantenere tali parametri durante la diagnosi.

| Confronto | Quantità da verificare |
| --- | --- |
| SMB e NFS isolati | Throughput e CPU totale per MiB, contributo `smbd`/`nfsd`, softirq, code e latenza per protocollo |
| SMB + NFS su fixture separate | Riproduzione delle pause con gli stessi parametri e misure dei membri |
| SMB + NFS su fixture residenti in cache | Stessa concorrenza di rete con pochi accessi fisici, confermati dai contatori a blocchi |
| SMB + NFS sulla stessa fixture | Stesso inode con offset indipendenti. Controllare residenza delle pagine, distribuzione sui membri e posizione |
| SMB + CPU locale | Competizione di CPU calibrata al carico NFS, con I/O disco e rete minimali |
| SMB + lettore locale diretto | Contesa disco calibrata al flusso NFS, senza il relativo traffico di rete |

Il banco diagnostico usa il massimo READ nativo a 8 MiB e mantiene il percorso cifrato, il numero di worker, lo scheduler e i limiti MD. DLNA, elenchi e richieste HTTPS del banco A–B–D restano fuori da queste finestre. Il costo complessivo usa i byte utili consegnati ai client SMB e NFS con i tick raccolti fra i due campioni del NAS, compresi lo strumento e i margini temporali. Nei controlli sostitutivi il carico locale pesa nel tempo CPU e i suoi byte sono riportati a parte. I campioni per processo possono perdere worker brevi. Le letture di memoria agli estremi e i contatori di reclaim danno due viste distinte sulla pressione.

Le finestre diagnostiche da 25 s misurano il progresso iniziale e la pressione sulle risorse. Tre dei quattro timeout dello screening sono comparsi oltre quella durata. Il lettore NFS usa `O_DIRECT` sul client. La residenza sul NAS e i settori MD permettono di verificare a parte il ruolo della cache del server. I digest sulle fixture a zero verificano i byte ricevuti rispetto al contenuto atteso, con blocchi identici fra loro. Verificare tasso reale e sovrapposizione prima di interpretare i controlli CPU e disco. La misura del client CIFS può conteggiare i READ e i byte pendenti. Per `smbclient` resta da raccogliere un’osservazione analoga sul client. [Contatori CIFS](tools/README.md#contare-i-read-effettivi-nel-client-cifs) · [Costo I/O e confronto LAN](io-cost-method.md)

Il primo tentativo si è fermato in preparazione con `group_limit`, prima di ogni finestra. La chiusura ha verificato la rimozione dell’account di prova dall’insieme degli account attivi e il ripristino del runtime. La r3 conserva UID e GID ritirati per evitare che un nuovo soggetto erediti autorizzazioni ancora legate a quegli ID. I record ritirati occupano ancora spazio nei limiti di 32 utenti e 16 gruppi, inclusi quelli riservati. Il tentativo ha ritirato un UID appena assegnato. I banchi ripetuti richiedono credenziali effimere in un passdb di laboratorio. [Gestore degli account nativi](../../../buildroot/full-system/access/revival-accounts.c)

#### Pilota fisico con Samba isolato

La seconda esecuzione usa una copia identica del binario CESA r3 su una porta di laboratorio, con passdb temporaneo, un solo client ammesso e una share sintetica in sola lettura. La negoziazione ha confermato SMB 3.1.1 con READ, WRITE e TRANS a 8 MiB, multi-credit e firma obbligatoria. Il controllo della sessione ha rilevato AES-128-CCM e AES-128-CMAC. NFS usa il listener nativo. La sigla D in questo pilota indica SMB e NFS senza limite su file distinti. Nel banco A–B–D precedente identificava il caso con domanda NFS controllata. Le misure del pilota descrivono una seconda istanza del server. Lo screening dei limiti ha usato il servizio gestito.

| Carico, una finestra di 25 s | SMB / NFS MiB/s utili | Primo progresso / pausa fra incrementi SMB | CPU attiva / softirq | Cambi di contesto | Letture MD |
| --- | ---: | ---: | ---: | ---: | ---: |
| S · Solo SMB | 2,56 / — | 8,10 / 4,80 s | 98,7% / 0,27 s | 19.521 | 82,00 MiB |
| N · Solo NFS | — / 36,52 | — | 98,9% / 5,11 s | 27.466 | 914,76 MiB |
| D · File distinti | 1,28 / 27,56 | 10,60 / 10,20 s | 99,6% / 4,01 s | 22.290 | 740,23 MiB |
| U · Stesso inode | 1,28 / 25,24 | 12,20 / 9,90 s | 98,7% / 3,47 s | 22.974 | 650,17 MiB |
| H · Due file residenti | 0,96 / 39,80 | 11,20 / 13,50 s | 100,0% / 4,65 s | 23.216 | 0,00 MiB |
| C · CPU locale | 1,92 / — | 5,50 / 6,50 s | 100,0% / 0,27 s | 21.017 | 66,00 MiB |
| I · Lettore locale diretto | 1,92 / — | 5,20 / 10,00 s | 99,5% / 0,43 s | 21.799 | 618,75 MiB |

In H entrambi i file da 96 MiB erano interamente residenti prima e dopo e i contatori di lettura dell’array e di entrambi i membri sono rimasti fermi. La contesa si manifesta quindi anche quando quelle letture fisiche sono assenti. H ha un working set più piccolo e NFS ha consegnato più byte al secondo rispetto a D. La differenza fra H e D non quantifica il contributo dei dischi nel carico freddo. Il tempo softirq e il numero di eventi indirizzano la prossima misura sul percorso comune di rete e scheduling. I singoli READ, i byte pendenti e il costo marginale degli eventi restano da isolare.

I due carichi sostitutivi si sono sovrapposti all’osservazione SMB per almeno 24,0 s. Il generatore CPU ha ottenuto **8,77%** di un core a fronte di un obiettivo del 28%. Il lettore locale ha ottenuto **21,79 MiB/s** a fronte di 28 MiB/s. In entrambi i casi SMB ha consegnato 48 MiB, contro 64 MiB in S. Nel controllo I è ricomparsa una pausa di 10 s senza traffico del client NFS. I carichi sostitutivi sono rimasti sotto gli obiettivi e l’equivalenza con il carico NFS resta da qualificare.

La CPU complessiva per MiB consegnato è stata **402,81 ms** con solo SMB, **28,65 ms** con solo NFS, **36,74 ms** in D e **26,44 ms** in H. I campioni coprono da 26,13 a 27,75 s fra gli estremi del NAS per le finestre client di 25 s. Questi costi descrivono il carico della finestra. Per SMB, i worker che terminano durante il campionamento lasciano una copertura incompleta. In D, U e H la stima dei processi riporta zero pur mentre il client riceve dati. La memoria disponibile agli estremi è rimasta sopra 380 MiB e i contatori di swap sono rimasti fermi. Si osserva reclaim anche nel controllo con file residenti.

Tutte le sette finestre hanno raggiunto la scadenza pianificata. Verificati sei prefissi SMB e quattro finestre NFS con confronto SHA-256. La chiusura ha verificato RAID inattivo, listener di produzione invariato e rimozione del materiale di prova. Restano i default r3. La prossima misura causale richiede carichi e working set pareggiati, repliche sufficienti e una traccia dei READ, dei tempi delle risposte e dei byte in sospeso. [Dati e ricevute del pilota](smb-server-data/physical-idle-controls.json)

## Regressioni della r3

Sono riuscite **24 esecuzioni di 23 programmi** tra host e ARM926, oltre all’audit della root. L’audit ha visto 59 ingressi e quattro job cron obbligatori, rifiutando sia le singole omissioni sia la tabella cron assente. Le fixture coprono SMART, rinvii, standby, protezioni e attribuzione del check. In ARM926 un check completo ha registrato esito attribuito mentre progredivano 18 copie ext4 verificate. Altri casi hanno verificato l’annullamento del check proprio, l’operazione subentrata e la richiesta scaduta.

I test ARM926 hanno verificato l’accesso SMB e NFS con sessioni nuove e aperte, il rifiuto a monte di un riavvio impedito, il ritorno alla configurazione Samba precedente dopo un avvio fallito e il File Manager in check sano. I casi `repair` e lock conteso hanno prodotto i dinieghi attesi. Sono passati anche i launcher e i pacchetti schema 1 e 2. Il rollback dell’intera immagine resta quello già provato nella qualifica r3. [Registro delle regressioni](smb-server-data/regressions.json) · [Installazione della r3](README.md#ts-419p--installazione-fisica-della-r3-19-dicembre-2026)
