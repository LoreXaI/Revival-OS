# Dalla prova alla decisione

Il [registro delle campagne](laboratorio.md) distingue i risultati ottenuti sul TS-419P+ dalle ipotesi da verificare. Per sapere quali funzioni sono disponibili nella versione distribuita, consultare la [qualifica della 1.90](v1.90.md).

## Quanto metodo serve?

**Metodo Revival 1.1.** Chi interviene sceglie in autonomia il percorso più breve che copre gli effetti della modifica. Non occorre dichiarare o far approvare il livello. Se cambia il rischio, adeguare le verifiche ancora necessarie e conservare quelle valide. Restano fermi i permessi, le protezioni e i controlli obbligatori del componente.

| Percorso | Quando basta | Come chiudere |
|---|---|---|
| L0 · Forma | Testo, link o stile senza variazioni di comportamento | Correggere e verificare la resa interessata, compresa l'accessibilità pertinente. |
| L1 · Difetto locale | Causa nota, effetto circoscritto, contratti invariati | Riprodurre o identificare il caso, correggere e verificare il caso originale e la regressione pertinente. |
| L2 · Indagine o funzione | Requisito nuovo, causa incerta, ottimizzazione o confronto prestazionale | Usare le parti pertinenti del metodo seguente. Definire cosa distingue successo, regressione ed esito incerto. |
| L3 · Impatto critico | Cambiano garanzie su dati, accessi, avvio, recupero, driver o contratti fra componenti con conseguenze rilevanti | Aggiungere verifica dei consumatori, casi di guasto, compatibilità, rientro e revisione proporzionata al rischio. |

