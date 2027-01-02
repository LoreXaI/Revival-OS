# Quale lavoro si può eliminare a parità di servizio?

Estensione di READ-04, gennaio 2027, solo laboratorio. Verdetti e allegati di v1 congelati al commit 036cea0a. Nessuna attività sul NAS o modifica al firmware.

## Prove discriminanti stabilite prima dei confronti

- Primo MiB. Cercare un ritardo analogo dopo il primo passo. Separare le geometrie di rete. Una correlazione con io_ticks sulla dose non localizza da sola una richiesta.
- Selettore e simulatore. Conservare byte per byte front.json, path.json e il dataset v1. Contare righe eseguibili e diramazioni prima e dopo sui medesimi componenti, separando gli strumenti nuovi. Verificare anche la memoria di lavoro del replay e i casi non coperti dal campione.
- GROW512 ordinario. Riesaminare il doppio reperimento del dispositivo di backing. Verificare la stessa configurazione e gli stessi flag ARM. Conservare lettura aggiornata, controlli di dimensione e identità, credito per apertura, comportamento su cambio di stato e ricaduta. Non proporre un aumento di complessità per un risultato solo nominale.
- Cooperazione. Confrontare prima una sola richiesta utile anticipata e poi gruppi limitati al cambio di regione, senza riordinare gli altri accessi. Controlli a calendario uguale e singolo sequenziale con pari budget. Escludere soluzioni che peggiorano il tempo integrale, il p99 o il massimo del concorrente in modo ripetibile rispetto al singolo. Misurare sia credito di memoria sia distanza logica. Mantenere i casi lenti, le interruzioni e i dati ostili. Valutare il ritiro del supplemento con segnali disponibili al momento della decisione. Nessuna scelta di produzione in assenza delle garanzie di MD.

## Variante proposta da Lore, assegnazione asimmetrica

Conservare il calendario dei byte. Confrontare 100/100, 100/75, 100/50 e 100/40 MiB/s, 10 ms di salto, GROW512 e credito +2/+4 MiB. Riferimento analitico proporzionale su cicli di 16 comandi, arrotondato a 512 KiB. È informato delle velocità, a differenza dei controlli reattivi. Primo controllo per gruppi contigui, con scelta del membro scarico a un confine. Secondo controllo, assegnare alla copia solo una parte del ciclo e ridurla o ritirarla se ostacola il lettore. Vietato usare l'istante futuro di fine di un comando in corso. Controprove con membri invertiti, fase, seek, lettore concorrente, seconda porta come sola capacità di consumo e clock del lettore. Nessun fit su dati del NAS. Conservare il costo della prima decisione sbagliata. Riportare la quota effettiva oltre al tempo medio.
