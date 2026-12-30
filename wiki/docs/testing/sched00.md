# Quando il check lascia spazio al lettore?

**SCHED-00 · 1.91 a `4734d02`, TS-419P+, Linux 6.12.119.** Nel guest la stessa velocità media di manutenzione nasconde finestre molto diverse. A limite nominale 32 MiB/s, il lettore può incontrare oltre 20 MiB di attività del check oppure nessuna nel proprio intervallo. Nessuno dei tre tentativi fisici ha prodotto un GET valutabile con LDMIA-U e CTR. Conservare il regolatore distribuito e la soglia 4 della 0009.

[Collaudi](index.md) · [SIM-08](sim08.md) · [PCIe e costi specifici](mem04c-pcie.md) · [Politica e alternative](https://github.com/LoreXaI/Revival-OS/tree/b2cde847a108671964de316f56300ab40dcc5170/tools/sched00)

## Cosa resta dei tre tentativi con CTR?

Il turno 01 si ferma sul controllo di identità prima della prima READ registrata. La riproduzione della collisione fra variabili nella shell del laboratorio spiega un possibile falso veto. La ricevuta originale non identifica il campo discordante. Il turno 02 trova il lock occupato prima di avviare il check. Nel turno 03 passano due rinnovi della protezione dopo la correzione, uno prima di READY e uno durante il controllo attivo. Due letture IRQ ricadono nello stesso centesimo di uptime. I tempi delle risposte sul PC non permettono di ricostruire il tasso IRQ sul NAS. Nessun GET utile. Nei turni con check, annullamento confermato e due controlli finali in idle.

Il progresso fra primo e ultimo marcatore misura **53,42 e 57,50 MiB/s di check** durante la preparazione, rispettivamente nei turni 01 e 03. Restano indeterminati banda e pause SMB, avanzamento RAID durante la lettura e recupero dopo il servizio. Mantenere la politica attuale senza dichiararla sufficiente sotto carico.

Per U-02 isolata il numeratore è 4.862 tick occupati, esclusi idle e iowait. La quota sui 4.939 tick di sistema è **98,44%**. Rapportare 48,62 s CPU ai 49,40 s trascorsi dà **98,42%**. Lo scarto fra i denominatori vale un tick nominale. Entrambe le letture conservano 12,852 ms CPU/MiB.

[Marcatori e impronte originali](evidence/sched00/mixed-v1/progress.json) · [Metodo di riduzione](evidence/sched00/mixed-v1/manifest.json) · [Impronte](evidence/sched00/mixed-v1/SHA256SUMS.txt)

## Che cosa cambia se il lettore arriva dopo l'avvio?

Quattro avvii ARM926, 256 MiB, PREEMPT_NONE, 100 Hz, RAID1 1.0 su due membri SCSI sintetici. Il modulo U riusa i buffer e confronta con LDMIA. MD comune nativo, patch 0008 e 0009. Sedici check isolati, due controlli del lettore e dodici check con lettore. Dose del check 127,9375 MiB. Il lettore diretto verifica 64 consegne da 128 KiB. Ogni coppia riporta i due ordini, senza mediarli.

| Limite e ritardo richiesto | Check intero MiB/s | MiB equivalenti del check durante il lettore | Lettore MiB/s | p95 ms | Massimo ms |
|---|---:|---:|---:|---:|---:|
| Lettore solo | — | 0 / 0 | 96,79 / 99,29 | 1,355 / 1,478 | 3,887 / 1,647 |
| Libero, 80 ms | 241,49 / 253,51 | 43,13 / 38,25 | 35,32 / 37,87 | 7,328 / 7,115 | 7,986 / 7,549 |
| 32, 80 ms | 36,82 / 36,51 | 0,19 / 0 | 81,36 / 85,67 | 1,964 / 1,604 | 3,061 / 2,208 |
| 32, 650 ms | 36,60 / 36,80 | 0 / 0 | 89,39 / 90,58 | 1,678 / 1,590 | 2,318 / 3,487 |
| Controprova 32, 20 ms | 36,18 / 36,29 | 21,94 / 20,19 | 48,47 / 51,41 | 5,168 / 5,655 | 11,287 / 7,590 |
| Controprova 32, 650 ms | 36,40 / 36,82 | 0 / 0 | 89,66 / 90,41 | 1,738 / 1,654 | 2,142 / 1,750 |
| Controprova 32, 1.020 ms | 36,61 / 36,48 | 4,38 / 0,25 | 79,18 / 89,88 | 2,733 / 1,587 | 5,155 / 3,784 |

Il caso a 650 ms ha motivato la controprova. Anticipando la richiesta a 20 ms, il p95 cresce di 2,97 e 3,42 volte rispetto a 650 ms nello stesso avvio. Il tempo complessivo varia da 3,475 a 3,536 s nei sei confronti. In ciascun misto lo stato resta attivo in 64 letture su 64. Dove il progresso centrale è nullo, i membri hanno già fornito l'equivalente di 32,125 MiB del check prima del lettore e ne forniscono altri 95,8125 dopo. Il p99 coincide col massimo per costruzione.

La dose centrale deriva dal delta dei settori di entrambi i membri, sottratti gli 8 MiB del lettore e diviso per due. I bordi sono sequenziali. Il dato localizza i completamenti sui membri, senza identificare il momento del confronto, un'attesa specifica o l'occupazione del 7042. I tempi includono verifica e campionamento del lettore. Nessun errore di contenuto, mismatch, degrado o errore di filesystem nei quattro rientri, con riassemblaggio in sola lettura.

## Quanto è trasferibile il costo per MiB?

**Fisico.** U-02 isolata, 3.783,0625 MiB in 49,40 s, 98,44% dei tick CPU globali occupati, 76,58 MiB/s. La riduzione a 12,852 ms/MiB comprende confronto, allocazioni, completamenti e altro lavoro presente. Il confronto LDMIA in RAM su due sorgenti da 64 KiB costa 1,637 ms/MiB di processo, circa 6,39 µs per pagina da 4 KiB. Il dato è già rappresentato nel costo complessivo e non si somma. U richiede fino a 8 MiB di pagine aggiuntive per questo array, oltre ai metadati.

LDMIA → U porta le letture da 7,52 a 9,43 per MiB logico, la media da 272,48 a 217,04 KiB e la CPU da 14,076 a 12,852 ms/MiB. U completa circa 722 letture/s sui due membri, 31,987 letture più fusioni per MiB e 9,327 IRQ storage/MiB aggregati. I contatori fisici non identificano i singoli drenaggi. Restano distinti il limite PCIe Gen1 ×1, MPS 128 B, MRRS 512 B e il modello SCSI del guest.

| MiB/s effettivi | CPU check ipotetica | Estremi degli otto intervalli | Punti CPU residui dopo il solo worker CTR a banda isolata |
|---:|---:|---:|---:|
| 8 | 10,28% | 9,01–12,17% | 45,30–47,58 |
| 16 | 20,56% | 18,01–24,33% | 35,01–37,30 |
| 24 | 30,84% | 27,02–36,50% | 24,73–27,02 |
| 32 | 41,13% | 36,03–48,66% | 14,45–16,74 |
| 40 | 51,41% | 45,03–60,83% | 4,17–6,46 |
| 48 | 61,69% | 54,04–72,99% | −6,11 a −3,82 |
| 64 | 82,25% | 72,05–97,32% | −26,68 a −24,39 |

Si mantiene costante il costo globale al variare della velocità. Gli estremi descrivono intervalli dipendenti a velocità libera. I due GET CTR da 49 MiB in RAM a QD1 precedono il boot integrato. Ai rispettivi ritmi richiedono 42,13 e 44,42 punti per il worker. Il bilancio trascura costi esterni e possibili sovrapposizioni di contabilità. Un saldo negativo rende incompatibili le ipotesi. La banda utile del servizio non si deduce dal saldo positivo.

**Controllo ARM926.** Il costo libero è 40 tick in entrambi gli avvii. Per la stessa dose, ai sette limiti da 8 a 64 MiB/s si osservano 33–38 tick globali, inclusi i controlli di fine fase. A 32 se ne osservano 36 e 38. Quindi anche nel guest conservare esattamente il costo libero sovrastima il totale. A 32 nominali il ritmo isolato è 36,69 e 36,78 MiB/s. A 40 è 36,28 e 36,70. La durata breve e l'attesa discreta rendono inadatto il solo valore impostato a stabilire l'equivalenza. Nel confronto retrospettivo contro la capacità di servizio del guest precedente, SIM-08 sbaglia il ritmo fra −5,33% e +15,18% sui 14 casi limitati. Nessun adattamento ai punti osservati.

## Quando serve il riporto frazionario?

Nel modello SIM-08 a 31 posti e 511,9375 MiB, con capacità equivalente a U-02, il limite ordinario di 200.000 KiB/s lascia inattive tutte e tre le regolazioni di velocità. Con limite artificiale 32 cambiano soprattutto le raffiche.

| Politica | Velocità MiB/s | Picco MiB in 100 ms | Finestre senza completamenti | Attese/s |
|---|---:|---:|---:|---:|
| Nativa | 32,51 | 7,69 | 48,46% | 1,14 |
| Calcolo fine e 100 ms | 32,05 | 6,38 | 0,40% | 7,26 |
| Riporto | 32,00 | 3,25 | 0% | 10,00 |

Le finestre scorrono di 10 ms a partire da un secondo. Il picco usa l'intera dose. Le attese sono del modello di emissione. La frequenza e il costo dei risvegli sul NAS restano ignoti. I posti simulati (4 e 31) non rappresentano la soglia del rilevatore di contesa. Il modello non stima latenza SMB, contesa di scrittura o equità.

## Riproduzione e limiti

[Codice e ricetta](https://github.com/LoreXaI/Revival-OS/tree/2b32f9b6967db76c309d5821d7f9e137fd2c0692/tools/kirkwood-sim/sched00) · [Identità e diagnostica](evidence/sched00/v1/identity.json) · [Misure](evidence/sched00/v1/samples.json) · [Risultati](evidence/sched00/v1/results.json) · [Previsione](evidence/sched00/v1/forecast.txt) · [Manifesto](evidence/sched00/v1/manifest.json) · [Impronte](evidence/sched00/v1/SHA256SUMS.txt)

Da `tools/kirkwood-sim` eseguire `python3 -B -m sched00.replay | cmp - sched00/results.json`. La verifica estesa `python3 -B sched00/identity/verify.py` richiede gli oggetti Git archivistici. DIAG v1 conserva il RAID1 di REF. Prima di attribuire eventi interni a U servirebbe riallineare quel firmware, solo in presenza di una nuova necessità. Nessuna variazione al percorso operativo, ai replay precedenti o alle procedure di recupero.
