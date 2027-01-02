# RAID1-READ-04 · piano preventivo

Prima di calcolare i nuovi scenari, due decisioni indipendenti.

1. I quattro contrasti REF sono appaiati per lotto. Mantenere tempo integrale, tempi del primo MiB e dei 263 successivi. Non attribuire al disco un costo riprodotto per costruzione. Cercare una smentita nei lotti precedenti e nei contatori del dispositivo.
2. Ricostruire prima le uscite archiviate a barriera stretta. Poi usare il prefisso che abilita il marcatore e tenere fisso l'ordine dei byte. Separare completamento unico da completamenti indipendenti a monte di MD, contiguità da frammentazione. Nessuna proprietà di posizione affidabile di un HDD è presupposta. Confrontare posizionamento ideale, split a budget invariato e lavoro utile anticipato per la prossima regione, sempre con pari credito sul singolo. Nessun risveglio ammesso.

Asse principale sintetico di 264 MiB, offset file 1 GiB, primo lotto lungo da 16,375 MiB, 128 KiB per richiesta utente, regioni da 4 MiB. Variano fase, dimensione della regione, accesso iniziale, velocità e salti, stop, riuso, servizio concorrente, memoria e limite di consegna. L'anticipo addizionale termina al più nella regione contigua seguente. Il caso ideale delimita l'interesse di ritoccare il selettore. Se resta solo un margine di bordo, fermare la taratura a domanda invariata. Il confronto include p99, massimo, attesa del secondo utente, occupazione, letture inutili, drenaggio e costo del frazionamento. Scartare una proposta incondizionata se la maggiore banda richiede una regressione ripetibile del servizio, dati sullo stato dei membri indisponibili o proprietà non garantite da MD. Nessuna previsione fisica da un coefficiente ipotetico.

Invarianti per l'intero lavoro: selettore, LDMIA-U, integrità, BBL, recupero, profilo energetico e composizione consegnata restano intatti. Non richiedere nuove acquisizioni.
