# Kirkwood · risultati della fase 5 offline

**L'inversione fra C1 e C2 a 320 µs scompare quando il tempo avanza all'interno del poll.** Con gli stessi arrivi basta però spostare la fase TX a 402 µs per ottenere di nuovo un vantaggio CPU di C1. A 400 µs il segno cambia tra le repliche. Il risultato dipende dalla posizione dell'arrivo rispetto alla lettura delle cause. La scelta della build richiede una misura fisica.

[Metodo e riproduzione](SIM05.md) · [Dati e cronologia del primo poll](examples/k5/findings.json) · [Matrice individuale](examples/k5/matrix.tsv) · [Confronti appaiati](examples/k5/contrast.tsv) · [Dataset di esempio](examples/k5/sample/manifest.json) · [Verifica delle misure fisiche](EXTERNAL.md) · [Passaggio di consegne](HANDOFF.md)

## Cosa sposta la graduatoria

Nei 6 ms osservati si offrono gli stessi dodici lotti TX e ACK RX alle tre build, con due porte del 7042, coalescenza SATA 0/0, Ethernet RX/TX 250/0 µs e produttore software. Valori della CPU occupata in µs virtuali, mediane di tre semi. C2 comprende C1. Credito TX 64 in entrambe, budget condiviso su r4. La differenza nell'ultima colonna è calcolata prima su ogni coppia e poi riassunta come minimo e massimo. Valori negativi favoriscono C2.

| Modello | Fase TX | Costi | r4 | C1 | C2 | C2 meno C1 |
|---|---:|---|---:|---:|---:|---:|
| Storico e SIM-05 | 80 µs | medi | 1.925,421 | 1.925,421 | 1.909,821 | −15,600 |
| Storico e SIM-05 | 320 µs | medi | 1.925,421 | 1.925,421 | 1.909,821 | −15,600 |
| Storico e SIM-05 | 80 µs | alti | 3.847,776 | 3.847,776 | 3.764,976 | −82,800 |
| Storico | 320 µs | alti | 3.747,216 | 3.664,416 | 3.764,976 | +96,960 … +100,560 |
| SIM-05 | 320 µs | alti | 3.747,216 | 3.664,416 | 3.581,616 | −82,800 |
| SIM-05 | 400 µs | alti | 3.747,216 | 3.664,416 | 3.642,736 | −21,680 … +8,880 |
| SIM-05 | 402 µs | alti | 3.747,216 | 3.664,416 | 3.703,856 | +39,440 |

A 320 µs con costi alti C2 passa da 24 IRQ e 24 poll a 12 IRQ e 12 poll. A parità di carico la riduzione di CPU ha una contropartita. Nel nuovo modello il p95 RX mediano è 480,480 µs per C2 contro 404,020 µs per C1, perché il completamento osservato dal cliente è accreditato a fine callback. Il p95 dell'attesa del produttore scende da 245,380 a 238,480 µs. Sono 480 RX e 12 richieste del produttore per replica. Con 12 osservazioni il p95 per rango superiore equivale al massimo.

### Primo poll C2 del caso edge, seme 17

| Istante in µs | Passaggio |
|---:|---|
| 263,876 | Ingresso. Il controllo storico applicava già la scrittura di riarmo in questo istante |
| 327,668 | Arrivano 63 TX. Il MAC registra la causa mentre la linea è mascherata |
| 405,976 | Prima lettura MAIN di SIM-05, dopo 40 RX e 40 refill |
| 406,926 | Lettura EXT, TX ora recuperabili nello stesso poll |
| 415,306 | Termine del primo poll del solo controllo storico, senza quei TX |
| 473,076 | Nuova lettura MAIN di SIM-05 |
| 474,026 | Richiesta ed esito positivo del completamento |
| 474,416 | Scrittura software della maschera, 1,340 µs dopo l'ultima MAIN |
| 474,806 | Uscita. Dei 210,930 µs trascorsi, 193,280 sono CPU NAPI e 17,650 sono hard IRQ |

**Sensibilità.** A costi alti la zona favorevole a C1 è stretta nel dominio esplorato. A 402 e 404 µs il segno è concorde, a 406 µs il vantaggio numerico torna a C2 ma resta sotto la variabilità, a 410 µs risulta di nuovo netto. A costi medi, 304 e 306 µs producono segni discordi. Gli intervalli esplorati hanno passo 2 µs. Tre semi non costituiscono un intervallo di confidenza.

Con fase 306 o 400 µs spostare la sola scrittura fra inizio e fine del costo di riarmo lascia invariato il delta CPU. Il driver ha già deciso se raccogliere TX. Invece a 400 µs aggiungere 500 ns di sonda in ingresso e 500 ns in coda porta l'intervallo da −21,680 … +8,880 a −45,960 … −13,400 µs. Si mantiene l'astensione per l'escursione delle repliche. Anche una sonda ipotetica può modificare la sequenza che si vuole osservare.

## Avanzamento e dischi

