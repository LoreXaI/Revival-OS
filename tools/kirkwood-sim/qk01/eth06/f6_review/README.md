# F6 · I due selettori restano indipendenti?

Su H3 6.12.119 con ETH-T0 e F2.5, ciascun dispositivo espone la propria terna. La prova in QEMU user ARM926 verifica le funzioni di controllo e la codifica dei risultati del [driver sperimentale](../f6_driver/). Le due porte, i lock, gli orologi, il completamento NAPI e il registro di riarmo sono simulati. Il banco fisico resta a B.

## Perché due dispositivi

Nel driver T0 le due porte Kirkwood possono avere entrambe `port_num=0`. La prova assegna a ciascuna uno stato privato, individua il relativo attributo da `net_device` e associa i campioni all'ifindex. Il gruppo specifico del dispositivo è previsto in Linux 6.12.119, `net/core/net-sysfs.c`, funzione `netdev_register_kobject`. Il percorso di scrittura usa RTNL senza attesa bloccante come nelle operazioni native sul dispositivo, quindi il mutex F2.5 e l'esclusione dei bottom half quando cambia la terna. La prova copre il profilo UP, PREEMPT_NONE, T0 e F2.5. Sul core unico rimane condivisa la cache delle intestazioni SKB.

La terna è in ordine riarmo condizionale, R1 RX, rilascio TX in NAPI. `000` iniziale su entrambe le porte. Il programma prova la rilettura di entrambe dopo ogni scrittura, inclusi i rifiuti. Una richiesta identica non cambia il modo e non prende il mutex F2.5. Il chiamante può evitare anche RTNL rileggendo lo stato sotto la propria custodia prima di invocare lo store.

**Le due scritture sono distinte.** Prima di avviare i flussi verificare identità, profilo, rilascio delle vecchie banche, due terne e stabilità del peer. In caso di successo parziale conservare il primo errore e ripristinare per identità solo le modifiche di proprietà, confermando entrambi gli stati. Se la lettura o il ripristino falliscono, sospendere il carico. Prima di chiudere ritornare a `000` su ambedue le porte. Un errore di cattura esclude la relativa prova. Un passaggio fra terne lascia nei ring descrittori e SKB dei cicli precedenti. Il riscaldamento e il riscontro dei percorsi effettivi restano necessari.

## Esito riproducibile

Da `tools/kirkwood-sim/qk01`, con `CC` ARM GNU 13.3.0, `QEMU` qemu-arm 10.2.1 e `TMPDIR` privato esportati, indicare in `F6_DRIVER` il file C assemblato di impronta SHA-256 `0e052cbe9cb5cef073ba98f3fb8c7ba03979040399ed58e770238565415b5ed0`.

```sh
python3 -B -m eth06.f6_review.replay "$F6_DRIVER"
```

La prova estende [l'estrattore F2.5](../f25/arm/harness.py) e usa le funzioni C effettive di selezione, armamento, rilascio, esportazione e decisione sul riarmo. La simulazione di memoria e periferiche usa [lo shim preesistente](../f25/arm/shim.h). I campioni temporanei sono interamente sintetici.

| Riscontro | Esito |
|---|---|
| 2 porte × 8 terne del peer × 8 partenze × 8 arrivi × 2 forme testuali | 2.048 cambi o conferme. Peer invariato. |
| Byte ammessi e lunghezze | 2.042 ingressi malformati respinti, incluso NUL. |
| Permessi e ciclo di vita | 0600 per il modo, 0400 per i contatori. Rifiuto senza CAP_NET_ADMIN, in fase di avvio, fuori registrazione o con RTNL occupato. |
| Cattura e lettori | 144 cambi rifiutati, inclusi 63 insiemi di blocchi artificiali su entrambe le porte e sequenze reali dei setter. La scrittura di rilascio è il singolo valore zero. |
| Memoria | Insuccesso simulato su ciascuna delle quattro allocazioni con ritorno a zero byte trattenuti. |
| Errore RTNL sulla seconda porta | 128 sequenze di rientro del chiamante, incluse 16 conferme senza cambio. |
| Riarmo e lettura dei dati | Banche invertite rispetto alle porte. Tre completamenti imposti per porta, negato, accettato, negato. Tre scritture emulate con `000`, una con `100`. Due decodifiche corrette e 14 controprove respinte, compreso il terzo campione oltre la pagina testuale. Impronte dei dati iniziali conservate. |

Le verifiche sequenziali non provano la sincronizzazione su hardware, il costo residuo, il drenaggio reale, il ripristino dopo perdita del canale o la stabilità del sistema sotto carico. La selezione di un modo e il conteggio delle chiamate a `napi_consume_skb` non garantiscono che il kernel riusi la testa di ciascun SKB. Sul ramo TX restano il conteggio dei riferimenti e il percorso FCLONE. Una terna priva di eventi idonei non dimostra l'efficacia dell'opzione.
