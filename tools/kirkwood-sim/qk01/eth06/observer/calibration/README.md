# SIM-05 e BUS-01 · quali costi includono le sonde?

Il costo CPU dei due controlli di sicurezza resta ignoto. SIM-05 ha un riferimento aggregato condizionato alle trame osservate, oltre a un motore temporale con costi esplorativi. BUS-01 misura operazioni e concorrenza in un altro profilo. Nessuna di queste prove consente di sottrarre una tariffa per controllo o attribuire alla sola rete le variazioni di CPU globale.

Revisione offline dei sorgenti del simulatore, riferimento ETH-06 a5c5803c73671ca4637f67810c4b4ed59ac74cbb, main 6fdc09c06b732a261fc7050324d702f64ff1c979. L'identificazione puntuale dei file letti è in `audit.json`. Eseguire da `tools/kirkwood-sim` con Python 3 e D impostata sulla directory di questi allegati.

```sh
(cd "$D" && sha256sum -c SHA256SUMS)
python3 -B "$D/replay.py" | cmp - "$D/audit.json"
```

Il replay ricalcola i coefficienti dall'insieme di sviluppo originario, confronta byte per byte il TSV di validazione e verifica le sette impronte BUS-01. Legge il risultato della simulazione pubblicato. Per rigenerare anche la simulazione si usa la procedura di `bus-v1/manifest.json`. Le frequenze richieste ai controlli derivano dall'ispezione dei raccoglitori d'archivio elencati sotto. Verificare le frequenze effettive e la fase relativa ai GET richiederebbe i grezzi.

## SIM-05

* `profiles/costs.json`, `core/lab.py:15–20` e `devices/services.py`. I 15 costi per evento sono ipotesi in ns. Per esempio IRQ 450/1200/3600, poll base 350/1300/6900, descrittore TX 110/340/700. In low, mid e high restano uguali sia la propagazione bridge/Orion di 1000/2000 ns sia il lavoro software di 1.064.351.600 ns per 8 MiB. Zero azzera tutti. Il valore software viene dalla mediana CPU thread GnuTLS r4, 10 chiamate isolate. La mediana di quattro chiamate miste è 1.144.782.020 ns, +7,56%. High usa ancora la prima. Fonte a7ea1b4ac7088a586804c0d31ba2ab07faddc455, `r4-smb-mixed-vs-solo.json`. La proiezione lineare in byte resta ipotetica. In `k6/sim06/application.py:81` le due mediane e la loro media intera definiscono invece tre scenari per seme.
* `adapters/sim05.py:11,28` usa 6 ns/B esplorativi su NFS con profilo diverso da zero. `profiles/sim05.py` include scenari MMIO 1500 ns, persistenza 3000 ns e sonda locale 500 ns per punto. Il loro significato è la sensibilità dei turni del driver. Mancano il percorso CESA, le richieste SSH periodiche di supervisione e la retroazione TCP.
* `adapters/physical/calibrate.py:34–50`. Sulle serie MAC fredde complete di sviluppo si calcola per kernel e domanda la mediana dei rapporti IRQ/s, poll/s e frazione softirq divisi ciascuno per trame TX valide/s. Per throughput complessivo, SMB, NFS, pausa SMB e p95/p99 dashboard si riusa la mediana assoluta. Il tabulato contiene i 54 valori e i denominatori. Su C2 si ottengono 0,0892573 e 0,0721702 IRQ/trama con SMB cifrato e rispettivamente NFS a 8 MiB/s o libero. Sono rapporti aggregati con il banco attivo.
* `adapters/k5_ethernet/validate.py`, serie Ethernet 5ae610359aea6580335a93343b0538ef2c437ac5. Le 76 finestre originarie si dividono fra sviluppo (14 osservatore, 18 MAC e 2 Samba), validazione TCP (26) e test (15 MD e una quotidiana). Le 23 aggiunte portano a 95 successi e quattro arresti. Le sessioni interrotte sono escluse per intero. Le serie 5, 6, 7 RX 125/500/250 µs e TX 0 hanno 17 posizioni fredde, confrontate con la serie 1. Il predittore usa la frequenza di trame della finestra da stimare. Per IRQ/s la direzione si inverte in 8/17 confronti, di cui 2/3 per RX 500 libero con errore percentuale assoluto medio di solo 1,478%. I sei valori assoluti costanti generano sempre parità previste. Validazione storica già osservata, nessuna nuova riserva.
* Per MAC e TCP due canali SSH indipendenti. Intervallo richiesto, silenzio massimo e avvio in secondi sono 1/3/8 per IRQ e 4/9/10 per salute. Limite 5500 IRQ/s. Il client pianifica la dashboard ogni 3 s senza sovrapporre richieste. Nelle 72 finestre di 60 s nominali delle sessioni complete, osservatore incluso, ci sono 20 campioni dashboard ciascuna. Le dieci sessioni complete MAC e TCP contano da 437 a 445 campioni IRQ **per sessione**, incluse le fasi esterne alle sei finestre. Nessuna divisione uniforme fra finestre. Il campo OFF dell'osservatore r4 coesiste con 434 campioni IRQ. Gli estremi TCP dei due servizi sono ulteriori letture nelle stesse finestre. Presenza e cadenza dei canali SSH restano indeterminate per l'ancoraggio GnuTLS, MD e uso quotidiano.

