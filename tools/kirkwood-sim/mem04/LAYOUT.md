# Quanto costa la testa di uno SKB nel guest?

Appendice al [piano MEM-04](PLAN.md) e a [SOCKET](SOCKET.md), Linux 6.12.119 ARM926. Controllo offline della build QK a richiesta di Lore. Il [guest diagnostico](KERNEL.md) ha già mostrato sei addebiti da 768 B nel primo parziale. Prima di aprire il nuovo oggetto ci aspettiamo taglie allineate 192 e 256 B, richiesta TCP di 288 B, cache di 576 B, fine dei dati lineari a 320 B e addebito iniziale 768 B. Le due taglie grezze restano da leggere. Rifiutare differenze di configurazione o di oggetto skbuff.o fra il riferimento e la ricostruzione. Nessuna nuova esecuzione ARM né modifica del kernel.

## Quali sono le dimensioni effettive?

| Valore nell'oggetto ARM | Byte |
|---|---:|
| Puntatore / linea di cache | 4 / 32 |
| sizeof(struct sk_buff) / dopo SKB_DATA_ALIGN | 176 / 192 |
| sizeof(struct skb_shared_info) / dopo SKB_DATA_ALIGN | 248 / 256 |
| MAX_TCP_HEADER / GRO_MAX_HEAD_PAD | 288 / 306 |
| SKB_HEAD_ALIGN(MAX_TCP_HEADER) | 544 |
| SKB_SMALL_HEAD_SIZE / SKB_SMALL_HEAD_CACHE_SIZE | 576 / 576 |
| SKB_TRUESIZE(0) | 448 |
| skb_end_offset | 320 |
| truesize assegnato dall'inizializzatore / ricalcolo TCP | 768 / 768 |

Il controllo A/A ricompila `net/core/skbuff.c` con il comando di Kbuild, omettendo la dipendenza in scrittura e spostando l'output in una destinazione nuova. L'oggetto è identico byte per byte sia a quello storico QK sia a quello dell'albero diagnostico. Anche `.config`, `include/generated/autoconf.h` e i flag al netto della radice del sorgente coincidono. La modifica diagnostica in tcp.c rimane esterna a questa unità di compilazione.

La seconda compilazione include il medesimo skbuff.c prima di [layout.c](layout.c) per usare le [macro private](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L99-L114). Il caso ordinario di [kmalloc_reserve](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L580-L600) ammette la richiesta da 544 B nella cache da 576 B. Dato questo ramo, il compilatore valuta [__finalize_skb_around](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L373-L396) con testa locale, [skb_end_offset](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/skbuff.h#L1718-L1726) e l'espressione di [tcp_stream_alloc_skb](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L881-L908). L'operando immediato in assembly impone la risoluzione durante la compilazione. La sezione ELF32 ARM `.mem04` contiene 15 interi little endian da 32 bit. Il primo controllo con area locale da 1.024 B ha segnalato un frame oltre soglia nel codice mai eseguito. Riducendo l'area a 640 B, ancora verificata sufficiente alla compilazione, l'avviso sparisce e i 60 B estratti sono identici.

La sezione misura le **dimensioni di questa build**. Non rileva quante allocazioni avvengano, quale ramo scelga l'allocatore in un altro contesto, la pressione globale della RAM o il tempo di servizio. Il riscontro dinamico indipendente del primo parziale ha cinque SKB in volo da 3.664 B e uno in attesa da 32.624 B. La differenza fra truesize e payload è 768 B per ciascuno, prima di sommare le sei voci. Il solo totale di 50.944 B non avrebbe identificato le taglie grezze.

## Come si riproduce?

Da tools/kirkwood-sim, L indica il deposito privato lab-results. Il primo comando richiede solo l'estratto JSON, il secondo anche gli alberi locali attestati e una destinazione nuova. [layout.py](layout.py) verifica impronte di kernel originale, configurazione, compilatore, objcopy, sorgente, flag normalizzati e controllo. Gli oggetti, il log con le invocazioni e il binario restano privati.

```bash
python3 -B -c 'from mem04.layout import report; import json,sys; print(report(json.load(sys.stdin)))' < "$L/mem-04/layout/layout.json"
python3 -B -m mem04.layout "$L/mem-04/kernel" "$(dirname "$L")/r4-root-md/kernel" "$L/mem-04/layout-replay"
```

Le impronte SHA-256 sono `de7924131b32f404176575fd574364be88a1f95e771367e3fe4fbd21287a42b8` per il controllo e `ed59108b6379a6a653fc606c1b31b413d5cba8561e95b57659e504c5c10c1e33` per la sezione. Il primo controllo con avviso è conservato in layout-first. Non installare né collegare alcun oggetto alla zImage.
