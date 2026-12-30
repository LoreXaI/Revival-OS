# Esplora file nella proposta 1.91

Il selettore **Posizioni** deriva dalle radici autorizzate per la sessione. Nella radice scelta, la matita consente di scrivere un percorso come `/Attività & foto/2026`. La barra iniziale indica quella posizione. L’icona del cestino apre una conferma con percorso, nome e **Annulla** già selezionato. L’eliminazione è definitiva.

Proposta per [`experimental/dashboard-191`](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58), base candidata `fae71d4`. Riferimento di main `6e61704`. Il confronto riguarda il client web. Servizio, configurazione dei volumi e autorizzazioni restano invariati.

## Funzioni e vincoli

| Operazione | Disponibilità e comportamento |
| --- | --- |
| Scegliere una posizione | `GET /api/files` restituisce le radici. Il client conserva la priorità di `@volume` quando presente. La condivisione principale può già coincidere con il volume. |
| Aprire una cartella | Nome della cartella, percorso a segmenti, freccia verso il livello superiore, percorso scritto o scorciatoia. Le prime 12 cartelle caricate alla radice sostituiscono i due nomi fissi. Le altre restano nell’elenco e sono raggiungibili per percorso. Ricaricando da una sottocartella si ricostruiscono le scorciatoie alla prossima visita della radice. |
| Consultare i contenuti | Griglia iniziale, elenco compatto, filtro per nome sugli elementi caricati. Quando l’elenco è parziale usare **Carica altro**. Nelle colonne strette la griglia mantiene dimensione e data, l’elenco dà precedenza al nome e ai comandi. |
| Creare, rinominare e spostare | Restano disponibili la nuova cartella, le azioni di selezione, il trascinamento con mouse e la scelta della destinazione nella stessa posizione. Il servizio impedisce la sovrascrittura. Per i completati aMule si mantengono le sole destinazioni multimediali approvate dal servizio. |
| Eliminare | Il comando già presente nella barra di selezione è ora raggiungibile anche dalla singola voce e con Canc sulla selezione attiva. Occorrono `writable` e `can_delete`. Un solo POST `/api/files?action=delete` alla conferma invia `share`, `path`, `name`. File, collegamenti e cartelle vuote. Nessuna eliminazione ricorsiva. |
| Accesso revocato | Al rifiuto HTTP 401 o 403 si svuotano posizioni e contenuti. La rilevazione avviene sulla richiesta successiva. Le azioni già inviate restano soggette ai controlli del servizio. |

Il percorso attraversa `web-files-cgi.c`, il broker, `revival-files.c`, `revival-access.c` e `file-operations.c`. Il servizio verifica identità, policy, blocchi del RAID e dello stato, mount ext4 di md0 e accesso effettivo alla directory. La risoluzione confinata rifiuta attraversamenti di mount e collegamenti. Si può eliminare il collegamento stesso. La richiesta identifica il nome al momento dell’operazione, senza un identificatore persistente dell’inode visto all’apertura della conferma.

Restano fuori dal contratto file gli altri mount, le aree private escluse dalle policy, la ricerca ricorsiva, il trasferimento HTTP dei contenuti, la copia e il recupero dal cestino. L’elenco delle radici rappresenta i permessi configurati. Un volume può risultare indisponibile alla successiva apertura. Enumerare mount o provare ogni posizione in anticipo comporterebbe altre letture e aggirerebbe la scelta delle radici operata dal servizio.

## Come riconoscere un supporto USB o eSATA?

**Altri dischi** consente all’amministratore di consultare l’ultimo inventario ricevuto da **Volumi e RAID**. L’apertura legge solo la memoria del browser e mostra data e ora della ricezione. La vista chiusa, il cambio di ruolo e la pausa di sessione rimuovono i dettagli. In assenza di dati si può passare a Volumi e RAID con il collegamento esplicito, che attiva il normale comportamento di quella pagina.

In `storage-layout.c`, `stage_controller` esclude USB dalla classificazione SATA interna. Anche un controller non riconosciuto può dare `internal: false`. Il JSON di `disk_json` non identifica con certezza USB, eSATA o il supporto di sistema. La mappa fisica eSATA è ancora aperta nel dossier di main, `testing/laboratorio.md`. Il getter `knownOtherDisks` della vista di archiviazione restituisce solo modello, dispositivo e capacità delle righe esplicitamente classificate con `internal: false`. Non si usa mai il nome del dispositivo come radice o destinazione. L’assenza di voci non dimostra l’assenza di dispositivi eSATA.

Per aggiungere l’esplorazione servirebbero un tipo di connessione attendibile, l’identificazione del supporto di sistema, una radice pubblicata dal servizio per ogni mount consentito e la verifica dell’identità al riutilizzo dopo rimozione o reinserimento. Eventuali nuovi permessi vanno provati anche in sola lettura, a sessione aperta dopo revoca e con alias verso aree private. Nessuna di queste estensioni è attiva nella proposta.

## Riscontri locali

- Firefox con `python3 -B ui/phase4/test-files.py`. Superati i casi precedenti di paginazione, creazione, conflitto, trascinamento, cartella non vuota e aMule. Aggiunti percorso con caratteri speciali, rifiuto locale di `..`, filtro, cambio vista, annullamento, cancellazione e revoca prima della conferma. Il test di Altri dischi simula il getter disponibile e assente, controlla il cambio di ruolo, la separazione dalle radici e il conteggio invariato delle risorse caricate. Un GET per percorso valido, zero GET per filtro e cambio vista, zero POST all’annullamento.
- Firefox con `python3 -B ui/phase4/test-dashboard-polling.py`. Superati cadenza, sospensione e ruolo limitato ai file. Nessun nuovo timer o servizio. I tre sorgenti della vista passano da 43 944 a 56 907 byte complessivi, prima del confezionamento. I costi fisici su ARM restano da misurare.
- Host Linux con Jansson e directory temporanea vuota. Da `buildroot/full-system/access`, compilare `test-file-operations.c` e `file-operations.c` con `-Wall -Wextra -Werror` e Jansson, poi invocare il binario passando la directory. Superati i controlli nativi di confinamento, permessi, paginazione e mutazioni, inclusa la conservazione del bersaglio esterno di un collegamento.
- Chromium con la stessa fixture e sei voci sintetiche, larghezze 320, 390, 900 e 1440 px. La griglia con tre colonne su desktop, due sul telefono e icone ingrandite rende riconoscibili cartelle, tipi e comandi. L’elenco è più efficace per confrontare date e dimensioni su desktop. Sul telefono le scorciatoie scorrono orizzontalmente. I colori della D sono stati simulati nella fixture isolata. La resa integrata dipende dal tema comune.

Nessun accesso al NAS o a dati reali. Le prove isolate non qualificano il percorso completo delle credenziali, della revoca e del mount su ARM926 o TS-419P+. Per tornare alla vista precedente ripristinare insieme i tre asset e il test della base, quindi rigenerare gli asset della dashboard. Nessuna migrazione dei dati.
