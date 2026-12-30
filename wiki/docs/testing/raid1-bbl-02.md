# RAID1-BBL-02 · Abilitare il registro dei blocchi difettosi

**Candidata 1.91 su TS-419P+, p1 `bfbc1f3f`.** Un amministratore ha attivato il registro su entrambe le unità del RAID1 QNAP storico dalla pagina SMART. Il NAS ha mantenuto lo stesso avvio. Il lavoro richiede un fermo dei servizi del volume. La [prima correzione di integrità](raid1-bbl-01.md) rileva difetti residui anche dopo il riassemblaggio. Questa funzione aggiunge l’ispezione e l’attivazione esplicita, senza modificare automaticamente gli array esistenti.

Il registro conserva gli intervalli segnalati da Linux MD. Se una lettura può essere servita dall'altra copia, il volume può restare utilizzabile anche con ridondanza localmente ridotta. Il registro non ripara la superficie e non sostituisce SMART o il backup. Un vecchio RAID senza registro può essere sano. Anche con entrambe le unità sincronizzate, un intervallo registrato richiede attenzione.

## Cosa vede l'amministratore

1. In **Archiviazione → SMART** aprire la guida con **?**. La consultazione ordinaria usa il risultato disponibile per quella revisione e lo stato MD in memoria. Dopo un riavvio può essere necessario controllare di nuovo.
2. **Verifica compatibilità** avvia l'ispezione dei membri e può risvegliare i dischi. Interrompere se ci sono avvisi di integrità, attività RAID o incertezze sui dischi selezionati.
3. Per un volume idoneo, prima di **Abilita registro BBL**, chiudere trasferimenti, file aperti e applicazioni che usano il volume. Verificare un backup indipendente e un'alimentazione stabile. Controllare il piano, il codice e la conferma del backup. Un piano scaduto richiede una nuova verifica.
4. Seguire le fasi del lavoro. La chiusura del browser lascia il lavoro al NAS. Alla riconnessione usare **Aggiorna stato**. Evitare nuovi invii, spegnimenti e rimozione della chiavetta. Accertarsi della ripresa dei servizi e del ritorno alla modalità di accesso precedente.
5. Con **Scarica ultimo backup metadati** conservare il file su un supporto protetto. Contiene dati identificativi e informazioni di recupero. Verificare localmente l'archivio prima dell'uso. In caso di esito incompleto lasciare in posizione dischi e USB, conservare il messaggio e richiedere assistenza. Non ricreare l'array.

| Riscontro | Azione |
|---|---|
| Due registri predisposti, nessuna anomalia conosciuta | Nessuna attivazione proposta |
| Entrambi assenti e profilo ammesso | Piano a conferma esplicita |
| Un solo registro | Configurazione incompleta, nessun aggiornamento automatico |
| Intervalli registrati o avviso di integrità | Proteggere i dati e controllare i membri |
| Geometria esclusa, verifica incompleta o volume occupato | Nessun permesso di scrittura ricavato da un risultato incerto |

## Perché controlliamo entrambi i dischi

