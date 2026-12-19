# SATA Marvell · fase 5 offline

**Controllo r4 invariato.** Coalescenza SATA 0/0, INTx e NCQ sul 7042. Conservare GE0, GE1 e le quattro baie. SATA-01 resta una patch del solo Device Tree da qualificare con supporti di prova. Nessuna promozione S2–S4, modifica a EDMA, workaround, ordinamento, flush o gestione errori.

[Profilo fisico di partenza](../hardware.md) · [Gara storica](../phase3.md) · [Verifiche ripetibili](storage.py) · [Risultati simulati](results.json) · [Scheda per il futuro banco](qualification.md)

## Una sequenza minima per il 7042

Il modello distingue due semantiche della conferma HC quando la causa COAL è attiva. In una versione sopravvivono le risposte contabilizzate dopo la fotografia di MAIN. Nell’altra la conferma azzera l’intero conteggio. Le istruzioni del driver sono le stesse. Rimane da verificare la semantica del chip.

Si parte con porte NCQ pronte e registri delle cause vuoti. Sul profilo B (2 I/O, 50 µs) bastano **due risposte su due porte**. Il ritardo della CPU e del ponte è 3 µs sintetici. Nessuna coda persistente della linea, terza richiesta o fonte indipendente di IRQ.

| Istante virtuale | Evento | Conseguenza |
|---|---|---|
| 0 µs | Risposta sulla porta locale 0 | Si arma il timer per 50 µs. DONE da solo resta mascherato |
| 50 µs | Scadenza | Il controller segnala COAL |
| 53 µs | Lettura MAIN | La porta 0 è inclusa, la porta 1 è ancora assente |
| 53 µs, dopo la lettura | Risposta sulla porta 1 | La nuova risposta non entra nella fotografia già acquisita |
| 53 µs, conferma HC | ACK di COAL e porta 0 | Restano MAIN `0x8` e HC `0x2`. Il ritiro della porta 0 segue l’ACK |
| 103 e 106 µs | Solo nel caso conservativo del conteggio | Nuovo timer e poi secondo ingresso. La porta 1 conclude |

Con azzeramento rimane un tag della porta 1 senza timer né IRQ pendente nel modello. Il caso è classificato `no_progress`. La conclusione vale per il sistema chiuso, privo di timeout libata, attività estranea o ulteriori I/O. Non dimostra uno stallo sul QNAP. A 0/0 il DONE della porta 1 è direttamente abilitato. Una persistenza di linea di 4 µs, superiore all’intervallo di 3 µs, può invece consentire un secondo ingresso anche dopo l’azzeramento e nascondere la differenza.

Il dominio di ricerca comprende i cinque profili A–E, la prima risposta su porta 0, l’eventuale seconda su ciascuna delle quattro porte prima di MAIN, fra MAIN e ACK o dopo ACK. Un caso vuoto non produce COAL. Nessuna delle cinque coppie con una sola risposta distingue l’avanzamento. Tra le 60 coppie con due risposte, 12 lo distinguono. Sono B–E con seconda porta diversa e arrivo fra lettura e conferma. La minimalità riguarda il numero di risposte in questo dominio. Il controllo separato della [tabella originale](../sim/sensitivity.tsv) richiede uguaglianza byte per byte di tutte le 960 sequenze. Con conservazione avanzano 480 su 480, con azzeramento ne restano pendenti 32 su 480. I casi costruiti non stimano probabilità.

La traccia di ogni controllo riporta tempo, MAIN, HC, conteggio, scadenze, tag attivi e ritiri. Gli eventi con la stessa marca temporale seguono l’ordine dell’array. Lo stato `ack` è raccolto prima del drenaggio CRPB. Nel percorso concluso il punto `end` include la quiete di verifica, pertanto non coincide con l’istante del ritiro.

## Due host sullo stesso ingresso CPU

Si usano istanze EDMA e linee indipendenti. Ogni 10 µs si iniettano risposte simultanee sulle porte 0 e 1 di ogni host attivo. Si osserva la banca Orion a +3 µs, con **una sola fotografia** dopo entrambe le possibili latenze di consegna. L’ordine atteso è 21, 9 con entrambi i percorsi visibili. Si controllano causa, maschere, tag, contatori, scadenze e lavoro dell’altro host prima e dopo ciascun ACK. Una seconda prova inverte l’ordine d’iniezione. Sono controlli funzionali senza costo CPU o previsione di throughput.

| Profilo sintetico | `pcie_7042` · INTx, Orion 9 | `soc_kirkwood` · Orion 21 | Fotografie |
|---|---|---|---:|
| `r4_unbound` | 128 ritiri, 64 azioni | Host non associato, misure assenti | 64 |
| `sata01_empty` | 128 ritiri, 64 azioni | Host ipoteticamente associato senza dischi, zero azioni o MMIO di I/O | 64 |
| `sata01_active` | 128 ritiri, 64 azioni | Host ipotetico con 128 ritiri e 64 azioni | 64 |

