# Perché la prima scrittura si interrompe a 32 o 37 MSS?

Nel guest QK-TCP il mittente può avere dieci MSS in volo e riempire un altro buffer fino a circa metà della finestra massima annunciata. **La finestra decide la dimensione del lotto. La memoria del socket e il limite dei byte ancora da emettere decidono se iniziare il successivo.** Nel primo tratto di [BUDGET](BUDGET.md) questo spiega 27/27 primi ritorni, compresi quelli completi. Nessuna ritrasmissione è necessaria. La prova riguarda il produttore sintetico su ARM926 e Linux 6.12.119, senza Samba e senza MAC Marvell.

## Quali previsioni si separano?

In [BOUNDARY](BOUNDARY.md) 74 casi a MSS 1.448 danno 46.336 B accettati e 31.856 B ancora da emettere al primo EAGAIN. Gli altri 74 a MSS 1.200 danno 44.400 e 32.400 B. Il risultato attraversa sia i casi nativi sia quelli con ACK trattenuti. In tutti i casi il residuo è sotto il limite effettivo TCP_NOTSENT_LOWAT, compresi 28 con opzione zero e valore di sistema 4.294.967.295. Da soli i primi due MSS lasciano indistinguibili tre ipotesi.

| Modello per il lotto G | MSS 1.448 | MSS 1.200 | MSS 1.360 | Primo arresto previsto a 1.360 con memoria automatica |
|---|---:|---:|---:|---:|
| 32 KiB fissi, arrotondati per difetto a MSS interi | 31.856 | 32.400 | 32.640 | 46.240 |
| Metà di 65.535 B, stessa regola | 31.856 | 32.400 | 32.640 | 46.240 |
| Metà di 65.160 B, stessa regola | 31.856 | 32.400 | 31.280 | 44.880 |

**Il terzo MSS dà 44.880 B.** I primi due ammettevano ogni finestra intera fra 64.800 e 66.607 B nel modello a metà finestra. Il taglio storico a 65.535 B di ETH-06 rimane un dato di un'altra connessione. Non è un quanto universale di Linux. La prova con finestra ridotta verifica anche la direzione dello spostamento.

## Da dove vengono 65.160 e 47.784 B?

