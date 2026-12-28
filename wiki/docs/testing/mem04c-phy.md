# Che cosa cambia nel simulatore con il secondo turno PHY-01?

**MEM-04C · 96 ordinaria · sviluppo.** Il check isolato occupa l'intero core a 35,98 MiB/s logici. Il modello aggiornato conserva quel punto di lavoro, il costo globale e la geometria misurata. Una sola finestra non determina la quota del confronto fra pagine. L'errore nel GET da RAM impone inoltre di separare tempo CPU del produttore e attese esterne.

[MEM-04C](mem04c.md) · [PHY-01 e registro](phy01.md) · [Contatori](evidence/mem04c/v1/counters.json) · [Profilo e residui](evidence/mem04c/v1/profile.json) · [SATA](mem04c-sata.md) · [Confronto RAID1](mem04c-pagine.md)

[Riscontro fisico separato in RAM sulla 96](mem04c-ram1.md)

## Quali vincoli si trasferiscono?

Ripresi i 66 punti di PHY-01, le controverifiche e le impronte dei 45 ingressi dell'archivio resume-v1. [Code](evidence/phy01/resume-v1/queues.json), [bordi](evidence/phy01/resume-v1/edges.json) e [check](evidence/phy01/resume-v1/solo.json) sono osservazioni. La nuova mappa delle letture ne usa i limiti senza alterare il profilo dei vecchi replay.

* MD e due membri, massimo operativo 1.280 KiB, hardware 32.767 KiB, 128 segmenti da massimo 64 KiB, readahead 128 KiB, settori 512/4.096 B, allineamento DMA 511, minimo 4 KiB, ottimo 0, `nomerges=0`. Membri mq-deadline, 62 richieste, profondità 31. Nel guest SCSI contano i suoi 96 segmenti e la sua profondità 16. [Limiti e mappa](mem04c-geometria.md).
* `MemAvailable` 443.616–451.724 KiB. I due campioni buddy elencano 119.740 e 119.224 **KiB**, circa 116,93 e 116,43 MiB. Di questi 52 MiB in 13 blocchi di ordine 10. Sommare le liste alla memoria disponibile conterebbe due volte parte delle stesse pagine. La contiguità dei futuri buffer DMA rimane ignota.
* IRQ CESA FIFO 50. Journal, ksoftirqd, worker RAID1, smbd e due nfsd ordinari a nice 0. Nice −20 su un esecutore associato a writeback in quel campione. Una richiesta può passare fra esecutori con priorità diverse. Nessun costo CESA aggiunto automaticamente a NFS.
* `fifo_batch`, `max_block_size` NFS, parametri correnti di coalescenza e MSI runtime restano nulli nell'inventario iniziale. PCI_MSI assente dalla configurazione 96. La previsione 0/0 sul controller resta da verificare. Gli IRQ storage raggruppano le corrispondenze SATA, AHCI e ATA.

## Che cosa misura la saturazione?

In 47,87 s avanzano 1.722,1875 MiB logici e 3.445,3125 MiB letti sui membri. Il piccolo disallineamento ai bordi vieta di sostituire un contatore con il doppio dell'altro. Usare l'avanzamento da mdstat, dato che il numeratore sysfs rimane fermo. I 4.786 tick occupati comprendono 4.449 sistema, 331 utente e 6 softirq, iowait zero. Ne derivano **27,79024 ms occupati/MiB logico**, inclusi gli altri esecutori. Lo scarto fra 47,86 s occupati e 47,87 s di finestra spiega la differenza fra inverso del costo e velocità osservata.

La prima metà a circa 36,99 MiB/s sovrastima la seconda a 34,96 del 5,82%. Nel [modello SIM-08](sim08.md) le capacità imposte di 32, 64 e 96 producono circa 31,99, 63,97 e 95,86 MiB/s nel corrispondente esercizio nativo. Manca una previsione indipendente della capacità fisica. I circa 29,48 MiB/s prima dei client e 10,44 sotto concorrenza della r3 appartengono ad altre condizioni. Non si può stimare l'effetto della revisione firmware sottraendo le due misure.

Il rapporto fra 29.006 letture e 28.998 IRQ rende quasi indistinguibili i due costi fissi sul totale. Attribuire per intero il tempo alle letture implica circa 1.650 µs ciascuna e sbaglia di quasi 2 s nel quinto intervallo. Il modello solo IRQ fallisce nello stesso punto. [Le fusioni e le medie per intervallo](mem04c-sata.md) escludono anche una distribuzione composta solo da 64 e 128 KiB. Per identificare i coefficienti occorre variare separatamente comandi, notifica e confronto.

