# K5 · Limite READ SMB sul TS-419P+

Il confronto fisico usa C2+C0, coalescenza RX/TX 250/0 µs, una USB r4 e RAID1 sano e inattivo. Entrambi i membri sono sul controller PCIe 88SX7042. Il SATA integrato risulta senza driver associato in questa configurazione. Il banco ha usato file sintetici distinti e un listener Samba temporaneo in sola lettura. Il listener ordinario e il suo limite da 8 MiB sono stati verificati alla chiusura. [Riferimento Ethernet C2](https://github.com/LoreXaI/Revival-OS/blob/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/kernel-mv643xx-c-series-results.md)

## Blocchi appaiati a 8 MiB e 256 KiB

Due GET isolati da 25 secondi hanno preceduto sei coppie da 60 secondi. NFS è stato offerto a 8 MiB/s nelle prime tre coppie, poi senza tetto. Ordine AB, BA, AB per il carico limitato, BA, AB, BA per quello libero. A è READ 8 MiB. Fra le finestre viene riavviato il solo listener isolato per verificare la negoziazione effettiva. Cifratura CCM, firma, versione SMB, crediti e software del client restano costanti. Il record di callback usa la sonda sullo stesso binario client, con identica strumentazione su tutti i bracci. I tempi includono il costo della sonda.

Tutte le 14 finestre hanno raggiunto il termine previsto con verifica SHA-256 dei prefissi SMB e delle letture NFS. Gli arresti a fine intervallo sono censurati. I byte arrivati dopo il termine sono distinti dai byte utili. Non si sono verificati timeout. Nelle dodici finestre miste sono disponibili campioni TCP dello stesso socket per ciascun servizio. La massima pausa file include la coda fino al termine; gli intervalli fra READ completati escludono estremi non chiusi. I rapporti CPU e IRQ per MiB sono stime, perché endpoint di sistema e progresso applicativo hanno intervalli adiacenti ma non identici. In una finestra la CPU cumulativa eccede di 25 ms la differenza degli estremi su uptime. L’export conserva i tick e lascia nullo il campo normalizzato che richiede estremi comuni. Il p99 è il massimo campionato ogni tre secondi nella singola finestra.

I GET isolati hanno misurato primo READ a 7,105 s con 8 MiB e a 1,256 s con 256 KiB. I dati misti sono mediane di tre finestre per braccio e offerta NFS.

| Indicatore | NFS 8 MiB/s, 8 MiB → 256 KiB | NFS libero, 8 MiB → 256 KiB |
|---|---:|---:|
| Throughput SMB, MiB/s | 2,133 → 2,204 | 1,067 → 1,196 |
| Throughput NFS, MiB/s | 7,950 → 7,950 | 23,650 → 23,583 |
| Primo READ completato, s | 5,674 → 1,174 | 11,040 → 1,255 |
| Massimo intervallo chiuso fra READ, s | 9,004 → 0,359 | 13,969 → 0,531 |
| Massima pausa file, s | 9,100 → 1,200 | 14,000 → 2,700 |
| Dashboard p95, s | 1,896 → 2,043 | 2,241 → 2,218 |
| Dashboard p99, s | 2,029 → 2,185 | 2,550 → 2,326 |
| Ritrasmissioni SMB per MiB TCP del socket | 1,248 → 2,641 | 2,584 → 2,260 |
| Ritrasmissioni NFS per MiB TCP del socket | 1,068 → 2,827 | 1,854 → 2,433 |
| IRQ/MiB applicativo, stima | 59,816 → 73,063 | 67,423 → 69,132 |
| CPU ms/MiB applicativo, stima | 103,041 → 101,255 | 42,448 → 41,539 |

| NFS | Coppia | Ordine | Prima risposta 8 MiB → 256 KiB, s | Pausa file 8 MiB → 256 KiB, s | SMB 8 MiB → 256 KiB, MiB/s |
|---|---:|---|---:|---:|---:|
| 8 | 1 | 8 MiB prima | 5,510 → 1,372 | 9,100 → 1,600 | 2,133 → 2,117 |
| 8 | 2 | 256 KiB prima | 5,674 → 0,938 | 8,300 → 1,100 | 2,133 → 2,292 |
| 8 | 3 | 8 MiB prima | 7,907 → 1,174 | 10,100 → 1,200 | 2,133 → 2,204 |
| Libero | 1 | 256 KiB prima | 11,040 → 1,135 | 14,000 → 3,100 | 1,067 → 1,229 |
| Libero | 2 | 8 MiB prima | 13,967 → 1,255 | 14,000 → 2,700 | 1,067 → 1,196 |
| Libero | 3 | 256 KiB prima | 10,493 → 1,299 | 14,200 → 2,300 | 1,067 → 1,192 |

In tutte le sei coppie, 256 KiB ha ridotto il tempo del primo READ e la pausa massima del file. Con NFS libero il throughput SMB è salito in tre coppie su tre. Con NFS limitato la riduzione delle pause si accompagna a più IRQ per MiB stimati e a un p95 dashboard leggermente più alto. Le due serie non stabiliscono quale componente abbia determinato le pause. Le osservazioni sono specifiche della C2, dei client e del carico provato con RAID inattivo.

Il wrapper locale conserva SHA-256 `58028b871fb2ea6e31b35e555a98cabd9bc53980195f5840c8f7d0acd1012199`. Identità `.notes` C2 `7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9`. Il lavoro futuro deve verificare carichi più lunghi, osservare il provider effettivo e ripetere una coppia durante una verifica RAID già programmata. [Dati per finestra](smb-server-data/k5-physical/pause.tsv) · [Metodo di osservazione delle pause](smb-datapath.md)

### Differenze appaiate

Per 256 KiB meno 8 MiB, mediana e intervallo min–max. Con NFS a 8 MiB/s il primo READ scende di 4,736 s [4,138–6,733] e la pausa massima del file di 7,500 s [7,200–8,900]. Il throughput SMB varia di +0,071 MiB/s [−0,017,+0,158]. Con NFS libero il primo READ scende di 9,905 s [9,193–12,712] e la pausa massima del file di 11,300 s [10,900–11,900]. Il throughput SMB cresce di 0,129 MiB/s [0,125–0,163]. I percentili dashboard sono nearest rank, con 20 campioni per finestra mista e 9 in ciascun GET isolato, 258 risposte valide in totale.

## Dimensioni attorno alla soglia del backend

Tre GET sintetici completi da 16 MiB hanno usato un relay TCP temporaneo che inoltra invariati i frame SMB e riduce in memoria le lunghezze dei transform. Il relay è usato esclusivamente in una verifica separata dalle finestre di prestazione. Non sono pubblicati i frame o il contenuto. Il client ha verificato i tre digest sui file ricevuti dal TS-419P+. Il relay sul PC ha contato le lunghezze dei messaggi dal NAS al client.

| READ | Messaggi pieni B × numero | Coda B | SMB isolato, MiB/s | SMB con NFS libero, MiB/s | NFS libero, MiB/s |
|---|---:|---:|---:|---:|---:|
| 96 KiB | 98.384 × 170 | 65.616 | 5,771 | 2,428 | 24,167 |
| 120 KiB | 122.960 × 136 | 65.616 | 5,231 | 2,441 | 21,850 |
| 128 KiB | 131.152 × 128 | — | 2,815 | 1,177 | 23,200 |

Le colonne di throughput provengono da sei finestre distinte senza relay, una per taglia e offerta, con digest verificati. Il vettore CESA 37 ha totalizzato rispettivamente 6.694, 4.972 e 1.512 IRQ nelle finestre isolate. Nelle finestre miste ha totalizzato 6.994, 5.666 e 1.342 IRQ. Sono delta globali inclusivi delle altre operazioni della finestra. Per READ da 128 KiB il messaggio completo supera 131.072 B di 80 B. La lunghezza osservata e il contatore CESA non identificano il provider del singolo PDU. Il banco conserva perciò l'attribuzione come ignota. La replica bilanciata confronta successivamente 120 e 128 KiB a NFS libero.

[Finestre soglie](smb-server-data/k5-physical/threshold.tsv) · [Framing verificato](smb-server-data/k5-physical/threshold-wire.json) · [Audit del provider C2](tools/smb-datapath/provider/c2.md)

### Replica bilanciata a NFS libero

Quattro finestre da 60 secondi, in due coppie, con ordine invertito. Le quattro copie SMB e le letture NFS sono integre. La velocità è misurata sui byte utili prima del termine.

| Coppia | Ordine | SMB 128 → 120 KiB, MiB/s | NFS 128 → 120 KiB, MiB/s | Pausa file SMB 128 → 120 KiB, s | IRQ CESA 128 → 120 KiB |
|---|---|---:|---:|---:|---:|
| 1 | 120 poi 128 KiB | 1,160 → 2,500 | 23,183 → 22,383 | 4,800 → 2,100 | 1.496 → 5.870 |
| 2 | 128 poi 120 KiB | 1,175 → 2,576 | 23,233 → 23,200 | 2,300 → 0,900 | 1.588 → 5.984 |

Il divario di throughput si ripete in entrambe le direzioni di ordine. Con 120 KiB il p95 della dashboard è salito di 0,490 s e 0,406 s nelle due coppie, con 20 campioni per finestra. Gli IRQ CESA sono delta del vettore di sistema. La differenza fra taglie e IRQ resta un’associazione misurata, con attribuzione del provider al singolo messaggio ignota. Per separare granulometria e percorso del provider occorrono bracci alla stessa taglia con attribuzione verificata. Il massimo READ di produzione resta 8 MiB. [Dati per finestra e connessione](smb-server-data/k5-physical/threshold-replicate.tsv)
