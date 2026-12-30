# Dashboard 1.91 · confronto dei due censimenti

Sul ramo [`experimental/dashboard-191`](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58) l'interfaccia copre 34 indirizzi espliciti, più gli approfondimenti per baia e i domini che il catalogo rende disponibili. La base locale è `fae71d4`. Rispetto ad `a10ad8e`, usato per il secondo censimento, cambiano solo due pagine wiki. La versione installata sul NAS resta fuori da questa prova.

## Che cosa ha anticipato il gruppo?

**9 riscontri diretti, 2 parziali e 13 integrazioni** sui 24 punti. Il confronto riguarda la scoperta del problema prima di ricevere le indicazioni specifiche. Alcuni obiettivi erano già nel mandato. È una lettura qualitativa del lavoro di gruppo, senza isolamento sperimentale dei partecipanti. Non è una percentuale di efficacia del Metodo 1.1.

Il primo riscontro usa il [censimento delle pagine](dashboard-inventory-191.md) a `a08d148`, le comunicazioni degli specialisti su file e storage e le consegne `e67d4dc` e `5450c48`. Per i punti parziali il dettaglio decisivo è arrivato con il confronto. Le correzioni successive non danno credito retroattivo.

| N. | Riscontro iniziale | Risultato nel ramo e limite |
|---|---|---|
| 1 | Diretto | [Elimina](dashboard-files-191.md) esisteva. Il cestino è raggiungibile dalla singola voce autorizzata. La prova copre annullamento, file, cartella non vuota e revoca. Non ricostruisce il motivo della vecchia sessione sul NAS. |
| 2 | Diretto | L'API accetta radici autorizzate sotto Dati su md0. Altri dischi elenca l'inventario già ricevuto. Un secondo mount non concede accesso. |
| 3 | Diretto | Le scorciatoie derivano dalle directory restituite. Filtro locale, percorso relativo alla radice, elenco e griglia. |
| 4 | Diretto | [Baia 3](dashboard-storage-191.md) raggiungibile fino al controllo. Con Dati già gestito, la politica blocca il disco singolo. Creare un array aggiuntivo ha requisiti differenti. |
| 5 | Parziale | I tre modi erano nel censimento. Dopo il confronto abbiamo distinto preparazione, registrazione del principale e registro aggiuntivo, inclusi partizione e metadati MD. |
| 6 | Diretto | In Gestione RAID, Operazioni non disponibili spiega i motivi restituiti per le preparazioni. Il controller omette alcuni profili. Il client non può determinarne la ragione. |
| 7 | Integrazione | La base riportava già l'errore del controller, con valori in byte. La nuova vista confronta i numeri nella stessa unità, evidenzia la fase di interruzione conosciuta e traduce altri impedimenti. |
| 8 | Integrazione | [reset](../buildroot/full-system/network-change.c) elimina il profilo statico salvato, sincronizza lo stato e rifiuta prove attive. Il [CGI](../buildroot/package/revival-lan-observer/management-cgi.c) non lo espone. Servono un percorso di riconnessione provato e una verifica di quando cambia l'indirizzo. |
| 9 | Integrazione | [carrier_changes](../buildroot/full-system/network-carrier) conta variazioni, incluse le risalite. Non costituisce un conteggio delle sole disconnessioni. Mancano questi dati nella risposta della pagina. |
| 10 | Integrazione | SMART mostra tentativi, acquisizioni, rinvii, sonde di alimentazione ed errori del timer quando pubblicati. |
| 11 | Integrazione | Contabilità del monitor in tick e frequenza. Separata dall'utilizzo istantaneo della CPU. |
| 12 | Integrazione | Tabella RAID con membri SMART falliti anche se il valore è zero. Dati assenti distinti da zero. |
| 13 | Integrazione | Generazione ed età della valutazione quando la telemetria consente il calcolo. Nessuna lettura dei file di transazione. |
| 14 | Integrazione | Soglia di ritardo da overdue_at. Avvio del servizio e lancio manuale di un controllo specifico restano distinti. |
| 15 | Integrazione | Sensori, giri e profilo disponibili. Servono stato del comando, riscontro del PIC e motivo del ripiego dal [controllore](../buildroot/thermal-autonomy/stable/thermal-checkpoint.sh). |
| 16 | Diretto | [Permessi per persona](dashboard-rights-191.md) incrocia identità, gruppi e cartelle superiori. Non certifica un'apertura reale né traduce SMB in autorizzazioni SFTP o NFS. |
| 17 | Parziale | Identificato il vincolo per file e Samba. Da estendere il contratto di selezione e isolamento degli altri servizi per volume. |
| 18 | Integrazione | Il [profilo NFS](../buildroot/full-system/config/adapters/nfs) prevede client in lettura e scrittura sull'export ordinario. La configurazione multipla richiede una nuova gestione del servizio. |
| 19 | Diretto | [La pagina di aMule](../apps/amule/web/revival-app.js) usa già ports e status. Ascolto locale e raggiungibilità esterna restano distinti. |
| 20 | Integrazione | Indicizzazione manuale disponibile in Media. Il suggerimento dopo uno spostamento richiede una destinazione riconosciuta nel catalogo. Nessun osservatore aggiunto. |
| 21 | Integrazione | [adopt](../buildroot/full-system/config/revivalctl.c) è riservato alla CLI, verifica la revisione e cancella previous e pending. La vista conserva valori effettivi divergenti e segnalazione di applicazione interrotta. Serve un confronto confermabile prima di esporre la scrittura. |
| 22 | Diretto | Versione kernel, immagini attiva, candidata e di ritorno e controllo Samba se forniti. Manca una distinta completa per NOR, p1, p2 e moduli. Ripristino pacchetto separato. |
| 23 | Integrazione | [Rapporto locale](dashboard-report-191.md) con anteprima e lista positiva di valori. Il JSON esclude log, testo libero e identificativi. Un archivio generale per l'assistenza resta da progettare. |
| 24 | Diretto | Ragioni contestuali per storage e file. Le risorse riservate restano escluse. Le azioni e le cause che il server omette restano sconosciute. |