Su mdadm 4.3 la [scrittura durante l'assemblaggio](https://github.com/md-raid-utilities/mdadm/blob/mdadm-4.3/Assemble.c#L692-L733) può produrre un avviso anche quando il comando termina con successo. Nel guest Virtio-SCSI l'errore di scrittura al settore 133104 su ciascun membro a turno ha lasciato **due checksum validi, RAID avviato in lettura e un solo registro**. La verifica indipendente ha rifiutato entrambi gli esiti. Il solo controllo di `[UU]`, del codice di uscita o della Feature Map avrebbe mancato l'anomalia.

La predisposizione di otto settori equivale a 4096 byte per membro e fino a 512 intervalli nominali. Il bit 0x8 segnala registrazioni. La mappa 0x0 da sola non distingue assenza e riserva vuota. Il verificatore legge anche posizione, capacità, offset e checksum.

| Caso | Supporto e risultato |
|---|---|
| RAID1 gestito, due partizioni 3, metadata 1.0, dati da settore zero, senza bitmap, settori logici di 512 byte | Unico percorso di modifica. Richiede almeno otto settori liberi prima del superblocco, area proposta tutta zero o tutta FF, due ruoli, identità, geometria e stato coerenti |
| Modello QNAP con 3 903 891 112 settori di dati e superblocco a 3 903 891 368 | In ARM a 32 bit il margine di 256 settori passa a 248, cioè da 128 a 124 KiB. Riserva a −8, mappa 0x0 e identità invariate. File sparsi ed ext4 piccolo, nessuna scansione di due terabyte |
| Coppie nuove 1.0 e 1.2 con e senza bitmap interna | Le quattro coppie hanno 512 voci per membro a −8 o +16. Mappa 0x1 con bitmap, 0x0 senza. Il gestore controlla le creazioni e segnala eventuali discrepanze |
| Singolo, RAID0, RAID1 con oltre due membri, RAID10, RAID5, RAID6 | Funzioni ordinarie esercitate nella matrice. Classificazione di coppia fuori ambito. Il formato dei metadati da solo non dimostra l'uso del registro da parte della personalità MD |

Il controllo del margine ammette otto settori e respinge sei su file sintetici. Il limite esatto resta da confermare attraverso mdadm. Per il QNAP fisico BBL-01 ha accertato l'assenza del registro su entrambi i membri. Le letture fisiche descritte sotto hanno trovato l’intera zona a zero. Anche un'area uniforme non prova da sola la disponibilità per altri usi.

## Come il gestore mantiene il controllo

Il percorso amministrativo esistente vincola piano, revisione, due seriali attesi, UUID, ruoli e geometria. Il client non sceglie percorsi o comandi. Il piano vale 120 secondi e il commit richiede la conferma del backup. Il lavoro distaccato condivide le esclusioni del gestore, verifica nuovamente la coppia e registra l'intenzione sulla p2. Non introduce un demone. Le risorse di rete e sistema rimangono sulla configurazione ordinaria.

Il gestore registra servizi e modalità di accesso, ferma i consumatori, smonta senza forzare e arresta MD. A freddo il lettore apre i membri in esclusiva e richiede due letture dirette stabili. Salva per ruolo 4096 byte della zona proposta e 4096 del superblocco. L'intenzione, lo stato dei servizi, il manifesto e le due copie sono legati da impronte. L'esportazione amministrativa ricostruisce solo questi cinque file, con parti da 4096 byte per rispettare il limite del broker. L'archivio rimane privato sulla p2 con le opzioni di mount ordinarie. Non è un backup dei dati.

Solo dopo sincronizzazione, rilettura e registrazione del vincolo persistente il processo usa `mdadm --assemble --readonly --update=bbl` con UUID e descrittori dei due membri. La modalità di sola lettura riguarda il volume assemblato. L'operazione scrive i metadati. Il processo verifica i ritorni di fsync, l'identità di md0 e di ext4, arresta il solo array atteso e verifica di nuovo i membri a freddo. Il confronto ammette esclusivamente i campi della riserva e il checksum atteso, con area del registro invariata. Il gestore ordinario riprende la proprietà soltanto dopo questa verifica. Un avvio di servizio con uscita zero e servizio assente lascia il lavoro incompleto.

## Interruzioni e recupero riservato all'assistenza

**Tenere fermi i consumatori finché lo stato non è chiarito.** Prima di ogni intervento identificare chiavetta, due membri, UUID, ruoli, avvio corrente, stato del job, servizi ed eventuale proprietario del volume. Conservare p2, archivio integro e log. Se manca la chiavetta o la copia è incoerente, arrestare la procedura. Non eliminare a mano i vincoli di integrità, riscrivere superblocchi o ritentare automaticamente.

| Punto di arresto | Decisione |
|---|---|
| Prima dell'aggiornamento, volume ancora montato | Il gestore tenta la ripresa solo se proprietà e accesso coincidono. In presenza di un utilizzatore residuo il volume resta protetto |
| Volume escluso con `storage-layout-hold`, senza operazione pendente | Verificare identità, motivo del fermo e stato dei membri prima della procedura ordinaria di montaggio |
| `storage-layout-integrity-pending` presente | Vietare il rimontaggio. Se md0 è ancora assemblato occorre prima attribuire la proprietà e verificare lo stato a mano. Il riconciliatore non lo arresta |
| Membri fermi e archivio completo | Solo l'assistenza locale può eseguire `/usr/libexec/revival/storage-layout bbl-reconcile`. Confronta intento, archivio, servizi e membri. Ammette esclusivamente originali identici o trasformazioni complete documentate, anche una per volta |
| Risposta `legacy`, `mixed` o `ready` | Resta il fermo del volume dopo la rimozione verificata del solo vincolo di integrità. In stato misto il registro rimane incompleto. Decidere separatamente la ripresa controllata tramite il gestore ordinario |
| Servizi non ripartiti, `storage-layout-resume` presente | Verificare identità, accesso e stato dei singoli servizi. Il gestore può riprendere quelli mancanti senza una seconda conversione |
| Checksum errato, modifiche ulteriori o nuovi difetti | Nessun ritorno automatico a una copia precedente. Preservare dati ed evidenze per il recupero dedicato |

Il ritorno software a LCD `2dbe2c52` è distinto dalla modifica MD. Non effettuare un cambio di versione durante la transazione. Una volta chiusa, la p1 precedente mantiene la capacità di leggere lo stato di salute BBL-01. Il ritorno non rimuove il registro. La preparazione di copie senza registro è limitata alle immagini sintetiche. Non è prevista una funzione amministrativa per rimuovere le registrazioni.

## Verifiche e limiti

Il [modello dei membri](evidence/raid1-bbl-02/v1/md.json) copre 18 avvii. Le immagini da 1.0 sono state fermate, riaperte e controllate con e2fsck in sola lettura e confronto del contenuto. I replay con un ruolo già predisposto funzionano nei due ordini sul materiale sintetico. La dashboard non offre questa modifica a un array misto.

Nel confronto con errore di scrittura sullo stesso settore di dati, il membro senza registro ha lasciato l'array degradato. Sulla coppia convertita MD ha mantenuto entrambi i membri. La lettura dai dati validi è riuscita e Health ha continuato a segnalare un settore a rischio dopo il riassemblaggio. La sostituzione con aggiunta di un nuovo membro non separa le due configurazioni, perché mdadm può già predisporre il nuovo disco. La [regressione G13](evidence/raid1-bbl-02/v1/g13.json) conserva i tre avvii e le nove osservazioni di integrità, compreso il rientro dopo la risoluzione effettiva del difetto. Non dedurre da una singola scrittura che ogni errore sia recuperabile.

- Il [lettore](evidence/raid1-bbl-02/v1/validator.json) concorda nei 168 controlli host, host strumentato e ARM in emulazione utente. I [limiti](evidence/raid1-bbl-02/v1/boundary.json) comprendono sei superblocchi scritti parzialmente con checksum precedente e dodici rifiuti tra verifica e riconciliazione.
- La [matrice](evidence/raid1-bbl-02/v1/matrix.json) conserva i dodici profili ordinari e due coppie con bitmap sulla nuova p1. L'esito `unknown` fuori dalle coppie RAID1 è intenzionale.
- I [dieci scenari del gestore](evidence/raid1-bbl-02/v1/jobs.json) includono RO e RW, sysfs inizialmente RO, servizi inizialmente fermi, p2 indisponibile, piena o in sola lettura, file aperto, richiesta ripetuta, conferma mancante, errore effettivo o silenzioso di ripresa, terminazione del processo e guasto su ciascun superblocco. L'esportazione normale ha prodotto cinque file, 22 016 byte in sei parti. L'alterazione dei dati salvati ha impedito esportazione e riconciliazione.
- Nei [controlli di riavvio, servizi e archivio](evidence/raid1-bbl-02/v1/checks.json) due avvii conservano lo stato sintetico dopo la terminazione del processo. Il secondo avvio mantiene il fermo fino alla riconciliazione. La prima chiusura esegue sync. La prova non copre la perdita di alimentazione, i dati volatili del disco o un errore differito di fsync senza differenza osservabile nelle riletture.
- Le suite esistenti di salute, termica, eventi, avvio, sostituzione e manutenzione sono state rieseguite. Il primo limite esterno di 65 secondi sullo scheduler è stato insufficiente. La suite completa separata è passata.

### Servizio e costo

Le prove usano QEMU ARM926 senza rete esterna. Il gestore e il lettore di metadati corrispondono ai file della nuova p1. Il comando layout è ricompilato per la sola ammissione del controller sintetico. La root del ciclo amministrativo è LCD con questi file aggiunti nel guest. I seriali, la convalida della p2, il controllo termico e i lanciatori dei servizi sono adattati al laboratorio. L'immagine finale di prova usa le verifiche di produzione. Le prove del ciclo non attestano un accesso fisico o la catena web completa.

Samba cifrato e NFSv3 sul loopback hanno consegnato ciascuno 8 MiB identici prima e dopo la manutenzione. La prima ricetta con init generico lasciava rpcbind attivo. La ricetta trattenuta usa demoni in primo piano e PID controllati secondo il percorso NFS di Revival. Una prova con letture non rallentate aveva già esaurito SMB prima del confronto ed è stata esclusa. Due FIFO hanno poi trattenuto i consumatori a 65 536 byte ciascuno al momento dell'invio. Un secondo processo che ha ripresentato lo stesso piano durante il lavoro è stato respinto. I byte dei due file hanno coinciso integralmente anche in questo caso, ma **SMB ha restituito 1 e NFS 0**. Il trasferimento SMB va considerato fallito dal client. Non promettere continuità delle sessioni aperte.

| Avvio del comando di stop → fine del comando di start | SMB | NFS | Primo stop → ultimo start |
|---|---:|---:|---:|
| Servizi avviati, letture concluse | 7,08 s | 8,26 s | 9,33 s |
| Due lettori rallentati | 8,30 s | 9,39 s | 10,51 s |

Un campione per condizione sull'orologio del guest, con attese di avvio incluse. I tempi si sovrappongono. La sola fase da MD fermo al ritorno del proprietario RO nei quattro lavori positivi con servizi simulati dura 2,26–2,51 s. Queste durate non predicono la finestra sul Feroceon. La sequenza temporale osservata non distingue quanto fosse già nei buffer del client al momento dello stop.

### Dashboard e composizione

![Scheda SMART con stato del registro e ispezione esplicita, dati sintetici](../images/raid1-bbl-02-smart.png)

La riga autonoma mantiene visibile la disponibilità anche con il dettaglio RAID chiuso. L'alternativa nel dettaglio chiuso la nascondeva. Nel [dialogo su schermo stretto](../images/raid1-bbl-02-mobile.png) la conferma del backup e il codice sono distinti e il contenuto può scorrere. In Gestione RAID la nuova creazione conserva il proprio esito anche se occorre verificare la riserva. Restano da controllare lettori di schermo, tema chiaro e dispositivi tattili reali.

Firefox con dati sintetici ha verificato il diniego al ruolo non amministrativo, scadenza, cambi di identità, doppio clic, riapertura dello stato e download a più parti. La schermata a riposo e la guida non effettuano nuove ispezioni dei dischi. La [variazione degli asset](evidence/raid1-bbl-02/v1/ui.json) è di 17 936 byte non compressi per SMART a cache vuota e altri 838 byte nel modulo Gestione RAID. Il caso di due vere sessioni amministrative concorrenti e la riconnessione dopo la perdita di una risposta sul NAS restano distinti dalla prova sintetica.

Le due compilazioni della [composizione di laboratorio](evidence/raid1-bbl-02/v1/build.json) producono la stessa p1 `99874d49` e lo stesso manifesto. Cambiano sette file su 1626 voci e 247 blocchi da 4096 byte rispetto a LCD. Controllati e2fsck in sola lettura, permessi, contenuti, ritorno byte per byte in memoria e identità degli ingressi H3, inclusi uImage, RootFS1 e SATA-01B. Le impronte dei file MD presenti nella p1 sono in `p1_modules`, separate dai riferimenti ereditati in `modules`. Restano invariati kernel, NOR, supervisore C, LCD, CTR, MC-14, LDMIA-U e N256. La composizione privata è senza firma per dispositivo.

## Verifiche indipendenti prima del banco

La replica della consegna `818fee73` ha riprodotto `99874d49`. Il [codice corretto](evidence/raid1-bbl-02/v2/freeze-v2.json) a `8a5b391b` genera due immagini identiche `bfbc1f3f`. Le variazioni rispetto all’esperimento riguardano quattro sorgenti del gestore. La dashboard resta quella esaminata. Le [prove mirate](evidence/raid1-bbl-02/v2/manifest.json) riprendono quattro profili sulla nuova composizione. Gli altri profili della matrice originale restano evidenze della versione precedente.

| Verifica | Esito e limite |
| --- | --- |
| Piano scaduto durante la rilettura | Il controllo iniziale accettava un piano diventato vecchio durante la verifica. Ora la scadenza si ricontrolla prima del consumo. Nella prova accelerata il gestore rifiuta il lavoro. |
| [Firme concorrenti](evidence/raid1-bbl-02/v2/arm-new.json) e [scritture incomplete](evidence/raid1-bbl-02/v2/arm-boundary.json) | Un’intestazione 1.1 nel primo settore impedisce la migrazione anche con una coda 1.0 valida. I dodici casi di aggiornamento parziale sono stati respinti. |
| [Errore di scrittura su ciascun ruolo](evidence/raid1-bbl-02/v2/partial-v2.json) | Regressione obbligatoria. Anche con uscita zero di mdadm 4.3 la rilettura indipendente blocca il completamento. La riconciliazione assistita riconosce lo stato misto e mantiene il fermo. |
| [Risposta HTTP persa e sessione scaduta](evidence/raid1-bbl-02/v2/live2.json) | Firefox ha ritrasmesso la richiesta dopo la perdita del 202. Il secondo invio ha ricevuto 409. Dopo il nuovo accesso è stato ritrovato un solo lavoro. Prova locale con identità sintetica, senza TLS di produzione. |
| [Interruzioni e servizi](evidence/raid1-bbl-02/v2/status.json) | Prima della modifica i due membri restano identici. Durante la ripresa, un falso successo del launcher poteva far perdere la richiesta di recupero. Il gestore conserva ora lo stato fino alla verifica di accesso, servizi, export NFS e integrità. Quattro trasferimenti SMB e NFS in loopback riusciti prima e dopo. |
| [G13](evidence/raid1-bbl-02/v2/g13-v2.json) | Tre avvii. Riconosciuti 1920 settori residui anche dopo riassemblaggio. Stato regolare dopo sostituzione verificata. |
| Soccorso USB in [andata](evidence/raid1-bbl-02/v2/forward.json) e [ritorno](evidence/raid1-bbl-02/v2/inverse.json) | ARM926 verifica le due p1, p2 e le due copie GPT. Rifiuta firma errata e p2 montata. Il ritorno alla p1 precedente non annulla modifiche ai membri. |

Il [manifesto delle impronte](evidence/raid1-bbl-02/v2/SHA256SUMS.txt) permette il riscontro degli estratti. Le console, i materiali esportati e le immagini restano nel deposito privato. Verificare anche la [prova funzionale di LCD-EVENT](h3-191.md#lcd-event) sulla base ordinaria.

```sh
E=wiki/docs/testing/evidence/raid1-bbl-02/v2
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-bbl-02/review_phy.py "$E"
```

## Installazione sul TS-419P+

Il [riscontro del 30 dicembre 2026](evidence/raid1-bbl-02/phy-v1/installation.json) lega le impronte delle ricevute private a una sola installazione di p1 da `2dbe2c52` a `bfbc1f3f`. Dopo il riavvio il gestore ha registrato `installed`. Tutti i 33 file controllati corrispondono al manifesto. Restano invariati GPT, kernel, FDT e note dei due moduli MD. La p2 è montata. Il pacchetto inverso firmato resta nel deposito privato. Sul NAS è stato eseguito il solo verso di andata.

L’audit legge separatamente `array_state`, `sync_action` e `degraded`. Ha ottenuto `clean`, `idle` e zero. La verifica della modalità di scrittura dalla cache ha dato esito positivo. SMB era in lettura e scrittura. NFS, SSH, cron e web erano attivi. Media è rimasto fermo con avvio manuale. Questi controlli attestano il nuovo avvio. La predisposizione del registro è un intervento distinto.

Per verificare le [impronte](evidence/raid1-bbl-02/phy-v1/SHA256SUMS.txt) usare `sha256sum -c SHA256SUMS.txt` nella cartella dell’estratto. La riduzione confronta gli identificativi di boot, le identità comuni, l’intero dizionario dei file e le righe di stato del controllo finale. Omette identità del dispositivo, chiavi, impostazioni private e pacchetti.

### Ispezione del RAID QNAP legacy

Con entrambi i dischi già attivi, l’operatore ha ottenuto dalla pagina SMART il piano per abilitare la BBL. Ha scelto **Annulla**. La schermata contiene informazioni riservate e resta fuori dall’archivio pubblico.

Le [letture indipendenti](evidence/raid1-bbl-02/phy-v1/regions.json) coprono ciascuna 256 settori da 512 byte per ruolo, dal settore 3 903 891 112 incluso al 3 903 891 368 escluso. Su entrambi i membri i 128 KiB sono interamente a zero. Gli ultimi otto settori iniziano a 3 903 891 360. Non si sovrappongono ai dati né al superblocco. Non sono emerse firme o informazioni residue. Il contenuto da solo non esclude una riserva proprietaria storica non documentata. Le copie originali sono conservate separatamente nel deposito privato. Per riprodurre le impronte del contenuto osservato calcolare SHA-256 su 131072 e 4096 byte nulli. La prova della provenienza richiede anche le ricevute private.

Il primo controllo si era fermato prima della lettura. Il percorso dell’immagine era duplicato e debugfs restituiva successo con uscita vuota. Lo strumento locale ora controlla il percorso, la diagnostica, il contenuto e l’impronta della politica di protezione. Sei regressioni e una ricomposizione identica di p1 verificano la correzione.

### Attivazione fisica dalla dashboard

Prima della decisione sono stati confrontati separatamente i due superblocchi originali con gli identificativi della precedente acquisizione. Il controllo ha verificato checksum, ruoli, UUID di array e membri, geometria e contatori degli eventi uguali. L’operatore ha confermato il backup indipendente dei dati da conservare, l’alimentazione stabile e la chiusura degli accessi. La coppia firmata e le copie private dei metadati erano disponibili. La prova separata di smontaggio è stata omessa per evitare un secondo fermo che non avrebbe verificato la scrittura parziale.

Dopo il consenso esplicito, un campione SMART più vecchio di 300 secondi ha rinviato il clic. Il campione nativo successivo ammesso aveva 16 secondi, senza settori riallocati, pendenti o non correggibili. Nessun riferimento aperto osservato nei due controlli sul percorso del volume e contatori di lettura e scrittura NFSv3 stabili. Sono osservazioni puntuali. Non garantiscono l’assenza di accessi futuri.

L’amministratore ha generato un nuovo piano e lo ha confermato una sola volta. Il [riscontro fisico](evidence/raid1-bbl-02/phy-v1/activation.json) documenta il passaggio osservato da `restoring` a `prepared` sullo stesso avvio. Il diario conserva l’ultimo stato. **19 s** separano i tempi di modifica di `intent` e `completed`, a risoluzione di un secondo. Non è disponibile la durata precisa dell’interruzione di SMB o NFS. Le finestre del guest usano estremi diversi e non consentono di calcolare un rallentamento sul NAS.

| Riscontro per membro | Prima | Dopo |
| --- | ---: | ---: |
| Settori dati da 512 B | 3 903 891 112 | 3 903 891 112 |
| Posizione dati / superblocco | 0 / 3 903 891 368 | invariata |
| Riserva BBL | assente | 8 settori a −8, 512 intervalli nominali |
| Spazio residuo prima della riserva | 256 settori | 248 settori |
| Feature Map | 0x0 | 0x0 |
| Registro | assente | predisposto, vuoto |

La rilettura di 8192 byte per ruolo ha confermato le due riserve vuote e i checksum validi. Sono invariati UUID, ruoli, capacità e formato 1.0. Nel confronto a volume rimontato sono avanzati il tempo di aggiornamento e il contatore eventi, concorde su entrambi i membri. Il controllo a freddo del gestore ammette variazioni più ristrette. MD è tornato pulito e inattivo con due membri sincronizzati, senza intervalli segnalati o in attesa di riconoscimento. La modalità di accesso e lo stato dei servizi corrispondono al campione iniziale.

L’esportazione scaricata dalla dashboard corrisponde al lavoro concluso. Il verificatore ha controllato le cinque voci dell’archivio di 22 016 byte, i due metadati salvati e il legame con la coppia. Non pubblicare il file, i codici di conferma, il contenuto dei dischi o le identità. Conservare il backup dei dati indipendentemente da questo archivio.

### Come hanno risposto i servizi dopo il rimontaggio?

Il [riscontro dei servizi](evidence/raid1-bbl-02/phy-v1/services.json) distingue il ritorno dei processi dai trasferimenti successivi. Il confronto con la copia esterna ha trovato 17 voci corrispondenti e 15 file identici byte per byte. Il campione copre i due elementi scelti dall’operatore. La dashboard ha consentito il download autenticato dell’archivio e l’operatore non ha osservato nuovi avvisi.

Il primo tentativo SMB si è chiuso senza completare il trasferimento. La prima preparazione di un account temporaneo si è fermata prima della creazione perché esisteva una configurazione SFTP. La verifica successiva ha accertato che SFTP era disabilitato e inattivo.

Con un account temporaneo senza shell, SMB3 cifrato ha scritto e riletto 4096 byte identici nella condivisione di prova. Il NAS ha negato allo stesso account l’accesso alla condivisione principale. Il controllo ha verificato la revoca, la rimozione di gruppo, account, condivisione e dati sintetici e il ritorno alla configurazione attiva iniziale. Il registro conserva le prenotazioni degli identificativi ritirati. La prova comporta riavvii di Samba e richiede una finestra senza sessioni in uso.

La finestra di autorizzazione locale per NFS si è chiusa senza conferma del trasferimento. Il turno congiunto resta incompleto. Il solo esito SMB è valido per quel turno.

Una prova separata NFSv3 su TCP ha usato un montaggio privato. Il client ha letto un file di 4096 byte preparato sul server, scritto un secondo file di 4096 byte, eseguito `fsync` e riletto il contenuto. Dopo lo smontaggio ordinario, il controllo sul NAS ha confrontato entrambi i file con le impronte attese prima di rimuoverli. Il montaggio abituale sul PC è rimasto inattivo. I due protocolli hanno quindi superato verifiche distinte. La prova non attesta un passaggio diretto dello stesso file da SMB a NFS.

### Standby dopo le prove di servizio

Prima dell’ultima prova NFS entrambi i dischi erano in rotazione, con timer ATA 241 (30 minuti), ultimo SMART sano e nessun avviso LCD attivo. I contatori MD e dei membri erano invariati nel secondo di osservazione. La successiva [misura CPU a dashboard chiusa](opt-03.md#quanto-assorbe-la-macchina-a-riposo) ha confermato lo standby di entrambi i dischi ai cinque campioni. I contatori di md0 e dei due membri sono rimasti invariati. Il riscontro copre 120,45 s e non ricostruisce l’istante di ingresso in standby o eventuali risvegli fuori finestra.

## Riproduzione e limiti

La [ricetta di laboratorio](https://github.com/LoreXaI/Revival-OS/tree/818fee736b27b6f822be6cc7f5a94b4e970e3d58/tools/raid1-bbl-02) separa test dei metadati, gestore, browser e composizione. Il [manifesto](evidence/raid1-bbl-02/v1/manifest.json) fissa la revisione del Metodo 1.1, le fonti della candidata, i commit, gli ingressi privati e le due schermate. I file binari di sistema, i dettagli dei dischi e le console complete restano in laboratorio. Confrontare le [impronte](evidence/raid1-bbl-02/v1/SHA256SUMS.txt) e rieseguire la verifica pubblica dalla radice.

```sh
E=wiki/docs/testing/evidence/raid1-bbl-02/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-bbl-02/review.py "$E"
```

Il controllo indipendente delle due catture è descritto in `tools/raid1-bbl-02/README.md`. Al prossimo riavvio programmato verificare il normale assemblaggio e la persistenza delle due riserve. Nessun riavvio aggiuntivo per completare questa verifica.

Il risultato riguarda questa coppia di dischi e questo firmware. Non è generalizzabile a tutti i formati QNAP. Guasti e interruzioni sono confinati al laboratorio sintetico. Le prove non coprono tutte le combinazioni di errori differiti della chiavetta o di applicazioni installabili. La stabile 1.90 resta invariata.
