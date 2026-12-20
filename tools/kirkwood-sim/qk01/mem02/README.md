# MEM-02 · costo delle copie su Kirkwood

Il confronto riguarda la libc ARM della r5 su H3 e la sua `memcpy` da 784 byte. Unità principale ns di CPU del processo per copia o per byte logico. Ogni variante esegue almeno 8 MiB complessivi, con stride arrotondato a 64 B, preparazione e verifica fuori cronometro, timer CPU esterno al timer monotono. La chiamata e il ciclo della sonda sono compresi. Il volume logico è il prodotto della dimensione per il numero di copie. Il doppio di tale volume conta lettura e scrittura logiche. Nessuna stima dei trasferimenti DDR.

## Dati e decisione

| Lotto | Misure | Domanda |
|---|---:|---|
| alignment | 80 | Quanto cambia la CPU spostando solo la sorgente, solo la destinazione o entrambe di un byte? Quattro ordini bilanciati per taglia. |
| word-grid | 50 | Quale costo può avere una copia da 120 KiB a offset 0/4/8/16/32? Due ordini inversi. |
| layout-grid | 12 | Posizioni a 24 e 25 verso 0, 16 e 24 modulo 32, scelte dopo replay ARM. |
| lines | 384 | Sedici dimensioni, confini a 32 e 64 B, fasi aggiuntive per 64 e 4.096 B. Due ordini inversi. |
| prologue | 48 | Prefisso di uno o tre byte, a parità di suffisso, con e senza riuso. |
| observed | 24 | Sorgente a fase 40 e controllo a fase 8 con destinazioni osservate nel GET e alternative allineate. |

In `copy` due aree distinte da 4 MiB ruotano per slot interi. In `reuse` si usano sempre gli stessi due slot. Entrambi i casi sono preriscaldati. Non si invalida la cache e non si presume la residenza completa degli slot. I controlli sui contatori e sulle guardie vanno eseguiti sui grezzi. Gli estratti pubblicano le durate, gli eventi e gli inizi relativi in ordine di piano. Per la riproduzione il riduttore ricostruisce le geometrie dal piano fissato e i tempi CPU da un'origine convenzionale per chiamata della sonda.

[Traccia ARM](asm/README.md) · [Ethernet RX e TX](ethernet/README.md) · [Samba e CESA](samba/README.md) · [TX netto](samba/net/README.md) · [MD e SATA](storage/README.md) · [Contratto DMA](dma/README.md)

## Uso nel simulatore

Da `tools/kirkwood-sim/qk01`, con Python 3.11 o successivo. Ogni tabella è legata a un esperimento. Non si mescolano repliche provenienti da lotti diversi, librerie, kernel o condizioni di riuso. Un accesso fuori dominio solleva `KeyError`. Nessun fit, selettore o modifica di K5/K6.

```python
import json
from pathlib import Path
from mem02.cost import CopyTable

folder = Path("../../../wiki/docs/testing/evidence/qk01/mem-v1")
table = CopyTable(json.loads((folder / "lines.json").read_text()))
table.cost("copy", 4096, 0, 1)                # CPU ns/chiamata, per replica
table.cost("reuse", 4096, 1, 0, "wall_ns")   # durata a sorgente disallineata
table.incremental("copy", 128, 4096, 0, 1)   # incremento della penalità in ns/B
```

Per ogni replica si sottrae il tempo per chiamata 0/0 al tempo della combinazione in esame. L'incremento è la differenza di queste penalità fra due taglie divisa per la differenza di byte. Serve per individuare una componente che cresce col volume. Non identifica cicli della sola istruzione di store. Le differenze di posizione cambiano il prefetch, i confini attraversati e talvolta il numero di giri e la coda. Il controllo dedicato sul prologo usa la stessa sequenza dopo l'allineamento e lo stesso stride, ma un numero di chiamate leggermente diverso fra le due geometrie. Con due repliche conservare entrambi i valori e il segno.

## Riproduzione

```sh
D=../../../wiki/docs/testing/evidence/qk01/mem-v1
(cd "$D" && sha256sum -c SHA256SUMS.txt)
for name in alignment word-grid layout-grid; do python3 -B -m mem02.alignment "$D/$name.json"; done
for name in lines prologue; do python3 -B -m mem02.cost "$D/$name.json"; done
python3 -B mem02/ethernet/audit.py
python3 -B -m mem02.storage.extract
python3 -B -m unittest test_mem02 mem02.storage.test_extract mem02.dma.test_contract
```

Per rigenerare le sonde usare i flag della [procedura assembly](asm/README.md). Con `-s` in fase di link la build ridotta conserva lo stesso digest. Senza macro la sonda BUS-01 rimane identica. I generatori stampano il piano JSON su standard output.

