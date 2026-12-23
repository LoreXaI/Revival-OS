# Design della console Revival OS

La console del TS-419P+ serve a capire se i dati sono accessibili, individuare cosa richiede attenzione e intervenire sul componente giusto. La Panoramica risponde a queste domande prima di mostrare le metriche di attività. La stessa gerarchia guida le viste operative. Ogni vista identifica l’oggetto gestito, espone lo stato utile alla decisione e mette l’azione accanto al suo destinatario. Questo documento descrive il design di riferimento. Evidenze, priorità e sequenza di implementazione sono nel [piano canonico](dashboard-plan.md).

Per richieste estetiche applicare la [procedura visiva](ui-review.md). Il riferimento grafico esplicito dell’utente guida l’integrazione. Una console può avere personalità, ritmo e profondità mantenendo il costo di presentazione sul client. Conservare il significato dei dati, i ruoli e le protezioni anche quando la composizione cambia.

## Profili e compiti

| Profilo | Ingresso | Compito principale |
| --- | --- | --- |
| Amministratore | Panoramica o destinazione richiesta dopo il login | Rilevare un problema, aprire la diagnostica e verificare l’esito di un intervento |
| Osservatore | Panoramica o vista di monitoraggio consentita | Consultare volume, RAID, dischi, rete e hardware con la freschezza dei dati visibile |
| Utente dei file | Esplora file | Trovare una cartella concessa e usare le operazioni disponibili con i permessi effettivi |
| Operatore da terminale | CLI amministrativa esistente o strumento di sola lettura sul client | Consultare lo stato e usare i percorsi amministrativi già previsti dal prodotto |

Il renderer usa i ruoli e le capability effettive. Il profilo file offre accesso diretto alle cartelle concesse e ai comandi di sessione. L’osservatore dispone delle viste consentite dalla propria modalità, incluso il viewer locale di sola lettura. I listener, le CGI e il broker determinano autorizzazioni ed effetti. [Dashboard e CLI](../wiki/docs/domains/dashboard.md) · [Sessione web](../buildroot/package/revival-lan-observer/web-session.c) · [Viewer locale](../ui/phase4/viewer.py)

## Struttura e orientamento

La navigazione permanente ha **Panoramica** e cinque aree. Ogni funzione ha una destinazione principale. I collegamenti contestuali fanno raggiungere la stessa destinazione con il compito già in corso.

| Area | Destinazioni |
| --- | --- |
| **Archiviazione** | Dischi e volumi (Panoramica, SMART, Gestione RAID) · Manutenzione · Eventi |
| **File e accessi** | Esplora file · Permessi per cartella · Utenti e gruppi Linux · Utenti Samba · Samba (SMB) · NFS · SFTP dati |
| **Rete** | Interfacce e traffico · Indirizzamento IPv4 · Accesso HTTPS · Accesso remoto (SSH e Telnet secondo profilo) |
| **Applicazioni** | Download Station, con accesso alle impostazioni rTorrent e aMule dalla vista relativa · Revival Media |
| **Sistema** | Stato dei servizi · Identità e orario · Hardware e ventola · Energia e standby · Log e diagnostica · Aggiornamenti e pacchetti · Configurazioni |

Su desktop la colonna di navigazione mostra inizialmente la sezione corrente aperta. Al cambio di sezione si apre quella nuova e si richiude la precedente. Su schermo stretto **Menu** apre le stesse destinazioni. Il focus iniziale va alla voce corrente, oppure al pulsante del suo gruppo quando la vista è accessibile da un collegamento contestuale. `aria-current="page"` indica la pagina. Il controllo del gruppo dichiara `aria-expanded` e, quando rappresenta la destinazione corrente, `aria-current="location"`. La selezione usa testo marcato e sfondo, con un contorno dedicato al focus. Alla scelta di una destinazione il focus raggiunge il suo titolo. Escape riporta al pulsante **Menu**. Il collegamento **Vai al contenuto** porta al contenuto della vista corrente e conserva il suo URL. Indietro e Avanti conservano la storia delle viste. Al ritorno da un dettaglio si riprendono riga, filtro e posizione utili. Un collegamento con il nome del compito, per esempio **Torna a Download Station**, rende lo stesso passaggio disponibile dalle impostazioni. Conservare i deep link esistenti e la risoluzione delle destinazioni per ruolo e listener.

