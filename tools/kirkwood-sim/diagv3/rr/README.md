# Quale differenza produce la scelta dei membri?

**RR-LBA rimane un modulo separato per il solo laboratorio.** Il parametro
read_region_kb è zero al boot. Si lascia invariata la granularità del mirror.
Una regione di 4096 KiB serve a preferire una delle copie ammissibili. Non
crea una stripe RAID0. La selezione nativa resta disponibile per i casi
esclusi e il retry. La [patch originaria](../../raid1read/md/RR-LBA.patch)
si applica dopo LDMIA-U. Vedere anche [guasti e vincoli](README-retry.md).

## Cosa prova la matrice?

La procedura è nel [kit](../README.md). matrix.py riusa il client locale
di RA con dati determinati dall'offset, due membri virtuali marcati
rotazionali prima dell'assemblaggio e una sola immagine ARM926. Controlla
il parametro dopo ogni cambio. Solo nel guest si svuotano le cache fra
i casi. Il lettore consuma i primi 32 MiB del file più grande. summary.py
controlla esito, contatori progressivi e assenza di richieste in volo
ai bordi campionati. I settori sono unità da 512 B e comprendono ogni
richiesta ai membri, anche l'eventuale lavoro di filesystem. Attendere
100 ms dopo la dose e controllare il bordo non certifica la quiescenza
permanente. Non attribuire ai soli dati futuri tutto il delta sui 32 MiB.

A parità di anticipo, la variazione della ripartizione è evidente. La
somma delle richieste resta uguale nelle quattro coppie. A 1 MiB e 8 MiB
il passaggio da 64 a 63 letture costa 12.544 settori ulteriori, ossia
6,125 MiB. Questo è un confronto fra finestre native, indipendente dal
modulo. Non c'è una serie temporale di richieste pendenti. Nessuna stima
di sovrapposizione, seek evitati o MiB/s fisici.

## Quando avrebbe senso un confronto sul ferro?

1. B fissa il migliore profilo nativo con A. Nessuna sostituzione del
   modulo su array attivo. Un'eventuale nuova p1 richiede convalida
   indipendente di catalogo, avvio, contenuto, ritorno e identità del
   modulo. Controllare che due soli membri siano sani e già attivi.
   Escludere altri RAID1, resync, check o recovery. La regolazione è
   a livello di modulo, non per file.
2. Confrontare prima a parità di anticipo e di domanda. Usare il valore 0
   letto all'avvio come riferimento. Solo su immagine qualificata passare
   a 4096 con rilettura, poi a 0 e rileggere. Ripetere in ordine inverso.
   Per separare RA e scelta del membro, incrociare anche a MD128 nativo e
   crescita selettiva. Non chiamare selettivo il profilo globale da 8 MiB.
   Usarlo come positivo diagnostico se la finestra effettiva non supera
   mai la regione e solo con margine di memoria.
3. Servono domanda lunga superiore alla RAM, seconda lettura breve,
   cronologia inizio/fine richieste su entrambi i membri e dose interrotta.
   Misurare separatamente byte utili, lavoro scartato, CPU/MiB, settori,
   p99 del secondo servizio, intersezione dei tempi pendenti sia rispetto
   all'unione sia rispetto al trasferimento intero. I soli contatori cumulati
   non bastano. Nessuna apertura fisica se la lettura nativa satura già la
   consegna senza pause o se non è possibile discriminare la simultaneità.
4. Su HDD diversi il membro lento può dilatare l'attesa della prossima
   regione. Più flussi possono aggravare i riposizionamenti. Il criterio
   di crescita di RA non disabilita automaticamente RR. In caso di contesa,
   calo della domanda, degrado o errore interrompere il confronto e
   ripristinare separatamente 0 e configurazione RA di partenza. Verificare
   salute e contenuto secondo il protocollo di B. Nessun guasto iniettato
   su dispositivi fisici.

Nessun automatismo nuovo. Un futuro consenso alla cooperazione richiede
che una seconda coda abbia lavoro utile già inviabile e resti margine sul
consumatore. Scartare l'alternanza quando riduce la continuità del secondo
servizio o si limita a ridistribuire lo stesso lavoro senza beneficio.
