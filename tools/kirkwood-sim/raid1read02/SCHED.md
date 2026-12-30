# Quaderno SCHED-01 · Quale limite può imporre un supervisore?

Proposta di ricerca per la 1.91. Il punto di partenza è la [formazione della domanda](https://github.com/LoreXaI/Revival-OS/blob/d3b533e/wiki/docs/testing/sched01-domanda.md). I segnali locali devono bastare anche a supervisore assente. Nessuna interfaccia permanente, prenotazione o nuovo processo. Il modello e il controllo del guest servono per delimitare il contratto di un eventuale intervento.

## Cosa separare?

- Il produttore conosce il prossimo byte utile. Usa continuità, intervallo residuo effettivamente richiesto, geometria e persistenza della consegna. L'EOF offre solo un massimo. Il conteggio delle richieste al server può includere anticipazioni del client.
- Il limite per flusso può ridurre il massimo ordinario, in pagine, senza alterare la porzione già richiesta. Le letture sincrone necessarie devono continuare anche con credito speculativo nullo. Per la richiesta oltre finestra, `io_pages` e la parte necessaria vanno contabilizzati separatamente.
- Il limite aggregato riguarda richieste speculative ammesse e dati completati ancora da consumare. Stimare le pagine uniche condivise per mapping e intervallo se già note. Sommare ciecamente i valori di `ra_pages` non identifica la residenza. Un credito rinunciato non libera una pagina, e un accesso da un secondo processo non richiede una nuova lettura se trova la pagina.
- Il permesso di cooperare abilita al massimo una scelta fra repliche ordinarie già ammissibili. Se non è noto che entrambe siano disponibili, evitare di imporre la seconda. Nessun bypass di recovery, barriere, errori, protezioni o standby. Su unità singola il permesso è irrilevante.
- Una diminuzione della produzione può usare una classe di pressione, ad esempio uno spostamento di 0, 1 o 2 bit del limite speculativo. Riabilitazione più lenta della contrazione. Se il servizio è rallentato dalla propria finestra, lasciare una prova limitata di crescita soltanto dopo altra domanda verificata.

Quattro interi sono sufficienti a esprimere il consiglio esterno, per esempio massimo pagine, budget pagine, permesso, grado di riduzione. Il desiderio del lettore resta locale. Una generazione coerente dell'insieme sarebbe necessaria per variazioni concorrenti. Pubblicare solo ai passaggi di stato. Leggere una volta per rinnovo, senza divisioni per pacchetto, timer o enumerazione dei file. Il modello aggiorna un profilo simulato. Il kernel di prova varia una sola dimensione. Una garanzia rigida sul totale richiederebbe una contabilità condivisa di richieste e completamenti, assente in queste prove.

## Qual è il tempo di risposta?

Distinguere ricezione del consiglio, primo punto in cui si limita una nuova emissione, completamento delle richieste già ammesse, consumo delle pagine pronte e recupero fisico da parte del VM. Pubblicare il limite a metà trasferimento non garantisce di recuperare subito la RAM. Con lettore fermo potrebbe non esserci alcun rinnovo. Non forzare l'espulsione di pagine condivise e non annullare una lettura necessaria ad altri. Alla fine di un flusso chiudere solo le risorse possedute. I dati utili restano nella normale page cache.

Nella prima verifica fisica mantenere separati incremento sul lettore lungo, secondo servizio interattivo, lettura breve interrotta e interferenza di scrittura. Registrare insieme statistiche di fine finestra e massimo delle pause. Il criterio di continuità protegge anche da un apparente successo ottenuto spostando il costo sull'altro lettore. Non ricavare una regola di produzione dal solo numero di worker, da una velocità aggregata, da un conteggio di chiamate o dall'occupazione delle due unità.