La barra comune raccoglie il marchio, la navigazione compatta e **Console** per tema, sessione e alimentazione secondo profilo. La vista espone un solo titolo principale. Nelle viste che usano la telemetria, l’ora di ricezione e **Aggiorna dati** stanno presso il riepilogo o la tabella che descrivono. In Esplora file la barra espone percorso, comandi contestuali e sessione. Il titolo della scheda usa `<Vista> · Revival OS`.

## Panoramica

```text
Panoramica                         Dati ricevuti alle 14:32 · Aggiorna dati

Avviso attivo · Baia 2 · Errori SATA                       SMART →

Volume dati    1,5 TB disponibili su 2 TB · Lettura e scrittura
RAID           Regolare                                   Dischi e volumi →

CPU 70 % · RAM disponibile 236 MiB · SoC 34,3 °C · Tempo di attività 4 g 19 h
Rete           Ricezione 1,2 MiB/s · Invio 43 KiB/s    Interfacce e traffico →
```

In assenza di un episodio attivo, la riga dell’avviso lascia spazio al volume. Lo storico rimane in **Eventi**. Con un episodio in corso, anche dopo la presa visione, mostra il fatto, la baia quando disponibile e un collegamento diretto a **SMART**. Il volume riporta separatamente stato del mount, accesso, capacità e salute RAID. Su schermo stretto i valori vanno a capo mantenendo ordine di lettura e link. A 390 × 700 CSS px, con un avviso attivo e i dati disponibili, avviso e stato del volume sono leggibili nel primo schermo.

## Viste operative

| Vista | Prima della scelta | Dettagli e azioni |
| --- | --- | --- |
| **Dischi e volumi** | Frontale nella sola Panoramica. La selezione evidenzia stato, membri, capacità e azioni nel dettaglio. | Identità dei dispositivi, filesystem, percorsi e modalità tecniche restano disponibili. La preparazione dei dischi mostra destinazione e conseguenze prima di confermare. |
| **SMART** | Schede o righe confrontabili per disco rilevato. Salute, causa di avviso, freschezza e alimentazione hanno etichette distinte. Temperatura e contatori principali restano confrontabili tra baie. | Il dettaglio della baia rende accessibili modello, appartenenza RAID, attributi, prova firmware, standby, soglie, ID consentito e storico. La presa visione preserva l’avviso attivo. |
| **Download Station** | Toolbar della coda per aggiunta, ricerca e filtri. In riga, nome, stato e avanzamento con i valori confrontabili allineati. La selezione nomina esplicitamente il torrent cui si applicano i comandi. | Disponibilità di rTorrent e aMule, informazioni di trasferimento, priorità e opzioni di verifica restano consultabili. Nel dialogo di aggiunta mantenere destinazione, esiti dell’ispezione e scelta tra riuso sul posto e cartella separata. |
| **Aggiornamenti e pacchetti** | Una riga **Sistema in uso** con versione e modalità della root. **Aggiorna il sistema** e **Installa un pacchetto** hanno ciascuno il proprio file e stato. | Mantenere verifica della firma, preparazione, attivazione, inventario, ripristino e rimozione applicativa. I comandi indicano se agiscono sull’immagine di sistema o su un pacchetto. |
| **Esplora file, identità e permessi** | Percorso, origine, elemento selezionato e permesso effettivo orientano l’azione. Gli elenchi di utenti e gruppi mantengono leggibili identità e concessioni. | La toolbar gestisce le azioni sulla raccolta. Le azioni locali stanno vicino alla riga o esplicitano la selezione. Nei dialoghi di spostamento o rimozione restano visibili origine, destinazione ed effetti. |
| **Rete, servizi e accessi** | In Rete, stato delle interfacce e contatori. In ciascun servizio, configurazione, stato osservato e listener hanno campi distinti quando esposti. | Andamento di rete a richiesta. SFTP conserva bozza, porta salvata e porta in ascolto. Le prove IPv4 e HTTPS mantengono indirizzo di prova, scadenza, conferma e percorso di ripristino. |
| **Eventi, log e Media** | Nei registri, gravità, data e oggetto. In Media, stato del servizio e indicizzazione. | Filtri, estratti, cursore del log e catalogo conservano il proprio ambito. I comandi di pulizia chiariscono quali elementi coinvolgono. Le pagine del catalogo mantengono accessibili le azioni di riproduzione e i relativi limiti di accesso. |

