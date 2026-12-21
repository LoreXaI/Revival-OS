# ETH-06 F0 · Verifica dei descrittori del master

Prototipo offline per lo stadio listener del controllo salute. Verifica che il master atteso esponga un descrittore collegato all'inode TCP atteso. Eseguire prima per il servizio gestito, poi per il listener privato. Ogni ritorno diverso da zero richiede l'arresto. Un ritorno zero consente soltanto di proseguire con le altre verifiche.

## Ingressi e limiti

Il chiamante fornisce un descrittore preso in prestito della radice procfs fidata, PID, starttime in tick, inode del socket, limite di ricerca e struttura contatori. Deve rileggere il PID gestito, verificare gli eseguibili attesi per H3/S1, ricavare una sola riga LISTEN per indirizzo e porta e confrontare le firme attese. Deve mantenere anche comm, gruppi di processi, librerie, isolamento, clienti, controlli identità e silenzio. L'associazione PID e inode da sola non certifica l'intera guardia.

* La directory del PID rimane aperta. Si controllano PID e campo 22 di stat prima della scansione e di nuovo tramite una nuova apertura con stesso dev e inode. I componenti directory e stat non seguono link simbolici. Il parser si aspetta una sola riga terminata da LF sotto 4.096 byte.
* Nel ciclo C non ci sono comandi esterni, fork o glob. Una lettura readlinkat per descrittore esaminato, confronto esatto con socket:[inode], seconda lettura sul positivo. Limite richiesto da 1 a 1.024 descrittori per firma, al massimo due voci aggiuntive per punto e punto doppio. Una sola directory FD in scansione, buffer di readdir della libc, nessun accumulo di nomi. Un successo anticipato non misura il totale dei descrittori. Non è stato stabilito un valore operativo del limite.
* L'ordine readdir può differire dall'ordine della shell. Un errore di accesso anche a una voce precedente al positivo interrompe la prova. La shell può ignorarlo. Un cambio osservato al secondo readlinkat, la sostituzione del PID o uno starttime diverso fermano il controllo. Le letture non sono atomiche. Un cambio e ritorno fra controlli può sfuggire. Il limite di richieste non garantisce un tempo massimo, serve la scadenza esterna già esistente.
* Le colonne stat_reads, examined, link_reads, confirmed contano tentativi di lettura stat, voci esaminate, chiamate readlinkat e doppia conferma del link. La conferma resta visibile se la verifica finale di identità fallisce. Vale solo il codice di ritorno della funzione. Il banco di prova riporta 1 nella colonna C quando quel codice è zero.

## Prove host

Eseguire nella cartella `python3 -B test.py | cmp - result.txt` con compilatore C11 e linker GNU, poi `sha256sum -c SHA256SUMS`. La fixture crea e ritira solo alberi sintetici locali. Prova il ciclo equivalente della shell con contatore, senza processi reali come bersaglio. I guasti simulati tramite wrapper di readlinkat intervengono nella sola esecuzione C. La shell confronta sempre i link iniziali e non esegue le verifiche di identità in questa fixture. La riga mixed riporta gli intervalli ammessi dopo aver controllato i conteggi effettivi. Le altre righe forniscono i conteggi puntuali.

33 casi host. Con un unico descrittore corretto la shell invoca readlink una volta e il C esegue due readlinkat. Con 32 link diversi dal bersaglio entrambi eseguono 32 letture. Su 12 link senza bersaglio il limite 5 ferma il C alla quinta lettura. Sono conteggi di operazioni. Mancano costo CPU, ABI ARM, esercizio sul sistema reale, confronto con BusyBox esatta e integrazione delle restanti verifiche. Nessuna autorizzazione di banco.

## Riferimenti delle copie esaminate

* isolate.py, listener e guard, righe 19–72, SHA-256 `b0a1e75af6cae0d6ff71a3772ab6d56d2f60ca2367a69340e545f88d3ed5436c`.
* compare-mac.py, health_guard, righe 138–154, SHA-256 `971bb94d2d8b577cd67d16a646252ce52abe50e4247dc490bb283b299087bc15`.
* quiet_adapter.py v2, guards, righe 41–57, SHA-256 `8d8d622eb4817c6225cfb1554335d76804c3d0a7d3f78743ae3e9b45262309ed`.
* run.py v2, sostituzione dell'eseguibile di produzione, righe 162–164, SHA-256 `e16dabe4b8e74bd25bd3ba5b1878fc2069e0aad8a1087f65c3244bfb403f707c`.
