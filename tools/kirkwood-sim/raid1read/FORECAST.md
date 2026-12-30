# RAID1-READ-01 r2 · Ipotesi prima del guest

Base candidata a6c926c, simulatore 2875512, main cde24df, mandato 812e62a8.
A parità di lettura fredda N256 su ext4, il solo 4096 KiB sui membri non
modifica la finestra del file aperto su MD. A 128/256/512/1024 KiB su MD
prevedo meno richieste per MiB fino al primo limite di aggregazione.
Escludere proporzionalità oltre quel limite. Non prevedo che questo basti
a far lavorare un secondo disco su un flusso contiguo.

Prima scelta per il confronto fisico a costo minimo, 128 contro 1024 e
il più piccolo punto di pari aggregazione, su stesso file in ordine inverso.
Conservare 128 se a pari dose non migliorano CPU/MiB o continuità o banda
oltre la dispersione A/A e la risoluzione di due bordi nei due ordini,
oppure se peggiorano concorrenza, memoria o lettura inutile oltre tali limiti.
Un avvio è un controllo funzionale, non tante repliche quante le READ.
Veto a mismatch, warning, errore, cache non controllata o mancato rientro.
Sul guest tenere separati codici, contatori e tempi.

Sul selettore alternato a regioni da 4 MiB la ripartizione non dimostra
parallelismo. A finestra 128 KiB mi attendo poca sovrapposizione. Provo
anche a pari anticipo con finestra maggiore e, se serve, WILLNEED locale,
sempre sul file. Un cambio ogni 256 KiB a 80 MiB/s vale 3,125 ms di
trasferimento. Con riposizionamento di 8 ms prevedo regressione.
Senza un vantaggio sul miglior nativo a parità di anticipo, nessuna
patch di distribuzione. Solo immagini sintetiche offline.
