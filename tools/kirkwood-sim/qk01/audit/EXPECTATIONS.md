# A3 · preregistrazione QK-01

Definita prima dei risultati QK. Le prove accertano la semantica del collegamento e la copertura, senza adattare costi alle osservazioni. La famiglia delle repliche è la stessa. Non si tratta di una riserva fisica nuova.

| Prova | Risultato atteso | Condizione di esclusione |
|---|---|---|
| Due avvii RAID1 concorrenti | Nuovi identificativi e fixture indipendenti. Stesso scenario, semi, build e digest dei dati dichiarati integri. Check sano con progresso osservabile e rilascio del volume | Confrontare ordine causale e bilanci. Non pretendere lo stesso interleaving o i medesimi clock assoluti |
| Replay funzionale | Conservare esiti e richieste accettate, distinguendo dati di servizio, journal e metadati ignoti | Il tempo QEMU non si somma ai costi del modello. Fallisce ogni attribuzione di IRQ o DMA emulati a Marvell |
| Replay per membro | Ogni evento di I/O speso una volta sul membro osservato. Nessun ulteriore passaggio di replica o parità. Ripetendo il replay i risultati devono coincidere | Un secondo conteggio RAID1, una copia con lo stesso identificativo e i contatori convertiti in eventi devono essere rifiutati |
| Validità della sequenza | Eventi con identità uniche, sorgente e unità dichiarate, predecessori chiusi, contabilità dei residui | Clock mescolati, perdita di un evento, duplicazione, sequenza fuori ordine, digest errato o troncamento invalidano la prova |
| Intervento sul costo | Alterare soltanto un costo positivo dello storage. Cambiano le previsioni temporali dipendenti senza cambiare lavoro, integrità, comando o prove funzionali | Una modifica di un'altra classe estranea al lavoro attivo non può cambiare quel tempo. Il replay invariato di un piano aperto non dimostra l'efficacia di una politica |
| Integrità del banco | Timeout, immagine mancante e arresto improvviso non producono rapporti positivi, ospiti residui o alterazioni della base | Verificare su fixture locali. Nessun device fisico dell'host ammesso |
| Confronto storico | K5 pause-02 sostituisce pause-01, nessuna somma fra i due. I sei lotti K6 del provider rimangono separati. Sono ammesse solo verifiche di compatibilità e invarianti, nessuna taratura | Escludere sessione s3, CPU e clock non confrontabili, fit, attribuzione del provider da IRQ e inferenza temporale da host a NAS |

Gli eventi mancanti alla fonte e il diverso livello di osservazione espongono limiti di copertura. Quando il tracciato è solo aggregato, riportarlo senza ricostruire timestamp per richiesta. L'assenza di una fonte per il singolo I/O lascia aperta la relativa prova. Ogni lacuna resta nel rapporto. La convalida su ferro è esclusa.
