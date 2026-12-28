# Changelog di Revival OS

## 1.91 in preparazione · 27 dicembre 2026

Prima raccolta delle modifiche rispetto alla [stabile 1.90](testing/v1.90.md). Il ramo `candidate/1.91` riporta ancora `1.91-rc1`. I tag di anteprima fotografano revisioni precedenti. Per la versione attuale fanno fede i [sorgenti e le verifiche di P4](testing/p4.md). La pubblicazione di un nuovo aggiornamento installabile resta da qualificare.

### Dopo la composizione 96

- **[Dashboard 1.91](testing/console-191.md)**. I sorgenti integrano le nuove viste, il modello locale delle risorse e la guida alle baie. Il frontale SVG riproduce sul PC una prova importata.
- **[Identifica disco](testing/console-191.md#quale-comportamento-e-previsto-dopo-la-qualifica)**. Scelto il LED verde di attività per i dischi installati. Dopo la qualifica fisica, il comando è previsto immediato per un disco attivo e con conferma esplicita per un disco in standby. Per un vano vuoto basta il frontale grafico. Il pilotaggio dei LED rossi è rinviato alla gestione hardware e allarmi.
- **[Magnet in Download Station](testing/rtorrent.md#richieste-dei-magnet-nella-candidata-191)**. rTorrent raggruppa le richieste in chiaro e limita quelle simultanee con i peer meno compatibili. La lettura MSE gestisce anche un bitfield frammentato. Le due modalità sono verificate con peer controllati in ARM926. Sul TS-419P+ l’operatore ha osservato metadati in pochi secondi e l’avvio del download. Il trasporto dei metadati usato sul NAS è rimasto indeterminato.
- **[Annulla download](flows/torrent-update.md#come-si-eliminano-i-file-di-un-download-incompleto)**. Per i nuovi download incompleti puoi eliminare con conferma i file creati dalla sessione. **Rimuovi dalla coda** conserva i dati. Il pannello di riuso distingue file locali e dati validi. L’operatore ha confermato il pulsante nel [collaudo della candidata sul NAS](testing/rtorrent.md#collaudo-funzionale-della-candidata-sul-nas).
- **[Avvio di aMule](domains/applications.md#amule-327)**. Un normale rinnovo della protezione del volume può accompagnare l’avvio già autorizzato. Download Station mostra quando la protezione impedisce l’avvio e il log distingue la fase e il motivo del rifiuto.
- **[Link eD2k in aMule](domains/applications.md#amule-327)**. L’esito di **Aggiungi** resta accanto al campo. Il gateway può riconoscere un duplicato tra i condivisi dopo il rifiuto del motore.
- **[Percorso verso l’uso quotidiano](testing/p4.md#come-si-passa-dalla-96-alla-191-consolidata)**. La p1 con la nuova libtorrent è stata installata sul NAS con l’aggiornamento ordinario per il collaudo rTorrent. Le altre verifiche della candidata seguono il piano di P4.

### Candidata 96 sul TS-419P+

- **Ethernet.** Il supervisore recupera la portante con DHCP o indirizzo statico. Al cambio di indirizzo, Samba e NFS possono tornare in ascolto sul nuovo IP dopo la verifica delle autorizzazioni e del volume. Sul TS-419P+ l’operatore ha confermato il [recupero dell’IP senza riavvio dopo il distacco e il reinserimento del cavo](testing/p4.md#il-nas-recupera-lindirizzo-ip-dopo-aver-ricollegato-il-cavo). La prova con cambio IP e nuove connessioni Samba e NFS è stata eseguita in ARM926.
- **Driver.** H3 riabilita le interruzioni solo quando Linux accetta il completamento NAPI. La correzione rispetta il contratto del kernel. Nessun guadagno di velocità attribuito al cambiamento.
- **Dischi.** Il DTB SATA-01B configura i pin del controller integrato. La supervisione recupera un risveglio attraverso una risposta ATA incerta entro 75 secondi, a identità invariata. Il nuovo modulo ext4 segnala l’arresto forzato anche con zero errori storici. La protezione sospende P2P, indicizzazione e manutenzione.
- **Aggiornamento.** Installata la p1 firmata dal soccorso in RAM sulla stessa USB. GPT e p2 invariate. [Avvio verificato, distinta, prove e limiti](testing/p4.md#quale-versione-e-avviata-sul-nas).

Il limite SMB da 1 MiB resta in qualifica separata. Il riciclo TX e R1 RX restano nel laboratorio. La candidata non contiene sonde o selettori ETH-06.

### Novità

- **Dischi e volumi.** La [dashboard](domains/dashboard.md#dischi-e-volumi) riunisce dischi, baie e RAID. Mostra le porte SATA riconosciute, i dati SMART disponibili e l’avanzamento della ricostruzione. Al primo accesso guida la configurazione iniziale.
- **Recupero e manutenzione.** All’avvio il NAS può recuperare volumi MD registrati e completi dopo i controlli di identità e protezione. La vista Manutenzione mostra il carico e la velocità MD osservata. La pianificazione distingue i volumi gestiti.
- **Aree private facoltative.** È possibile pubblicare via SMB un’[area riservata a un gruppo](testing/private-areas.md). L’abilitazione è esplicita. Per un’area personale occorre un gruppo con un solo membro.
- **Download Station.** Con [Aggiungi](flows/torrent-update.md) la ricerca dei metadati prosegue anche a pagina chiusa. Per i nuovi magnet con avvio richiesto e destinazione libera, il download parte al termine della ricerca. Le sovrapposizioni richiedono una scelta. I magnet precedenti senza richiesta di avvio restano fermi.
- **Samba cifrato.** Sui sistemi r5 idonei con CESA abilitato, [S1](testing/samba-s1.md) si seleziona all’avvio. Resta disponibile il ritorno esplicito a S0.

### Bug risolti

| Sintomo | Correzione nella candidata | Verifica |
|---|---|---|
| Un magnet restava senza nome mentre un file torrent partiva | Le nuove cartelle temporanee sono private e attraversabili dal proprietario. **Riprova ricerca** può riparare la sola cartella vuota riconosciuta. | [NAS e ARM926](testing/rtorrent.md) |
| Con alcuni peer la ricerca poteva fermarsi anche con permessi corretti | libtorrent consuma il bitfield già completo prima di attendere altri dati. | [Riproduzione ARM926](testing/rtorrent.md) |
| Un avvio automatico interrotto molto presto lasciava rTorrent fermo senza richiesta di recupero | Il percorso S53 gestisce il recupero limitato anche prima della prima conferma di disponibilità. Un arresto manuale conserva il proprio significato. | [Prove di avvio e limiti](testing/p4.md#avvio-di-rtorrent) |
| Il riepilogo Samba poteva contraddire i gruppi | Utenti e gruppi mostra il diritto effettivo sulla condivisione principale e conserva separatamente la regola da modificare. | [ARM926 e NAS](testing/accounts.md) |
| Gruppi ritirati potevano esaurire lo spazio dei gruppi attivi | Le prenotazioni persistenti dei GID sono separate dai gruppi Linux attivi. Gli identificativi ritirati restano protetti dal riuso. | [Controlli r5](testing/samba-s1.md) |
| Un campione in attesa di valutazione poteva sembrare già elaborato | Ricevute e recupero distinguono consegna, valutazione e contesa. La revisione della decisione conserva anche i blocchi intermedi per classe di servizio. | [Consegna iniziale](testing/sys-01-functional.md) e [revisione P4](testing/p4.md) |

### Prestazioni e affidabilità

- La cifratura delle risposte SMB idonee usa il percorso diretto CESA e riutilizza il socket per il singolo messaggio.
- La telemetria HTTPS usa una CGI in C. Il supervisore web reagisce agli eventi e mantiene il controllo periodico. Discovery verifica i listener SMB con un lettore nativo.
- La lettura termica riutilizza le informazioni già disponibili. Per due membri ATA sincronizzati il campionatore C mantiene la protezione standby di `smartctl`. Le altre configurazioni conservano il percorso di compatibilità.
- La manutenzione ricontrolla identità e protezioni dopo la misura del carico. I pacchetti compatibili possono indicare una classe di esecuzione in background.

### Limiti aperti

La [misura di riposo](testing/p4.md#misura-di-riposo) riguarda un’unica finestra di cinque minuti per configurazione. Restano aperte la coerenza SD1, la copia Linux da 4.097 MiB, la segnalazione Windows da 4 GB e la continuità video durante il completamento di aMule. Anche eSATA, identificazione delle baie e LED richiedono riscontri dedicati. Non è ancora disponibile una stima del beneficio sotto quei carichi.
