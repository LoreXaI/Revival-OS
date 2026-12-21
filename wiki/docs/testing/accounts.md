# Concessioni Samba nella pagina Utenti e gruppi

**Integrato in `candidate/1.91`**, a partire da [1.91 r5](https://github.com/LoreXaI/Revival-OS/commit/8caabe228351774008f58f93c66f67821f08e9f4). La colonna **Concessione Samba** indica il diritto calcolato sulla condivisione principale, tenendo conto della scrivibilità del volume. La regola individuale salvata resta disponibile per l'editor. Il pannello non concede nuovi diritti. La modifica non è distribuita con la stabile.

[Procedura di controllo](../flows/share-folder.md) · [Servizi e identità](../domains/services.md) · [Indice dei collaudi](index.md)

## Perché il riepilogo poteva contraddire i gruppi

Nella [riproduzione iniziale su 1.90 e 1.91](https://github.com/LoreXaI/Revival-OS/blob/a5c5803c73671ca4637f67810c4b4ed59ac74cbb/wiki/docs/testing/identity.md), con primaria a gruppi, la colonna mostrava «Sola lettura» per quattro account collegati. Solo un lettore aveva davvero quella concessione. Due utenti potevano scrivere e uno era escluso. Il riepilogo interpretava come lettura anche il valore salvato `groups`. Samba generava le liste dalle appartenenze correnti. Il difetto riguardava l'informazione usata dall'amministratore per decidere. Una concessione errata del servizio non è stata dimostrata.

### Un solo criterio per il calcolo

Il programma di gestione conserva il catalogo persistente. All'atto della lettura acquisisce il blocco condiviso di pubblicazione per le identità native collegate, con acquisizione non bloccante. Riusa la conferma di pubblicazione già restituita dalla lettura degli account Linux. Il blocco resta valido durante le consultazioni dei nomi e gruppi, poi viene rilasciato prima dell'invio della risposta. Il calcolo riusa il processo di lettura già previsto dal backend.

1. Per un'identità collegata controlla disponibilità della pubblicazione, associazione dell'UID, sospensione e stato della credenziale Linux. L'assenza di una conferma impedisce di presentare come certo un permesso ricavato da informazioni parziali.
2. La primaria individuale usa la modalità personale. Un collegamento riservato ai gruppi non concede da solo accesso alla primaria individuale. Una primaria gestita da gruppi richiede un account Linux collegato. Si applica il valutatore esistente di Samba, con risoluzione Linux dei gruppi per nome e GID. Prevale la concessione più ampia fra le regole valide della stessa pubblicazione.
3. Il vincolo del volume riduce una concessione di scrittura a lettura quando la scrittura non è disponibile. Il servizio può essere fermo o limitato ulteriormente. Le regole del filesystem e la disponibilità delle altre condivisioni restano verifiche indipendenti.

La risposta di `GET /api/access` aggiunge `users[].primary_permission`. Il valore persistente `permission` resta immutato. Il browser non ricalcola gruppi o precedenze.

| Valore | Significato per la principale |
| --- | --- |
| `read` | Lettura, anche quando il volume limita la scrittura |
| `write` | Scrittura concessa con volume scrivibile |
| `none` | Nessuna concessione su questa pubblicazione |
| `unavailable` | Mancano le condizioni per attestare la concessione dell'account collegato |

Sospensione, credenziale bloccata e collegamento mancante hanno messaggi distinti. Una risposta precedente priva del nuovo campo può indicare l'origine dai gruppi senza dedurne i diritti. Durante il salvataggio o davanti a una contesa la pagina mostra **Permesso temporaneamente non disponibile**. La pagina ripete solo le letture, fino a due volte dopo 400 e 1.200 ms. Una risposta corrente ripristina la concessione e la distingue dalla regola individuale salvata. Se la risposta manca, il browser non ripresenta la regola precedente. All'uscita ignora gli esiti tardivi. Il riepilogo è una lettura puntuale. Cambiamenti successivi e sessioni già aperte richiedono un aggiornamento della vista e una verifica del servizio.

## Risultati sul codice

Il [commit del riepilogo](https://github.com/LoreXaI/Revival-OS/commit/a3f7ae4f1ed6165e46b54e865ae641584a462ef4) ha superato le quattro suite host in modalità ordinaria e con ASan e UBSan. Il confronto delle liste della principale su 2.304 combinazioni con NSS sintetico ha restituito gli stessi byte della candidata. Il caso con 16 utenti SMB e 32 collegati occupa 6.986 degli 8.192 byte del canale. Le verifiche in Firefox usano risposte simulate, compresi il mancato recupero dopo il secondo tentativo e la transizione da stato indisponibile a scrittura.

Il guest ARM926 ha completato dieci gruppi di verifiche sulla base e dieci sulla build finale con il solo gestore sostituito. Il test aggiuntivo ha mantenuto il blocco in scrittura durante la lettura, poi lo ha rilasciato e ha verificato il ritorno del valore corrente. Il risultato preliminare con impronte di ingresso cambiate durante la prova è escluso. La replica finale usa ingressi verificati.

[Verifiche e limiti](evidence/accounts/v1/checks.json) · [Provenienza e riproduzione](evidence/accounts/v1/manifest.json) · [Impronte](evidence/accounts/v1/SHA256SUMS.txt)

## Immagine completa e prova fisica

La revisione indipendente ha riprodotto due volte la stessa immagine di sistema. Cambiano quattro file della r5, il programma di gestione, lo script della pagina e due frammenti HTML. Firefox ha verificato gli asset estratti dall'immagine con risposte simulate. La prima esecuzione ARM926 si è fermata sulla lettura dello stato di cifratura della condivisione principale. La ripetizione ha aggiunto diagnostica in caso di errore, mantenendo le stesse condizioni di riuscita. Ha superato tutti e dieci i blocchi, incluse quattro osservazioni di firma e cifratura. La causa del primo arresto resta indeterminata. Installazione e ritorno sul disco virtuale hanno conservato p2 e GPT.

Il TS-419P+ ha ricevuto la sola correzione della dashboard tramite aggiornamento firmato ordinario. La verifica del nuovo avvio ha confermato immagine, GPT, H3, quattro file, servizi, lettura del riepilogo, S1 attiva e RAID1 sincronizzato senza errori ext4. La conferma esplicita ha restituito codice 3 dopo la lettura dello stato di prova. Il controllo successivo ha trovato il sistema già installato e senza impedimenti. Il servizio di avvio tenta periodicamente la conferma automatica. Il momento esatto della transizione non è documentato. Non è stato ripetuto il comando. Il ritorno è stato provato sul guest. Le combinazioni di account restano casi sintetici, senza modifiche agli utenti del NAS.

## Criteri di integrazione e ritorno

1. Costruire gestore e asset della stessa revisione in un checkout pulito. Verificare che il generatore conservi liste e condizioni di ammissione. Controllare UID e GID validi, errati, ritirati e mancanti, appartenenze multiple, revoca, contesa del blocco, sospensione, sola lettura e ritorno alla modalità individuale. Controllare il limite di risposta del canale amministrativo sulle configurazioni ammesse.
2. Nel guest usare account e dati esclusivamente sintetici. Confrontare la risposta con le regole generate, il contenuto visto dal client SMB e le radici disponibili in Esplora file. In Firefox verificare il riepilogo, gli stati ignoti e il rinvio alle altre pubblicazioni. Verificare anche la combinazione con la vecchia API durante un aggiornamento. Conservare separatamente il risultato delle prove sul codice e quello sull'immagine destinata alla distribuzione.
3. Prima della promozione ripetere sull'immagine completa la pubblicazione degli account, il riavvio, la disattivazione e riattivazione del servizio, il passaggio fra volume scrivibile e in sola lettura, la gestione delle sessioni e il ritorno alla versione precedente. Un'operazione contraria alle regole del percorso usato, un dato inattendibile presentato come diritto certo o una divergenza non spiegata delle liste bloccano la promozione.
4. Per il ritorno rimuovere insieme la modifica al gestore e quella agli asset, ricostruire la revisione precedente e usare il percorso di aggiornamento già qualificato. Verificare di nuovo le liste, lo stato degli account e le aperture attese. La modifica non richiede una migrazione degli archivi, delle proprietà dei dati o degli export. La versione precedente conserva il limite del vecchio riepilogo.

## Perimetro dell'integrazione

La candidata integra il riepilogo e i controlli sulla pubblicazione concorrente degli account. Non cambia l'identità di servizio delle condivisioni ordinarie. L'immagine qualificata contiene soltanto i quattro file indicati sopra. La versione stabile e gli aggiornamenti pubblici rimangono invariati.

Il ramo [experimental/accounts-1.91](https://github.com/LoreXaI/Revival-OS/tree/experimental/accounts-1.91) resta aperto per le aree private sul medesimo RAID. La configurazione H3 non abilita ACL POSIX ext4 né dispositivi loop. Le verifiche su RAID sintetico usano UID e gruppi Linux, setgid e metadati ext4. L'export NFS dell'intero volume può mostrare il nome della directory protetta. La prova in guest ha confermato il rifiuto dell'elenco interno e della lettura del file, insieme alla lettura riuscita di un file di controllo ordinario.

Prima di integrare le aree private occorre verificare la revoca sulle sessioni, il comportamento attraverso le altre pubblicazioni e i servizi, le modifiche della policy ordinaria dopo un ritorno alla versione precedente e il recupero da una creazione interrotta. Il ramo potrà essere rimosso quando tutte le modifiche utili saranno confluite nella candidata o archiviate con un esito documentato.

## TODO architetturale distinta

Il controllo del riepilogo non trasforma gli utenti Samba in proprietari Linux individuali. Il [laboratorio sulle identità](https://github.com/LoreXaI/Revival-OS/tree/a5c5803c73671ca4637f67810c4b4ed59ac74cbb/tools/kirkwood-sim/qk01/identity) copre modalità POSIX, ACL in tmpfs, lock locali e pubblicazioni SMB sovrapposte. La verifica del percorso NFS resta di sorgente. Nessuna conclusione prestazionale sul trasporto.

| Obiettivo | Procedura per la revisione strutturale |
| --- | --- |
| Confine di autorizzazione | Stabilire se la promessa all'utente riguarda un nome di condivisione oppure l'intero sottoalbero. Inventariare condivisioni superiori, secondarie, export e applicazioni che raggiungono lo stesso oggetto. Segnalare le vie ancora aperte durante la revoca. |
| Identità e ACL | Riutilizzare account e gruppi Linux pubblicati, UID e GID persistenti e controlli di appartenenza. In un guest separato confrontare identità per servizio e per persona. NFS con `all_squash` opera per computer autorizzato. Un gruppo aggiuntivo non separa soggetti con la stessa identità effettiva. Prima di proporre ACL verificare kernel e filesystem. H3 esaminato non abilita ACL POSIX ext4 o ACL NFSv3. |
| Contabilità | Tenere distinti login, sessione, PID e proprietario dei file. I totali CPU e memoria dell'host restano disponibili. Per imputare consumi usare intervalli e contatori del servizio e lasciare espliciti lavoro differito e costi non attribuibili. Non ricavare consumi personali dal solo UID di servizio. |
| Quote | H3 esaminato non abilita le quote disco. Una quota per l'UID comune aggrega più persone. Prima di decidere fra budget per utente, gruppo o area dati verificare supporto del volume, allocazioni, file già presenti e costi di gestione. Le soglie del catalogo identità non sono quote di spazio. |
| Concorrenza | Provare sullo stesso file sintetico accessi simultanei da SMB e NFS, lock su intervalli, cache, revoca, rinomina e scritture differite. Il conflitto POSIX locale osservato fra due processi non dimostra l'interoperabilità fra i protocolli. |
| Migrazione | Progettare prima il controllo in sola lettura delle differenze, poi una copia di prova con verifica di integrità, account tecnici e ritorno completo. Nessuna trasformazione automatica dei file esistenti. |

Un eventuale requisito di compartimentazione per tutto il sottoalbero richiede la verifica di tutte le pubblicazioni prima di assegnare nuovi permessi. Per il banco temporaneo usare un'area sintetica privata separata dalle radici ordinarie. Le prove sulla rete proseguono indipendentemente da questa revisione.
