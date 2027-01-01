# RAID1-READ-03B · Quanto costa anticipare il marcatore?

**A 17 MiB il modello distingue NATIVE512 da BOUNDED. A 16 MiB + 192 KiB le due code coincidono.** Usare il secondo taglio per confrontare la fase iniziale con GROW512 e il primo per verificare la maggiore esposizione di NATIVE512. La previsione appresa del calo di concessioni pareggia quella manuale. Nessuna regola appresa entra nel kernel.

Preselezione su `experimental/kirkwood-sim`, Linux 6.12.119, MD128, p1 di destinazione `464d73db`, Metodo Revival 1.1 di main `cde24dfb`. [Prove precedenti e tracce ARM926](raid1-read-03.md) · [Controlli sui tempi H3](h3-timing.md) · [Indice](index.md). Nessuna nuova misura fisica.

## Perché due passi da 512 KiB possono comportarsi diversamente?

Il [modello dei marcatori](evidence/raid1-read-03b/v1/markers.json) parte da una lettura fredda contigua con marcatore atteso a pagina 32 e file ben oltre l’ultimo taglio. Dopo 130 rinnovi da 32 pagine, NATIVE512 e BOUNDED emettono una volta 64 pagine e poi 128. Ogni pagina vale 4 KiB. La prossima posizione attesa è la fine della nuova finestra meno `async_size`. NATIVE512 mantiene asincrona l’intera finestra. BOUNDED lascia 32 pagine asincrone. Il riferimento GROW512 conserva il salto diretto dopo 4096 pagine.

| Indicatore ideale | REF | GROW512 | NATIVE512 | BOUNDED |
|---|---:|---:|---:|---:|
| Prima crescita, pagina | — | 4128 | 4192 | 4192 |
| Coda a 16 MiB + 192 KiB, KiB | 192 | 576 | 192 | 192 |
| Coda a 17 MiB, KiB | 128 | 256 | 768 | 256 |
| Media di 64 tagli da 16 a meno di 20 MiB, KiB | 160 | 350 | 658 | 330 |
| Media di 16 tagli da 48 a meno di 49 MiB, KiB | 160 | 352 | 736 | 352 |
| Massimo sui tagli a regime, KiB | 192 | 576 | 960 | 576 |
| Pagine utili emesse con passo 128 su 264 MiB | 0 | 63424 | 63296 | 63296 |

Tagli ogni 64 KiB, peso uniforme. Spostando il primo marcatore a pagina 48 o anticipando la crescita di un rinnovo, la differenza di 512 KiB a 17 MiB rimane in tutte e quattro le combinazioni. A 16 MiB + 576 KiB scompare in due casi su quattro. È una proprietà della griglia ipotizzata. Metadati, salti di cache, contrazione ed EOF possono alterare i settori misurati.

A 100 MiB/s le 128 pagine di NATIVE512 corrispondono a 5 ms di consumo al rinnovo, contro 1,25 ms per BOUNDED, solo se sono già disponibili. Verificare che questa distanza riduca davvero le pause del lettore senza peggiorare il traffico concorrente. A pari servizio la coda minore favorisce BOUNDED o GROW512. Una contrazione applicata al primo rinnovo fra 48 e 64 MiB conserva le pagine già emesse, rispettivamente 128 e 32. Il modello impone esplicitamente la riduzione del passo a 32 e il riaddestramento da freddo.

## Che cosa cambia con 512 MiB e un client separato?

Nei [100 bordi storici](evidence/raid1-read-03b/v1/edges.json) di DIAG v2, il minimo campionato di `MemAvailable` era 459728 KiB per le letture locali lunghe, 463856 KiB su NFS singolo e 462576 KiB con secondo lettore. I campioni locali seguono pre, fine, drenaggio e stabilità. Quelli NFS seguono le tre istantanee pubblicate. `MemAvailable` include memoria recuperabile. Non consente di ricostruire la RAM libera o un minimo fra due bordi.

