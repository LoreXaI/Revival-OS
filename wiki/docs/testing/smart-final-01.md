# SMART-FINAL-01 · Che cosa si può qualificare separatamente?

**1.91 RC2 · 1 gennaio 2027.** Sul Feroceon la p1 combinata `464d73db` ha completato il turno SMART **2/2** attraverso l’aggiornamento. Mantiene l’etichetta RC1. La [p1 RC2](evidence/smart-final-01/rc2-v1/p1.json) cambia soltanto la versione. Due copie identiche e [G13](evidence/smart-final-01/rc2-v1/g13.json) superata su ARM926, tre avvii e nove osservazioni. In seguito la coppia è stata firmata per il dispositivo. La RC2 `67d1d758` è stata [installata e riletta sul NAS](raid1-read-03.md). Il riavvio ha conservato i tre record di piano, membri e copertura. Rientro alla combinata RC1 provato in ARM926.

## Quali componenti sono entrati nella RC2?

- **SMART-CORE** con DRIVEDB-ADAPTIVE, riuso della temperatura, stato e avanzamento dell’autotest. Il profilo accelerato in RAM si rigenera dalla selezione canonica dopo riavvio o invalidazione. Il confronto 502 → 7 compilazioni di espressioni regolari riguarda il guest.
- **SMART-ADMIN** con dashboard, pausa, ripresa e rinnovo del certificato della stessa chiave su richiesta amministrativa. Il database verificato e il materiale di recupero persistono su p2. Nessun aggiornamento periodico implicito.
- **OPT-04 Policy** include Health C e lettura e conservazione dei dati termici. Il worker energetico SAT16 alternativo resta sperimentale.

## Quanto costa il monitoraggio?

[Misure e stato finale](evidence/smart-final-01/rc2-v1/feroceon.json) · [Manifesto](evidence/smart-final-01/rc2-v1/manifest.json) · [Impronte](evidence/smart-final-01/rc2-v1/SHA256SUMS.txt). Verificare con `sha256sum -c SHA256SUMS.txt` nella directory degli allegati. Le ricevute integrali restano private.

| CPU Health a 100 Hz, dischi in standby | H3 prima | Variante RAM | H3 dopo |
| --- | ---: | ---: | ---: |
| OPT-04, cache e policy, tick | 33 | 3 | 32 |
| OPT-04, energia, tick | 35 | 37 | 35 |
| BUILTIN, energia, ms CPU per sonda | 175 | 15 | 175 |

Ogni tratto OPT comprende una sonda per disco. Il residuo aggregato scende da 325 ms medi a 30 ms per coppia. L’overlay è attestato, ma manca il PID centrale per separare con certezza C e ripiego shell. BUILTIN isolato ha quattro sonde per tratto, con PIC finale indeterminato e ripristino verificato. Nessun risveglio, tentativo SMART o traffico dati NFS e disco. I valori misurano il costo locale, senza stimare la CPU globale o il guadagno del profilo adattivo.

## Come si è chiuso il turno fisico?

Orari UTC del NAS. Il primo disco sulla base `bfbc1f3f` è passato fra 6 h 15 min 02 s e 6 h 20 min 02 s dall’avvio. Dopo la certificazione 1/2, in soccorso RAM senza dischi, la sola USB è stata inserita a selezione terminata e /dev in sola lettura. Il pacchetto firmato ha aggiornato p1. La prima analisi attendeva una riga assente nel writer. Esito nativo e rilettura indipendente hanno confermato p1, p2 e GPT senza una seconda scrittura. Al nuovo avvio la pausa era integra. La ripresa esplicita ha mantenuto il primo esito.

Solo il secondo membro è partito alle 14:11:02. Durata nominale 361 minuti, residuo 10% dopo cinque ore con il primo disco in standby. Completamento osservato fra 6 h 04 min 53 s e 6 h 10 min 05 s. Alle 20:21:02 entrambi superati, copertura e identità confermate su p2, RAID sano e cache a 26/30 °C. La pubblicazione finale riportava `history=[]` e `current_coverage=null`. Resta da verificare la presentazione dello storico. I campioni disponibili non attestano ogni istante termico né la durata interna esatta. Nessun ritorno fisico alla p1 precedente.

