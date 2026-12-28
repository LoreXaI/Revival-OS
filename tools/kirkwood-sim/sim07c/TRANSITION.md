# G10 · Quando una coda piena rende indispensabile la copia?

## Attese prima della prova

Metodo 1.1, simulatore 9267d3d. Riutilizzo l'immagine verificata di [G8](PRESSURE.md), in snapshot QEMU isolato. Una sola coppia di guest ARM926 Linux 6.12.119. Dodici scritture da 65.536 B a 4 MiB/s nominali, MSS 1.448 B, pausa del produttore di 450 ms dopo il quarto rilascio, due stadi seriali da 100 Mbit/s. Stesso ponte G2, una FIFO di uscita con capacità di lavoro residuo pari a 24 × 1.538 B sul filo. La capacità include il servizio residuo. Il tempo durante il quale l'uscita è sospesa non occupa buffer.

Alla prima presentazione della trama che inizia a +30 MSS nella quarta scrittura (240.048 B dall'origine TCP), il ponte inserisce prima del dato un carico iniziale pari a 0, 4, 8, 9, 10, 12, 16 o 24 trame massime. Confrontare ciascun livello con e senza sospensione dell'uscita per 35 ms. I due riferimenti esterni per verso hanno occupazione iniziale nulla e uscita sempre disponibile. Un passaggio per verso, ordine inverso nel ritorno. Il concorrente rappresenta lavoro preesistente, senza pacchetti generati nel guest. Le copie subiscono la stessa regola di ammissione degli originali. Nessun altro intervento su dati o ACK.

- Senza sospensione attendiamo ritardo senza perdita quando l'occupazione iniziale lascia almeno una trama libera. A 24 la prima trama incontra la FIFO piena.
- Con sospensione, se il mittente offre tutto il resto della scrittura prima della riapertura, ci attendiamo 15 trame massime e una da 466 B sul filo (376 B TCP). A 0, 4 e 8 trame iniziali entrano anche l'eventuale replica della coda e tutti gli originali. Cerchiamo una copia inutile seguita da DSACK, ammettendo che il timer possa non scattare.
- A 9 trame iniziali entrano i 15 MSS ma la coda breve non trova posto. A 10, 12, 16 e 24 si prevedono anche 1, 3, 7 e 15 originali pieni scartati. Se una replica si presenta durante la sospensione e non entra, si può arrivare a RTO. Una copia necessaria dovrebbe sostituire i byte scartati senza DSACK. I conteggi dipendono anche dal momento in cui il mittente offre gli originali. Confrontare la previsione condizionata con gli ingressi reali.
- Conservare esiti contrari, scarti di copie e copie aggiuntive, distinguendo emissione al ponte, uscita verso il ricevitore, DSACK, RTO, fuori ordine e tempi di consegna al lettore. Verificare contenuto, intervalli di sequenza, contatori ai due estremi, uscite e scarti ricostruiti indipendentemente. Nessun secondo tentativo. La pausa sintetica non attesta un evento PAUSE né una durata fisica.

## Dove cambia la necessità della copia?

**Da otto a nove trame iniziali, a parità di sospensione, la prima copia da 376 B passa da duplicato consegnato a tentativo perduto.** In entrambi i versi il recupero del segmento diventa necessario e riesce con la seconda copia. È una transizione riprodotta con TCP Linux reale su una coda simulata. I numeri otto e nove dipendono dalla geometria imposta.

Tutti e 36 i flussi e 432 blocchi risultano integri, senza errori RX segnalati né intervalli fra completamenti di almeno 500 ms. Una sola esposizione per cella e verso, senza stima di frequenza. Nei 16 casi sospesi tutti i 16 segmenti residui della quarta scrittura e la prima replica della coda si presentano prima della riapertura. La prima copia arriva alla FIFO fra 18,419 e 19,352 ms prima della riapertura. Il carico concorrente è espresso in trame massime equivalenti.

| Carico iniziale | Originali persi | Copie perse | Repliche TCP | DSACK | RTO | Intervallo 3→4 al lettore in ms, mittente 0 / 1 |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 1 | 1 | 0 | 55,194 / 55,326 |
| 4 | 0 | 0 | 1 | 1 | 0 | 55,423 / 55,570 |
| 8 | 0 | 0 | 1 | 1 | 0 | 56,244 / 55,638 |
| 9 | 1 | 1 | 2 | 0 | 1 | 354,987 / 305,430 |
| 10 | 2 | 1 | 3 | 0 | 1 | 304,455 / 306,948 |
| 12 | 4 | 1 | 5 | 0 | 1 | 258,842 / 308,645 |
| 16 | 8 | 1 | 9 | 0 | 1 | 307,109 / 260,863 |
| 24 | 16 | 1 | 17 | 0 | 1 | 262,900 / 260,599 |

La tabella riguarda la sospensione di 35 ms. I contatori coincidono fra i versi. Il tratto da 261.768 a 262.144 B esclusi è l'ultimo della quarta scrittura. Con otto trame iniziali, il picco di lavoro è 23 × 1.538 + 2 × 466 = 36.306 B sul filo. Originale e copia entrano entrambi e il DSACK riporta il loro esatto intervallo. Con nove trame, 24 × 1.538 = 36.912 B esauriscono il budget prima della coda. La FIFO respinge il segmento originale e la prima copia. La successiva entra dopo la riapertura. Con più pressione cadono ulteriori MSS consecutivi prima della coda. I tempi fra terza e quarta consegna non crescono in modo monotono con il numero di copie.

**Controlli.** Senza sospensione i livelli fino a 16 e i quattro riferimenti esterni danno zero repliche. A 24 il primo MSS incontra la coda piena. I 15 segmenti successivi passano prima del riempimento, il ricevitore conta 15 fuori ordine, il mittente una replica da 1.448 B senza DSACK né RTO. Intervallo 3→4 di 26,877 / 24,623 ms. Con sospensione gli scarti coinvolgono invece un suffisso della scrittura e mancano dati successivi in grado di esporre subito il buco. Fuori ordine zero anche con 16 originali persi. La pausa del produttore favorisce questa condizione.

Il contatore globale delle sonde cresce di uno in ciascuna condizione sospesa. Per riconoscere direttamente il timer della singola emissione servirebbe la strumentazione distinta di [G7](TIMERS.md). Il contatore RTO appartiene al socket. Nessuna deduzione sui timer del NAS o sui buffer del router. La griglia mostra un caso sufficiente con pressione iniziale e sospensione imposte. Non misura la probabilità di queste condizioni sulla rete fisica.

## Verifica offline

Da tools/kirkwood-sim indicare con TRANSITION il percorso dell'estratto pubblico.

```sh
python3 -B -m unittest sim07c.test_transition
python3 -B - "$TRANSITION" <<'PY'
import json,sys
from pathlib import Path
from sim07c.transition import report
print(json.dumps(report(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
PY
```

L'estratto conserva la quarta scrittura con i campi di G, i tempi di fine delle dodici letture e il primo ritorno positivo della quarta. In before_resume figurano originali e copie presentati alla FIFO durante la sospensione. tail_sent indica l'inoltro al peer per ciascuna emissione della coda. Il riduttore ricostruisce l'occupazione residua a ogni arrivo da wire_ns, rimuove il servizio solo fuori dalla sospensione, controlla uscite virtuali e scarti, ordine al rilascio, copertura e byte ripetuti. L'istante di inoltro al peer appartiene al clock host, le consegne a quello del guest. La verifica del contenuto e delle emissioni esterne all'estratto richiede il deposito privato.

Nel deposito sim-07c, g10/guest.jsonl ha SHA-256 `8f07091e04e2818ddaa95d6134a464bc2b03fe91efdbcc8dc4c5a099aaac4170`. sources.plan identifica il prefisso della pagina prima della sezione dei risultati, senza riga vuota finale. sources.acquisition attesta il sorgente privato al momento dell'avvio, prima dell'aggiunta del riduttore e della formattazione. Immagine G8 verificata prima e dopo l'unica coppia di avvii. Per rigenerare transition.json usare extract(Path(...)/"g10") e json.dumps con sort_keys=True, separators=(",",":") e LF finale. SHA-256 `6a751aa625fc091cbb9ee66c52221866fb4de30ed66d611bfee82ef4a0ef3648`.
