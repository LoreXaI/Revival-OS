# Quale lavoro paga il lettore ordinario?

Il disassemblato Kirkwood dei quattro oggetti senza sonde permette di contare le istruzioni sul ramo scelto. A parità di eventi, E256-R attraversa nove istruzioni A32 in più per incremento valido e sedici in più per rinnovo a regime rispetto a G512. Il valore per MiB dipende dalla sequenza dei marcatori. Il tempo CPU sul Feroceon resta da misurare.

Da `tools/kirkwood-sim`, con `F` uguale alla directory dei risultati GROW-FINAL-01, eseguire `python3 -B -m growfinal.cost "$F/obj"`. Il verificatore richiede i quattro `phase/asm.txt` prodotti da `growfinal.variants objects`, identificati per SHA-256. Un diverso disassemblato richiede la rilettura dei predicati. Nessun boot e nessun programma sul NAS.

## Perimetro

`cost.py` segue i PC del chiamante sincrono o asincrono fino al ritorno, entrando solo in `grow512` e, quando raggiunto, in `grow_pair`. Per ogni scenario sono espliciti i PC i cui predicati condizionali ARM sono veri. Gli indirizzi di salto, le chiamate e i ritorni vengono dal disassemblato. Le chiamate esterne sono contate al sito di chiamata. Il costo interno di BDI, confronto del filesystem, ricerca di pagine, invio dell'anticipo e tutto il lavoro a valle resta escluso.

* `slots` conta tutte le posizioni A32 attraversate, comprese istruzioni a condizione falsa e salti condizionali caduti in sequenza.
* `predicate_true` conta le istruzioni a condizione vera o incondizionate. Non misura cicli risparmiati quando la condizione è falsa.
* `conditional_B` conta le istruzioni di salto condizionale B incontrate, prese e non prese. I ritorni condizionati mediante LDM sono nel totale ma fuori da questo sottoinsieme.
* `memory_ops` conta le istruzioni di caricamento e memorizzazione a predicato vero. LDM, STM, PUSH e accessi doppi valgono una istruzione ciascuno, indipendentemente dal numero di registri. Le colonne non si sommano.

## Conteggio delle posizioni A32

Folio di ordine zero, richiesta da 16 pagine di 4 KiB salvo il marcatore corto, MD128, file regolare ext4 su md0 di dimensione sufficiente. Salvo il veto esplicito, si assumono memoria libera sopra riserva più 256 pagine e tutte le protezioni soddisfatte. La stessa traccia logica vale per i quattro oggetti con posizioni di rinnovo proprie.

| Evento | G512 | G512-R | E256 | E256-R |
|---|---:|---:|---:|---:|
| S0, prima lettura sincrona a pagina 0 | 57 | 67 | 57 | 67 |
| A, primo marcatore a pagina 16 con residuo 16 | 107 | 116 | 113 | 120 |
| C, marcatore atteso con credito sotto 4096 | 136 | 144 | 139 | 145 |
| Prima concessione larga con credito 4096 | 182 | 192 | 193 | 198 |
| Rinnovo a regime | 182 | 192 | 193 | 198 |
| Veto a regime per poca memoria libera e cache pulita insufficiente | 204 | 213 | 222 | 229 |
| Veto per prev_pos arretrato di 64 pagine prima della soglia | 120 | 129 | 127 | 134 |
| Marcatore atteso fuori md0, credito nullo e finestra da 32 | 78 | 87 | 84 | 91 |
| Scambio 79/80, eventi S + T + X | 223 | 395 | 229 | 396 |

Per la terna dell'inversione si assume una storia contigua di 32 pagine alla richiesta sincrona S a 2560, il marcatore T a 2591 con una pagina residua e il ritardatario X a 2528 senza lacune nelle successive 32 pagine. Sulle varianti R si entra una volta nell'helper per ciascuno dei tre eventi. Senza R, T indica l'ordinario rifiuto della geometria con una pagina residua. Il conto riguarda queste tre decisioni, senza assumere che il numero di decisioni successive rimanga identico dopo il recupero. Nessuna chiamata a `grow_pair` per S0, A, C o per le concessioni larghe in ordine.

## Effetto su una sequenza ideale

A partire da zero, 264 MiB utili su file più lungo, tratti splice da 16 pagine, nessuna perdita di marcatore. La sequenza ipotizzata è S0, A, 128 C, prima concessione a pagina 4128 e 495 rinnovi. Con G512 il secondo marcatore largo è 4256, con E256 è 4224. I successivi avanzano di 128 pagine fino al limite escluso di 67584. La somma riguarda la sola decisione. Un invio può generare più BIO o nessuna.

| Variante | Posizioni | Predicato vero | B condizionali | Istruzioni memoria | Incremento posizioni/MiB su G512 |
|---|---:|---:|---:|---:|---:|
| G512 | 107844 | 88768 | 19206 | 35813 | 0 |
| G512-R | 113847 | 94771 | 20328 | 35816 | 22,74 |
| E256 | 113690 | 92998 | 19703 | 36808 | 22,14 |
| E256-R | 116955 | 96263 | 20329 | 36811 | 34,51 |

Questa ricostruzione statica non sostituisce un contatore hardware o una misura del costo del servizio. Mancano attese di memoria, predizione dei salti, cache istruzioni, interferenza fra worker e durata dell'I/O. Non sommare questi conteggi ai millisecondi CPU del modello ALIGN.