**Per L0 e L1 ci si può fermare qui.** Quando possibile correggere e verificare nello stesso turno. Per il [contrasto dei controlli durante il cambio di tema](https://github.com/LoreXaI/Revival-OS/commit/d1c80bb7e5c5f7a082fc2d3399756f793a9014d0) basta esaminare la resa negli stati interessati. Un doppio invio di un filtro locale a causa nota richiede di verificare che una singola azione produca una sola richiesta e che l’azione successiva funzioni. Di norma non servono piano, indagine storica estesa, delega, simulazione o dossier aggiuntivo.

Anche una riga può cambiare chi accede ai dati, cosa persiste o quale operazione è autorizzata. Se un pulsante permette di formattare un disco accanto a un RAID attivo, verificare l’identità del bersaglio e il rifiuto lato servizio per i membri protetti. Per L2 e L3 scegliere fra le indicazioni seguenti quelle che riguardano il caso.

## Prima di scrivere una patch

Partire dal risultato che interessa a chi usa il NAS. Una richiesta come «usa il DMA» contiene già una soluzione possibile. La domanda verificabile può essere «durante il controllo di parità, quanto lavoro conclude il lettore entro mezzo secondo e con quale latenza?». Anche mantenere il codice esistente è un esito utile.

Usare il piano, il messaggio di presa in carico o il dossier già aperto. Le domande seguenti orientano la scelta della prova. Se la risposta è già documentata basta collegarla.

| Domanda | Risposta attesa |
|---|---|
| Che cosa deve cambiare? | Caso d'uso, esito visibile e condizione da preservare anche in errore. |
| Che cosa accade oggi? | Versione, percorso effettivo, migliore alternativa già disponibile ed evidenza riutilizzabile. |
| Che cosa potrebbe smentirci? | Ipotesi concorrenti, osservazione che le distingue e limite della prova. |
| Come decidere se il risultato conferma, smentisce o lascia il dubbio? | Scelta per ciascun esito, criterio di arresto e dato che giustificherebbe una riapertura. |

### Verificare che il mandato sia coerente

Tradurre il requisito in un caso osservabile con attore, stato iniziale, azione, risultato e comportamento in caso di rifiuto. Individuare ipotesi nascoste, casi incompatibili e ciò che resta fuori dal mandato. Risolvere i dubbi tecnici tramite sorgenti e prove. Chiedere una scelta solo quando rimangono alternative sostanziali che spettano all'utente.

Prima di distribuire il lavoro verificare le dipendenze. Ogni attività deve servire un obiettivo, un vincolo o una verifica necessaria. Per esempio, un confronto fra servizi in RAM che richiede dischi attivi va riesaminato per distinguere una protezione indispensabile da una condizione ereditata. Conservare il vincolo fino alla verifica della sua funzione. Separare le attività indipendenti, parallelizzandole solo quando il guadagno supera il coordinamento e non altera il banco.

Per una funzione con più esiti riusare gli identificativi già presenti nel piano. Collegare ciascun obiettivo al punto di implementazione e alla prova che può confermarlo. Per esempio, preparare un disco, montarlo e ritrovarlo dopo il riavvio sono tre esiti distinti. Una prova di formattazione copre solo il primo.

### Seguire il lavoro fino a chi ne beneficia

1. Consultare il [registro](laboratorio.md) nella revisione verificata di `main`, poi la wiki, i sorgenti e le modifiche locali del ramo. Distinguere il tag distribuito, la candidata, la variante in prova e il binario effettivamente avviato. Se la pagina manca nel checkout, leggerla con `git show <sha-main>:wiki/docs/testing/metodo-laboratorio.md` dalla radice, senza cambiare ramo. Indicare il riferimento disponibile se si lavora offline.
2. Partire sia dall'azione dell'utente sia dall'effetto atteso. Far incontrare le due ricostruzioni verificando chiamanti, autorizzazioni, configurazione risolta, implementazione selezionata, ripiego, completamento e consumatore. Per una funzione nascosta controllare anche la condizione che abilita il comando. Per un'ottimizzazione distinguere lavoro eseguito, già evitato e ancora ignoto. Se il carico salta il ramo, cambiare caso di prova o archiviare l'ipotesi.
3. Cercare prima nel progetto e nei dati già raccolti. Controllare le primitive Linux, le opzioni della build e gli strumenti già distribuiti. Per un limite dubbio o una nuova dipendenza risalire dal simbolo alla storia Git, alla documentazione della versione, alle discussioni dei manutentori, alle patch accettate, corrette o ritirate. Confrontare, se utile, distribuzioni, firmware del produttore e sistemi simili. Conservare il riferimento preciso e spiegare quale prerequisito coincide o manca su Revival. Una segnalazione suggerisce una prova. Per riusare codice verificare anche licenza, dipendenze e provenienza.
4. Confrontare il comportamento attuale, la migliore via nativa applicabile e la modifica più piccola che colma la lacuna. Chiedersi se si può eliminare il lavoro, riusare un risultato ancora valido o raggruppare operazioni prima di accelerarle. Per ogni riuso identificare proprietario, durata, invalidazione e comportamento in errore. Per ogni raggruppamento controllare ordine, coda finale e latenza. Separare correzioni funzionali, ottimizzazioni e strumenti diagnostici.

Fermare la ricerca quando il dato mancante si può ottenere solo provando. Se tutti gli esiti portano alla stessa scelta, evitare la prova facoltativa. Restano obbligatori i controlli di integrità, protezione, rilascio e recupero pertinenti.

### Quando basta verificare lo stato?

Prima di modificare il sistema, verificare se lo stato desiderato è già raggiunto, quando la verifica è sicura e utile. Se una lettura affidabile garantisce lo stesso risultato fino al momento dell’uso, evitare scritture, acquisizioni di lock e transizioni superflue. Non aggiungere una lettura che provoca effetti collaterali o duplica un controllo già svolto atomicamente dal sistema.

Verificare anche la funzione del comando. Un selettore già impostato può richiedere soltanto una rilettura. Se un altro processo può cambiarlo prima dell’uso, conservare la sincronizzazione necessaria. Un valore uguale non attesta da solo proprietà esclusiva, persistenza o completamento. Per esempio, rileggere il dato dalla cache non sostituisce un `fsync` richiesto. Se una scrittura precedente ha avuto esito incerto, verificare lo stato effettivo e mantenere il recupero finché il rilascio è confermato.

### Scegliere la prova che distingue le alternative

Una riproduzione dimostra che un meccanismo può causare il sintomo. Per attribuirgli l’episodio osservato occorre localizzare la prima fase che si è interrotta. Nei [due casi magnet di rTorrent](https://github.com/LoreXaI/Revival-OS/blob/4a1a5f817c3cb475c91e356016b69c5ff37f8144/wiki/docs/testing/rtorrent.md), il lettore poteva attendere dati già ricevuti. Sul NAS la cartella inaccessibile impediva di aprire il file dei metadati ancora prima dello scambio. Tenere separati i casi di regressione.

- Prima di misurare di nuovo, verificare se bastano un ricalcolo delle tracce, la lettura del sorgente o un caso minimo che fallisce sulla base. Per riusare una prova confrontare le dipendenze che ne determinano l'esito. Ripetere solo i controlli invalidati e quelli richiesti dal protocollo.
- Sotto contesa simulare anche il caso contrario. Due letture normali agli estremi possono nascondere un blocco intermedio. Introdurre fra le letture un cambiamento, un errore o un riavvio e controllare la decisione presa da chi agisce. Distinguere richiesta, esecuzione, pubblicazione, valutazione e applicazione. Nella [prova di disarmo durante l’attesa](https://github.com/LoreXaI/Revival-OS/blob/907ded8e293361b432e8e4749ccc7024f9422d8b/wiki/docs/testing/sys-01-functional.md) il controllo finale respingeva una richiesta ormai superata. Verificare anche la validità della decisione nel punto in cui il servizio la usa. Verificare l'età della misura originale anche quando cambia la generazione della cache.
- Per le prestazioni stimare prima il massimo recuperabile da frequenza e costo eliminabile. Separare CPU, attesa, attività autonoma e sovrapposizioni. Sul singolo core contare anche processi figli, copie, chiamate di sistema, risvegli e interruzioni. Verificare che un risparmio conservi lo stesso lavoro utile e le stesse protezioni.
- Se il rischio principale riguarda la misura, qualificare prima il banco. Confrontare il riferimento con sé stesso quando serve stimare il rumore. Distinguere il minimo beneficio utile dalla sensibilità disponibile. Controllare durata, costo e perdite delle sonde, identificazione del flusso e allineamento degli orologi. Per ogni limite temporale individuare il rischio coperto, l’inizio e la fine dell’intervallo. In caso di arresto conservare fase, condizione osservata e parti rimaste senza verifica. Se manca il motivo preciso, dichiararlo ignoto.

## Quale prova serve?

| Domanda | Ambiente e ingresso | Cosa si può concludere |
|---|---|---|
| Un servizio riparte con lo stesso stato dopo un aggiornamento? | [QEMU ARM926](index.md), immagini identificate, stato di prova e percorso di ritorno | Si controllano comportamento software e integrità del disco virtuale. Periferiche e avvio dalla NOR richiedono una verifica fisica. |
| Quante operazioni arrivano ai due dischi? | [Ponte QK-01](https://github.com/LoreXaI/Revival-OS/tree/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/tools/kirkwood-sim/qk01), richieste del guest dopo Linux MD | Il simulatore riceve una traccia per membro. Replicare ancora le operazioni RAID falserebbe il conteggio. Confrontare richieste, settori, flush, FUA, completamenti e residui. |
| Il cambio di politica può ripagare il suo costo? | [Simulatore e dataset](https://github.com/LoreXaI/Revival-OS/tree/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/dataset) e [ricerca sulle politiche](https://github.com/LoreXaI/Revival-OS/tree/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy) | Confrontare prima il controllo, il miglior profilo fisso e la scelta ideale a esiti noti. Se il margine è insufficiente, conservare l'esito negativo. |
| Chi esegue il lavoro e quale servizio ne beneficia? | [Banco fisico](performance.md), versioni identificate, carico ripetuto e digest | Un conteggio IRQ da solo non identifica il provider. Separare le prove diagnostiche dalle misure di costo e annotare i campi ignoti. |

## Dopo il primo risultato funzionante

Prima di ampliare il banco riesaminare una volta il percorso completo. Quale lavoro viene ripetuto a ogni richiesta, a ogni campione o anche a riposo? Quale parte si può evitare usando ciò che il sistema conosce già? Verificare anche i chiamanti e il consumatore finale. Una copia eliminata in una funzione può ricomparire subito dopo. Due controlli simili possono proteggere da errori diversi.

Se emerge una semplificazione concreta, conservare come confronto la versione funzionante, isolare la modifica e verificare lo stesso caso normale e il caso avverso che tutela l'invariante. Quando il vantaggio massimo è trascurabile o l'effetto non si distingue dal rumore, descrivere il limite e chiudere la valutazione con le prove disponibili.

### Dall’evidenza all’intervento minimo

Per un costo ricorrente significativo, spiegare perché il chiamante sostiene quel lavoro. Che cosa si può eliminare, riusare o aggregare? Una primitiva esistente può bastare quando il chiamante richiede meno garanzie della funzione generica. Per esempio, confrontando due pagine intere allineate può servire la sola uguaglianza. Cercare precedenti anche in altri sottosistemi e verificare le istruzioni prodotte se contano architettura, configurazione o compilatore.

Nel dossier in uso indicare il punto della modifica minima, il massimo recuperabile sul servizio e la prova meno costosa che potrebbe smentire il vantaggio. Se si rinvia, conservare il motivo e la condizione di ripresa nel [registro pertinente](opportunita.md). Nessuna nuova scheda o procedura per L0 e L1.

## Come condurre e chiudere il confronto

Se lavorano più gruppi, condividere il caso e i vincoli. Se ci sono valutazioni indipendenti, confrontarle prima della sintesi. Nei confronti ciechi tenere separate previsioni e osservazioni fino alla consegna prevista. Segnalare subito un rischio operativo. Usare un unico piano e identificare il responsabile di ciascuna consegna.

Usare la combinazione più semplice di ambienti che risponde alla domanda. Sul computer di sviluppo isolare la logica con casi sintetici e regressioni. Nel guest verificare anche errore, ritorno e persistenza quando pertinenti. Nel simulatore usare profili supportati, dichiarare le lacune e congelare ipotesi e previsioni prima del riscontro indipendente. Sul NAS un solo responsabile autorizzato gestisce accessi, client di misura, carico e rientro. Gli altri lavorano su copie isolate compatibili con la quiete del banco. Raggruppare le prove compatibili nello stesso avvio conservando riferimenti separabili.

Per i confronti prestazionali fissare prima unità indipendente, ordine, soglie motivate, condizioni di esclusione e ripresa. Cinque trasferimenti consecutivi nella stessa sessione descrivono anche il regime, ma non equivalgono a cinque sessioni indipendenti. Bilanciare gli ordini quando la deriva può cambiare il verdetto. Misurare effetto locale, servizio reso, costo globale e progresso dei concorrenti separatamente.

Se una prova si interrompe, distinguere mancato avvio del carico, interruzione sotto carico e verifica finale incompleta. Conservare ciò che resta dimostrato, rispettare i veti e verificare il rientro. Se il protocollo prevede un’autorizzazione monouso, annotare separatamente se è stata consumata, anche in assenza di carico. In caso di dubbio indicare lo stato come ignoto e non riutilizzarla.

Per il confronto primario riusare solo unità complete ammesse dal piano. Un file integro può dimostrare l’integrità del trasferimento anche se la sessione è esclusa dal confronto. Separare le analisi supplementari. Documentare le modifiche al protocollo prima della ripresa, senza cambiare retroattivamente il verdetto. Un'anomalia sospende le conclusioni che dipendono da essa. Il resto del lavoro indipendente può continuare.

Prima di modificare il modello, confrontare atteso e osservato con unità e segno, registrare inversioni e distinguere errore di misura, ipotesi sbagliata e fenomeno mancante. Se manca un evento decisivo, valutare la minima osservazione necessaria nel perimetro autorizzato. Conservare il confronto originale e verificare l'eventuale nuova taratura su sessioni indipendenti.

Nel resoconto esistente indicare **decisione, prova, limite e condizione di riapertura**. Per una regressione conservare il caso che falliva. Per un miglioramento indicare anche chi ne paga il costo. Se una scoperta non cambia la decisione corrente, collegarla al lavoro pertinente senza estendere automaticamente la campagna.

### Come decidere se adottare una modifica?

Scegliere prima delle misure integrate una via di accettazione e dichiarare cosa produrrebbe un esito negativo o incerto. Basta una via motivata se restano garantite integrità, correttezza, disponibilità, protezioni e recupero.

| Via | Beneficio da misurare | Cosa proteggere |
|---|---|---|
| Prestazioni | Più lavoro utile per unità di tempo | CPU, reattività, integrità |
| Efficienza | Meno lavoro CPU o I/O per lo stesso servizio | Banda, avvio, latenze di coda, memoria |
| Qualità del servizio | Maggiore continuità o reattività | Costo complessivo proporzionato e progresso di ogni servizio |

Fissare unità, riferimento, ordini e tolleranze in base alla ripetibilità di **ciascuna metrica** e alle conseguenze per l’utente. L’escursione della banda non misura quella degli interrupt. Due contatori dello stesso fenomeno valgono come riscontro incrociato. L’assenza di una differenza evidente lascia aperta l’equivalenza finché manca una verifica entro la tolleranza. Verificare anche dove si trasferisce il costo. Una regressione operativa grave e ripetibile richiede una decisione esplicita prima della promozione.

Distinguere i rischi per dati e recupero dai limiti di confrontabilità e dalla diagnostica accessoria. Includere nei tempi preparazione, dose utile, drenaggio e ripristino. Se le protezioni sono garantite, completare le attività indipendenti e classificare a posteriori i campioni tardivi. Conservare il verdetto originale quando cambia l’obiettivo e datare la nuova decisione con perimetro e motivazione.

### Prima di dichiarare concluso il lavoro

Rileggere la richiesta originale e le variazioni concordate. Verificare nei due sensi quali prove coprono ciascun requisito e a quale requisito o vincolo risponde ciascuna modifica. Se manca un controllo pertinente ed è eseguibile nel mandato, completarlo. Per esempio, aver qualificato la CGI copre il relativo obiettivo. Per chiudere la campagna Ethernet verificare anche gli altri obiettivi concordati.

Quando ci sono più obiettivi usare il registro esistente. Conservare i suoi stati se equivalenti. **Completato** indica esito dimostrato nel perimetro richiesto. **Parziale** identifica la copertura mancante. **Escluso** richiede una motivazione verificabile. **Differito** conserva la condizione di ripresa. **Bloccato** identifica la dipendenza concreta. Una variante scartata può chiudere una domanda di ricerca. Un requisito ancora richiesto e insoddisfatto resta visibile. Riaprire un esito chiuso solo se cambia una premessa rilevante.

## Cosa conservare

Per ogni campagna registrare la domanda, il responsabile, la revisione del codice, la configurazione risolta e l'identità delle immagini. Specificare unità, durata, orologio, carico concorrente, ordine, controlli, soglie e condizioni di arresto. Usare un nuovo identificativo per ogni ripetizione. Conservare il tentativo precedente con la ragione dell'interruzione e l'elenco delle finestre non avviate.

**Selezionare le metriche durante la riduzione.** Quando lo strumento acquisisce già una sorgente diagnostica per intero e conservarla ha un costo trascurabile, salvare nel deposito privato il contenuto originale anonimizzato in forma strutturata. Mantenere intestazioni, valori, unità e istanti di lettura associati alla finestra. Separare i dati grezzi dalle trasformazioni versionate e dai risultati derivati. Documentare eventuali omissioni per riservatezza, costo o lettura parziale. La regola non richiede nuove sonde, accessi o scritture durante la misura.

In ETH-06, per esempio, conservare tutte le sezioni di `/proc/net/snmp` e `/proc/net/netstat` già lette ai due bordi permette di riesaminare anche `Ip` e `IpExt` quando cambia la domanda. Prima di calcolare i delta verificare che le letture coprano la stessa finestra nello stesso avvio e spazio dei nomi di rete. La sola apertura dei file non garantisce di aver acquisito entrambi i gruppi di contatori.

Per il [contratto K5](https://github.com/LoreXaI/Revival-OS/tree/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/contracts/k5-v1) tenere separati dati di sviluppo, validazione e riserva. Una nuova esportazione delle stesse finestre sostituisce la precedente nel confronto. Non sommare due volte le osservazioni. I dati esclusi dalla taratura restano tali anche quando entrano in un nuovo indice.

Per le [prove Ethernet](https://github.com/LoreXaI/Revival-OS/tree/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation) distinguere le correzioni valutate sul driver Linux originale dalla serie integrata in Revival. Le varianti U partono dall'originale. Le guardie H si applicano alla serie C. Sovrapporre le due serie vanificherebbe il confronto. Conservare la provenienza e la base di ogni patch anche quando resta sperimentale.

## Dove depositare le prove

La wiki di `main` raccoglie le decisioni consolidate. Il ramo sperimentale conserva il protocollo e le varianti. Per una candidata identifica l’immagine provata e le verifiche ancora aperte. Per la stabile collega la [qualifica della versione distribuita](v1.90.md).

1. Crea `wiki/docs/testing/evidence/<tema>/<versione>/` per ogni nuova serie. Conserva gli allegati già pubblicati con le loro impronte.
2. Deposita un [estratto leggibile](evidence/laboratorio/v1/campagne.json), un [manifesto](evidence/laboratorio/v1/manifest.json) e le [impronte SHA-256](evidence/laboratorio/v1/SHA256SUMS.txt). Indica nel manifesto campagna, commit, file di origine, condizioni, unità, esito, limiti e procedura per ricavare l’estratto. Lascia dati privati, immagini di dispositivo e log integrali nell’archivio di laboratorio.
3. Collega i file dalla pagina tematica con percorsi relativi, per esempio `[Manifesto](evidence/laboratorio/v1/manifest.json)` da `testing/laboratorio.md`. Riusa lo stesso allegato per tutti i rimandi. Verifica link e impronte nelle due [edizioni della wiki](../generation/index.md), aprendo quella offline senza rete.

## Verifica prima di pubblicare

Dopo un riordino controllare gli elementi ignorati e quelli già tracciati. Applicare una regola di esclusione non ritira file già in Git. Esaminare la differenza pronta per il commit, i collegamenti, i metadati di immagini e PDF, gli archivi e le due edizioni generate. Rimuovere dagli estratti identificativi personali o di dispositivo, indirizzi di rete del banco, percorsi locali e dati di accesso. Usare nomi di prova neutri e conservare la corrispondenza solo nel deposito privato. Ripetere i controlli di integrità e di navigazione dopo la revisione.

## Quando aggiornare la wiki

Al termine di un lotto verificato, collegare dal registro la revisione immutabile del dossier, riportare la decisione e spiegare quale nuova osservazione la potrebbe cambiare. Separare una correzione di integrità, un miglioramento prestazionale e la scelta di distribuire una modifica. Trasferire nella pagina tematica solo il comportamento confermato per la versione interessata.

Prima di ritirare una directory di lavoro, verificare la disponibilità della storia Git, delle prove e degli ingressi privati necessari alla ripetizione. Provare il recupero in uno spazio separato. Per le istruzioni operative vedere [generazione della wiki](../generation/index.md) e [preparazione del rilascio](release.md).
