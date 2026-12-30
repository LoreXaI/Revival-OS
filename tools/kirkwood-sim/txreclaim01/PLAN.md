# TX-RECLAIM-01 · Confronto congelato prima delle prove

Candidata 9a8e73e1, simulatore e0ba53c, main cde24dfb. Solo laboratorio.
H3 RX128 TX512, indipendenti 64/64/64 con quanti 16, 100 Hz, RX250 TX0.
Nessuna variazione al percorso TCP, al formato dei descrittori o agli offload.

Criterio eliminatorio per una variante fisica. Zero violazioni di ownership, duplicazioni, mancato progresso, perdite di notifica, regressioni dei controlli H3 e messaggi kernel. Nessun affidamento esclusivo su un altro pacchetto. Il modello non abilita la disattivazione degli interrupt. Le varianti con solo timer hanno un limite di selezione prudenziale di 1 ms aggiuntivo per credito dati, non garantito da un jiffy.

Confrontare REF, T1 64/200/256 µs, controllo condizionale del registro, END con DONE, recupero RX, produttore e timer su corse, fasi e provocazioni comuni. Preferire a parità di rischio la rimozione deterministica di almeno una lettura MMIO per evento utile senza aggiungerne su altri ingressi. Non trasferire al produttore i crediti NAPI. Ritardo di un quanto al massimo per il controllo di kick nelle varianti senza timer. Scartare proposte dipendenti da una stima ignota di ACK puri. Non convertire gli istogrammi aggregati in sequenze osservate.

Banco futuro di B. Prima A/A, poi ordini opposti con uguale servizio e frequenza. Per ogni metrica usare come tolleranza il maggiore tra escursione A/A e risoluzione dello strumento, senza fit sul confronto. Richiedere CPU globale/MiB migliorata oltre tolleranza in entrambi gli ordini oppure miglior continuità con CPU equivalente. Verificare banda, p99 e progresso del secondo flusso entro tolleranza, recuperi TCP e errori senza regressioni. Nessuna promozione da IRQ o tempi emulati.
