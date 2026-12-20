# RC-INT-01 · due arresti sintetici di XOR-DMA-01

X0 e X1 usano R0 e hanno i propri moduli. La ricetta di [costruzione](../kernel/xor.sh) conserva i nomi OFF e ON rispettivamente per gli alberi di oggetti. La [fixture di 69f765e](https://github.com/LoreXaI/Revival-OS/tree/69f765eca8aa67ee07dc12d0590006484b780ba4/tools/async-tx-dma/channel) simula il fornitore DMA. Il programma host compila nuovamente gli estratti Linux 6.12.119 a `-O0` e `-O2` con UBSan nel secondo caso, usando i simboli del rispettivo Kbuild. Per ogni profilo verifica le 42 righe TSV originali, le macro, i sorgenti estratti, il digest della composizione C e la coppia `.config` e `autoconf.h`.

| Controllo | X0 con le dipendenze della fixture | X1 con il guasto iniettato |
|---|---|---|
| `persistent-XOR-refusal` | XOR CPU completato, un callback | Il provider rifiuta l'operazione 8 volte. La guardia del test arresta il tentativo prima dell'invio. Nessun callback. La fixture rilascia il mapping residuo solo durante la propria pulizia |
| `partial-after-submit` | Copia CPU completa, un callback | Un invio, metà destinazione modificata, errore intercettato in attesa, nessun callback o recupero CPU. La seconda metà conserva i byte precedenti |

Una risorsa indisponibile prima della scelta del canale può ammettere il percorso CPU. Il rifiuto persistente dopo tale scelta e l'errore dopo l'invio hanno esiti differenti. Un retry cieco dopo una modifica parziale rischia di utilizzare dati incoerenti. Gli arresti **restano aperti**. La fixture descrive il comportamento in condizioni imposte, senza stimarne probabilità su Kirkwood o in un array reale. Il motore XOR appartiene al SoC. RAID1 da solo non prova offload della parità.

## Replica locale

Dalla radice Git con l'oggetto 69f765e disponibile, usare il medesimo prefisso ARM della build e un percorso di uscita nuovo. `WORK` contiene `src/`, `OFF/` e `ON/` completi, inclusi i file `.i` e `.o` prima della pulizia. Gli alberi sono letti senza modificarli.

```sh
D=tools/rc-int-01/xor
export CROSS_COMPILE
python3 -B "$D/replay.py" --arm "$WORK/src" "$WORK/OFF" "$WORK/ON" "$OUT"
cmp "$OUT/summary.json" "$D/evidence/summary.json"
```

La modalità `--arm` controlla per ciascun profilo gli otto oggetti ARM di async_tx, raid5, dmaengine e mv_xor, le chiamate desunte dalle rilocazioni, il selettore nel preprocessato e gli estratti del disassemblato. Senza questa opzione resta il solo controllo host. La verifica del ramo ON trova le chiamate a `dmaengine_get` e `dma_find_channel`, assenti nel selettore OFF. Una rilocazione dimostra la presenza del percorso nel binario. Per osservare una transazione DMA effettiva occorre una misura separata. Il [riepilogo](evidence/summary.json) non qualifica integrità su disco, avvio, recupero, prestazioni o disponibilità sul NAS.
