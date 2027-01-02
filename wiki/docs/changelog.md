# Changelog 1.91 rispetto alla stabile 1.90

## Dopo il tag 1.91-rc2

**2 gennaio 2027 · ramo `candidate/1.91`**. [Differenze dal tag fino a ba504abd](https://github.com/LoreXaI/Revival-OS/compare/v1.91-rc2...ba504abdd2e74cd846cfe2e8d6da7c9768060c0a). Le modifiche seguenti sono successive al tag del 1° gennaio. La versione visualizzata resta 1.91-rc2. Per distinguere le immagini di sistema usare l’impronta della partizione USB p1.

### Utenti e permessi

- **[UID-191](testing/accounts.md#posti-disponibili-dopo-la-cancellazione-di-un-utente)** libera un posto quando si elimina un utente. Prima, quattro utenti presenti e 28 cancellati bastavano a bloccare ogni nuova creazione. Ora sono ammessi fino a 32 utenti contemporanei, inclusi quelli con password bloccata. Nome e UID ritirati restano riservati. Il gestore può assegnare altri 224 UID dopo i primi 32.
- La [correzione ac6e8980](https://github.com/LoreXaI/Revival-OS/commit/ac6e8980303b5e84f19c1f4f59add0d7d18420c3) allinea gestione account, Samba, SFTP e accesso web. La [ricetta di composizione](https://github.com/LoreXaI/Revival-OS/tree/ba504abdd2e74cd846cfe2e8d6da7c9768060c0a/tools/uid-191) riproduce la p1 `b87a22aa` dalla `67d1d758` cambiando solo quattro programmi. [Installazione sul NAS](testing/accounts.md#uid-191-sul-ts-419p) con kernel e NOR invariati. [Prove con utenti sintetici e ritorno in ARM926](testing/evidence/accounts/uid-191-c-v1/checks.json).
- **Prima di creare utenti con UID oltre 3031** occorre confermare l’avvio della p1 compatibile. La sola prova in RAM sulla vecchia p1 non garantisce la lettura del registro al riavvio. Per tornare alla versione precedente seguire la [procedura di ritiro](testing/accounts.md#persistenza-e-ritorno).

### Letture sequenziali e servizi

- **[GROW512](testing/grow512-191.md)** ha introdotto l’anticipo selettivo su ext4 e RAID1. Nel confronto locale con READ-03 le richieste al disco sono diminuite del 70,3% e il tempo CPU del lettore del 10,4%. L’anticipo ordinario MD resta a 128 KiB. [Uso quotidiano](flows/grow512.md).
- **[E256-M16](testing/grow-phy-01.md)** è il profilo H3 promosso e installato dopo G512. Conserva la finestra da 512 KiB e la soglia da 16 MiB. Rinnova quando restano 256 KiB. Nelle prove fisiche del client NFS ordinario su 264 MiB la banda media è passata da 58,39 a 77,65 MiB/s, le letture da 1.075 a 747 e la CPU NAS da 15,97 a 10,95 ms/MiB. Il divario fra i tre profili è sceso da 36,87 a 14,11 MiB/s. G512 resta disponibile per il ritorno.
- **Limiti osservati.** A bassa profondità il p99 è salito da 26,21 a 61,00 ms, con una sola apertura G512 e tre E256. Con cache parziale è aumentato il costo CPU, incluso il precarico. Le prove SMB con istanza isolata e HTTPS con AES-256-GCM verificano compatibilità e contenuto. Non misurano il percorso Samba ordinario con CESA né la preferenza ChaCha20 della dashboard.
- **[NFS-READ-01 e 01B](testing/grow512-191.md#nfs-read-01b-quali-limiti-si-possono-rimuovere-sul-client)** hanno separato l’effetto del client da quello del NAS. Sul client Linux, portare l’anticipo da 128 a 256 KiB ha dimezzato le READ da 2.112 a 1.056 a parità di chiamate applicative. A cache calda la banda è passata da 106,79 a 111,35 MiB/s. Il parametro del PC è stato ripristinato. Nessun automatismo introdotto nel Manager.

## Contenuto del tag 1.91-rc2

**1 gennaio 2027** · [Tag sorgente](https://github.com/LoreXaI/Revival-OS/tree/v1.91-rc2) · [Composizione H3](testing/h3-191.md) · [Risultati e limiti](testing/smart-final-01.md). La [1.90](testing/v1.90.md) rimane stabile.

- **SMART-CORE** riconosce i dischi con DRIVEDB-ADAPTIVE, condivide i campioni termici e conserva la copertura dei singoli membri al riavvio certificato.
- **SMART-ADMIN** aggiunge pausa e ripresa controllate, stato in dashboard e rinnovo verificato del certificato su richiesta. Il turno esteso fisico è passato da 1/2 a 2/2.
- **OPT-04 Policy** riduce il lavoro di Health e dei controlli termici. Resta esclusa la variante energetica SAT16. La p1 iniziale della RC2 `67d1d758` differisce dalla precedente p1 `464d73db` soltanto per la versione. [Stato dopo il riavvio](testing/raid1-read-03.md). G13 superata in ARM926.

## Funzioni conservate dalle revisioni precedenti

- **Storage e servizi.** [RAID1 LDMIA-U](testing/raid1-191.md), [CTR/CESA per Samba e MC-14 per rTorrent](testing/opt-01.md), [NFS con blocchi massimi di 256 KiB](testing/opt-02-phy.md). L’anticipo di lettura MD resta a 128 KiB.
- **eSATA.** La patch [SATA-01B](testing/sata-01-r.md) abilita entrambe le porte Kirkwood con MPP15 e MPP16. DTB `5864b79f` verificato nella NOR. Resta la [prova di ciascuna presa con disco dedicato](testing/sata-01-r.md#scheda).
- **Monitoraggio.** [OPT-03](testing/opt-03.md) porta il supervisore in C e il monitor LCD a eventi. La candidata mantiene RX128, TX512 e le temporizzazioni H3. Le varianti DIAG-V3 restano sperimentali.
- **Registro dei blocchi difettosi.** [RAID1-BBL-02](testing/raid1-bbl-02.md) aggiunge in SMART la verifica di compatibilità e una procedura amministrativa distinta per predisporre il registro. Sul TS-419P+ sono state verificate due riserve da 4 KiB, predisposte dalla dashboard senza riavvio. La sola ispezione lascia invariati i metadati. L’attivazione sospende i servizi del volume e richiede un backup verificato.

- **Verifica della p1 prima dell’ispezione BBL.** Un percorso duplicato poteva far restituire a `debugfs` un risultato vuoto con codice di uscita zero. Lo [strumento di verifica sul PC](testing/raid1-bbl-02.md#ispezione-del-raid-qnap-legacy) usa ora il percorso assoluto dell’immagine e controlla i messaggi di errore, il contenuto e l’impronta SHA-256 di `storage-protection.sh`. Sei test di regressione superati. La p1 ricomposta è identica a quella allora installata (`bfbc1f3f`).
- **Servizi dopo l’attivazione BBL.** Le [prove separate SMB3 cifrato e NFSv3](testing/raid1-bbl-02.md#come-hanno-risposto-i-servizi-dopo-il-rimontaggio) hanno confermato lettura e scrittura sul RAID rimontato. L’account temporaneo non poteva accedere alla condivisione principale ed è stato rimosso. I [controlli di avvio successivi](testing/grow-phy-01.md#servizi-integrita-e-stato-finale) hanno confermato BBL senza allarmi e turno SMART esteso 2/2.
- **[CPU a riposo](testing/opt-03.md#quanto-assorbe-la-macchina-a-riposo).** Sulla p1 RC2 `67d1d758` il TS-419P+ ha registrato il 5,12% a dashboard chiusa e il 5,47% con Panoramica aperta, in due finestre da 120,60 s nello stesso avvio con dischi in standby. Il precedente 5,75% si riferisce alla p1 `bfbc1f3f` in 120,45 s.

**[LCD-EVENT sul Feroceon](testing/h3-191.md#lcd-event).** Dopo la rimozione del polling del monitor da 300 ms, il display ha segnalato la disconnessione Ethernet, rilevato il ritorno del collegamento e aggiornato l’indirizzo IP senza ritardo percepibile né intervento manuale sul servizio.

La [qualifica RAID1-READ](testing/raid1-read-phy.md) conferma
l’anticipo di 128 KiB su md0. I valori superiori aumentano le letture
inutilizzate alla chiusura del file. Con un lettore NFS e MD512
si riducono le richieste ai dischi ma aumentano il tempo del primo
MiB e il p99 nei due ordini. Con due lettori MD512 risparmia circa
il 75% degli interrupt SATA, mentre la banda cambia segno fra gli ordini.
Il parametro del firmware resta invariato.

**[RAID1-READ-03 sul Feroceon](testing/raid1-read-03.md).** Confermato MD128. In 14 letture locali GROW512 e COMPACT hanno ridotto il numero di richieste al disco. Nei due ordini il margine di banda di MD512 è rimasto sotto la dispersione dei riferimenti. Questa campagna si è chiusa senza modificare il firmware.

**Integrità delle copie RAID1.** [RAID1-BBL-01](testing/raid1-bbl-01.md) distingue la sincronizzazione dai settori difettosi residui su RAID1 a due dischi e vincola protezioni, manutenzione e chiusura del ricambio alla verifica delle copie. Il pannello LCD riusa gli eventi attivi e mostra «Copia a rischio», «Rischio 2 copie» o «Verifica copie». La presa visione conserva i comandi esistenti. Non si aggiungono letture dei dischi o timer.

[Confronto storico dei sorgenti fino a f0ca946](https://github.com/LoreXaI/Revival-OS/compare/v1.90...f0ca9462f2025a7ade51371bb96d4a884a4598ff) · [Inventario](testing/evidence/h3-191/composizione-v1/changes.tsv) · [Composizione e prove residue](testing/h3-191.md)

Il confronto tra `v1.90` e `f0ca946` comprende 965 file aggiunti, 186 modificati, 4 rimossi e 1 rinominato. L’inventario include anche prove e documentazione.

Le voci descrivono le modifiche integrate nel ramo. Le opzioni richiedono l'abilitazione indicata. I componenti per PC e gli strumenti di sviluppo sono elencati a parte.

## Dashboard e accesso

[Guida alla console](testing/console-191.md) · [Dashboard](domains/dashboard.md)

- **Primo accesso** — Una guida accompagna la configurazione iniziale e porta alle operazioni disponibili sul NAS.
- **Navigazione** — La barra si adatta a monitor grandi, finestre intermedie e telefoni.
- **Ricerca** — La lente e Ctrl K trovano le pagine accessibili al ruolo corrente.
- **Console** — Tema, password, uscita e comandi di alimentazione sono riuniti in un unico menu.
- **Tema** — Il tema iniziale è scuro e la scelta salvata vale anche nella pagina di accesso.
- **Accesso** — La pagina di login rimane utilizzabile quando il browser blocca la memoria locale.
- **Risorse della console** — Le viste riutilizzano i dati di sessione, inventario, permessi e telemetria già acquisiti.
- **Caricamento** — Tabelle SMART e stili delle operazioni RAID sono caricati insieme alle viste interessate.
- **Rete** — La dashboard separa il traffico totale da quello delle singole interfacce.
- **CPU** — La vista mostra i contatori del processore ricavati dalle istantanee di telemetria già disponibili.
- **Hardware** — L'amministratore può vedere un'anteprima ed esportare sul PC un JSON di valori diagnostici selezionati.
- **Aggiornamenti** — La console distingue l'aggiornamento del sistema dal ripristino di un'applicazione.

## Dischi, baie e SMART

- **Dischi e volumi** — Un'unica sezione riunisce panoramica, SMART, RAID, manutenzione ed eventi.
- **Frontale del NAS** — La rappresentazione delle baie collega i dischi riconosciuti ai rispettivi dettagli.
- **Identità della baia** — L'interfaccia usa la corrispondenza fra identità e porta SATA prima di assegnare un numero fisico.
- **Membri RAID** — La selezione di un volume evidenzia i membri e le dipendenze disponibili.
- **Operazioni RAID1** — La console distingue i percorsi ammessi dal controller e spiega i motivi di esclusione.
- **Altri dischi** — L'amministratore vede i dispositivi già censiti con l'orario dell'ultima lettura.
- **SMART** — La vista mostra contatori, storico disponibile e ritardi dei controlli usando le istantanee già raccolte.
- **Identifica disco** — Sulle porte abilitate per l'esemplare, letture limitate rendono riconoscibile il LED verde del membro RAID1.
- **Guida alle baie** — Il frontale della console può riprodurre sul PC le osservazioni dei LED importate dal laboratorio.
- **Risveglio del disco** — L'identificazione richiede conferma per un disco a riposo e rimane disabilitata nel profilo generico.
- **Arresto dell'identificazione** — Un allarme SMART o un ritardo eccessivo dopo l'ammissione interrompe le letture.

## RAID, volumi e manutenzione

[Serie del kernel](architecture/kernel-maintenance.md) · [Qualifica fisica e ritorno](testing/raid1-191.md)

- **Driver MD** — Le configurazioni dei servizi includono i moduli per RAID0, RAID10 e RAID4/5/6 oltre a RAID1.
- **Avvio a freddo** — Il NAS può riassemblare gli array completi registrati dopo la verifica di membri, geometria e filesystem.
- **Prontezza termica** — Il rilevamento dei volumi rinviato all'avvio riprende quando è disponibile la protezione termica.
- **RAID1 principale** — La verifica dei metadati riconosce le politiche ammesse di risincronizzazione e bitmap interna.
- **Recupero** — La dashboard mostra lo stato del recupero all'avvio e guida l'operatore nelle azioni consentite.
- **Avanzamento** — La telemetria associa il progresso MD all'identità verificata dell'array.
- **Sostituzione** — La gestione dei membri controlla topologia e identità del volume prima di operare.
- **Pianificazione** — La manutenzione distingue i volumi gestiti e mostra perché un lavoro è stato rinviato.
- **Attività MD** — La vista mostra carico, avanzamento, velocità osservata e stato sospeso dell'array.
- **Controlli SMART** — I tentativi successivi conservano le verifiche già superate.
- **Avvio del check** — L'osservatore verifica che il worker abbia effettivamente iniziato ad avanzare.
- **Annullamento del check** — Il ripristino di `sync_min` richiede che il checkpoint appartenga alla manutenzione osservata.
- **Contabilità MD** — La patch 0008 corregge il conteggio delle operazioni completate nello stesso tick.
- **Contesa MD** — La patch 0009 usa una soglia di quattro unità nel controllo della contesa durante il check.
- **Confronto RAID1** — La patch 0010 confronta le pagine intere allineate con LDMIA su ARMv5 e conserva il confronto generico per repair e pagine parziali.
- **Riuso RAID1** — La patch 0011 riutilizza i buffer in eccedenza nei check sani a due membri senza bitmap o cluster.
- **Memoria RAID1** — La scorta aggiuntiva può crescere parzialmente fino a circa 8 MiB per array e preserva la riserva originale.

## Protezione dei dati e temperatura

[Consegna dei campioni e recupero](testing/sys-01-functional.md)

- **ext4** — Il kernel espone l'arresto forzato anche quando il contatore storico degli errori è a zero.
- **Volume non sicuro** — La protezione sospende P2P, indicizzazione e manutenzione quando il volume non è utilizzabile.
- **Consegna dei campioni** — Le ricevute distinguono una richiesta accodata da una valutazione conclusa o in contesa.
- **Recupero delle valutazioni** — Il servizio riprende le richieste pendenti e conserva il blocco se la coda non è affidabile.
- **Pubblicazione delle decisioni** — Una prova collega la decisione al file effettivo e alla revisione che l'ha prodotta.
- **Blocchi intermedi** — La cronologia conserva l'ultima attivazione di ciascuna delle cinque classi di protezione.
- **Stato della protezione** — I servizi verificano freschezza e coerenza della decisione prima di ammettere un lavoro.
- **Spegnimento protettivo** — L'arresto ordinato verifica che l'episodio sia ancora autorizzato dalla politica corrente.
- **Campionamento termico** — Le letture riutilizzano le informazioni già disponibili e distinguono un campione dalla prontezza del controllo.
- **Dischi ATA** — Per due membri sincronizzati il campionatore in C conserva la protezione standby di smartctl.
- **Compatibilità termica** — Le configurazioni escluse dal percorso nativo continuano a usare il procedimento compatibile.
- **Risveglio SATA** — Il supervisore gestisce per un massimo di 75 secondi una risposta ATA incerta se l'identità resta invariata.
- **[Controller SATA](testing/sata-01-r.md)** — Il Kirkwood inizializza due porte con il profilo 01B e il 7042 conserva i due membri RAID1.

## Utenti, permessi e file

[Account](testing/accounts.md) · [Aree private](testing/private-areas.md)

- **Utenti Linux** — Il riepilogo Samba distingue l'accesso effettivo alla condivisione principale dalla regola salvata.
- **Gruppi** — Le prenotazioni persistenti dei GID sono separate dai gruppi attivi per evitare l'esaurimento degli slot.
- **Ritorno di versione** — Gli identificativi dei gruppi ritirati restano protetti da riuso e collisioni con la base.
- **Permessi per cartella** — La console incrocia utente, gruppi e regole SMB dei percorsi superiori.
- **Aree private facoltative** — Su ext4 gestito si può pubblicare esplicitamente una condivisione SMB cifrata per un gruppo Linux.
- **Area personale** — Un gruppo con un solo membro permette di riservare una condivisione a un singolo utente.
- **Proprietà dei file** — I nuovi file privati conservano l'UID dell'autore e il gruppo della directory.
- **Revoca** — La proprietà di un file non permette di mantenere l'accesso SMB dopo la revoca della concessione.
- **Confini dei servizi** — Il controllo delle identità e dei percorsi impedisce l'accesso ordinario alle aree private da app, SFTP e NFS.
- **Creazione interrotta** — La procedura di recupero riconosce le aree private incomplete e verifica la destinazione prima di riprendere.
- **Esplora file** — Griglia, elenco, percorso corrente e filtro locale facilitano la consultazione delle cartelle autorizzate.
- **Eliminazione** — Il comando per singola voce richiede conferma definitiva e permette di eliminare cartelle vuote.
- **Accesso durante il check** — Esplora file resta disponibile sul volume gestito durante un check RAID1 sano.

## Rete, Samba e NFS

[Servizio Samba S1](testing/samba-s1.md) · [Recupero della rete](testing/p4.md)

- **Ethernet** — La supervisione recupera la portante dopo il reinserimento del cavo con DHCP o indirizzo statico.
- **Cambio IP** — Samba e NFS possono tornare in ascolto sul nuovo indirizzo dopo la verifica di volume e autorizzazioni.
- **Contabilità dei riavvii** — Un trasferimento riuscito del listener conserva il conteggio dei guasti precedenti senza consumare un tentativo.
- **Avvio di rete** — Una concessione rinviata invalida il client precedente e impone una nuova acquisizione della portante.
- **Driver Ethernet** — H3 riabilita le interruzioni solo quando Linux accetta il completamento NAPI.
- **Discovery** — Un lettore nativo verifica che i listener SMB siano effettivamente disponibili.
- **Samba S1** — All'avvio il sistema seleziona il percorso S1 sulle configurazioni r5 idonee con CESA abilitato.
- **Cifratura SMB** — Le singole risposte READ CCM idonee usano il percorso diretto CESA e riutilizzano il socket per il messaggio.
- **[Samba CTR](testing/opt-01.md)** — Il server prepara una sola volta per lotto il prefisso comune ai contatori delle risposte cifrate.
- **Ripiego Samba** — Restano disponibili la scelta esplicita di S0 e il recupero limitato se il primo avvio di S1 non riesce.
- **Compatibilità Samba** — I kit LCD Net precedenti conservano S0 con la loro libreria privata.
- **Modifica delle regole SMB** — Il servizio controlla i requisiti di riavvio prima di disconnettere i client e segnala i blocchi.
- **[NFSv3](testing/opt-02-phy.md)** — Il server imposta e verifica un massimo di 256 KiB per richiesta in lettura e scrittura, con due worker e gli stessi permessi. [Verifica sul TS-419P+ dopo il riavvio](testing/opt-02-phy.md#installazione-n256).
- **NFS e rTorrent** — La configurazione verifica i prerequisiti del riavvio prima di cambiare il servizio.

## Download Station e applicazioni

[Download e aggiornamenti](flows/torrent-update.md) · [rTorrent](testing/rtorrent.md) · [aMule e Media](domains/applications.md)

- **[Precaricamento rTorrent](testing/opt-01.md#quali-file-cambiano)** — Quando richiesto, libtorrent visita tutte le pagine del blocco. La funzione resta disattivata per impostazione predefinita.
- **Magnet** — La ricerca dei metadati prosegue anche dopo la chiusura della pagina.
- **Avvio automatico** — Un nuovo magnet con avvio richiesto parte all'arrivo dei metadati se la destinazione è libera.
- **Compatibilità dei magnet** — I magnet precedenti senza richiesta di avvio conservano lo stato di attesa.
- **Riutilizzo dei file** — La finestra di scelta compare in caso di sovrapposizione e distingue i dati presenti dai pezzi verificati.
- **Cartelle temporanee** — La creazione conserva il permesso di attraversamento per il proprietario anche con la maschera restrittiva del broker.
- **Riprova ricerca** — Il recupero dei permessi è limitato alla cartella vuota riconosciuta per la sessione.
- **Metadati in chiaro** — libtorrent raggruppa le richieste e limita quelle simultanee con i peer meno compatibili.
- **Bitfield completo** — Il client consuma i dati già disponibili prima di aspettare un'altra lettura.
- **Bitfield frammentato** — La lettura cifrata MSE mantiene il corretto allineamento dei metadati tra frammenti.
- **Annulla download** — Per un nuovo download incompleto la conferma consente di eliminare solo i file creati dalla sessione.
- **Rimuovi dalla coda** — La rimozione della voce resta distinta dall'eliminazione dei dati locali.
- **Avvio di rTorrent** — Il recupero limitato copre anche un'interruzione prima della prima conferma di disponibilità del servizio.
- **Arresto manuale di rTorrent** — La scelta dell'utente viene distinta da una terminazione imprevista.
- **Avvio di aMule** — Un rinnovo coerente della protezione del volume può accompagnare un avvio già autorizzato.
- **Diagnosi di aMule** — Download Station mostra il blocco all'avvio e il log distingue la fase e il motivo del rifiuto.
- **Link eD2k** — L'esito di Aggiungi rimane vicino al campo di inserimento.
- **Duplicati eD2k** — Il gateway verifica se un link rifiutato dal motore corrisponde a un file già condiviso.
- **Media** — Nei pacchetti abilitati lo scanner applica la priorità di fondo prima di aprire SQLite, mantenendo separato lo streaming.
- **Risveglio dello scanner** — La patch del motore chiude la finestra in cui un segnale di scansione o arresto poteva perdersi prima dell'attesa SSDP.

## Carico, pacchetti e supervisione

- **Campione del carico** — La manutenzione registra l'attività di archiviazione e la freschezza dei dati prima di avviare un lavoro.
- **Topologia in lettura** — Il rilevamento passivo del carico resta utilizzabile durante la contesa sul lock dello storage.
- **Ammissione della manutenzione** — Identità e protezioni sono ricontrollate dopo il campionamento del carico.
- **Classi di lavoro** — I pacchetti compatibili possono dichiarare una classe di esecuzione nel manifesto firmato.
- **Priorità di fondo** — Il lanciatore applica la soglia nice prevista senza rialzare una priorità già più bassa.
- **Stato dei lavori** — Le viste distinguono la priorità richiesta, il lavoro accettato e l'avanzamento verificabile.
- **Telemetria HTTPS** — La raccolta per la dashboard passa a una CGI in C.
- **Supervisione web** — Il controllo reagisce agli eventi sui descrittori e mantiene una verifica periodica di riserva.
- **Risposte di servizio** — Il client di controllo usa limiti distinti per i dati di salute e manutenzione.

## Immagini, aggiornamenti e recupero

- **Serie kernel** — Catalogo, ordine, dipendenze e impronte delle patch Linux 6.12 sono verificabili nell'albero del progetto.
- **Kernel H3** — La ricetta della candidata verifica la combinazione di kernel, Device Tree, RootFS1 e moduli della root USB.
- **Moduli RAID** — La ricostruzione verifica identità del kernel, ABI, simboli e dipendenze dei moduli MD.
- **Root USB** — Il kit confronta i moduli effettivi nell'immagine con quelli selezionati durante l'assemblaggio.
- **Kit Samba** — La costruzione seleziona il pacchetto in base alla libreria GnuTLS privata e permette una scelta esplicita S0 o S1.
- **Controlli S1** — La verifica richiede gli otto componenti distinti del pacchetto prima di accettarne le impronte.
- **Revisioni di anteprima** — Le revisioni tecniche con la stessa etichetta sul NAS si distinguono tramite tag e ricevuta della root.

## Revival OS Manager per PC

[Manager e manuali](https://github.com/LoreXaI/Revival-OS/tree/85c4a56ea1b64bdcffd78e5ef6b3923533624447/manager) · Queste modifiche appartengono al programma desktop separato, fino alla versione 0.4.1.

- **Distribuzione** — Il repository include l'installatore per utente Windows, il pacchetto Debian e il wheel Python.
- **Ambiente Windows** — Il controllo dei prerequisiti guida l'attivazione di WSL 2 e la configurazione Linux con consensi separati.
- **Catalogo** — Il Manager distingue stabili, anteprime e archivio e mantiene la scelta del tag durante la navigazione.
- **Download** — Il cambio di selezione azzera il risultato precedente e il programma verifica le impronte prima dell'uso.
- **Fiducia del catalogo** — Il client include la radice pubblica TUF e verifica validità e freschezza dei metadati.
- **Uso offline** — Il catalogo in cache resta utilizzabile entro la scadenza dei metadati verificati.
- **Assemblaggio** — Il passaggio all'ambiente Linux conserva la versione selezionata e verifica i prerequisiti del kit.
- **Supporti** — Il controllo di compatibilità riconosce le liste di stringhe del Device Tree.
- **Scrittura Windows** — Le verifiche sui supporti di prova mantengono l'identità del dispositivo durante l'I/O esclusivo e riaprono per la rilettura.
- **Aggiornamenti HTTPS** — Il flusso richiede l'approvazione esplicita del pacchetto e distingue la preparazione dall'installazione.
- **Attività NAS** — Una vista in sola lettura mostra carico, lavori accettati e avanzamento esposto dal NAS.
- **Interfaccia desktop** — Gli strumenti di compilazione verificano la presenza dei glifi italiani nei font usati su Windows e Linux.
- **CLI** — L'uscita JSON resta leggibile con differenti pagine di codice Windows.
- **Installazione Debian** — I permessi dei file installati non dipendono più dalla maschera del processo di assemblaggio.
- **Manuali** — Le guide illustrate in italiano e inglese includono attività del NAS e classi di lavoro.

## Sviluppo e verifica

- **[OPT-03](testing/opt-03.md)** — Il profilo integrato della 1.91 include il monitor A125 a eventi e il supervisore C. In RAM su DIAG v2 scompaiono i 125 intervalli periodici del monitor attorno a 310 ms. Il supervisore riduce le creazioni per ciclo sano da 70 a una, il timer. BusyBox resta invariata. Il confronto congiunto su GE0 verifica i due cicli durante la ricezione e il rientro degli originali. Aggiornamento e ritorno della radice USB sono verificati in ARM926. La [candidata installata](testing/h3-191.md) ha avviato H3. Restano le verifiche a regime dell’operatore.
- **[Servizi e traffico concorrente](testing/hr-softirq-01.md#quanto-lavoro-concorrente-si-osserva-su-ge0)** — Su DIAG v2 il singolo TX libero consegna 112,15 MiB/s. I due flussi liberi sono integri ma si sovrappongono per il 45,81% del tratto lungo. NFS N256 in RAM verifica 64 MiB più 37 byte in ciascun verso e HTTP un GET di 4 MiB. [SMB cifrato](testing/hr-softirq-01.md#smb-cifrato-con-ctr) completa un GET da 49 MiB in RAM a 13,40 MiB/s con verifica del contenuto e attività CESA. La preparazione offline della diagnostica TX identifica il profilo v3-TX anche in U-Boot.
- **[HR-SOFTIRQ-01](testing/hr-softirq-01.md)** — La 1.91 conserva la scadenza a jiffies e RX128. Il limite a 2 ms non offre un beneficio ripetibile. Su 12 ricezioni GE1 in ordini inversi RX160 perde il vantaggio al ritorno e RX256 peggiora le raffiche in entrambi gli ordini.
- **[ASYM-01-PHY](testing/asym-01-phy.md)** — Il replay offline confronta i contatori MAC di GE1 con le ricezioni su RX128, RX160 e RX256. La candidata mantiene RX128. Il controllo dei simboli esportati da DIAG v2 documenta le dipendenze mancanti per RX-PAGE.
- **Controllo dei lanci** — La build verifica punti di avvio, configurazioni shell, hook facoltativi e incarichi cron della root assemblata.
- **Controllo delle patch** — Il verificatore prova l'applicazione della serie anche sul percorso di primo avvio.
- **Regressioni RAID** — Le prove ARM926 coprono geometrie MD, recupero, interruzione e riassemblaggio su volumi sintetici.
- **Regressioni SMB** — Il banco verifica formato delle risposte, cifratura, interruzioni e ripiego del servizio.
- **Regressioni delle applicazioni** — Le prove includono ricerche magnet, riuso, annullamento e avvio protetto.
- **Automazione** — La verifica dei contributi al Manager separa compilazione, prove su Windows e WSL e richieste di firma protette.
- **Attivazione del catalogo** — La procedura guidata per il gestore controlla la prima registrazione prima di attivare rinnovo e monitoraggio periodici.
- **Pubblicazione** — Gli strumenti del catalogo distinguono i ruoli di firma offline, il rinnovo e il recupero dei metadati.

## Limiti della candidata

La 1.90 resta la [stabile](testing/v1.90.md). La configurazione sperimentale SMB con limite READ da 1 MiB, la cessione RAID1 R, i prototipi di riciclo Ethernet e le sonde diagnostiche di ricerca restano fuori dalla composizione. Le prove residue di concorrenza, comprese le copie lunghe e la continuità video durante il completamento di aMule, passano alla qualifica integrata. Restano da verificare la corrispondenza fisica delle baie e i trasferimenti su entrambe le prese eSATA.