Ulteriori lacune riscontrate dal gruppo riguardano il collegamento LCD prima del catalogo, il ritorno alla pagina Hardware, le app fuori dal riepilogo Servizi e il rischio di usare la posizione di un disco dopo il cambio di identità. Il primo accesso a Hardware offre Altre impostazioni fino alla lettura del catalogo. Le viste di configurazione conoscono la pagina di provenienza. Il menu dei servizi riusa le pagine installate.

## Quanto del modello comune esiste già?

Il browser ricostruisce relazioni per la vista attiva. Le osservazioni non sono tutte contemporanee. Non esiste una chiamata di sincronizzazione generale.

| Momento | Collegamento verificabile | Incertezza da conservare |
|---|---|---|
| Panoramica | [observedStorage e resourceSlots](../ui/phase4/observer.js) filtrano il supporto di sistema, osservazioni vecchie, identità duplicate e assegnazioni in conflitto. Confrontano dati di posizione espliciti con lo stato delle baie. | Il [produttore nativo](../buildroot/full-system/storage-health-native/health.c) pubblica bay nullo e ata_port. Il numero ataN e la lettera sdX non sono posizioni fisiche. Al primo ingresso il frontale indica il conteggio e le temperature disponibili. |
| Dopo Volumi e RAID | [bayModel](../ui/phase4/view-storage-recovery.js) arricchisce i dati del controller con smart_identity. Il numero SATA è riutilizzabile solo con identità e porta coincidenti. Le partizioni dei membri provengono dallo stesso inventario. UUID array, registro e mount verificato collegano volume, spazio, accesso e servizi associati. | Una porta SATA non dimostra l'etichetta della baia. Un array senza elenco completo dei membri conserva l'indicazione parziale. Le dipendenze pubblicate non attestano che il servizio sia in esecuzione. |
| Esplora file | Le radici sono le sole risposte di /api/files. L'inventario precedente, con ora, è separato e disponibile su richiesta all'amministratore. | internal=false comprende dispositivi non riconosciuti e può includere quello di sistema. USB ed eSATA richiedono trasporto, identità filesystem, mount e radice autorizzata. Nessuna esplorazione arbitraria di /dev o /mnt. |
| Permessi | Il browser usa le tre risposte già lette dalla vista. Uscendo, cancella selezione e risultati. | Un elenco di concessioni non dimostra accessibilità attraverso ogni antenato, protocollo o sessione già aperta. |
| Dopo una modifica | Si riutilizzano revisione, invalidazione dell'inventario e riletture già previste dalle pagine. Il server ricontrolla ogni operazione. | Le altre schede del browser non ricevono notifiche immediate. Non è garantita una fotografia atomica del sistema. |

Per aggiungere un volume indipendente occorre prima qualificare registrazione, identità persistente e ritorno al riavvio. Poi serve una radice autorizzata comune a file e protocolli, con revoca, percorsi alternativi e aree private coperti su ARM e sul NAS. La sequenza conclusiva è disco libero, SMART, piano, preparazione, montaggio, pubblicazione, assegnazione e verifica da una seconda identità. In questa campagna il controllo della terza unità si arresta al piano non ammesso. La pubblicazione e le autorizzazioni sono state esercitate sul primario, in una prova distinta.
