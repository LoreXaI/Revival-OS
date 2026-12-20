# Estensione ibrida dopo M1

Nessuna modifica alla riserva o all'esito M1. La domanda nuova è quanto debba restare occupata una pagina perché valga la pena di copiare dopo la conclusione del DMA. La dimensione usata per la scelta è byte_cnt − 6, dopo la verifica di proprietà e lunghezza. Nessuna predizione del prossimo pacchetto. Nessuna identificazione del protocollo in base alla sola taglia.

## Disegno registrato

- Cinque profili sintetici separati con 16 turni ciascuno, 15 tracce per profilo. Quindici combinazioni di cinque distribuzioni temporali e tre livelli di disponibilità. 75 tracce, ciascuna con R0, R1 e 144 combinazioni di geometria, soglia e capacità. Nove capienze, sette soglie più controllo senza copia, due geometrie. Se due soglie producono scelte identiche su ogni frame, riusare i risultati entro la stessa traccia, geometria e capacità. Verificare per campione che coincidano. Pubblicare il numero di simulazioni effettive.
- Gli ACK sono un'ipotesi di payload del traffico, il riciclo si decide sulla lunghezza L2 senza FCS. ACK prevalenti con e senza opzioni, upload a frame lunghi, download con ACK e controllo, bidirezionale e misto, quest'ultimo in transizione. Piccoli frame fra 60 e 96 B, classi intermedie a cavallo dei tagli e frame da 1.514 B. I frame rappresentano dati sintetici coerenti con MTU 1.500. Nei due casi più leggeri la dimensione della risposta è ignota al driver di ricezione.
- Durate in ns, da immediate a decine di ms. Confrontare ritardi dipendenti dalla taglia, code lunghe, rilasci raggruppati ed estremi lenti. Nessuna distribuzione misurata sul TS-419P+. I confronti sono a offerta fissa, i limiti del ricevitore sono studiati a parte in feedback.py.
- Applicare i limiti di servizio di M1 rispetto a R0 e calcolare il costo aggiuntivo o risparmiato rispetto a R1. Stessa quotazione centrale delle operazioni. Su due metà sincronizzare 2.048 B per la CPU e 4.096 per il dispositivo. Modellare l'estremo ottimistico di costo indipendente dalla lunghezza e l'estremo proporzionale ai byte. Esplicitare l'onere incrementale della gestione dei frammenti. La disponibilità di una sola metà non costituisce una pagina riusabile. Conteggi, picchi e durata dei riferimenti devono restare distinti.
- Se nessuna variante passa in tutti i casi, riportare il vincolo che la esclude. Distinguere confronto a copertura completa, confronto appaiato prima delle guardie e migliore per caso con ripiego su R1. La riserva M1 non partecipa alla selezione. Nessun addestramento. Gli estremi temporali non hanno pesi di frequenza fisica. Una graduatoria che dipende dal prezzo della cache richiede una misura.

## Risultati

**R1 rimane la scelta statica per la prima prova.** La copia selettiva ha senso in condizioni circoscritte. Prima di proporre il Page Pool va misurata la relazione fra lunghezza, vita e prossimità delle restituzioni. Una pagina intera non è necessariamente trattenuta per ogni ACK fino al successivo poll.

Sono 75 tracce per 146 configurazioni, 10.950 confronti. Le soglie 64, 96, 128, 192, 256, 384 e 512 B e il controllo a copia disabilitata sono incrociati con 8, 16, 32, 64, 96, 128, 160, 256 e 512 slot. La deduplicazione per identità delle scelte ha evitato 1.386 valutazioni su 10.950, lasciando 9.564 simulazioni più 17 controlli di equivalenza, senza ML. Quattro tracce estreme sono escluse anche per il riferimento. Dei 71 casi restanti nessuna combinazione Page Pool è ammissibile dappertutto.

| Migliore ex post con tutti i vincoli, a parità di domanda | R1 | R2 | R3C | R4 | R4C |
|---|---:|---:|---:|---:|---:|
| Prezzo centrale | 40 | 19 | 2 | 10 | 0 |
| Sync a costo indipendente dai byte e gestione dei frammenti gratuita | 32 | 7 | 0 | 31 | 1 |
| Copia e rilascio più costosi | 41 | 20 | 1 | 9 | 0 |

[Scelta congiunta per traccia](results/hybrid/joint.tsv) · [Esiti per famiglia e geometria](results/hybrid/summary.tsv) · [Manifest](results/hybrid/manifest.json) · [Script](hybrid.py)

