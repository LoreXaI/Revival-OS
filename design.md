# Design della console Revival OS

La console del TS-419P+ serve a capire se i dati sono accessibili, individuare cosa richiede attenzione e intervenire sul componente giusto. La Panoramica risponde a queste domande prima di mostrare le metriche di attività. Il [piano canonico](docs/dashboard-plan.md) registra l’audit della RC25 e la sequenza di implementazione di questa specifica.

## Profili e compiti

| Profilo | Ingresso | Compito principale |
| --- | --- | --- |
| Amministratore | Panoramica o destinazione richiesta dopo il login | Rilevare un problema, aprire la diagnostica e verificare l’esito di un intervento |
| Osservatore | Panoramica o vista di monitoraggio consentita | Consultare volume, RAID, dischi, rete e hardware con la freschezza dei dati visibile |
| Utente dei file | Esplora file | Trovare una cartella concessa e usare le operazioni disponibili con i permessi effettivi |
| Operatore da terminale | CLI amministrativa esistente o strumento di sola lettura sul client | Consultare lo stato e usare i percorsi amministrativi già previsti dal prodotto |

Il renderer usa i ruoli e le capability effettive. Il profilo file offre accesso diretto alle cartelle concesse e ai comandi di sessione. L’osservatore dispone delle viste consentite dalla propria modalità, incluso il viewer locale di sola lettura. I listener, le CGI e il broker determinano autorizzazioni ed effetti. [Dashboard e CLI](wiki/docs/domains/dashboard.md) · [Sessione web](buildroot/package/revival-lan-observer/web-session.c) · [Viewer locale](ui/phase4/viewer.py)

## Struttura e orientamento

La navigazione permanente ha **Panoramica** e cinque aree. Ogni funzione ha una destinazione principale. I collegamenti contestuali fanno raggiungere la stessa destinazione con il compito già in corso.

| Area | Destinazioni |
| --- | --- |
| **Archiviazione** | Volumi e RAID · Dischi e SMART · Manutenzione storage · Eventi storage · Preparazione dischi |
| **File e accessi** | Esplora file · Permessi per cartella · Utenti e gruppi Linux · Utenti Samba · Samba (SMB) · NFS · SFTP dati |
| **Rete** | Interfacce e traffico · Indirizzamento IPv4 · Accesso HTTPS · Accesso remoto (SSH e Telnet secondo profilo) |
| **Applicazioni** | Download Station, con accesso alle impostazioni rTorrent e aMule dalla vista relativa · Revival Media |
| **Sistema** | Stato dei servizi · Identità e orario · Hardware e ventola · Energia e standby · Log e diagnostica · Aggiornamenti e pacchetti · Configurazioni |

Su desktop la colonna di navigazione mostra inizialmente la sezione corrente aperta. Al cambio di sezione si apre quella nuova e si richiude la precedente. Su schermo stretto **Menu** apre le stesse destinazioni. `aria-current="page"` indica la pagina, il controllo del gruppo dichiara `aria-expanded`. Alla scelta di una destinazione il focus raggiunge il suo titolo. Escape riporta al pulsante **Menu**. Il collegamento **Vai al contenuto** porta al contenuto della vista corrente e conserva il suo URL. Indietro e Avanti conservano la storia delle viste. Al ritorno da un dettaglio si riprendono riga, filtro e posizione utili.

La barra comune raccoglie il marchio, la navigazione compatta e **Console** per tema, sessione e alimentazione secondo profilo. La vista espone un solo titolo principale. Nelle viste che usano la telemetria, l’ora di ricezione e **Aggiorna dati** stanno presso il riepilogo o la tabella che descrivono. In Esplora file la barra espone percorso, comandi contestuali e sessione. Il titolo della scheda usa `<Vista> · Revival OS`.

## Panoramica

```text
Panoramica                         Dati ricevuti alle 14:32 · Aggiorna dati

Avviso attivo · Baia 2 · Errori SATA                       Dischi e SMART →

Volume dati    1,5 TB disponibili su 2 TB · Lettura e scrittura
RAID           Regolare                                   Volumi e RAID →

CPU 70 % · RAM disponibile 236 MiB · SoC 34,3 °C · Tempo di attività 4 g 19 h
Rete           Ricezione 1,2 MiB/s · Invio 43 KiB/s    Interfacce e traffico →
```

