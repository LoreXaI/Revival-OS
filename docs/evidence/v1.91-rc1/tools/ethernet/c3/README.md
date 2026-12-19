# C3, recupero del deficit RX preesistente

La [patch C3](../../../../../../kernel/patches/6.12/ethernet/experiments/c3-mv643xx-refill-debt-turn.patch) si applica dopo C1 e C2. In un poll positivo conta i buchi nelle code già segnalate per refill, fermando il conteggio a 16. Usa quel credito quando la callback ha consumato almeno una RX, ha raggiunto il budget NAPI e ha esaurito il credito ordinario di refill. La quota è condivisa fra le code. L'helper C2 addebita al credito anche il primo tentativo fallito e il flag OOM termina il turno. Un richiamo con budget zero mantiene il prologo C1/C2.

Il limite è di 80 tentativi complessivi per callback, compreso l'eventuale fallimento. Restano applicabili i [limiti ereditati](../c2-refill.md#proprietà-dei-descrittori-e-vincoli-dma) su DMA, timer e riarmo. Il credito considera il debito aggregato alla porta. La scelta delle code mantiene la precedenza di C2 e l'avanzamento di una singola coda dipende dal carico.

## Riproduzione e risultati

Usare l'albero stock r4 preparato da Linux 6.12.119 come per il [banco C1](../c1/README.md#riproduzione).

```sh
python3 -B docs/evidence/v1.91-rc1/tools/ethernet/c3/check.py "$TREE_R4"
```

Il runner applica le tre patch, verifica gli hash, confronta 1.750 tracce Orion e compila con ASan e UBSan i percorsi C2 e C3 insieme agli helper RX e TX reali nel banco host. Per ogni variante controlla 65 valori di deficit iniziale, otto callback con 64 RX offerti a ogni ingresso, drain, budget zero e consistenza dei ring. Prova anche il credito condiviso fra due code, il carico RX breve, il budget consumato dal solo evento link e i fallimenti ai tentativi 64–80.

Con 64 buchi iniziali, C2 conserva il deficit durante le otto callback. C3 lo colma al quarto poll e consuma in tutto 64 tentativi di refill aggiuntivi. Con 13 buchi su due code usa al massimo 13 tentativi aggiuntivi. Con nove RX e 64 buchi iniziali entrambi i percorsi consumano 64 tentativi al primo poll e nove al successivo. Le verifiche controllano la consistenza del ring anche dopo il ritorno delle allocazioni.

Gli oggetti ARM di C3 compilano con `-Werror` nei profili LCD Lab e NETPOLL. In entrambi il simbolo poll misura 1.908 byte contro 1.656 per C2 e l'IRQ misura 80 byte. Il banco qualifica il differenziale offline. La selezione fisica parte da C0–C2 secondo la [matrice](../c-series-qualification.md).