## Prove precedenti e alternative

Il [primo inventario](smart-01.md) e le varianti seguenti spiegano la scelta. Le indicazioni di laboratorio si riferiscono alle rispettive revisioni.

## Come conservare il turno già a metà?

**Il 1 gennaio 2027 il laboratorio ha ritirato la proposta `2c8d2e9d` per la ripresa del turno.** Una prova assente o interrotta poteva produrre un esito di successo perché il ramo di errore riportava l'esito di una rimozione. Il primo disco ripartiva anche con 1/2 visualizzato. La p1 originale ignora la pausa persistente. **È vietato il ritorno operativo alla p1 originale a metà turno.**

La revisione sperimentale [7248ef2f](https://github.com/LoreXaI/Revival-OS/blob/7248ef2f/tools/smart-final-01/README.md) propone un solo aggiornamento di p1 dopo confronti RAM brevi e separati. La nuova ripresa associa il risultato all'appuntamento, all'avvio, all'identità MD e ai membri ordinati. Fra due scritture sincronizzate il sigillo ammette solo la vecchia e la nuova attestazione. Un dato incoerente lascia la pausa. Se si perde la generazione volatile dopo la ripresa, il gestore rinvia l'avvio e richiede una nuova associazione esplicita. Per il caso del 1 gennaio alle 03 UTC la finestra di riassociazione termina **prima delle 03 UTC dell'8 gennaio**. Il limite richiede un orologio attendibile. Non autorizza a riusare una rilevazione storica del NAS.

| Impiego | SHA-256 abbreviato | Prova offline |
| --- | --- | --- |
| p1 CORE + ADMIN con rinnovo + OPT | `464d73db` | 51 differenze nell'albero, 8.781.824 byte liberi, replica identica |
| Recupero protetto 1/2 | `14b5581b` | Cambia solo lo scheduler, replica identica e avvio in pausa |
| CORE senza ADMIN né OPT | `66f030d9` | Replica identica, test SMART e dashboard |
| Alternativa con ADMIN e senza OPT | `f4705151` | Avvio e ripristino database. Migrazione e seconda replica da rifare se selezionata |
| RAM BUILTIN, CORE, OPT, sigillo | `3fc41f28`, `647d4c38`, `c072b14a`, `d74de93f` | Manifesti distinti, rispettivamente 1, 9, 4 e 1 file. Repliche identiche |

I sei avvii ARM926 distinti sono partiti dalla p1 reale `bfbc1f3f`. Nel primo avvio, stop nativo S46 senza lavori attivi prima del sigillo, perdita forzata del custode e due tick vecchi senza ripartenza. **Start sul vecchio sistema rimuoverebbe la barriera.** Nel secondo avvio la combinata ha subito un'interruzione dopo la scrittura dei membri. Nel terzo il recupero protetto ha rispettato la pausa. Il quarto ha rifiutato l'inversione dei ruoli e accettato la ripresa corretta. Nel quinto, dopo la perdita della generazione, sono occorse nuova pausa e ripresa. È partito solo rd1, con certificazione finale da log. Il sesto ha ritrovato 2/2 sulla p1 originale. In 13 percorsi sul PC ogni ruolo è partito una volta. Rifiutati 9 ingressi legacy, 30 riprese incoerenti e 4 casi con marcatori attivi.

La fixture usa una p2 ext4 sintetica persistente e una mappa MBR ricreata dal PC. Verifica p1, mappa, sincronizzazione, smontaggio e controllo filesystem. Dischi, SMART, orologi, ammissione e fattori di carico sono simulati. I tick vengono invocati esplicitamente. Il taglio avviene dopo sincronizzazione, senza perdita di alimentazione. La prova del writer è separata dalla migrazione del turno.

### Perché il ritorno ordinario resta escluso a 1/2?

**Il codice zero del gestore può indicare che è tornata la vecchia p1.** A 1/2 il recupero previsto è la p1 protetta `14b5581b`. Il percorso ordinario può invece ripristinare `bfbc1f3f` e consentire il passaggio a una versione che al riavvio ignora la pausa. Prima di ricollegare i dischi dati occorrono una rilettura indipendente di p1 e il controllo del turno e dei record di aggiornamento. Il ritorno ordinario provato riguarda 2/2.

Cinque ulteriori avvii ARM926 hanno usato il codice di soccorso H3 `217a0435`, un PID 1 di laboratorio e una GPT sintetica. In ogni avvio il guest ha consumato la richiesta iniziale senza supporti. Il PC ha collegato la sola USB emulata dopo la permanenza in soccorso. Il passaggio alla root operativa era inibito nella prova.

**La sola scomparsa della richiesta non basta per inserire la USB.** Nella [controprova di B sulla sequenza di avvio](evidence/smart-final-01/rescue-v1/handoff.json) la selezione può ancora riuscire nei dieci secondi di rilevamento, anche a richiesta già consumata. Occorre osservare il ritorno di `/dev` in sola lettura e il messaggio `REVIVAL_USB_ROOT_RESCUE retained` prima dell'inserimento. Questa discriminante deriva dalla simulazione della shell di B. Il guest di C omette l'attesa e collega la USB soltanto dopo quel messaggio.

| Condizione | Osservazione dopo smontaggio |
| --- | --- |
| 1/2, pacchetto assente in entrambi i versi | Lo strumento reale rifiuta entrambe le preparazioni. Rimane solo `held` nella directory di aggiornamento. |
| Riavvio sullo stesso disco | Il gestore rispetta `held`. Simulando il successo del ripristino esplicito, poi un errore di installazione con autoripristino riuscito, rimane solo `result=rolled-back`. In entrambi i casi il gestore consente il passaggio. |
| 1/2, due copie pulite con p1 protetta e combinata | Le due letture passive conservano byte per byte il filesystem p2 di partenza. |
| 2/2, p1 originale | La lettura passiva conserva il filesystem p2 finale. Il sesto avvio applicativo della migrazione ha verificato il ritorno con entrambi gli esiti. |

In tutti e cinque i casi sono rimasti invariati i registri SMART, le impostazioni, gli avvii dei membri e le regioni esterne al filesystem p2. Solo i primi due hanno modificato i record di aggiornamento. Il verificatore ha respinto la sostituzione della p2 al riavvio e il riuso di 1/2 al controllo finale.

B ha esercitato separatamente il writer ARM926 con tre coppie di scrittura e rilettura su GPT, compreso il recupero protetto da una p1 ibrida con intestazione ext4 azzerata. La corruzione è stata introdotta sul PC a guest spento. Il writer usava un'altra p2 sintetica. Restano da verificare la sequenza integrata sul supporto reale e il soccorso fisico con A e B. Nessun permesso di intervento discende dal replay.

[Procedura e limiti](https://github.com/LoreXaI/Revival-OS/blob/acce8f92/tools/smart-final-01/README.md) · [Risultati incrociati](evidence/smart-final-01/rescue-v1/verified.json) · [Manifesto del recupero](evidence/smart-final-01/rescue-v1/manifest.json) · [Impronte del recupero](evidence/smart-final-01/rescue-v1/SHA256SUMS.txt)

### Che costo rimane?

Nei sei avvii il gestore ha prodotto 13 chiamate per rd0 e 14 per rd1. La [pesatura SAT16](https://github.com/LoreXaI/Revival-OS/blob/7248ef2f/tools/smart-final-01/ata.md) di un guest distinto senza log GP stima 97 comandi, inclusi 19 READ DATA. Sono esclusi i campioni Health. La prova separata su 1.800 secondi, due dischi e pubblicazioni ogni 30 secondi porta a 216–218 comandi e 17 READ DATA per CORE contro 231–233 e 20 per A+B, 189–191 e 14 per il vecchio percorso. CORE tutela la continuità con tre letture aggiuntive rispetto al vecchio percorso. Due pubblicazioni consecutive perse possono già lasciare scadere la pubblicazione, anche quando il dato termico ha meno di 300 secondi. Rinnovo a 210 secondi, limite 300 e raffreddamento cautelativo invariati.

Nella combinata, su 16 acquisizioni per variante in due ordini, il tempo CPU guest medio è 130 ms per BUILTIN e 31,25 ms con profilo caldo. Restano sette comandi e un D0, con 502 e 7 compilazioni regex. La ripetizione su CORE dà 120 e 30 ms. Il test copre risposte sintetiche identiche. Il guadagno sul Feroceon resta da misurare.

La dashboard separa la soglia di sorveglianza del test lungo (48 ore) dalla raccomandazione del disco. Firefox desktop e mobile con API simulate ha verificato la visibilità dell'errore accanto al comando, i casi scaduti e l'attesa parziale. Broker e CGI sono stati verificati separatamente. La verifica del rinnovo copre la vecchia scadenza, firma e certificato, revoca sintetica, indisponibilità del trasporto, blocco delle regressioni e recupero dopo perdita di p2. Non misura la connettività del NAS.

[Avvii e giornale sintetico](evidence/smart-final-01/migration-v2/turn.json) · [Strati e impronte](evidence/smart-final-01/migration-v2/layers.json) · [Riscontri e veto del writer](evidence/smart-final-01/migration-v2/trials.json) · [Contabilità e fasi](evidence/smart-final-01/migration-v2/ata.json) · [Manifesto](evidence/smart-final-01/migration-v2/manifest.json) · [Impronte degli allegati](evidence/smart-final-01/migration-v2/SHA256SUMS.txt)

## Prime immagini archiviate, superate per la migrazione

| Immagine | SHA-256 abbreviato | Verifica disponibile |
| --- | --- | --- |
| BUILTIN | 2915b321 | Database incorporato, eliminazione della tabella automatica e dell'aggiornatore standard |
| CORE | 8ca95588 | Due composizioni identiche e confronto SMART su ARM926 |
| OPT | 7727e758 | Policy e sensori separati da CORE |
| CORE con ADMIN autonomo | 2e5e9c8c | Composizione isolata da OPT |
| CORE, ADMIN e OPT | 604f3d | Ripristino su p2 sintetica con gpgv |
| Con rinnovo autonomo | a9d72ff4 | Due composizioni identiche e ripristino ARM926 |
| Variante E5 nativa | 95c0f94f | Composizione sperimentale, costo incrementale sul dispositivo da stabilire |

Le immagini sono derivate da p1 mediante installatori e controlli dei singoli file. Non sono firmate per l'installazione. H3, RootFS1 e DTB sono riferimenti invariati. Ogni ritorno simulato ha come obiettivo l'identità di p1. Il guest usa il kernel compatibile ARM926 e risposte SAT sintetiche. Restano da verificare sul Kirkwood i tempi, il consumo e la continuità del servizio.

## Cosa cambia per chi usa il sistema?

La prima acquisizione completa riconosce modello e firmware nella tabella canonica. Il percorso modificato in smartctl riusa il formato delle regole prioritarie e le rivaluta dopo IDENTIFY. Il chiamante non deve indovinare il dispositivo prima di aprirlo. Un cambio di generazione, firmware, regole o una pubblicazione incompleta richiede di ritornare alla selezione canonica. La sonda energetica semplice non apprende un profilo. Le identità dei dischi e le temperature rimangono separate.

Nei 17 confronti sono stati verificati output normalizzato, esito e comandi, inclusi standby, profilo troncato, sostituzione, Samsung e disco sconosciuto. A caldo, 502 compilazioni regex contro 7, sette comandi per entrambi, di cui un READ DATA. Per due ordini contrapposti di otto acquisizioni per gruppo il tempo CPU medio è passato da 120 a 30 ms. Il tempo trascorso medio è passato da 120,625 a 30 ms. I conteggi per riga CPU sono operazioni, tick a 100 Hz, processi creati e due estremi in secondi. Nessuna proiezione diretta sul Feroceon.

Il rinnovo ordinario a 210 s lascia margine rispetto al limite termico di 300 s. Il riuso del campione per la manutenzione ha una finestra distinta di 120 s. Senza campione valido resta il raffreddamento di sicurezza. La durata del firmware è indicativa, l'esito finale richiede verifica del registro. La dashboard mostra lo storico per dispositivo, attesa del secondo membro e campioni scaduti. Non ricostruire lo storico precedente senza identità certa. La pausa rinvia gli avvii. Il test già avviato nel disco prosegue. Verificare la riconciliazione prima del ritorno a versioni che ignorano la pausa. Il conteggio dei dischi riconosciuti rimane indisponibile quando mancano associazioni affidabili.

## Serve aggiornare le chiavi a ogni scadenza?

La variante con rinnovo verifica il certificato nel [programma upstream](https://github.com/smartmontools/smartmontools/blob/main/src/update-smart-drivedb.in) come dati esclusivamente al comando amministrativo. Per la primaria già autorizzata GnuPG 2.4.7 verifica autocertificazioni, capacità, scadenze e revoche presenti. Per una primaria diversa occorre autorizzazione separata. Il [manuale di gpgv](https://www.gnupg.org/documentation/manuals/gnupg26/gpgv.1.html) chiarisce il rapporto di fiducia con il portachiavi. Nella prova storica il certificato scaduto nel 2025 produce anche codice zero e VALIDSIG. Il controllo completo lo rifiuta, ammette il rinnovo al 31 dicembre 2030, respinge un ritorno al vecchio certificato e rileva la revoca sintetica. Nessuna scoperta offline di revoche successive. La persistenza richiede data attendibile e p2 integra.

Su immagini p1 complete il rinnovo costa 831.131 byte con gzip -1 e 777.725 con gzip -9 rispetto alla variante con gpgv. La differenza di spazio libero ext4 è 1.732.608 byte. La variante con gpgv da sola richiede in futuro un certificato distribuito attraverso un canale fidato. Non è stato realizzato un servizio di distribuzione Revival.

### Quanto semplifica un caricamento locale?

La [tabella per smartmontools 7.4](https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h) e la [firma distaccata](https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h.raw.asc) sono due file. La finestra potrebbe consentire un'unica selezione multipla, riusando l'upload del broker. Servirebbero comunque un'azione autorizzata, la verifica della coppia e la gestione del certificato. Il solo file di testo non dimostra l'origine. L'upload è una possibilità valutata, non implementata. Per minimizzare gli interventi resta disponibile il solo aggiornamento esplicito, senza polling, insieme al database incorporato. Un formato di pacchetto proprio introdurrebbe una responsabilità di pubblicazione.

## Come riprodurre le verifiche?

Consultare [composizione e restituzione ad A e B](https://github.com/LoreXaI/Revival-OS/blob/616782f1/tools/smart-final-01/README.md), [verificatore](https://github.com/LoreXaI/Revival-OS/blob/16e57a2f/buildroot/full-system/smart-admin/README.md) e [replay del simulatore](https://github.com/LoreXaI/Revival-OS/blob/3b6de566/wiki/docs/testing/opt-04.md). Console 2 per i profili, 3 per il ritiro RAM, 4 per gpgv, 5 per il rinnovo e 6 per CORE. I digest consentono di riconciliare gli estratti con il deposito privato. La copertura comprende il rifiuto del campione corrotto, perdita di p2 e ripristino. La prova di rinnovo end-to-end usa trasporto locale su host. Il guest verifica separatamente certificati e ripristino. Non equivale al download amministrativo sul dispositivo.

La prova RAM di CORE copre otto file, veto dei lock, termine regolare, EOF, scadenza e perdita del processo proprietario. Il TTL massimo è 300 s, con tempo di ritiro aggiuntivo. Le immagini con ADMIN richiedono qualifica separata. Prima del banco servono revisione di A e preparazione indipendente del ritorno con B. Il trasferimento dei risultati su main resta subordinato alla decisione di integrazione.

[Qualifica, costi e digest](evidence/smart-final-01/v1/qualification.json) · [Confronti OpenPGP](evidence/smart-final-01/v1/renewal.json) · [Manifesto](evidence/smart-final-01/v1/manifest.json) · [Impronte](evidence/smart-final-01/v1/SHA256SUMS.txt)