In assenza di un episodio attivo, la riga dell’avviso lascia spazio al volume. Lo storico rimane in **Eventi storage**. Con un episodio in corso, anche dopo la presa visione, mostra il fatto, la baia quando disponibile e un collegamento diretto a **Dischi e SMART**. Il volume riporta separatamente stato del mount, accesso, capacità e salute RAID. Su schermo stretto i valori vanno a capo mantenendo ordine di lettura e link. A 390 × 700 CSS px, con un avviso attivo e i dati disponibili, avviso e stato del volume sono leggibili nel primo schermo.

Il modello delle altre viste segue il compito. **Volumi e RAID** e **Dischi e SMART** favoriscono il confronto per riga. I dettagli SMART, le identità lunghe e lo storico si aprono dalla riga del disco. **Stato dei servizi** mostra una voce per servizio interrogato, con configurazione e stato effettivo in campi distinti quando le fonti li forniscono. Le azioni della coda, delle condivisioni e dei file indicano il destinatario selezionato. Filtri e ricerca dichiarano il loro ambito, per esempio «Cerca nella pagina corrente» quando la ricerca è locale alla pagina.

## Dati, rappresentazioni e testi

| Segnale | Rappresentazione |
| --- | --- |
| Capacità | Valori disponibili e totali in GB o TB decimali. Una barra etichettata «Spazio usato» accompagna i valori se entrambi sono validi. Modalità del mount e stato RAID restano leggibili anche con capacità assente. |
| Rete | In Panoramica, velocità di ricezione e invio dell’ultimo intervallo valido con KiB/s o MiB/s riferiti ai valori. Nel dettaglio Rete, contatori esplicitamente «Ricevuti» e «Inviati» in MiB e stato della singola interfaccia. |
| Andamento rete | In **Interfacce e traffico**, grafico locale su richiesta con massimo 25 punti entro gli ultimi 5 minuti, asse del tempo e scala comune etichettata da zero. Valori numerici e intervallo leggibili fuori dal canvas, legenda con nomi e tratti distinguibili, lacune ai reset dei contatori, variazioni del set di interfacce e campioni incompatibili o mancanti. Il dettaglio identifica le interfacce aggregate. |
| CPU, RAM e temperature | CPU come percentuale dell’intervallo misurato e carico a 1 minuto nel dettaglio. RAM disponibile in MiB e temperatura SoC in °C. Temperature dischi associate alla rispettiva baia e all’età del campione. |
| SMART | Baia, salute, temperatura e contatori principali allineati. Stato energetico, prova firmware e freschezza hanno etichette distinte. Lo storico indica giorni UTC, finestra e punti effettivi per disco. Zero e lacune restano distinguibili. |
| Eventi e log | Evento con severità testuale, orario e oggetto. Gli eventi storage indicano la finestra effettiva del registro e l’ambito del filtro. Il log di sistema espone il cursore della vista ed eventuale troncamento. |

Usare l’italiano per stato e azione e conservare i nomi tecnici RAID, SMART, SFTP, rTorrent e aMule. Impiegare la stessa etichetta in menu, titolo, collegamenti e guida. Spostare versione, kernel, architettura e dettagli di origine nel punto diagnostico pertinente. Usare **Tempo di attività**, **Interfaccia**, **Porta in ascolto** e **Indirizzo di ascolto** per indicare il concetto specifico. In SFTP dati, distinguere anche la **Porta salvata** dalle modifiche pendenti nel campo. **Copia indirizzo** segue il listener attivo. I messaggi di errore indicano il blocco e un recupero pertinente quando esiste.

| Stato | Copy e comportamento |
| --- | --- |
| Prima lettura | «Lettura della telemetria…». Per una velocità che richiede due campioni, «In attesa di un secondo campione». |
| Lettura riuscita | «Dati ricevuti alle 14:32», con data e fuso consultabili quando servono. L’età SMART resta quella del disco riportata dalla fonte. |
| Lettura fallita dopo un successo | «Dati non aggiornati · Ultima ricezione alle 14:32». Conservare valori, ora, selezione e accesso al refresh. |
| Lettura assente o parziale | «Telemetria non disponibile» o «Dato non disponibile» nella parte interessata. Un valore valido a zero mantiene cifra e unità. |
| Elenco vuoto o filtrato | «Nessun evento registrato» o «Nessun evento corrisponde ai filtri», con **Azzera filtri** nel secondo caso. |
| Accesso e pacchetti | Messaggi distinti per «Sessione scaduta», «Accesso non disponibile», «Pacchetto non installato», «Servizio fermo» e «API in avvio», quando il backend conferma lo stato. |
| Operazione | «Richiesta inviata», «In corso», «Completata» o esito specifico, secondo il contratto. Conservare gli input al fallimento e impedire doppi invii. Una conferma nomina entità, effetti, dati coinvolti ed eventuale scadenza. |