Con i dati del caso SATA, la riga mostra **Baia 2 · sdc**, **Attenzione · Errori SATA/CRC**, **Campione scaduto · 1 h 25 min fa** e **In standby**. I valori che si confrontano fra dischi rimangono in riga. **Dettagli SMART** e **Storico SMART** mantengono la baia come contesto. A 390 × 700 CSS px, partendo dal collegamento all’avviso, salute, causa, freschezza e alimentazione della baia si leggono senza aprire i dettagli.

### Continuità dei contenuti

In caso di ripristino, **Dischi e volumi** mostra il nome del volume, la fase e il prossimo passaggio utile. Lo stato di montaggio mantiene la sua fonte e le sue etichette. La barra di avanzamento ha un nome accessibile e il valore è leggibile anche come testo. L’eventuale tempo residuo è una stima della fase MD. In **Gestione RAID** una separazione visiva distingue l’attività osservata dalle azioni applicabili. Il piano di conferma resta associato al volume e alla destinazione verificati. La rilettura conserva focus e ricambio finché esistono, mentre la perdita del candidato richiede una nuova selezione.

Per ogni modifica tenere traccia di campo, unità, origine, stati, condizioni di accesso e azioni disponibili. Indicare il punto in cui ognuno si consulta prima e dopo. Preservare valori esatti, nomi, filtri, scorciatoie, comandi e messaggi operativi. I dettagli spostati rimangono raggiungibili dalla stessa entità con tastiera e touch. Stato in corso, guasto, freschezza ed effetti dell’azione rimangono visibili al momento della decisione. La ricerca dichiara il suo ambito, per esempio **Cerca nella pagina corrente** quando il filtro è locale alla pagina.

## Dati, rappresentazioni e testi

| Segnale | Rappresentazione |
| --- | --- |
| Capacità | Valori disponibili e totali in GB o TB decimali. Una barra etichettata «Spazio usato» accompagna i valori se entrambi sono validi. Modalità del mount e stato RAID restano leggibili anche con capacità assente. |
| RAID | La salute, l’operazione MD e l’età del campione sono leggibili insieme. Un dato scaduto è riconoscibile come ultimo campione. Lo stato del mount e l’accesso al volume mantengono le proprie etichette. |
| Rete | In Panoramica, velocità di ricezione e invio dell’intervallo corrente, in KiB/s o MiB/s. Una lacuna produce «Velocità non disponibile». Nel dettaglio Rete, l’ultima velocità valida resta consultabile con età, durata e interfacce. La tabella per porta affianca velocità dell’intervallo e contatori cumulati. L’identità della porta resta visibile durante lo scorrimento. |
| Andamento rete | In **Interfacce e traffico**, grafico locale su richiesta con massimo 25 punti entro gli ultimi 5 minuti, asse del tempo e scala comune etichettata da zero. Valori numerici e intervallo leggibili fuori dal canvas, legenda con nomi e tratti distinguibili, lacune ai reset dei contatori, variazioni del set di interfacce e campioni incompatibili o mancanti. Il dettaglio identifica le interfacce aggregate. |
| CPU, RAM e temperature | La percentuale CPU indica la durata del campione. Dopo una pausa lunga, il browser attende un intervallo valido. Nel dettaglio espandibile compaiono carico a 1, 5 e 15 minuti, RAM disponibile e swap. La temperatura SoC resta in °C. Le temperature dei dischi riportano baia ed età del campione. |
| SMART | Baia, salute, temperatura e contatori principali allineati. Stato energetico, prova firmware e freschezza hanno etichette distinte. Lo storico indica giorni UTC, finestra e punti effettivi per disco. Zero e lacune restano distinguibili. |
| Eventi e log | Evento con severità testuale, orario e oggetto. Gli eventi storage indicano la finestra effettiva del registro e l’ambito del filtro. Il log di sistema espone il cursore della vista ed eventuale troncamento. |