Tutti i numeri descrivono una simulazione senza costo di probe. L’host inattivo non genera lavoro fittizio. Non si sommano le azioni dei due host per contare gli ingressi CPU. Una porta è un indice locale sintetico, mai una posizione fisica. Gli IRQ Linux e la mappa dei connettori restano ignoti. Il rapporto `sata-k5-local-v1` è un allegato funzionale separato dai pacchetti di finestre K5 e conserva le impronte delle sorgenti. Non usare queste righe come repliche fisiche.

## Riproduzione

Dalla radice del ramo `experimental/sata-mv`, Python 3.11+ con libreria standard. L’output di ogni sessione rimane fuori dalla storia Git.

```bash
set -euo pipefail
lab=docs/evidence/v1.91-rc1/sata-mv/k5
out=$(mktemp -d)
python3 -B "$lab/storage.py" > "$out/results.json"
cmp "$out/results.json" "$lab/results.json"
python3 -B "$lab/test_storage.py" -v
```

Per l’ulteriore verifica [DTB con Kbuild](check_kbuild.py) usare Linux 6.12.119 preparato con la serie r4, configurazione LCD Lab e toolchain ARM corrispondente. Servono GNU make, patch, cpp, compilatore host, flex, bison, m4, dtc 1.7.2, fdtget e fdtput. Lasciare in TMPDIR spazio per una copia dell’albero sorgente. SRC e KOBJ sono la sorgente pulita e la directory di configurazione. CROSS_COMPILE è il prefisso assoluto terminante con il trattino. L’opzione `--copies` confronta anche le [copie private r4 e C2](../qualification.md#compatibilità-con-ethernet-c2). Ometterla se assenti e dichiarare il limite del controllo.

```bash
TMPDIR="$out" python3 -B "$lab/check_kbuild.py" \
  --source "$SRC" --config "$KOBJ/.config" --cross "$CROSS_COMPILE" --copies "$COPIE"
```

Il controllo esegue [dtc e la verifica indipendente delle due proprietà](../../../../../kernel/experiments/sata-mv/README.md). Poi ricompila nella copia privata il solo target DTB per r4, SATA-01 e inversione. L’applicazione è senza fuzz. Si forza la ricostruzione a ogni passo, verificando SHA-256 e byte originali del DTS dopo l’inversione. Il controllo LCD usa identità sintetiche e include un controllo negativo su GE1. Nessuna immagine di boot viene emessa.

### Esito della ripetizione del 20 dicembre 2026

Il riferimento è `16f0401fae4cf247e626e9d286f1d2ab44a0ad4f`. Due generazioni autonome del rapporto hanno restituito lo stesso SHA-256 `2a17ab985586b846e0edba99a45edffbb7c99fb37cb5c5377fc3f079e29fce6d`. Le cinque prove sono passate. Nella prima esecuzione il test del discriminante si aspettava il ritiro della porta 0 già al punto ACK. Il modello pubblica il ritiro dopo il drenaggio CRPB. Il controllo corretto richiede due tag presenti all’ACK e uno alla fine nella variante con azzeramento. Nessuna modifica al modello storico.

| Risultato | Byte | SHA-256 |
|---|---:|---|
| r4 e inversione, dtc e Kbuild | 11.620 | `efed24ce092603a520508613507ec0363709bd1fceeb000392086e7a745ba799` |
| SATA-01, dtc e Kbuild | 11.548 | `bfdb3a05a9585e6c86ff44910e463b6101692dd0ea2384e5542eb89f17f89de2` |
| LCD r4 con identità sintetiche | 11.692 | `5149f1f9ebe725505d1b3e8a78b57f7bee2bdf67e4c91aff77fbc414ea5a9b79` |
| LCD SATA-01 con identità sintetiche | 11.620 | `0866aa3eead50c191762dbbb62675cbf906578b20bfe62129b5c210216ba5870` |

Verifiche con dtc 1.7.2 e GCC ARM 13.3.0. La prima compilazione si è fermata perché bison cercava m4 fuori dal percorso predisposto. La ripetizione con `M4` impostato al binario locale ha compilato tutti e tre i DTB. Superati GE0/GE1, MPP20–23, entrambi i ponti PCIe e PHY SATA, layout NOR in sola lettura, prova negativa disabilitando GE1 e ritorno. Le copie di r4 OFF e C2 con C0 base hanno superato controlli delle rispettive zImage, CRC, configurazioni, export e RootFS1. DTB identici fra i due archivi, che preservano entrambe le identità originali. La sostituzione dei due soli indirizzi su copia privata riproduce il riferimento LCD sintetico.

Il contenitore sintetico calcolato in memoria con la zImage C2 e il DTB LCD SATA-01 misura 1.665.380 byte, con margine di 169.628 byte sui sette blocchi del kit. La verifica riguarda dimensione e topologia. Il 7042 è enumerato da PCIe. Le quattro baie, la disponibilità delle due eSATA e il traffico delle due Gigabit richiedono la [verifica sul dispositivo](qualification.md). Nessun accesso al banco in questa fase.
