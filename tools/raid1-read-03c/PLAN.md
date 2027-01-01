# READ-03C · Prova discriminante

Ramo experimental/raid1-read-03 b1230b60, Metodo 1.1 main 64feeda2, H3 6.12.119 e p1 combined-8 464d73db. Nessun aggiornamento fisico. La serie 03B conferma crescita ma allocstall e p99 NFS maggiori. Non localizza il reclaim.

Incrociare nello stesso guest NFS N256, due worker, 264 MiB, ordine 8 9 10 8 10 9 8 e controllo locale, senza build concorrente. 8 COMPACT, 9 come 8 togliendo il solo bit DIRECT_RECLAIM nel supplemento, 10 come 9 senza la congiunzione free/inactive. Identico limite per file. Registrare successi e rinunce prima e dopo il marcatore, aggiunte e pagine usate almeno una volta sul server. Controlli sintetici di mancata allocazione, errore di inserimento, pagina residente, rientro e contenuto. Solo la serie a iniezione spenta vale per i tempi.

Per attribuire vantaggio cercare minor p99 e meno reclaim in entrambi gli ordini oltre dispersione di 8, senza peggiorare sistematicamente banda e continuità. A parità mantenere la soluzione più semplice che preserva protezioni e servizio. Controllare anche attese spostate su domanda e kswapd. Se un'uscita anticipata perde la crescita, considerare recupero del marcatore nel solo lotto privato. Verificare su 544 MiB locale se cambia la geometria. Non trasferire al silicio una stima loopback.
