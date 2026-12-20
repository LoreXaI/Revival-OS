# R5 · regressione RX sul sorgente H3

Dalla radice del checkout, con Git e un compilatore host GCC compatibile con ASan e UBSan, impostare `tree` alla radice del Linux 6.12.119 preparato per la build. Il test esige l'impronta H3 del [manifesto](../series.json). La serie parte da C2 e incorpora H1, H2 e H3.

```bash
CC=cc python3 -B tools/rc-int-01/ethernet/r5/check.py "$tree"
```

Il comando usa gli oggetti Git locali `8862a08` e `29214f1`. Compila estratti del driver indicato. Confronta il primo risultato con l'intera ricevuta H3 della prova storica. Poi usa gli stessi estratti per [le nuove prove](retry.c) sostituendo soltanto il corpo di test in una copia temporanea.

- Due poll RX da 64 esauriscono il ring da 128 mentre il mapping fallisce. Seguono quattro fallimenti alternati di allocazione e mapping con budget uno. Le chiamate con budget zero devono preservare il retry. Per tre cicli si esige il ripristino completo del ring. Al quarto si verifica lo stop con timer pendente e la successiva riapertura. I mapping riusciti devono avere tutti un rilascio corrispondente.
- Con MTU 1500 si verificano nove valori di `byte_cnt`. I tre validi sono 20, capacità meno uno e capacità. Il conteggio delle statistiche include ancora descrittori scartati con almeno due byte. Per misurare i byte utili occorre verificare la consegna.

Il replay modella una coda. DMA, timer, allocazione, stack e TX sono sostituti host. La contemporaneità di IRQ reali, il tempo di fermata hardware, le cause tardive e le prestazioni richiedono riscontri separati.