## Quando ricalibrare SIM-08?

**In scaletta dopo la misura del costo globale.** Il profilo di riferimento rimane immutato. Il comando `python3 -B -m mem04c.feroceon.budget` genera 30 condizioni ipotetiche. Per una frazione netta risparmiata `g`, costo iniziale `C` in ms/MiB e velocità logica `v`, il costo residuo vale `C × (1 − g)`. I punti di core recuperati a lavoro costante sono `v × C × g / 10`.

| Risparmio globale ipotetico | ms/MiB | Tetto solo CPU in MiB/s | Punti di core a 32 MiB/s |
|---:|---:|---:|---:|
| 0% | 27,79 | 35,98 | 0 |
| 5% | 26,40 | 37,88 | 4,45 |
| 10% | 25,01 | 39,98 | 8,89 |
| 15% | 23,62 | 42,33 | 13,34 |
| 20% | 22,23 | 44,98 | 17,79 |
| 25% | 20,84 | 47,98 | 22,23 |

1. Variare solo il predicato a parità di geometria, temperatura di cache, dati, cronologia e carico. Misurare il costo complessivo su dose uguale con controlli inversi. Il rapporto del microbenchmark da solo non determina `g`.
2. A pari velocità **effettiva** di check confrontare CPU residua, progressione di SMB e NFS, p95 e pause, durata fino al drenaggio. A 16 MiB/s con il 10% di risparmio sarebbero disponibili 4,45 punti, anche senza accelerare il check.
3. A core saturo cercare il successivo limite fra membri, EDMA, banda di memoria, lavoro pendente e controllo MD. Verificare anche la direzione opposta, a continuità applicativa fissata.
4. Ripetere nativo, frazionario e adattivo a costi vecchi e nuovi, stessi ingressi e fasi indipendenti. Un confronto più veloce restituisce prima il credito e può **concentrare** le emissioni. Misurare volume per ripresa, risvegli a vuoto, barriera, contesa di scritture, massimo e fine di entrambi i lavori. Se il vantaggio scompare sotto carico o deriva solo da lavoro rinviato, conservare il profilo attuale. Archiviare separatamente calibrazione e validazione.

## Perché il quarto GET resta un controllo di rete?

[Misure e consegne](evidence/phy01/resume-v1/report.json). Errori in ms con segno previsione meno misura, nell'ordine fisico. Sorgente RAM e RAID inattivo.

| READ MiB | MiB/s | Pausa ms | Repliche NAS | Errore durata ms | Errore worker ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 12,35 | 101,56 | 0 | +66,66 | +22 |
| 8 | 12,71 | 659,28 | 0 | +131,49 | +102 |
| 8 | 12,60 | 678,71 | 155 | +99,60 | +62 |
| 1 | 10,72 | 299,08 | 260 | −537,31 | +12 |

Le pause massime calano dell'84,60% e del 55,93% a costo del 2,81% e del 14,95% di banda. La previsione congiunta fallisce. Nell'ultima finestra il massimo è sottostimato di 212,01 ms. La READ 47 comprende 0,158 ms prima dell'invio, 66,906 fino all'intestazione, **229,726 per il drenaggio al proxy**, 1,858 alla ricezione e 0,435 alla destinazione. Sottraendo la mediana delle altre READ complete (9,481 ms), l'eccesso è 220,245 ms. Anche togliendolo per intero rimarrebbero 317,066 ms di errore sulla durata. È una scomposizione retrospettiva.

Lo slot `b2` del turno 96 ha 35.816 − 35.556 = 260 segmenti di scarto, 376.480 B ritrasmessi, zero DSACK NAS, 159 fuori ordine al PC, un RTO e un recupero. Il **B2 storico** aveva 526 repliche, 35 fuori ordine e transito da 237,460 ms nella READ 42. Nessuno dei due bilanci assegna gli eventi alla singola pausa. La READ 47 fisica storica con 9+9+12 MSS è ancora un altro episodio. Conservare separatamente i TLP A e B alle code di dati e credito, C per mancate consegne interne e D per il controllo in chiusura senza payload (224,506 ms). I massimi da 220,555 e 211,730 ms di SIM-07 e SIM-07B non identificano un timer comune. [Ricostruzione delle famiglie](mem04b.md) e [SIM-07](sim07.md).