Usare l’italiano per stato e azione e conservare i nomi tecnici RAID, SMART, SFTP, rTorrent e aMule. Impiegare la stessa etichetta in menu, titolo, collegamenti e guida. Spostare versione, kernel, architettura e dettagli di origine nel punto diagnostico pertinente. Usare **Tempo di attività**, **Interfaccia**, **Porta in ascolto** e **Indirizzo di ascolto** per indicare il concetto specifico. In SFTP dati, distinguere anche la **Porta salvata** dalle modifiche pendenti nel campo. **Copia indirizzo** segue il listener attivo. I messaggi di errore indicano il blocco e un recupero pertinente quando esiste.

| Stato | Copy e comportamento |
| --- | --- |
| Prima lettura | «Lettura della telemetria…». Per una velocità che richiede due campioni, «In attesa di un secondo campione». |
| Lettura riuscita | «Dati ricevuti alle 14:32», con data e fuso consultabili quando servono. L’età SMART resta quella del disco riportata dalla fonte. |
| Lettura fallita dopo un successo | «Dati non aggiornati · Ultima ricezione alle 14:32». Conservare valori, ora, selezione e accesso al refresh. |
| Lettura assente o parziale | «Telemetria non disponibile» per un errore generale e un messaggio circoscritto per la singola fonte assente, per esempio «Stato della manutenzione non disponibile». L’orario di ricezione descrive la risposta. Un valore valido a zero mantiene cifra e unità. |
| Registro indisponibile, vuoto o filtrato | «Registro non disponibile» durante l’indisponibilità, con i filtri ripristinabili al recupero. Con registro disponibile usare «Nessun evento registrato» per un elenco vuoto o «Nessun evento corrisponde ai filtri», con **Azzera filtri** quando il filtro è attivo. |
| Accesso e pacchetti | Messaggi distinti per «Sessione scaduta», «Accesso non disponibile», «Pacchetto non installato», «Servizio fermo» e «API in avvio», quando il backend conferma lo stato. |
| Operazione | «Richiesta inviata», «In corso», «Completata» o esito specifico, secondo il contratto. Conservare gli input al fallimento e impedire doppi invii. Una conferma nomina entità, effetti, dati coinvolti ed eventuale scadenza. |

