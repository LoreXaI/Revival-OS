# MEM-04 · Quale limite ha fermato la copia?

Metodo 1.1, addendum a 6bd68ed, main 6e61704 verificato nella campagna. Variante diagnostica del solo guest Linux 6.12.119 ARM926. Riusare il laboratorio [G7](../sim07c/TIMERS.md) con sorgenti r4 e Kconfig verificati. Controllare prima l'identità binaria della zImage di riferimento. Nessun sistema fisico o kernel condiviso da modificare.

Prima delle osservazioni. A invio ordinario non bloccante la soglia del non inviato e l'addebito di memoria possono entrambi limitare la creazione di un nuovo skb. La copia sullo skb di coda può proseguire senza ripassare dal controllo di nuovo segmento. Distinguere il ramo percorso prima della spinta dei dati, gli eventuali vincoli simultanei, l'esito dell'attesa e il valore restituito. Un ritorno parziale può nascondere EAGAIN. Registrare separatamente coda di scrittura e albero di ritrasmissione con sequenze relative e addebiti, senza leggere payload. Consentire il caso senza blocco ed escludere catture troncate. Nuovo profilo solo strumentale, orari e costi non confrontabili direttamente con quelli senza sonda.

## Risultati

**In questo guest il primo invio da 46.336 B si ferma dopo aver riempito la coda di una finestra di congestione iniziale e di un altro skb.** Il limite che blocca l'aggiunta del successivo può essere la memoria di trasmissione o la soglia dei byte ancora da inviare. La quantità consegnata alla chiamata da sola non discrimina i due percorsi. La misura riguarda TCP non bloccante con dati sintetici. Non identifica la causa di una ritrasmissione reale, né ricostruisce le code del Marvell.

Il piano precedente alla sezione risultati ha SHA-256 `744d77cd8c85d6e589484dc3e39cc786d32eaecd45635652f7884e8fda36e84b`. Il confronto riusa [BUDGET](BUDGET.md) dopo ispezione dei suoi primi risultati. 27 casi da quattro invii logici di 65.536 B, più due casi a lettore pronto da quattro invii di 1.048.712 B con memoria automatica oppure 2 MiB. Una sola coppia di guest ARM926 a 256 MiB, un solo flusso per volta, nessun accesso esterno. 29 casi integri, nessuno scarto del ponte, errore NIC osservato o ritrasmissione TCP del mittente. I 157 invii parziali e i 95 EAGAIN sono conteggi applicativi sull'intero lotto. Si acquisiscono solo il primo di ciascun tipo per connessione.

### Quanto accetta il primo invio?

Budget automatico iniziale 44.800 B, soglia per socket zero con valore effettivo 4.294.967.295 B. Per questi sei casi si osservano `snd_una=0`, `snd_nxt=10×MSS` e `size_goal=floor(max_window/(2×MSS))×MSS`. La formula qui spiega le dimensioni obiettivo degli skb di coda, subordinata ai massimi GSO. Non è un limite generale dei pacchetti sul filo. La finestra annunciata al primo invio è 47.784 B con clamp richiesto 49.152, 65.160 B senza clamp.

| max_window B | MSS B | size_goal B | Segmenti per skb RTX | skb in attesa | Copiati B | sk_wmem_queued B |
|---:|---:|---:|---|---:|---:|---:|
| 65.160 | 1.448 | 31.856 | 2+2+2+2+2 | 1 | 46.336 | 50.944 |
| 65.160 | 1.200 | 32.400 | 5+5 | 1 | 44.400 | 46.704 |
| 65.160 | 1.360 | 31.280 | 5+5 | 1 | 44.880 | 47.184 |
| 47.784 | 1.448 | 23.168 | 5+5 | 2 | 60.816 | 63.888 |
| 47.784 | 1.200 | 22.800 | 5+5 | 2 | 57.600 | 60.672 |
| 47.784 | 1.360 | 23.120 | 5+5 | 2 | 59.840 | 62.912 |

Con MSS 1.360 la previsione basata su 32.768 B darebbe 46.240 B. Ne arrivano 44.880, coerenti con il limite di mezza finestra osservato. Nel primo caso, cinque skb da 2.896 B in RTX e uno da 31.856 B in attesa hanno ciascuno un addebito aggiuntivo di 768 B. Lo stesso payload da 46.336 B con 5+5 e un solo skb residuo costa 48.640 B nella prova grande automatica e nei tre controlli LOWAT con quel MSS. La differenza fra 50.944 e 48.640 vale tre volte 768 B. Non si può scegliere il numero di skb a partire dal solo cwnd.

**Ridurre la finestra può far avanzare di più la prima scrittura.** Con MSS 1.448 e clamp, il conto a un solo skb residuo sulla geometria osservata sarebbe 14.480 + 23.168 + 3 × 768 = 39.952 B, sotto 44.800. Una seconda aggiunta porta a 63.888. I conti intermedi sono ricostruiti, la fotografia è quella del primo arresto. Nel caso grande con 2 MiB il primo arresto parziale è alla terza chiamata. Si osservano 8 skb RTX e 41 in coda, max_window 184.032 e size_goal 65.160. Qui la sola mezza finestra sovrastima l'obiettivo.

### Quale condizione chiude l'invio?

La sonda [kernel_probe.inc](kernel_probe.inc) osserva il ramo diretto a `wait_for_space` in [tcp_sendmsg_locked](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L1052-L1351) prima della rimozione dell'eventuale skb vuoto e della spinta dei dati, poi il valore restituito ancora sotto lock. Tutti i 46 eventi seguono il primo degli otto siti, `!sk_stream_memory_free(sk)` a `new_segment`. I vincoli sono ricostruiti sullo stato di quel ramo seguendo l'ordine del sorgente locale, senza rivalutare il predicato nel kernel.

