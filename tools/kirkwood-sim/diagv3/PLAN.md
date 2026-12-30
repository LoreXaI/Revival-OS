# DIAG v3 · Criteri del laboratorio

Prima consegna autonoma per A e B su DIAG v2 kit2. H3 ordinaria resta
l'unica destinazione di ritorno finale. Riferimento V3-REF con sonde spente,
RX128 TX512 e temporizzazione ordinaria. Un solo delta per confronto.
Nessuna variazione al formato dei descrittori, agli offload, a TSQ, a NFSD,
alla geometria di storage o al ritmo del peer nel confronto guard.

1. Misurare V3-REF contro il riferimento v2 a parità di strumenti, volumi,
   residenti, clock e stato servizi. A/A prima di AB e BA. Separare preflight,
   intervallo utile e drenaggio. Usare il maggiore tra risoluzione e massima
   escursione tra i riferimenti come tolleranza di ciascuna metrica. Se le
   finestre non sono comparabili, nessuna attribuzione del costo residuo.
2. Prima prova guard. Previsione congelata da TX-RECLAIM-01 a eventi fissi,
   una lettura evitata per ogni raccolta R o TR senza E. Nessun vantaggio
   assegnato a priori in punti CPU, IRQ o banda. Vietato aggiungere readback
   MMIO in quel punto. Joint solo con prova di svuotamento entro 16.
3. Separare diagnosi attiva e prestazioni. Per ciascun ordine richiedere
   CPU globale per MiB o continuità migliore oltre tolleranza e le altre
   metriche entro tolleranza. Verificare anche banda, CPU processo, p95,
   p99, massimo ed eccesso delle pause, progressi dei servizi, softirq,
   memoria, MAC, recuperi TCP e costo della strumentazione.
4. Zero tolleranza a identità dubbia, errori dati, mancato progresso, code
   non drenate, nuovi errori MAC o kernel, mancata conferma di ritorno.
   Mantenere i veti del custode. Fallimento dell'osservatore o campione
   incompleto comporta esclusione dalla graduatoria. Nessuna promozione
   in base al solo conteggio delle operazioni.
5. Le prove indipendenti di proprietà RX, cessione NFS e readahead possono
   escludere singoli profili senza bloccare il lotto TX. Il confronto nativo
   su md0 di A e B precede la graduatoria RA. Nessun effetto di una patch
   dedotto da un'altra. Nessun accesso di C al NAS.