| Piano dopo `python3 -B -m` | Opzioni C |
|---|---|
| `mem02.plan` | `-DQK_CACHE_FACTORIAL` |
| `mem02.words` | `-DQK_CACHE_WORDS` |
| `mem02.words --layout` | `-DQK_CACHE_WORDS -DQK_CACHE_LAYOUT` |
| `mem02.lines`, `mem02.prologue` | `-DQK_CACHE_LINES` |

La sonda per l'ABI usa il checkout candidato `8caabe228351774008f58f93c66f67821f08e9f4`, gli header dell'immagine, la toolchain ARM, `qemu-arm` e la root estratta in area privata. `OUT` è una directory di prova nuova. Il comando di verifica confronta corpo statico e funzione dinamica e verifica l'import in S1.

```sh
python3 -B -m mem02.libc "$OUT/cache.sym" "$ROOT/lib/libc.so.6" "$OVERLAY/usr/lib/revival/samba-s1/tx.so"
bash mem02/workspace.sh "$CANDIDATE" "$ROOT" "$OUT/workspace"
bash mem02/observe/build.sh "$CANDIDATE" "$ROOT" "$OUT/observer"
```

Nel replay sotto ARM926 `workspace.c` usa il test originale e una sorgente volutamente spostata di un byte. Sette risposte con offset sorgente 25 modulo 32, destinazione 16 per 67 copie e 24 per 342, oppure 0 per tutte mediante `posix_memalign`. Il modello considera solo i 409 lotti pieni da 120 KiB. La prima raccolta e le code parziali sono escluse. Su queste geometrie il passaggio a destinazione 0 darebbe 22,56 e 21,96 ms di CPU lordi su 49 MiB. La sensibilità di 97,57–134,10 ms riguarda invece la rimozione integrale delle copie piene nelle 25 celle della griglia di parole. I due risparmi si sovrappongono. La distribuzione della fixture e l'inviluppo della griglia non rappresentano una previsione di servizio.


### Dal replay al servizio

Il controllo indipendente rigenera prima la libreria originale e ne verifica il digest. [La sonda](observe/residues.patch) aggiunge solo quattro contatori per messaggio, scritti nel CSV privato del listener di laboratorio. Nessun puntatore assoluto. [Il validatore](observe/check.py) richiede sei risposte da 8 MiB e una da 1 MiB con 80 B aggiuntivi, conteggi e dimensioni delle operazioni, impronta uniforme all'interno di ogni messaggio. Il codice del servizio ordinario e il suo listener restano in sede.

Sul singolo GET diagnostico da 49 MiB, i sette payload iniziano a fase 56 modulo 64. Il primo lotto contiene 64 B di prefisso e 80 B di intestazioni. La prima porzione di dati successiva parte a (56 − 144) mod 64 = 40 e conserva tale fase per ogni blocco da 122.880 B. Le destinazioni sono 16, 56, 24, 24, 24, 24, 16. In tutto 74 copie piene a fase 16 e 335 a fase 24 modulo 32. Sono sette allocazioni in una sola sequenza sul listener strumentato. Non è una distribuzione generalizzabile a tutte le sessioni.

Il [piano aggiuntivo](observed.py) misura 24 punti in due ordini, compilando la sonda con `-DQK_CACHE_LINES -DQK_CACHE_OBSERVED`. Il replay delle 409 copie piene costa 121,15 e 117,73 ms CPU usando le geometrie osservate. Se tutte le destinazioni cadessero a offset 0 o 32, il risparmio lordo simulato sarebbe compreso fra 18,87 e 22,08 ms. Il percorso S1 usa ripetutamente il proprio workspace e avanza nel payload, a differenza dei due slot rotanti della sonda. Il costo netto va cercato nella prova autonoma che esegue entrambe le passate.

### Lettura delle tabelle

Nel confronto sul prologo in rotazione, le differenze per chiamata variano fra −3 e +72 ns sui due suffissi. In riuso si arriva da −16 a +202 ns con alcune inversioni di segno. Le due repliche non permettono di assegnare un costo fisso al prologo. In rotazione la penalità 0/1 cresce invece da circa 213 ns a 128 B a 2.566 ns a 4 KiB e 179.425 ns a 256 KiB. La pendenza addizionale, tra 128 B e 4 KiB, è 0,560 e 0,626 ns/B per 0/1, contro −0,044 e −0,034 per 1/0. In riuso anche la sorgente incide (0,328 e 0,325 ns/B per 1/0). Evitare l'estensione delle percentuali da un regime all'altro.

Per riprodurre le geometrie della cattura e controllare i lotti completi usare il verificatore seguente. Il pacchetto contiene solo estratti anonimi, mentre l'attribuzione del provider, i controlli di avvio, i digest sorgente e la pulizia richiedono anche l'archivio privato di B.

```sh
python3 -B -m mem02.review "$D"
```
