# ML-02 · controllo differenziale dei crediti C2

**Esito** — Su 9.504 coppie di prove, il motore Python riproduce tutti i 20
campi osservati a ogni uscita di poll nei due percorsi C compilati su host.
Per ciascuna delle 383 terne diverse dalla nominale esiste almeno un caso
in cui il comportamento della callback parametrizzata differisce da C2.
Una differenza nella sequenza di lavoro non dimostra un vantaggio prestazionale.

## Cosa supporta il codice

La C2 ricostruita su r4 Linux 6.12.119 usa 64 descrittori TX e 64 tentativi di
refill per poll, condivisi tra le code della porta. Il lato RX usa il budget
del chiamante. Il quanto interno massimo rimane 16. Un tentativo di allocazione
fallito consuma credito. Il poll può fare refill anche dopo aver saturato RX.

[host.py](host.py) usa [l'adattatore congelato](../../../kirkwood-sim/adapters/eth_reference.py)
per verificare i digest dei sorgenti e delle fixture, estrarre il codice
e applicare le patch nella sola directory temporanea. Mantiene la funzione
C2 originale e vi affianca nello stesso eseguibile una seconda funzione
ricavata con cinque sostituzioni verificate. Cambiano la firma, i valori dei
crediti e la restituzione del budget. Nella variante il tetto effettivo è
`min(budget_chiamante, cap_rx)`. Alla saturazione RX, o se resta lavoro
bloccato dai crediti, si restituisce il budget **del chiamante** senza
completare NAPI. Il resto del corpo e gli helper sono quelli estratti.
Nessuna di queste regolazioni viene installata sul NAS.

| Dimensione | Valori del banco host |
|---|---|
| TX e refill | 8, 16, 24, 32, 48, 64, 96, 128 |
| Tetto RX | 8, 16, 24, 32, 48, 64 |
| Budget del chiamante | 0, 1, 7, 16, 63, 64 |

Con chiamante fino a 64, la terna 64/64/64 replica l'originale nelle fixture.
Nel controllo esterno alla griglia con budget 65 e 65 frame, C2 ne tratta 65
alla prima chiamata e la variante nominale 64. Con budget zero entrambe
lasciano sospesi anche i completamenti TX. Per provare la ripresa la fixture
invoca un secondo poll con budget 64. Il caso zero documenta il limite di C2.

## Osservazioni

[report.json](report.json) contiene digest, ordine dei campi e conteggi.
La sonda storica conserva le 1.387 callback di C2-64 con la stessa impronta
di K5. La seconda modalità di prova usa [callbacks.h](callbacks.h) e avvia
ogni coppia con gli stessi descrittori, debito e fault, sempre da reset.
I casi coprono limiti esatti e adiacenti compatibili con il ring da 128 slot,
RX tardivo a IRQ mascherata, ring TX da 512, saturazione, errore singolo di
allocazione, ripresa per timer e ripianificazione NAPI MISSED.

| Metrica | Esito |
|---|---:|
| Terne TX/RX/refill verificate | 384 |
| Callback C2 originale nelle coppie | 37.456 |
| Callback parametrizzate nelle coppie | 55.776 |
| Coppie con sequenza diversa da C2 | 7.721 |
| Posizioni diverse, incluse le code di sequenza in eccesso | 38.503 |
| Callback parametrizzate con budget zero | 384 |
| Callback parametrizzate con OOM | 1.776 |
| Callback parametrizzate con timer OOM armato | 1.056 |
| Completamenti rifiutati per MISSED nelle varianti | 768 |

Il digest `callbacks_sha256` copre le righe numeriche emesse in ordine
di griglia e fixture, prima C2 poi la variante. Le asserzioni verificano
coerenza dei descrittori, barriere di memoria simulate, mappe e rilasci RX,
tentativi, crediti e drenaggio finale entro 512 poll. I campi includono
lavoro svolto, ritorno, richiesta e accettazione del completamento,
riarmo, bit di lavoro, cause grezze, stato NAPI, maschera, timer e OOM.

Un frame arrivato dopo l'IRQ iniziale con 512 TX pronti viene servito al
poll 65 con credito TX 8, al 9 con 64 e al 5 con 128. C2 può richiedere
un nuovo poll prima di rileggere MAIN. Ridurre il credito TX può quindi
aumentare l'attesa RX in questo scenario. In caso di MISSED il driver
scrive la maschera anche se il completamento non è accettato. Conserviamo
questa semantica per il confronto.

Le prove riguardano una coda attiva e ingressi finiti. Non coprono il costo
fisico, i tempi di propagazione Orion, la concorrenza durante il poll, il
traffico perpetuo, il cambio link o un errore di mappatura DMA. Il modello
non pubblica lo slot se la mappatura fallisce. Tale precauzione resta fuori dal confronto.
Il drenaggio di queste fixture non garantisce equità per ingressi illimitati.

## Riproduzione

Dalla directory `tools/kirkwood-policy` sono necessari Python 3, Git con gli
oggetti del commit `3d40776c54bf49a00fc706f52dc1fc9c4d3e793c`, patch, cc
con ASan e UBSan e il percorso assoluto `TREE` della sorgente r4 originale.
La compilazione C è unica per esecuzione. Il rapporto finale coincide byte
per byte in due directory indipendenti.

```bash
set -eu
: "${TREE:?impostare la sorgente r4 Linux 6.12.119}"
OUT=$(mktemp -d)
python3 -B -m unittest -v ml02.reference.test_reference
python3 -B -m ml02.reference --tree "$TREE" --out "$OUT/check"
cmp ml02/reference/report.json "$OUT/check/report.json"
```