**Prendi visione** conserva visibile la condizione finché attiva. **Svuota storico** mostra la portata e usa la revisione visualizzata. Per i log usare **Nascondi righe già viste**. Le azioni di configurazione conservano i verbi **Verifica**, **Salva**, **Applica** e **Ripristina precedente**, con revisione desiderata, applicata e rilevata accanto ai valori pertinenti. [Registro storage](buildroot/full-system/storage-events/README.md) · [Configurazioni](wiki/docs/domains/dashboard.md#configurazione-e-controllo)

## Composizione, densità e accessibilità

- Usare un piano di lavoro continuo, con separatori tra sezioni, righe allineate e dettaglio espandibile. Riservare superfici distinte agli avvisi con una decisione, ai dialoghi e alle prove temporanee. Un controllo primario per compito, azioni secondarie accanto all’entità.
- Mantenere l’identità Revival, la palette chiara/scura e il verde acqua per link, focus e selezione. Usare avviso e criticità con etichetta testuale. Separare i token per sfondo, testo, link, separatore e bordo di controllo. Usare i colori attuali come base e verificare entrambi i temi a partire dagli stati effettivi. [Palette sorgente](ui/phase4/settings.css)
- Usare font di sistema. Corpo 15–16 px equivalenti, testo secondario 13–14 px, titoli di vista 24–28 px, interlinea 1,4–1,5. Numeri tabulari nelle colonne e monospace per ID, percorsi e comandi. Spaziatura su multipli di 4 px, sezioni separate da 16–24 px, righe desktop 36–40 px e bersagli touch da 44 px nelle azioni frequenti.
- Usare elementi nativi per link, disclosure, tabelle, moduli e dialoghi. Verificare contrasto del testo 4,5:1 e 3:1 per elementi grafici e contorni di controllo necessari. Rendere distinguibile il focus visibile con entrambi i temi e senza dipendere dal colore. Annunciare cambi di stato ed esiti significativi, con aggiornamenti numerici silenziosi. Ripristinare il focus dopo una chiusura o un refresh che interessa righe e controlli.
- A 320 CSS px il documento scorre verticalmente. Per i confronti tabellari ampi usare una regione di scorrimento nominata, operabile da tastiera, con intestazioni e identità di riga riconoscibili. Provare nomi lunghi, zoom al 200%, tastiera, touch e preferenza di movimento ridotto.
- Eliminare i pattern generici dalla console. Ammessi solo raggruppamenti che aiutano a trovare uno stato, prendere una decisione o associare un controllo alla sua entità. La review cerca griglie di KPI indistinti, badge e icone ornamentali, gradienti, animazioni d’ingresso, intestazioni duplicate, copy riempitivo, elementi promozionali e grafici senza una domanda operativa. L’esito atteso è zero occorrenze nei flussi rivisti.

## Confine fra client e NAS

Il NAS serve HTML, CSS e JavaScript statici con Lighttpd e risponde con dati e operazioni attraverso le interfacce native. Il browser gestisce navigazione, aggiornamenti DOM, filtri locali, formattazione, grafici e preferenze. La console iniziale carica il solo codice necessario, i moduli di dominio vengono richiesti alla prima apertura. Asset locali all’immagine, JavaScript nativo, zero dipendenze runtime aggiuntive, zero chiamate esterne, zero persistenza server per lo stato della vista.

Le letture automatiche sono di competenza della vista attiva. La telemetria di base usa al più una richiesta in corso per scheda, con cadenza normale di 15 s nelle viste che la usano, ripresa se serve e rallentamento ai guasti. Una scheda in background sospende i nuovi poll automatici. Esplora file e le viste senza dipendenza dalla telemetria usano le proprie API quando necessario. Il refresh mostra dati già acquisibili dai percorsi passivi. Frequenze e policy dei campionatori, allarmi storage e protezione termica appartengono al NAS.

Il viewer di sola lettura conserva il percorso PC → snapshot → browser su loopback. La CLI resta il percorso testuale operativo. Qualunque TUI terminale dedicata usa un eseguibile installato sul client e riusa i canali e i permessi esistenti, con parità degli stati rilevanti e senza processo residente aggiuntivo sul NAS. Il piano attuale applica questa architettura alla dashboard web e copre la compatibilità del viewer. [Pubblicatore snapshot](ui/phase4/publish-revival.sh) · [Telemetria nativa](buildroot/package/revival-lan-observer/telemetry-cgi) · [Piano e budget](docs/dashboard-plan.md#budget-e-protocollo-di-misura)