In caso di parità si preferisce il primo braccio nell'ordine del manifest. A prezzi centrali R3C vince soltanto su due tracce ACK con tetto di 192 pagine. Su 17000013, rilasci raggruppati, soglia 64 B e 64 slot copiano 65 frame su 157 e il vantaggio rispetto a R1 è 5,07%. Ci sono sei soluzioni a pari CPU. Su 17000014, con rilasci lenti, bastano 96 B e 8 slot. Si copiano 153 frame su 153 con un vantaggio del 2,41% e 54 soluzioni a pari CPU. Questi risultati non identificano un taglio univoco. I profili ACK includono solo taglie fino a 96 B. Usare il numero di ACK senza durata e stato della memoria per decidere una soglia adattiva non ha qui un fondamento sufficiente.

![Copertura con e senza copia](results/hybrid/accept.svg)

A 64 slot, R2 completa 56 tracce su 71 e passa tutti i filtri su 18. Con copia fino a 96 B si arriva a 60 complete e 30 ammesse. R4 senza copia completa 71 su 71 ma ne supera solo 21. Il filtro del massimo del poll interviene 50 volte. R4C a 96 B ne supera 19. Le esclusioni possono sovrapporsi. Un miglioramento dell'ammissione non garantisce minor CPU.

Nei 15 casi di restituzione immediata R2/64 senza copia ha una copertura completa e riduce il costo medio rispetto a R1 del 15,26% a prezzi centrali. Questo è il caso favorevole da tentare di smentire. Il confronto a [256 turni di 64 frame](results/long.tsv) mostra la fragilità di una conclusione fondata sul solo riuso. A 100 µs R2/64 ricicla il 99,61% e risparmia il 17,21% centrale rispetto a R1, ma il massimo del poll sale da 89,48 a 100,125 µs e a riposo si aggiungono 458,81 KiB. A 20 ms il riuso è ancora del 92,19% e il picco aggiunge 2.928,75 KiB. La maggiore durata della prova ammortizza l'avvio ma non elimina il vincolo di RAM. La scala bassa inverte il vantaggio CPU anche a rilascio immediato.

## Cosa determina il costo degli ACK

- [Percorso C e layout](side/README.md). Il ring è alimentato in anticipo. Dopo ownership, sincronizzazione per CPU e controlli, il driver sceglie la copia su dimensione effettiva. Se l'allocazione compatta fallisce prova a prestare il buffer originale. Con due frammenti, restituire la prima metà non permette di riciclare l'intera pagina.
- [Contabilità a frammenti](frag/README.md). A 128 descrittori e ACK immediati il picco dati di R4 è di 64 pagine contro 128 con R2. La carica iniziale allo stack scende da 4.288 a 2.240 B, ancora sopra i 2.016 di R1. A coppie complete riciclate si sincronizzano in media 2.048 B per la CPU e 2.048 B per il dispositivo, contro 1.536 + 1.536 B di R2. È un incremento del 33,3% di lunghezza richiesta. Non implica lo stesso incremento di traffico sul bus. A parità di durate, disporre i riferimenti lenti a coppie o alternarli fa passare R4 da 192 a 256 pagine. R4C copiando tutti gli ACK rimane a 144. [Pannello di controllo](frag/panel.json). Il [limite geometrico preliminare](results/paired.tsv) è affiancato dal modello esplicito, che simula anche turni dispari.
- [Studio della copia](copy/README.md). Per 512 ACK da 60 B, R3 con soglia 128 e 32 slot pareggia R1 a 0,792 ns/B nella quotazione centrale. A 3 ns/B costa 67.836 ns in più. Anche un frammento di copia da 1 KiB può immobilizzare una pagina da 4 KiB. Disperdere quattro riferimenti lenti su quattro pagine invece di una aumenta il picco di 228 KiB nella sequenza studiata.
- **Combinare R1 e pool.** Il ramo di prestito usa già napi_build_skb in contesto consentito. Il ramo di copia usa napi_alloc_skb. Entrambi possono accedere alla cache dei metadati NAPI. Non si può aggiungere una seconda volta il vantaggio ipotizzato di R1. Il percorso di ripiego del pool resta H.

Quotazioni di hybrid.py in ns. Il caso centrale usa la scala centrale M1 con 3 ns/B di copia. Per i frammenti assume 20 ns di prelievo, 40 di restituzione e 25 per la rimozione del bias. Si aggiunge il costo della maggiore area di sync, lineare rispetto ai prezzi di 220 e 160 ns per 1.536 B. Il caso ottimistico azzera i tre sovraccosti e l'incremento di sync. Il caso costoso aggiunge 2 ns/B di copia e 60 ns a ogni ritorno di frammento. Queste quotazioni differiscono dalle tre scale complete di M1. Nessuna temporizzazione fisica. Il modello non misura GRO, conflitti tra linee di cache, burst DMA reali o effetti del carico sul tempo di detenzione.
