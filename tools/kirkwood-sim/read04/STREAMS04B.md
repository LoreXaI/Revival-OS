# READ-04B · Servono due dischi per servire due lettori?

**Il selettore nativo può già separare due sequenze.** Nell'ipotesi favorevole raggiunge i 152,12 MiB/s del modello a dischi assegnati. La stessa banda è possibile con un solo disco se i lettori condividono le pagine. Lo sfasamento delle aperture può invece far competere le sequenze sullo stesso membro. Questo replay riguarda due HDD sani e già in rotazione. Lascia intatti GROW512, MD e la candidata.

## Precedenti e limiti di trasferimento

| Precedente | Decisione e costo | Garanzia e controprova |
|---|---|---|
| [RAID1 Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L714-L844) e [RAID10](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid10.c#L750-L849) | Scansione delle copie. Prossimo settore, ultima posizione completata e richieste pendenti bastano per creare affinità implicita in RAID1. In RAID10 una copia near libera può ottenere distanza zero | Copie leggibili secondo MD. La scorciatoia near esclude far per salvaguardare la sequenza. Non estendere gli indici dei dischi o l'affinità a layout diversi |
| [FreeBSD GEOM Mirror, load](https://github.com/freebsd/freebsd-src/blob/main/sys/geom/mirror/g_mirror.c#L1493-L1549) | Due visite. Al carico per membro con memoria 7/8 sottrae due unità per contiguità o una per distanza sotto 1 MiB | Sceglie fra dischi attivi. L'offset inviato è una stima della testina. Provare sfasamenti prima di aggiungere punteggi e stato |
| [OpenMediaVault](https://docs.openmediavault.org/en/stable/administration/storage/raid.html) e [TrueNAS](https://www.truenas.com/docs/references/zfsprimer/) | Il primo delega a Linux MD con mdadm. Il secondo impiega ZFS, il cui [mirror 2.4](https://github.com/openzfs/zfs/blob/zfs-2.4.0/module/zfs/vdev_mirror.c#L169-L225) valuta coda e salto per copia | La documentazione conferma gli stack. Non attesta i parametri o le versioni installate. Nessun trasferimento di codice CDDL |
| Thomasian e Han [2005](https://digitalcommons.njit.edu/fac_pubs/19691/) e Thomasian [2006](https://digitalcommons.njit.edu/fac_pubs/18794/) | Ripartizione per zona con un confine, eventualmente adattato dal carico. Una coda condivisa richiede conoscenza dello stato dei dischi | Abstract consultati. Priorità al posizionamento e alla disciplina locale. Il profilo casuale e la disposizione trasposta non giustificano una divisione rigida per LBA in H3 |

## Replay indipendente

Dalla directory `tools/kirkwood-sim` con Python 3 e asserzioni attive eseguire

```sh
python3 -B -m unittest read04.test_streams04b
python3 -B -m read04.streams04b | sha256sum
```

Digest JSON `eefd6dc0ec06b7031578d0fdd96a18273a8d9cb4889cac6958d568ac8c05434e`. Nessun dataset privato richiesto. Riferimento READ-04 66537d67. [two_files](share.py) assegna un disco per lettore. [streams04b](streams04b.py) passa tutte le richieste alla stessa [Pair](selector.py) nativa, osservando i completamenti prima di nuove decisioni, senza conoscere le velocità future. A tempi uguali precedono le richieste già pronte e poi il lettore 0 a parità di evento.

Due lettori da 264 MiB su file più grandi. Calendario di [grants](front.py), crescita dopo 16.768 KiB, domanda a quanti da 64 KiB, FIFO per disco, 100 MiB/s ciascuno, 50 µs per comando più 10 ms sul primo o su discontinuità. Un intervallo contiguo assente per concessione produce un comando. Ogni lettore consuma al massimo 76,5 MiB/s su due corsie indipendenti, oppure entrambi usano una sola corsia serializzata da 110 MiB/s. La banda aggregata usa il tempo dal primo avvio all'ultimo byte sul filo. Il primo MiB di ciascuno include la partenza dal proprio avvio. Il p99 successivo usa rango superiore su 263 intervalli. Le code speculative sono addebitate anche se drenate dopo il termine.

| Ipotesi | GROW512 MiB/s | Con +512 KiB per lettore MiB/s | Salti con supplemento |
|---|---:|---:|---:|
| Due file distanti 1 GiB, due porte | 102,357 | 152,122 | 0 |
| Stesso file, aperture a 384 MiB di distanza | 102,357 | 152,122 | 0 |
| Stesso intervallo, richieste condivise | 102,357 | 152,122 | 0 |
| Due file, una porta | 109,613 | 109,676 | 0 |
| Un worker bloccato sui miss di entrambi | 101,374 | 150,434 | 2 |
| Secondo HDD da 40 MiB/s | 58,142 | 79,283 | 0 |
| Primo accesso di rd1 penalizzato di 400 ms | 94,991 | 136,402 | 0 |
| Vuoto da 3 MiB ogni 8 MiB | 36,302 | 143,582 | 68 |

- Sulle sequenze indipendenti simultanee a +512, 271.232 KiB per membro e residuo logico totale 1.792 KiB contro 768 senza supplemento. Sugli stessi offset sono 271.232 KiB totali su rd0 e altrettanti richiesti mentre la lettura era già pendente. Con offset a 8 MiB si riusano 263.040 KiB se trattenuti. Con soli 10 ms di riuso dopo il completamento scendono a zero. La durata è una sensibilità sintetica, non una scadenza introdotta in Linux. Le pagine richieste da ciascun lettore restano disponibili a quel lettore. Il modello non simula conflitti sui flag dei marcatori.
- Con due file e secondo avvio a 11, 12 o 13 ms la banda a +512 passa per 151,641, 106,517 e 151,554 MiB/s con 0, 135 e 0 salti. A 12 ms rd0 ha già completato i primi 128 KiB a 11,30 ms. Entrambi sono liberi e per il secondo lettore prevale rd0. Il risultato dipende dalla fase. Anticipando la consegna al trasporto di 128 KiB i tre casi hanno zero salti. Un secondo lettore di solo 1 MiB avviato a 500 o 501 ms impiega 54,62 o 26,15 ms. Primo accesso di rd1 a 410 ms è una perturbazione ipotetica separata dal costo del salto, senza attribuzione fisica a parcheggio o standby.
- Il supplemento non migliora in modo sostanziale la porta condivisa. La serializzazione del filo offre già tempo per preparare la lettura successiva. Le due porte non garantiscono due capacità indipendenti del single core. [ETH-06 nel replay v2](share.py) è un limite osservato senza lettura disco.

## Quale anticipo sta mancando?

`delivery` mantiene identico il calendario logico storage e varia soltanto quanto il produttore può avanzare prima che il consumatore abbia terminato il trasferimento. Ogni quanto ha un costo sul filo e l'ultimo deve essere consegnato. Il caso 110 per lettore è un controllo del modello senza limite CPU aggregato.

| KiB pendenti ammessi al trasporto per lettore | 0 | 128 | 256 | 320 | 384 |
|---|---:|---:|---:|---:|---:|
| MiB/s per lettore a 110, zero supplemento | 60,337 | 69,269 | 81,262 | 88,964 | 98,279 |
| MiB/s aggregati a 2 × 76,5, zero supplemento | 102,357 | 121,486 | 149,334 | 152,501 | 152,501 |

Si può recuperare il plateau nel modello **senza supplemento storage**, con memoria impegnata nel trasporto. Le pagine possono essere le stesse della cache. Evitare doppi conteggi. La sensibilità al punto in cui si considera consumato un marcatore impedisce di attribuire direttamente a MD i 60,34 MiB/s. In questo scenario i 320 o 384 KiB sono i primi valori sufficienti sulla griglia, senza valore di soglia operativa.

Per decidere servirebbe distinguere il consumo locale dal completamento sulla rete. Per NFS contano RPC effettive, richieste sovrapposte e worker bloccati, per SMB la profondità e il costo della cifratura, per HTTP Range il primo MiB e il riuso, per ReadyMedia distanza dei lettori e velocità richiesta. Il replay non emula questi servizi. Nei [riscontri GROW512](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/testing/grow512-191.md) NFS con lettura secondaria breve e GET concomitante differisce dalla coppia di file grandi. ReadyMedia e SMB cifrato rimangono senza riscontro equivalente.

**Raccomandazione**. Conservare MD nativo per i flussi indipendenti. Prima di proporre ulteriore anticipo verificare se le pagine già affidate al trasporto coprono la distanza utile. SCHED-01 potrebbe limitarsi ad ammettere la concorrenza sulla base degli intervalli richiesti e della pressione osservabile. Evitare pin al worker, ritardi imposti per allineamento e assegnazioni statiche per membro. Nessuna questione di affidabilità o retry viene qualificata da questa simulazione.