La [sensibilità della memoria](evidence/raid1-read-03b/v1/memory.json) calcola il ricambio minimo richiesto se il budget per i dati resta fisso. Con 512 MiB nominali, riservandone 64 per altro, restano 448 MiB. Per 264 MiB utili le due copie loopback richiedono 528 MiB e almeno 80 MiB di ricambio. Con rilascio del client ogni 8 MiB ne servono al picco 272. Sul server separato la sola copia locale richiede 264 MiB. Per 512 MiB utili anche il server separato richiede almeno 64 MiB di ricambio. Sono esclusi prefisso speculativo, metadati, buffer di rete e concorrenza. I budget sono ipotesi e non derivano da `MemAvailable`.

Le protezioni termiche e le operazioni SMART restano indipendenti. Per il veto di memoria il modello richiede contemporaneamente meno pagine libere delle riserve più 256 e meno pagine file inattive di un trentaduesimo della RAM più pagine sporche e in scrittura. Sulle quattro tracce pregresse mancano riserve e pagine sporche effettive. Nei nove incroci ipotetici tra riserve di 4/8/16 MiB e somma sporche e in scrittura di 0/16/32 MiB, nessun bordo di 8 MiB attiverebbe il veto. Fra i bordi lo stato resta ignoto. Il ricambio delle cache può verificarsi con numerose pagine pulite recuperabili.

## Vale la pena apprendere la soglia?

**Escludere il classificatore dall’esecuzione.** Il [protocollo fissato prima del fit](https://github.com/LoreXaI/Revival-OS/blob/b4dd4d751f2074f0e40f3396c31a3ef396e1eb08/tools/kirkwood-sim/raid1read03b/PLAN.md) utilizza esclusivamente [quattro dosi di sviluppo note](evidence/raid1-read-03/cache-v1/arms.json). Obiettivo della previsione è un calo sotto 32 concessioni GROW512 nei successivi 16 MiB. Si osservano pagine libere, file inattive e concessioni dell’intervallo precedente. Nessuna misura fisica, previsione sintetica, identità, posizione assoluta o dato futuro entra nell’addestramento.

[Confronto per avvio](evidence/raid1-read-03b/v1/continuity.json), 14 finestre per dose e due dosi per gruppo. Le due letture dello stesso avvio restano sempre insieme. Si scambiano addestramento e verifica tra RAM nominale da 160 e 256 MiB.

| RAM di verifica | Errori costante su 28 | Persistenza | Regola manuale | Albero |
|---|---:|---:|---:|---:|
| 256 MiB | 17 | 2 | 0 | 0 |
| 160 MiB | 19 | 2 | 1 | 1 |

La persistenza prevede lo stesso esito del blocco precedente. La regola manuale presume un calo anche con meno di 4096 pagine libere. La ricerca esaustiva fra confronti interi di profondità massima due restituisce in entrambi i versi il solo confronto `free < 4096`. L’unico errore è un falso allarme. Le alternative possono divergere fuori traccia. Due avvii già osservati e finestre correlate non bastano per validare un predittore prospettico. Prevedere meno concessioni non dimostra che ridurre il passo migliori la latenza, la CPU o la banda. Non applicare questa soglia come veto di memoria.

## Come riprodurre?

[Manifesto](evidence/raid1-read-03b/v1/manifest.json) · [Impronte](evidence/raid1-read-03b/v1/SHA256SUMS.txt) · [Sorgenti](https://github.com/LoreXaI/Revival-OS/tree/714c45bb0198ba18a447c24d4cd6e86ddc9de3c4/tools/kirkwood-sim/raid1read03b).

Da `tools/kirkwood-sim` eseguire il replay offline e i test.

```sh
python3 -B -m raid1read03b
python3 -B -m unittest discover -s raid1read03b -t .
```

Per ricostruire i bordi aggiungere `--physical` con il percorso locale di [raid1-read-phy](https://github.com/LoreXaI/Revival-OS/tree/f1eec6b758b80f5f6c73a7e7eefeb4f3cbb611a4/wiki/docs/testing/evidence/raid1-read-phy). Con `--out` si crea una directory nuova. A e B mantengono la decisione sul confronto fisico e sul ritorno a MD128, A il raccordo con il laboratorio di main.