- Spostando una completion SATA ogni 2 µs da 0 a 60 µs, i 31 casi C2 di ciascun motore consumano tutti 38,991 µs di CPU. L'attesa del produttore varia da 15,510 a 21,750 µs, mediana 21,750 µs. Fra gli offset di 2 e 60 µs restano i 6,240 µs della fase 4, di cui 4,640 µs di IRQ e 1,600 µs differiti. Cambia quale lavoro precede il produttore.
- Nel controllo TX continuo, RX con timer zero rimane nel registro. Nelle tre build arriva a destinazione dopo 326,100 µs, con 14 poll complessivi. Il controllo abbreviato a 60 µs chiude dopo tre avvii di poll con una RX ancora pendente. Sono nove timeout espliciti. Le nove prove a raffica a costo alto con scarti sono escluse dalla scelta.
- Sul profilo NFS libero l'aggiunta delle letture di check porta la CPU da 1.552,920 a 1.852,440 µs e il p95 di attesa del produttore da 19,070 a 25,310 µs, senza differenza fra build. La domanda NFS è imposta e il check rappresenta completamenti aggiuntivi. La prova non misura il lavoro reale di MD.
- Il [controllo SATA separato](examples/k5/sata.json) mantiene 480/480 sequenze con conteggio conservato e 448/480 con azzeramento. Due risposte bastano a distinguere le ipotesi. La seconda cade fra MAIN e ACK su un'altra porta senza ulteriore IRQ che possa nascondere la mancata notifica. Il profilo 0/0 resta il controllo. Sui due host attivi simulati si ritirano 128 risposte ciascuno, con ordine Orion 21 poi 9 e stati indipendenti. Il modello non associato conserva dati mancanti, quello vuoto non produce lavoro.
- [SATA-01](https://github.com/LoreXaI/Revival-OS/blob/c6033672f863268b6b09c48972534d5944078812/docs/evidence/v1.91-rc1/sata-mv/k5/README.md) supera dtc e Kbuild. Il DTB passa da 11.620 a 11.548 byte e l'inversione restituisce gli stessi byte di r4. Configurazioni e immagini di riferimento r4/C2 verificate su copie. GE1 e PCIe preservati nel DTB. Il binding del SoC e il cablaggio delle prese restano da qualificare con la [scheda dedicata](https://github.com/LoreXaI/Revival-OS/blob/c6033672f863268b6b09c48972534d5944078812/docs/evidence/v1.91-rc1/sata-mv/k5/qualification.md). Nessun flash, avvio di immagine o accesso al banco da A.

## Dati e revisione

Sui 771 replay simulati sono disponibili 753 esiti completi, 9 errori e 9 timeout, 15.941 decisioni e 14.732 record di callback temporizzate inclusi quelli censurati. La vista statica registra 371 astensioni, 63 parità, 116 configurazioni dominate, 17 preferenze circoscritte e 204 esclusioni, compresi i casi senza tutti gli obiettivi come il solo spostamento SATA. I punti di frontiera sono 410. L'equità spesso satura a uno. La misura di attesa va letta a parte.

L'[importazione storica](adapters/k5_ethernet/README.md) conserva 99 finestre fisiche. Sono state riconciliate 18 finestre native e 42 di coalescenza con 84 coppie di osservazioni TCP. Sono 42 le finestre comuni alla fase 4. Le nuove sono 18 complete più cinque nelle sessioni interrotte. A NFS libera la previsione condizionata agli stessi frame MAC sbaglia gli IRQ/s del 30,18% a 125/0, dell'1,48% a 500/0 e del 22,61% nel controllo finale 250/0. Anche a 500/0 inverte due volte su tre il segno rispetto al controllo. Una media accurata non garantisce un ordine affidabile.

Il [protocollo di riserva](HOLDOUT.md) separa l'analisi dei dati di B dalla matrice SIM-05. La singola misura prioritaria è una **traccia temporale per callback dall'ingresso all'ultima MAIN e alla scrittura di riarmo**, con TX, RX, tentativi e successi di refill, esito del completamento e sovrapposizione IRQ se misurabile. Occorre confrontare sonda spenta e accesa. B ha confermato che C0 non offre questi tempi ed ETH-T0 richiede una nuova build. La scrittura MMIO non osserva lo stato elettrico.

### Verifiche

La fase 4 è stata congelata in clone pulito a `841208db2052f92c416d7f7d2062d29ce6f6b75e`. Prima delle modifiche sono stati eseguiti i 33 test originali, il controllo Ethernet, la suite SATA senza albero e le generazioni sample e physical. Con l'albero 6.12.119 r4 sono poi passate le sei suite Ethernet, i 27 test SATA e il confronto nativo di 22.267 callback su 13 configurazioni. I 5 test del ramo SATA verificano il nuovo allegato. Le revisioni indipendenti hanno portato a distinguere la precedenza CPU al bordo della lettura, a controllare coperture parziali, ordine MAIN/EXT, finestre sovrapposte e indici locali di porta.

Due cloni puliti di `85fcc996e4d66e0a69399f6d064ca707acbd8c66` con PYTHONHASHSEED 19 e 38 superano 70 test ciascuno. I 29 file scientifici di fase 4 sono invariati, incluse 505 simulazioni, 76 finestre fisiche e 17.295 decisioni. Per SIM-05 coincidono i [26 file scientifici](examples/k5/scientific.sha256) del campione e della campagna. I manifest coincidono salvo il timestamp della base v1. Le nuove impronte riflettono tracce, decisioni, inventario storage e popolazione differenti. [Manifest esteso](examples/k5/full-manifest.json) e [base v1](examples/k5/v1-manifest.json). Entrambi i rami superano MkDocs in modalità strict online e offline.