**Prendi visione** conserva visibile la condizione finché attiva. **Svuota storico** mostra la portata e usa la revisione visualizzata. Per i log usare **Nascondi righe già viste**. Le azioni di configurazione conservano i verbi **Verifica**, **Salva**, **Applica** e **Ripristina precedente**, con revisione desiderata, applicata e rilevata accanto ai valori pertinenti. [Registro storage](../buildroot/full-system/storage-events/README.md) · [Configurazioni](../wiki/docs/domains/dashboard.md#configurazione-e-controllo)

## Composizione, densità e accessibilità

- Scegliere la composizione dal compito. Un frontale con dettaglio laterale rende leggibile una relazione fisica, le colonne aiutano a confrontare misure e un menu interno evita di duplicare pagine. Lasciare in vista azione primaria e segnali critici. Avvicinare comandi e destinatari. Espandere sul posto i particolari occasionali.
- Regolare tipografia e spazi guardando la vista intera. Le misure del [piano](dashboard-plan.md#design-rinnovato) sono punti di partenza. Usare il peso e la scala per separare oggetto, stato, dato e azione. Controllare nomi lunghi, leggibilità dei dettagli, cifre tabulari nelle colonne e comportamento al cambio di larghezza. Conservare il marchio **Revival OS** con il pittogramma.
- Conservare bersagli da 44 px per le azioni touch frequenti. Consentire il ritorno a capo di percorsi, stati e controlli con testo lungo.
- Conservare la semantica dei controlli anche quando se ne ridisegna l’aspetto. Una riga selezionabile può mostrare icona, evidenza e barra contestuale mantenendo il controllo accessibile da tastiera.
- Usare elementi nativi per link, disclosure, tabelle, moduli e dialoghi. Il nome accessibile dei controlli include l’etichetta visibile. Rendere distinguibile il focus visibile con entrambi i temi e senza dipendere dal colore. Annunciare cambi di stato ed esiti significativi, con aggiornamenti numerici silenziosi. Ripristinare il focus dopo una chiusura o un refresh che interessa righe e controlli.
- A 320 CSS px il documento scorre verticalmente. Per i confronti tabellari ampi usare una regione di scorrimento nominata, operabile da tastiera, con intestazioni e identità di riga riconoscibili. Provare nomi lunghi, zoom al 200%, tastiera, touch e preferenza di movimento ridotto.

### Palette e movimento

| Funzione | Scuro | Chiaro |
| --- | --- | --- |
| Fondo | `#10151d` | `#f7f9fb` |
| Navigazione | `#111922` | `#edf2f5` |
| Superficie di dialogo | `#19222e` | `#ffffff` |
| Testo primario | `#eaf0f5` | `#172431` |
| Testo secondario | `#aebdca` | `#526372` |
| Link, azione primaria e focus | `#78d3bd` | `#126a57` |
| Sfondo della selezione | `#214039` | `#d9eee7` |
| Separatore | `#303d4a` | `#cdd9e0` |
| Bordo del controllo | `#6a7f8e` | `#7b8d99` |
| Avviso e criticità | `#f0c281` e `#f3a99f` | `#88550b` e `#9c342c` |

Avviso e criticità associano testo e segno al colore. Le serie di rete usano verde acqua e blu, tratto continuo e tratteggio. Il passaggio di tema aggiorna insieme testo e sfondo. Verificare **4,5:1** per il testo normale e **3:1** per segni grafici e contorni necessari, anche all’apertura di viste e dialoghi. Il movimento si limita al feedback che chiarisce l’interazione e rispetta la preferenza di movimento ridotto. [Palette sorgente](../ui/phase4/settings.css)

### Controllo dei pattern generici

Verificare il risultato nel browser. Ombre, gradienti, icone, illustrazioni e pannelli possono distinguere livelli, dare forma all’hardware e sostenere l’identità del prodotto. Ridurli se competono con gli stati importanti. Correggere anche la piattezza che fa sembrare equivalenti titolo, allarme, metadato e azione. Mantenere distinguibili attenzione, selezione, focus e conferma.

Confrontare [alternative e modello](ui-review.md#fedeltà-al-modello-fornito) sullo stesso compito. Registrare la motivazione e l’effetto visibile delle modifiche. I controlli automatici aiutano a trovare difetti. Il giudizio visivo richiede l’esame della pagina renderizzata secondo i [criteri di chiusura](dashboard-plan.md#criteri-di-chiusura).

## Confine fra client e NAS

Il NAS serve HTML, CSS e JavaScript statici con Lighttpd e risponde con dati e operazioni attraverso le interfacce native. Il browser gestisce navigazione, aggiornamenti DOM, filtri locali, formattazione, grafici e preferenze. La console iniziale carica il solo codice necessario, i moduli di dominio vengono richiesti alla prima apertura. Asset locali all’immagine, JavaScript nativo, zero dipendenze runtime aggiuntive, zero chiamate esterne, zero persistenza server per lo stato della vista.

Le letture automatiche sono di competenza della vista attiva. La telemetria di base usa al più una richiesta in corso per scheda, con cadenza normale di 15 s nelle viste di monitoraggio, ripresa se serve e rallentamento ai guasti. Una scheda in background sospende i nuovi poll automatici. Esplora file e le viste senza dipendenza dalla telemetria usano le proprie API quando necessario. Aggiornamenti riusa uno snapshot recente o legge una volta versione e modalità della root all’ingresso, con rilettura esplicita e invalidazione a seguito di cambi pertinenti. La procedura di aggiornamento segue la propria API. Il refresh mostra dati già acquisibili dai percorsi passivi. Frequenze e policy dei campionatori, allarmi storage e protezione termica appartengono al NAS.

Il viewer di sola lettura conserva il percorso PC → snapshot → browser su loopback. La CLI resta il percorso testuale operativo. Qualunque TUI terminale dedicata usa un eseguibile installato sul client e riusa i canali e i permessi esistenti, con parità degli stati rilevanti e senza processo residente aggiuntivo sul NAS. Il piano attuale applica questa architettura alla dashboard web e copre la compatibilità del viewer. [Pubblicatore snapshot](../ui/phase4/publish-revival.sh) · [Telemetria nativa](../buildroot/package/revival-lan-observer/telemetry-cgi) · [Budget della revisione](dashboard-plan.md#criteri-di-chiusura)
