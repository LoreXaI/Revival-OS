# Kirkwood su un core · fase 4

**[GROW-PHY-01 · 1.91 H3](../../wiki/docs/testing/grow-threshold-01.md#grow-phy-01)** · E256-M16 fisica, G512 di ritorno e scarti dalle previsioni congelate. Da questa cartella eseguire `python3 -B -m growfinal.physical`.

**[ALIGN-01](align01/README.md)** · Frontiere a domanda fissa e variabile, controlli ARM e riproduzione con `sh align01/replay.sh`.

**[PIPELINE-01](pipeline01/README.md)** · Page cache, richieste NFS e consegne al trasporto. Replay con `python3 -B -m pipeline01.replay`.

**[RAID1-READ-04](read04/README.md)** · 14 letture fisiche, 3.696 passi da 1 MiB e confronto fra posizionamento e anticipo utile. `python3 -B -m read04.front`.

**[RAID1-READ-03](../../wiki/docs/testing/raid1-read-03.md)** · Confronto fra GROW512 e ADAPTIVE, interruzioni e costo dei servizi. Replay locale con `python3 -B -m raid1read03`.

**[Riscontro PHY-01 sulla 96](transfer96/README.md)** · Replay dei due versi, accumulo pre-GRO, costo per READ e geometria TCP. [Esiti](../../wiki/docs/testing/phy01.md).

**[Replay TCP](tcp_replay/README.md)** · Previsione della prima scrittura e distinzione fra consegna dei dati e chiusura.

**[MEM-04B](mem04b/README.md)** · Concorrenza, HTTP e ammissione TCP durante una scrittura. [Esiti](../../wiki/docs/testing/mem04b.md).

**[MEM-04](mem04/README.md)** · RAM, lavoro evitabile e condizioni di ammissione TCP. [Esiti](../../wiki/docs/testing/mem04.md).

**[SIM-07C](sim07c/README.md)** · Geometria TCP, code Ethernet e lettore su due guest isolati. [Esiti](../../wiki/docs/testing/sim07c.md).

**[SIM-07](sim07/README.md)** · Continuità SMB, concorrenza fra servizi, rete e avanzamento di Linux MD su un core. [Prove e limiti](../../wiki/docs/testing/sim07.md).
**[SIM-07B](sim07b/README.md)** · Previsione della contesa RAID, recupero TCP e indicatori di saturazione nello stesso dossier.

**Dal guest al simulatore.** [QK-01](qk01/README.md) riusa le richieste per membro prodotte da Linux MD. Il [profilo di rete](qk01/NETWORK.md) aggiunge SMB e NFS via NIC virtuale, rTorrent e replay C2. [Prove con i relativi limiti](../../wiki/docs/testing/qk01.md).

**Aggiornamento alla fase 5.** Il [rapporto SIM-05](PHASE5.md) riesamina il risultato storico con tempo interno al poll. [Istruzioni e dataset 1.1](SIM05.md) · [Contratto con la sessione B](contracts/k5-v1/README.md) · [Verifica delle misure fisiche](EXTERNAL.md).

Laboratorio offline per il TS-419P+ 88F6282, Linux 6.12.119 r4 LCD Lab. Su una stessa traccia si confrontano il MAC Marvell, due porte del 7042 e un produttore con domanda CPU software. **La graduatoria CPU cambia sia con la fase degli arrivi TX sia con i costi ipotizzati.** Consulta il [rapporto](REPORT.md) prima di interpretare i tempi.

La fase è confinata a `experimental/kirkwood-sim`. Il simulatore gira sul PC. Nessun accesso al NAS, modifica a driver o Device Tree, servizio, addestramento o scelta automatica di una build.

## Riproduzione

Da un clone pulito del ramo servono Git, Python 3.10+ e la libreria standard. Verificato con Python 3.14.4. I percorsi di uscita sono a scelta, esterni a Git e inizialmente vuoti. Dalla radice del repository eseguire in Bash

```bash
set -euo pipefail
cd tools/kirkwood-sim
OUT=$(mktemp -d)
echo "$OUT"
python3 -B -m unittest discover -v
python3 -B -m adapters.eth_reference
python3 -B ../../docs/evidence/v1.91-rc1/sata-mv/sim/verify.py
python3 -B runner.py validate examples/sample
python3 -B runner.py sample "$OUT/sample"
python3 -B runner.py full "$OUT/full"
python3 -B runner.py validate "$OUT/full"
python3 -B runner.py export "$OUT/full" "$OUT/full-views"
python3 -B runner.py physical "$OUT/physical"
python3 -B runner.py validate "$OUT/physical"
python3 -B -m adapters.physical.calibrate > "$OUT/validation.tsv"
python3 -B -m adapters.physical.calibrate --pairs > "$OUT/replicas.tsv"
(cd "$OUT" && sha256sum -c "$OLDPWD/examples/scientific.sha256")
```

`sample` ricostruisce il [dataset di esempio](examples/sample/manifest.json), inclusi casi avversi e aggregati fisici. `physical` importa solo i dati fisici già ridotti. `full` aggiunge tutte le repliche della matrice. `validate` controlla manifest, schema, relazioni, misure e impronte, comprese cronologia e matrice se presenti. `export` verifica prima di produrre le due viste. Le [impronte scientifiche](examples/scientific.sha256) confrontano le tabelle, le viste complete e le due tarature. Il manifest conserva la data reale, il commit e lo stato del clone. Questi metadati possono differire dopo la pubblicazione degli esempi. A parità di commit pulito, nei due replay cambia soltanto `generated_utc`. Per ripetere sul codice originario usare la revisione indicata nel [manifest completo](examples/full-manifest.json).

### Verifiche aggiuntive con i sorgenti r4

Usare un albero Linux 6.12.119 preparato come r4, il compilatore C host con ASan e UBSan, GNU patch e gli oggetti Git Ethernet già disponibili. Un clone superficiale del solo ramo del simulatore può usare le firme già versionate. La ricompilazione richiede l'oggetto Ethernet storico, disponibile anche tramite `--repo`. Dalla directory del laboratorio con `TREE_R4` impostata sulla radice dei sorgenti

```bash
git cat-file -e '3d40776c54bf49a00fc706f52dc1fc9c4d3e793c^{commit}'
ASAN_OPTIONS=detect_leaks=0 python3 -B -m adapters.eth_reference --tree "$TREE_R4" --suites
python3 -B ../../docs/evidence/v1.91-rc1/sata-mv/sim/verify.py --tree "$TREE_R4"
```

Le [prove antecedenti](profiles/baseline/README.md) fissano provenienza e risultati dei due laboratori. La [scheda MAC](devices/mac.md) descrive i confronti C e l'eccezione di sicurezza sul mapping. La [scheda fisica](adapters/physical.md) mostra come ripetere facoltativamente l'importazione dai grezzi privati. Il replay pubblico è autonomo.

## Modello e limiti

- [Calendario](core/clock.py). Tempi interi in ns, ordine stabile per istante, priorità e progressivo. A parità di tempo prima gli arrivi, poi timer, visibilità, fine CPU e dispatch. Con `cpu_first=True` la fine CPU precede gli arrivi. Ogni evento di [timeline](examples/sample/timeline.jsonl) ha identificatore, padre, risorsa, stato prima e dopo. Il campo `ready_event` collega il lavoro all'evento che lo rende eseguibile. `wait_ns` contiene le attese accumulate, incluse le sospensioni. Gli eventi scaduti di un lavoro sospeso sono invalidati.
- Un solo esecutore, priorità fissa hard IRQ, NAPI, completamenti differiti, task. FIFO a pari classe. Le hard IRQ tengono disabilitati gli IRQ locali. Il lock TX con esclusione dei bottom half lascia passare le hard IRQ. Il calendario accetta anche prefissi critici espliciti. Si omettono CFS, budget softirq globale, migrazioni a ksoftirqd, cache, arbitraggio DRAM/DMA e code dei processi reali.
- [Orion](core/orion.py) legge una banca all'ingresso CPU e serve in ordine decrescente GE0 11 e ponte 9. Il 7042 passa da INTA, il SATA integrato 21 rimane inattivo. Solo le funzioni di snapshot verificate sono condivise. Il fronte di salita è ritardato e la discesa è immediata nel replay. Le diverse persistenze dopo ACK e le gare interne al gestore restano nel [banco dedicato SATA](../../docs/evidence/v1.91-rc1/sata-mv/sim/irq.md).
- [Dispositivi](core/lab.py). Un lotto RX diventa disponibile alla scadenza del timer dal primo arrivo, TX è immediato. Si modellano TX già recuperabili e ACK RX esterni. Le completion NCQ sono prestabilite su due porte, con emissione sintetica all'istante di arrivo nel ring e massimo 31 tag per porta. Nessuna stima del servizio del disco. Il modello EDMA mantiene la propria unità interna in µs. Con coalescenza 0/0 non si usano i suoi timer di aggregazione.
- Gli effetti sui registri e ring vengono valutati all'ingresso del gestore o poll, la consegna al cliente a fine lavoro. Gli arrivi intermedi alimentano la callback successiva. Questo può cambiare il numero di IRQ rispetto a letture distribuite dentro la callback. Il retry OOM è approssimato a 100 ms. L'orizzonte include gli eventi al bordo, le richieste incompiute sono censurate. L'eventuale arresto anticipato è registrato. Tempo occupato più idle deve uguagliare la copertura. IRQ-off è un sottoinsieme del tempo CPU.
- [Costi](profiles/costs.json). `low/mid/high` cambiano soltanto i costi CPU del percorso IRQ, MAC, EDMA e completamenti. La propagazione resta a 2 µs più 1 µs per il ponte. La domanda applicativa resta proporzionale alla mediana software solo da 8 MiB. La linearità fino a 512 B o 128 B è esplorativa. Il profilo `zero` annulla CPU e propagazione per il confronto funzionale. I coefficienti distinguono lock, descrittori, allocazione, pubblicazione, raccolta, riarmo, MMIO e retirement. Sono ipotesi e non intervalli di confidenza. Il [contratto CESA](devices/services.py) resta inattivo.
- [Arrivi](profiles/workloads.py). Domanda esterna fissata, nessun feedback TCP. Il produttore richiede CPU in modo indipendente. La domanda TX, gli ACK e le completion non cambiano se un servizio rallenta. I profili reali sono invece regolati dal sistema. Le due popolazioni restano distinte.

## Lettura dei dati

Lo [schema e le regole](dataset/README.md) descrivono la struttura v1. Ogni `pair_id` abbina la stessa traccia, replica e ipotesi temporale. Gli identificativi sintetici usano il digest canonico delle triple ordinate tempo, tipo e valore. L'offerta `app` nello scenario è in byte, nelle finestre `offered_app` conta task. Per SATA l'evento seleziona la porta. Per TX e RX indica il numero di descrittori. Un frame TX ammesso corrisponde per ipotesi a uno SKB e un descrittore. Il lavoro utile sintetico è 1.448 byte per TX completato. La velocità risultante descrive il drenaggio di quel carico. Non permette previsioni SMB o NFS.

I ritardi vanno dall'arrivo esterno al termine del lavoro, incluso il timer RX. Istogrammi con limite inferiore a potenze di due in ns e classe zero. Percentili per rango superiore con numerosità. La frontiera usa CPU, p95 RX, byte sintetici al secondo e indice di Jain delle frazioni completate per classe attiva. A regime interamente drenato l'equità vale uno e il throughput è identico per costruzione. Con sole tre repliche le escursioni segnalano sensibilità. La vista statica conserva anche le esclusioni. La vista locale associa lo stato precedente alla decisione al solo esito successivo della callback, con CPU esclusiva e durata inclusiva. La finestra globale è il contenitore. Il credito è fisso per build e dopo la prima decisione gli stati possono divergere.

## Provenienza

[Input storici](profiles/baseline/inputs.json) · [estratti C](adapters/eth_inputs.json) · [archivi di misura](adapters/physical/sources.json) · [licenza del progetto](../../LICENSE) · [avvisi di terze parti](../../THIRD_PARTY_NOTICES.md). I file SATA `irq.py` ed `edma.py` provengono dal commit 16f0401. L'unico adattamento è l'import del modulo IRQ in EDMA. Un test confronta le copie con l'originale. Le intestazioni SPDX specifiche rimangono valide.
