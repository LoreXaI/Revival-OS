# MEM-01 · registrazione prima della campagna

SIM ee95a8b, policy 73a7278 e SATA 610c292. C2 64/64/64 turno 16, RX/TX 250/0 µs, una coda RX da 128. ML-03, K5 e GET di B restano storici senza ruoli nel fit. Unità sperimentale = una sequenza sintetica, identica fra bracci. Le derivate restano nella stessa partizione. Taglia di un frame senza FCS. Le callback finite sono imposte dall'esterno. Nessuna deduzione di throughput TCP a ciclo chiuso.

## Ipotesi

La pagina per descrittore può penalizzare già a riposo. Una coda più lunga può trattenere RAM senza ridurre allocazioni. Il punto di saturazione dipende da quante pagine tornano insieme mentre il consumatore non svuota il ptr_ring. Verificare anche la restituzione sincronizzata rispetto alla dispersa. Separare tre scenari di costo con diversa incidenza di metadati, cache e chiamate DMA sulle stesse operazioni. Sono sensibilità deterministiche.

## Campagna

M0 separato di 5 sequenze, 145 replay. Procedere solo dopo confronto con C, conservazione su ogni evento, due esecuzioni identiche e controllo del tempo per episodio. M1 ha 12 famiglie per 30 realizzazioni, 360 tracce. Prime sette di sviluppo, tre di validazione, due riservate. 29 configurazioni (R0, R1, R2 persistente e transiente, R3 persistente, nove taglie per serie) per 10.440 replay. Le tre quotazioni del costo non aumentano il conteggio. Usare lotti per famiglia con checkpoint e digest. Massimo quattro processi, destinazioni nuove, spazio residuo ≥4 GiB. La fase di sviluppo e validazione precede il confronto finale.

Eliminare prove con perdita, deficit finale, fallimento di allocazione, doppio uso, mancato dreno, saturazione temporale o mancata parità di servizio. Una C2 incompleta esclude la coppia. Limiti sperimentali sulla differenza da C2 a MTU 1500 per la stessa sequenza e lo stesso tetto di pagine. Picco aggiuntivo ≤512 KiB e a riposo ≤384 KiB per coda. Limite per p95, p99, massimo della callback e p99 RX pari al maggiore fra 110% del riferimento e riferimento +10 µs. Sono ipotesi decisionali. Riportare anche gli estremi fuori graduatoria.

Costo obiettivo CPU per frame a domanda interamente servita, rapportato a R0, una traccia un voto. Migliore fisso scelto sul solo sviluppo con copertura integrale delle tracce confrontabili. A parità preferire la soluzione meno invasiva. Robusto minimizza il peggior rapporto individuale sulle tre ipotesi. Per famiglia evidenziare la capacità minima entro 0,5 punti di risparmio dal migliore della serie, con copertura completa. Oracolo per episodio alla riapertura. Fit solo se il vantaggio aggiuntivo medio supera 1 punto sia in sviluppo sia in validazione per tutte e tre le scale, con comparatore sempre valido. Verificare senza fit anche quanto costerebbe saltare i punti intermedi con interpolazione lineare.

M2 da 100.000 solo se l'incertezza sulla configurazione globale deriva dai campioni e si riduce variando i semi a modello fissato. Se la decisione è limitata da costi e durate fisiche ignote, limitarsi a prove mirate sui cambi di pendenza, stress di memoria e falsificazione delle premesse. M3 solo con una nuova regione di dominanza riprodotta in M2 e una decisione ancora instabile. Nessun tuning sulla riserva. Nessuna promozione hardware se l'ordine cambia per costi non misurati, se manca un margine netto dimostrato o se resta un problema di sicurezza.
