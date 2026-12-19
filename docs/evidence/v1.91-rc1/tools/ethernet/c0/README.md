# C0, contatori comuni per r4, C1 e C2

[overlay.py](overlay.py) accetta soltanto i tre sorgenti `mv643xx_eth.c` con SHA-256 atteso. C2 include C1. Il generatore scrive in un file nuovo. Non cambia l'albero di ingresso o Kconfig. Le definizioni di compilazione sono riservate al laboratorio.

| Definizioni presenti | Osservazione |
| --- | --- |
| Nessuna | Codice originale, 40 statistiche legacy |
| `CONFIG_MV643XX_ETH_IRQ_DIAG` | 28 statistiche aggiuntive, zero letture MMIO aggiunte all'azione IRQ |
| Anche `CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO` | Stessi nomi, quattro letture aggiuntive per azione prima del gestore |

## Riproduzione

Preparare [l'albero r4 stock](../c1/README.md#riproduzione). Il runner richiede Python 3.10 o successivo, GNU patch e un compilatore host con ASan e UBSan. Dalla radice del progetto

```sh
c0=docs/evidence/v1.91-rc1/tools/ethernet/c0
python3 -B "$c0/check.py" "$TREE_R4"
```

Per ottenere una singola copia strumentabile, scegliere `r4`, `c1` o `c2` e fornire il sorgente dello stadio corrispondente. Esempio per r4

```sh
python3 -B "$c0/overlay.py" r4 \
  "$TREE_R4/drivers/net/ethernet/marvell/mv643xx_eth.c" \
  "$NEW_SOURCE"
```

Il replay facoltativo richiede due directory di build ARM locali attendibili con toolchain GCC, header generati e il comando Kbuild di `.mv643xx_eth.o.cmd` ancora validi. Usa i comandi registrati con `-Werror`, destinazioni temporanee e senza generare dipendenze nell'albero della build.

```sh
python3 -B "$c0/check.py" "$TREE_R4" \
  --lcd-build "$LCD_BUILD" --netpoll-build "$NETPOLL_BUILD"
```

## Lettura e verifiche

I contatori a 64 bit durano per la vita del netdevice. Una sezione critica dedicata protegge aggiornamenti e letture anche su ARM32. Usare differenze nella stessa registrazione, con porta e ring stabili. La lettura di `ethtool -S` include l'aggiornamento MIB del driver, da conservare agli estremi in tutti i gruppi.

- `c0_irq_total` somma gli esiti `handled`, `none` e `other` dell'azione registrata. La chiamata diretta netpoll la scavalca. Il core può aggregare altre azioni sul vettore condiviso.
- I campi di causa e maschera richiedono `c0_irq_snapshots` positivo. Le letture di causa MAIN, causa EXT, maschera MAIN e maschera EXT sono successive. L'eleggibilità segue la maschera del singolo banco. `ext_only` osserva il sommario senza bit grezzi noti. Le letture possono alterare la propagazione delle scritture.
- Ogni poll raggiunto dal rilevatore è classificato una volta fra budget zero, ritorno a budget pieno e richiesta di completamento. Il punto di osservazione precede il rilascio NAPI e copre anche il ritorno anticipato per credito esaurito. Un poll bloccato prima di quel punto sfugge al contatore. Le richieste di schedulazione e di completamento non ne determinano l'esito.
- `c0_tx_reclaimed` esclude il recupero forzato. `c0_rx_processed` include gli scarti. `c0_rx_refilled` conta i successi restituiti dal driver e il nuovo campo in coda `c0_rx_refill_failed` conta i fallimenti di allocazione. Il prologo azzera l'OOM precedente e la prima allocazione fallita esclude altri tentativi nella callback. In C2 si sottrae tale fallimento al credito consumato, includendo il refill finale. La contabilità non certifica l'esito delle mappature DMA.
- `c0_poll_without_work` include tentativi di refill falliti senza altro lavoro. Un tentativo di riavvio TX o un evento link escludono il poll da questa classe anche in assenza di progresso dei descrittori.

La verifica usa i percorsi effettivi di poll e completamento con i ring simulati di C1. Per ogni stadio, 2.688 casi confrontano originale e base con sei budget positivi, sette carichi TX, otto RX e otto impostazioni del fallimento di allocazione. Ogni caso inizia con una chiamata a budget zero. Le callback osservate per singola esecuzione sono 109.422 su r4, 52.548 su C1 e 30.762 su C2. Coincidono i riepiloghi per caso di ritorno iniziale, pubblicazioni, tentativi, poll, richieste di completamento, recuperi TX e conteggi di accessi MMIO e lock TX. A ogni callback si confrontano i contatori con il lavoro osservato dai servizi simulati. Il test copre anche l'errore al tentativo 64 della fase finale di C2.

I test dei wrapper e delle callback ethtool verificano letture aggiuntive, risultati IRQ, nomi, valori oltre 32 bit e limiti del buffer. Le 24 compilazioni ARM comprendono originale, OFF, base e snapshot su due profili per ciascuno stadio. Nelle sei coppie originale/OFF gli oggetti coincidono byte per byte dopo aver riallineato nome del file e direttive `#line` della copia di confronto. L'esito riguarda oggetti isolati. [Immagini, rientro e costo fisico ancora da misurare](../c-series-qualification.md)