1. `include/net/sock.h:1376` verifica prima se `sk_wmem_queued >= sk_sndbuf`. Per ciascuna classe di ritorno questo spiega 17 eventi su 23. In tre anche il limite dei byte ancora da inviare sarebbe raggiunto. Il controllo si ferma già alla memoria.
2. Nei sei rimanenti `net/ipv4/tcp_ipv4.c:3481` con wake zero richiede `write_seq - snd_nxt < tcp_notsent_lowat(tp)`. La soglia effettiva è 16.384 B. Nelle nove combinazioni LOWAT, a MSS fissato, la prima quantità copiata resta uguale con budget automatico, 64 KiB o 2 MiB. Le altre sei connessioni a budget 2 MiB e messaggi da 64 KiB senza LOWAT specifica non incontrano alcuno dei due ritorni. Il raddoppio usato per il risveglio appartiene a un altro controllo.
3. `net/core/stream.c:118–184`, tempo disponibile nullo. Si osserva sempre −11 dopo `sk_stream_wait_memory`. Se la chiamata ha già copiato byte il ramo `do_error` torna su `out` e ne restituisce il numero. Altrimenti `out_err` restituisce −11. Nessun bisogno di attribuire l'evento a una perdita.

In tutte le 92 fotografie le sequenze coprono esattamente da snd_una a snd_nxt nell'albero RTX e da snd_nxt a write_seq in coda. La somma dei truesize coincide con sk_wmem_queued. RTX indica gli skb inviati ancora conservati dal TCP, senza implicare una replica. Nei 46 eventi le due fotografie interne coincidono. Invece SO_MEMINFO, letto dal mittente dopo la chiamata, differisce già in 6/23 parziali e 2/23 EAGAIN. Le misure esterne non sono campioni simultanei alla decisione.

### Perimetro e replica

La sonda statica vale solo per questi guest uniprocessore e le 29 connessioni seriali con porte di destinazione 10001–10029. Quattro fotografie per connessione, ciascuna limitata a 512 skb. Nessun payload o numero iniziale assoluto. Lettura di `/proc/mem04` dal solo mittente dopo drenaggio e misure dei tempi. Il costo del percorso strumentato, le strutture statiche e l'ordine possono modificare la segmentazione. Escludere concorrenza, riuso della porta, TCP Fast Open, modalità bloccante, splice, zerocopy e uso in produzione. La sonda legge `tcp_shrink_window=0` nello spazio di rete del **mittente** del guest. Nessuna deduzione sullo spazio del ricevente o sui sistemi fisici.

Il log privato conserva M4H (indice, chiamate e presenza dei due esiti), M4R (chiamata, richiesti, copiati, sito, obiettivo, MSS, esito di attesa e ritorno), M4Q (memoria, sequenze, finestra, limiti e conteggi) e M4S (geometria). I campi esatti sono in [kernel.py](kernel.py). Lunghezze e sequenze in B, cwnd in segmenti. L'estratto `kernel.json` contiene gli estremi applicativi, tutte le fotografie, impronte degli ingressi, di `guest.log`, `guest.jsonl` e `sources.json`. Dalla radice del simulatore per il replay senza boot, impostare FILE sul JSON e WORK soltanto se si dispone del deposito privato `mem-04/kernel/diagnostic`.

```sh
python3 -B -m unittest mem04.kernel_test
python3 -B - "$FILE" <<'PY'
from mem04 import kernel
import json, os, sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_bytes())
if os.getenv("WORK"):
    assert kernel.extract(Path(os.environ["WORK"])) == data
print(json.dumps(kernel.report(data), sort_keys=True))
PY
```

Per ricostruire la sola variante da una destinazione nuova W, ROOT è la radice principale con ambiente QK e R4_INDEX la directory privata del registro r4 che contiene base.json.gz, indexes.json.gz e delta. [kernel_source.py](kernel_source.py) estrae solo i sorgenti necessari per contenere lo spazio, verifica l'impronta dell'indice r4 completo e quella di ciascun file usato. Nella prima preparazione alcuni Kconfig e dipendenze mancavano. Le copie aggiunte provenivano da sorgenti locali verificate sugli stessi digest. Lo script ora le include dal tarball. La base ricompilata è identica byte per byte alla zImage di riferimento. [kernel_patch.py](kernel_patch.py) verifica questa impronta e quella del solo tcp.c di partenza. La trasformazione è stata riletta con confronto byte per byte del risultato.

```sh
set -eu
umask 077
. "$ROOT/out/r4-root-md/env"
mkdir "$W"
export TMPDIR="$W"
python3 -B -m mem04.kernel_source "$ROOT" "$W/linux" "$R4_INDEX"
mkdir "$W/build"
cp "$ROOT/out/r4-root-md/kernel/.config" "$W/build/"
make -C "$W/linux" O="$W/build" LOCALVERSION=-arm926-md-lab -j10 olddefconfig
make -C "$W/linux" O="$W/build" LOCALVERSION=-arm926-md-lab -j10 zImage
python3 -B -m mem04.kernel_patch "$W"
make -C "$W/linux" O="$W/build" LOCALVERSION=-arm926-md-lab -j10 zImage
sha256sum "$W/build/arch/arm/boot/zImage"
```

SHA-256 zImage diagnostica `874e9d75b0b126d55b8b282b66c569ad430263a535de6ad61449a2e73a8b7a62`. L'acquisizione separata è `kernel.acquire(lab, work, zimage)` con oggetti Path assoluti, lab pari a ROOT/out, work nuovo, PYTHONPATH=qk01 e CC pari al prefisso CROSS_COMPILE seguito da gcc. Al termine si chiudono i due guest. Il lanciatore comune conserva la zImage originale.