Il ricevitore parte con [131.072 B di memoria](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L5182-L5192). Il [rapporto iniziale di 1/2](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tcp.h#L1552-L1573) dà 65.536 B di spazio. Sul [lato passivo](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_minisocks.c#L413-L449) l'MSS locale di 1.460 perde 12 B per i timestamp. TCP_MAXSEG viene variato solo sul lato attivo. Il ricevitore [applica il limite e arrotonda](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L207-L238) a 45 × 1.448 = 65.160 B, oppure 33 × 1.448 = 47.784 B con TCP_WINDOW_CLAMP di 49.152 B. Il [SYN-ACK](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L6579-L6583) non applica il fattore di scala.

Con M pari all'MSS utile del mittente e W pari a max_window, qui vale **G = M × floor(W / (2 M))**. Lo impongono [tcp_bound_to_half_wnd](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tcp.h#L728-L747) e [tcp_xmit_size_goal](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L911-L942) per finestre ordinarie, senza limiti GSO più stretti. BUDGET legge snd_wnd corrente all'inizio, coerente con W, non il massimo interno. [Gli ACK possono cambiarli](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L3709-L3738). Usare snd_wnd del momento al posto di max_window nelle scritture successive sarebbe ingiustificato.

## Perché il budget vale 44.800 B e ogni testa costa 768 B?

La coppia ARM926 da 256 MiB con 8139cp e ponte a 100 Mbit/s usa il [kernel QK-01](../qk01/inputs.json). In entrambi i manifesti privati sources.json le impronte SHA-256 sono `2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819` per il kernel e `da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019` per la configurazione. I riferimenti seguenti usano le righe del sorgente 6.12.119 prima della strumentazione.

1. **Budget S**. Da 16.384 B iniziali, [all'apertura senza blocco esplicito](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L575-L583), [tcp_sndbuf_expand](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L440-L470) stima il caso di un buffer per segmento. Somma al maggiore fra mss_clamp e mss_cache 288 B di testata e 256 B di shared_info, arrotonda alla potenza di due superiore, aggiunge 192 B di sk_buff. Tutti e tre gli MSS danno 2.048 + 192 = 2.240 B. Con CUBIC, massimo fra dieci, cwnd e reordering + 1 pari a dieci e tetto tcp_wmem[2] non vincolante, S = 2 × 10 × 2.240 = **44.800 B**. [SO_SNDBUF](https://github.com/gregkh/linux/blob/v6.12.119/net/core/sock.c#L1315-L1332) limita e raddoppia la richiesta e blocca l'espansione. In BUDGET i valori espliciti effettivi sono 65.536 e 2.097.152 B. Su tutti i bracci del mittente il massimo tcp_wmem passa da 1.990.528 a 2.097.152 B e wmem_max da 180.224 a 1.048.576 B.
2. **Addebito Q**. Con allineamento a 32 B, [MAX_HEADER](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/netdevice.h#L160-L177) vale 144 e [MAX_TCP_HEADER](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tcp.h#L69) vale 288. La [cache delle teste piccole](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L99-L114) usa [GRO_MAX_HEAD](https://github.com/gregkh/linux/blob/v6.12.119/include/net/gro.h#L15) + 32 + 2 = 306 B, allineati a 320, più 256 di shared_info. Per [tcp_stream_alloc_skb](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L881-L908) restano 320 B di spazio lineare e [SKB_TRUESIZE(0)](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/skbuff.h#L255-L274) = 192 + 256. Ogni testa costa quindi **768 B**. Alla [testa](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L676-L689) si aggiunge il [payload](https://github.com/gregkh/linux/blob/v6.12.119/include/net/sock.h#L2253-L2268). [tso_fragment](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2164-L2207) aggiunge una testa e redistribuisce il payload.
3. **Controverifica sugli oggetti ARM**. Nel disassemblato di net/ipv4/tcp_input.o, tcp_sndbuf_expand usa 543 prima dell'arrotondamento (288 + 256 − 1) e 192 dopo. In net/core/skbuff.o si ritrovano 576 in kmalloc_reserve e 256 in __alloc_skb. In net/ipv4/tcp.o, tcp_stream_alloc_skb richiede 288 e usa end + 448. Sono valori di questa configurazione. [SO_MEMINFO](https://github.com/gregkh/linux/blob/v6.12.119/net/core/sock.c#L3926-L3933) distingue WMEM_QUEUED da WMEM_ALLOC, che può essere zero nello stesso campione. Q è memoria contabilizzata sul socket e non misura da sola la RAM fisica occupata.

## Quando il produttore si ferma e quando riparte?

Nel [ciclo di sendmsg](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1141-L1180) il controllo di spazio precede un **nuovo** SKB. Si può completare quello in coda, se accorpabile, salvo [vincoli di memoria e frammenti](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1193-L1227). Il test non sottrae anticipatamente tutto il prossimo lotto. Per questo Q può superare S.

Raggiunto G, [TCP tenta di emettere dati](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1299-L1307). L'[adattamento TSO](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2020-L2051) e il [limite di metà cwnd per invio](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2088-L2102) possono [suddividere](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2790-L2858) il lotto. Con dieci MSS emessi e ancora senza ACK, il residuo torna a crescere fino a G. La prima occasione di rifiuto è X = 10 M + G, con N = G byte ancora da inviare e Q = X + k × 768. Due tagli da cinque lasciano k = 3. Con [attesa nulla](https://github.com/gregkh/linux/blob/v6.12.119/net/core/stream.c#L118-L142), [i byte già copiati](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1309-L1349) producono un ritorno positivo parziale. Un successivo tentativo senza progresso può restituire EAGAIN.

| Punto del percorso normale | Memoria | Byte non emessi N = write_seq − snd_nxt |
|---|---|---|
| Ammettere un nuovo SKB | Q < S | N < L |
| Segnalare POLLOUT | Q < S e S − Q ≥ floor(Q / 2) | 2 N < L |

Le due isteresi discendono dai [test sul socket](https://github.com/gregkh/linux/blob/v6.12.119/include/net/sock.h#L1376-L1399), dallo [spazio minimo](https://github.com/gregkh/linux/blob/v6.12.119/include/net/sock.h#L1058-L1066) e da [tcp_stream_memory_free](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_ipv4.c#L3481-L3489), con wake = 1 sia in [tcp_poll](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L579-L595) sia in [sk_stream_write_space](https://github.com/gregkh/linux/blob/v6.12.119/net/core/stream.c#L30-L44). L è il [limite effettivo](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tcp.h#L2252-L2260). Il raddoppio di N resta entro 32 bit in queste prove. Per S fermo a 44.800 e L = 16.384 il risveglio richiede Q ≤ 29.867 e N ≤ 8.191. Con memoria automatica anche S può [aumentare](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L5730-L5777) fra due campioni.

## Cosa sposta davvero il primo arresto?

I primi 27 casi di [budget.c](budget.c) inviano quattro messaggi da 65.536 B su ciascuna connessione, due vettori con prefisso da 136 B. Le celle indicano il primo ritorno positivo in byte, in ordine di MSS 1.448 / 1.200 / 1.360.

| Condizione | S automatico | S fisso 64 KiB | S fisso 2 MiB |
|---|---|---|---|
| W = 65.160, L di sistema | 46.336 / 44.400 / 44.880 | tutti 65.536 | tutti 65.536 |
| W = 65.160, L = 16.384 | 46.336 / 44.400 / 44.880 | 46.336 / 44.400 / 44.880 | 46.336 / 44.400 / 44.880 |
| W = 47.784, L di sistema | 60.816 / 57.600 / 59.840 | tutti 65.536 | tutti 65.536 |

- Con finestra ordinaria e memoria automatica, Q al primo parziale vale 50.944 / 46.704 / 47.184 B. Il primo caso implica **sei teste equivalenti** (46.336 + 6 × 768), compatibile con cinque tagli da due MSS. Nei casi a L ridotto, Q vale 48.640 / 46.704 / 47.184 B per ciascun budget, cioè tre teste. I campioni esterni permettono di inferire il numero equivalente, non la sequenza dei tagli. A L ridotto e S automatico entrambi i vincoli risultano superati. Il codice valuta per prima la memoria.
- Riducendo W, G scende a 23.168 / 22.800 / 23.120 B. A X, con tre teste, Q sarebbe 39.952 / 37.104 / 39.024 B, **sotto** 44.800. Entra un secondo lotto. A 10 M + 2 G si osservano N = 46.336 / 45.600 / 46.240 e Q = 63.888 / 60.672 / 62.912 B, quattro teste. Una finestra più stretta ha permesso al produttore di consegnare più byte al primo tentativo.
- In tutti i 15 primi parziali il primo EAGAIN arriva allo stesso offset. Fra i 12 primi ritorni completi, con S fisso a 64 KiB l'EAGAIN arriva più tardi, a 86.880 / 100.800 / 96.560 B oppure 92.672 / 90.000 / 92.480 B con finestra ridotta. Nei sei a 2 MiB non c'è attesa. In tutti i 27 casi il ponte registra zero scarti, il mittente zero ritrasmissioni e alla fine Q = N = 0.
- Su 21 primi EAGAIN, la fotografia successiva mostra 12 volte solo Q ≥ S, sei solo N ≥ L, due entrambi, una nessuno. In quest'ultima, M = 1.200 e S fisso a 65.536, fra parziale e arresto Q passa da 68.640 a 61.872 mentre cwnd passa da 20 a 31. Il programma legge SO_MEMINFO e poi TCP_INFO, in istanti distinti. I 67 ritorni dal poll rispettano il criterio di memoria, mentre solo 45 fotografie successive all'EAGAIN mostrano Q ≥ S. I 21 primi risvegli rispettano anche 2 N < L. Non si può attribuire ogni EAGAIN alla fotografia successiva.

**Riscontro sul kernel diagnostico separato.** Nel primo caso di [kernel.py](kernel.py), il primo parziale e il successivo EAGAIN si fermano entrambi a new_segment con max_window = 65.160, size_goal = 31.856 e S = 44.800. Prima e dopo la spinta si contano nell’albero di ritrasmissione cinque SKB in volo da 2.896 B (truesize 3.664 ciascuno) e in coda uno da 31.856 B (truesize 32.624). La somma 5 × 3.664 + 32.624 = 50.944 B conferma i sei addebiti, con headroom 288 ed end 320 su ogni elemento. L’albero conserva anche dati originali in attesa di ACK. La prima chiamata ritorna 46.336 B e la seconda −11, pur avendo entrambe ricevuto −11 dall’attesa. È una riproduzione strumentata di questa configurazione. Il [controllo di compilazione](LAYOUT.md) separa il costo delle strutture dalla traccia dinamica.

[STEP](STEP.md) isola la disuguaglianza stretta con scarti di due byte. [KERNEL](KERNEL.md) distingue la decisione interna dalle letture dopo la chiamata. Il costo di servizio, i messaggi da 1.048.712 B e la contesa appartengono a prove separate del [piano](PLAN.md). Questi dati non giustificano da soli un aumento della memoria dei socket del NAS o un'attribuzione delle ritrasmissioni fisiche.

## Come verificare senza avviare i guest?

Eseguire con L impostato sulla radice privata lab-results. Il calcolo a tre teste è l'ipotesi minima di due tagli. Nel primo caso a sei teste la previsione del ritorno resta invariata.

```bash
python3 -B - "$L/mem-04" <<'PY'
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json, sys

base = Path(sys.argv[1])
def rows(name, n, digest):
    with (base / name / "guest.jsonl").open("rb") as f:
        data = [f.readline() for _ in range(n)]
    assert sha256(b"".join(data)).hexdigest() == digest
    return [json.loads(line)["results"][0] for line in data]

b = rows("boundary", 148, "4428c8e8261aa8f225da58128009124479d238d75f536a9860ace4c00829ace1")
assert Counter((x["offset0"], x["pre0"]) for x in b) == {(46336,31856):74, (44400,32400):74}
assert all(x["pre0"] < (x["lowat"] or x["default_lowat"]) for x in b)
a = rows("budget", 27, "a0e16fedfe35d811e994a2169268e9abbc3cc2bfc45d98c8671bd1f0238efe47")
stops = Counter()
for r in a:
    m, w, s = (r[k] for k in ("mss_start", "begin_window", "begin_snd"))
    limit = r["lowat"] or 4294967295
    g = m * (w // (2*m))
    assert r["begin_cwnd"] == 10 and not r["begin_queued"]
    x, n, heads = 10*m + g, g, 3
    while x < 65536 and x + heads*768 < s and n < limit:
        x, n, heads = x+g, n+g, heads+1
    assert r["firstbytes"] == min(x, 65536)
    if x < 65536:
        assert (r["prior_bytes"], r["part_notsent"]) == (x,n)
        assert r["part_queued"]-x in (heads*768, 6*768)
    if r["polls"]:
        stops[r["stop_queued"] >= r["stop_snd"], r["stop_notsent"] >= limit] += 1
        assert 2*r["resume_notsent"] < limit
    assert not (r["retrans"] or r["final_queued"] or r["final_notsent"])
print(len(b), len(a), stops, [sum(r[k] for r in a) for k in ("polls","over","under")])
PY
```

## Da quali discussioni upstream provengono i meccanismi?

Nel 2014 si discutono [il limite GSO di metà cwnd](https://lists.openwall.net/netdev/2014/11/13/137) e [la dimensione dinamica TSO](https://lists.openwall.net/netdev/2014/12/05/122). Nel 2016 si rende [il moltiplicatore del budget dipendente dal controllo di congestione](https://lists.openwall.net/netdev/2016/09/20/43). Nel 2018 [l'isteresi di TCP_NOTSENT_LOWAT](https://lists.openwall.net/netdev/2018/12/04/135) mira a ridurre le notifiche POLLOUT. Nel 2023 [la cache dedicata alle teste piccole](https://lists.openwall.net/netdev/2023/02/06/301) cambia la contabilità delle allocazioni. Le proposte spiegano il motivo degli interventi. Formule e costanti qui derivano dalla versione effettiva del guest.
