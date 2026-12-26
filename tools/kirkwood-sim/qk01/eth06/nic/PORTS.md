# ETH-06 F4.1 · Identità delle porte nelle sonde

T0 v4 seleziona per indice. F2.5 v2 filtra anche lo spazio di rete.
Prima di interpretare i contatori occorre dimostrare la corrispondenza
tra dispositivo, spazio di rete e socket durante l’intera finestra.

## Riproduzione

Usare il driver assemblato da F2.5 v2 indicato nel manifesto di build,
il compilatore ARM Linux del laboratorio e QEMU user. Il generatore
rifiuta un ingresso diverso. Dalla directory di questa pagina, con OUT
esterno a Git e DRIVER percorso assoluto di mv643xx_eth.c, eseguire

```sh
python3 -B port_selection.py "$DRIVER" > "$OUT/ports.c"
"$CC" -I../f25/arm -std=gnu11 -Wall -Werror -Wno-unused-variable \
  -Wno-unused-function -Wno-unused-const-variable -march=armv5te -marm \
  -mfloat-abi=soft -static -O2 "$OUT/ports.c" -o "$OUT/ports"
qemu-arm -cpu arm926 "$OUT/ports" > "$OUT/ports.txt"
```

Si riusa la fixture F2.5 sostituendo il confronto sempre vero di
`net_eq` con l’uguaglianza di due puntatori simulati. Si eseguono
`t0_match`, `f25_match`, `f25_packet` e `mv_f25_retransmit` originali.
In apertura, su dispositivo e socket esterni a `init_net`, il pacchetto
e le due chiamate TCP lasciano a zero persino il contatore degli eventi
privi di ancoraggio. Si ancorano poi entrambi i flussi nello spazio
iniziale prima dei sette casi in tabella.

Gli indici 2 e 3 sono sintetici. Il peer individua il flusso. Il flag
isolated vale 1 nello spazio alternativo. Le banche sono numerate da 0,
−1 significa nessuna corrispondenza. Si inietta un pacchetto solo se
peer e indice coincidono, perché il generatore storico deriva il peer
dall’indice. Le due chiamate TCP per riga coprono prima e dopo un
singolo tentativo sintetico. La prova non sposta interfacce, non misura
tempi e non esegue il kernel su un controller Marvell. Nessun aggiornamento
della configurazione o della strumentazione destinata al NAS.