## BUS-01

* TS-419P+, H3 r5 S1, Linux 6.12.119, p1 52406872483181f1, RAID1 7042 inattivo. `qk01/ram/study.py` fissa 36 prove da 32 MiB su 16, 256, 1024 e 8192 KiB. `sustain.py` usa 512 MiB per operazione su 8192 KiB, tre rotazioni. Mediane sul tempo trascorso di lettura, copia e scrittura pari a 561,82, 466,11 e 529,25 MiB/s logici. Nessuna misura diretta di banda DDR. I controlli delle coppie riprendono prove isolate già contate. Il test indipendente del provider usa 8 MiB + 80 B con verifica successiva separata dal TX. Controlli di salute e campioni prima e dopo le prove RAM e le coppie, senza cadenza periodica nel corpo.
* La matrice con SSH e dischi ha otto configurazioni per tre rotazioni. Controllo locale prima del carico, poi fino a 18 giri con attesa di 1 s **più** controlli e scheduling. Guardia su delta IRQ ≤ 5500 × (Δt in secondi + 0,02) + 20. Solo verifiche agli estremi anche nello script di trasporto. SSH 24 MiB a 2 MiB/s, TX con 384 comandi head da 64 KiB, RX con una lettura e digest dopo la fine del trasferimento. Disco diretto sul volume MD a domanda 8 MiB/s per 10 s. Il tempo CPU globale comprende attività ulteriori rispetto al solo trasferimento. Lo script non documenta quante volte il controllo locale sia partito in ogni finestra.
* `qk01/ram/sensitivity.py:44–82` su ingresso 3aca4b108fcffc66b323575087a165fd15b4e61e, FIFO, allineamento centrale, CESA sintetica. Per 128/256/512 MiB/s, 372.925.010 B complessivi identici a drenaggio, i byte negli intervalli GET variano da 31.915.842 a 38.142.799 e 42.436.156. Sulle 453 sonde il p95 degli scarti appaiati di attesa del primo dispatch CPU rispetto a 256 è +198.307/0/+206.795 ns. Ci sono segni misti a entrambe le estremità. Scenari senza retroazione, estratti descrittivi con fit e aggiornamento del profilo disabilitati.

## Passo discriminante

In una nuova sessione GE0 mantenere due sorveglianze indipendenti attive e la stessa domanda. Cambiare un solo esecutore alla volta, prima in quiete e poi durante GET verificati. Fissare prima del carico fasi, frequenze, numero di richieste, arresti, margini e identità della sessione di riserva. Misurare separatamente il costo cumulativo dei due alberi di processo e il tempo globale. Registrare latenze di risposta e mancati controlli. Tenere separata la previsione condizionata alle trame misurate da quella autonoma. Conservare il modello precedente se la riserva indipendente non migliora scala e ordinamento.

## Impronte dei raccoglitori in archivio

```text
9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996  ethernet_guard.py
971bb94d2d8b577cd67d16a646252ce52abe50e4247dc490bb283b299087bc15  compare-mac.py
1a9c8bcf10ea46fa50427c7c85b712f770ced993459ac80bc68eca15bd48ea12  compare-mac-tcp.py
7b1691469b9573f1daf35583236ffbe8d6fedccc3d90eeb21a6b23cd2f359521  bus_matrix.sh
0e4e42d557cd8e9227ce0026404de13c5cf23c3696216e2eeea434843ead2eec  bus_matrix.py
8d3b2af36707dacaf87ce7ba64290079767426e009d584bdf01571c9fe4217dc  physical.sh
7032077488fba029fb2594d2cc03c97eb5a08f2d2c95f3defd965367ffd909cf  overlap.sh
```
