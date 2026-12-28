# SIM-07C · G2 · Quale attesa raggiunge il lettore?

## Aspettative prima dei nuovi avvii

[Il piano G](PLAN.md) osserva la ricomparsa dei byte sul ponte. La ricezione da parte del processo rimane distinta. G2 aggiunge un solo incontro di due guest ARM926 isolati e due letture del clock monotono per blocco ricevuto. Stessi 18 casi, ordine, direzioni e interventi di G. I risultati si giudicano separatamente. La strumentazione e il nuovo avvio possono cambiare la replica spontanea.

- Verificare 12 blocchi da 65.536 B in ordine e integri per connessione, primo ritorno positivo di recv e completamento del blocco. Gli istanti sono relativi all'avvio del trasferimento locale dopo accept. Il primo ritorno positivo può consegnare insieme più byte. Nessun allineamento con il clock host.
- A parità di verso ci aspettiamo che almeno lo scarto interno e la coda condivisa aumentino il tempo fra fine del terzo e fine del quarto blocco oltre entrambi i riferimenti di inizio e fine. Verificare separatamente il tempo dentro al quarto, dal primo ritorno positivo al completamento. Il ritardo lungo può lasciare completare la copia prima del rientro dell'originale. Il sorpasso breve non richiede una nuova emissione.
- L'ACK ritardato viene trattenuto dopo la copertura del quarto blocco. Non ci aspettiamo che basti a portare il suo completamento oltre la pausa 4→5. Prevediamo la massima pausa fra 4 e 5 anche nei casi con recupero, per i 100 ms aggiunti alla cadenza nominale di 15,625 ms. Confrontare anche il tratto 3→5 e la massima pausa inclusa la prima consegna. L'avvio e ogni pausa ≥500 ms restano nel conteggio.
- Conservare ritrasmissioni inattese, violazioni delle previsioni, timeout e scarti di NIC. Se i contatori TCP e il ponte non concordano o i blocchi non sono integri fermarsi. Non trasferire al silicio una differenza fra due singole esposizioni.
