# TX-RECLAIM-01 · laboratorio H3

Interventi isolati per Linux 6.12.119. [Piano](PLAN.md), [antecedenti](HISTORY.md)
e [scheda per A e B](BANK.md). Nessun accesso al NAS da questi programmi.
H3 di riferimento RX128/TX512, RX 250 µs richiesti e TX 0. La diagnostica
e le misure di servizio hanno finestre distinte. Gli scenari seguenti non
sono una taratura.

## Come riprodurre le prove?

Dalla directory di questo file, Python 3.11+ e un checkout che conserva
gli oggetti Git delle campagne indicate nelle sottocartelle.

```sh
set -eu
E=../../../wiki/docs/testing/evidence/tx-reclaim-01/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B observed/reduce.py --verify "$E/observed.json"
python3 -B tlp/reduce_tlp.py --verify "$E/tlp.json"
python3 -B bidi/reduce_bidi.py --verify "$E/bidi.json"
python3 -B credit/credit.py | cmp - "$E/credit.json"
python3 -B work.py "$E" | cmp - "$E/work.json"
python3 -B model.py | cmp - "$E/model.json"
python3 -B race.py | cmp - "$E/race.json"
python3 -B probe/probe.py | cmp - "$E/probe.json"
(cd .. && python3 -B -m unittest discover -s txreclaim01 -t .)
```

Per gli altri riduttori vedere [dati HR](observed/README.md),
[TLP fisici](tlp/README.md), [credito socket](credit/README.md) e
[controprove ACK](probe/README.md). Non trasferire al silicio i nanosecondi
di sensibilità.

## Che cosa misura il modello?

* `model.py` riusa le forme dei descrittori ASYM-01. Una coda FIFO per porta.
  Offerte a periodo fisso in ns. I nomi FULL, COPY, TRUNC e SPLICE sono
  esempi di diversa frequenza delle trasmissioni corte. Non sono riproduzioni
  delle singole finestre. Frame piccoli da 84 byte sul filo, 1538 per segmento
  dati, restituzione OWN comune a fine SKB dopo altri 2 µs ipotetici. END
  anticipato se il produttore nominale non ha offerto altro lavoro prima
  della fine sul filo. Lo stato attivo durante la lettura del comando e i
  tempi delle istruzioni sono astratti. La coda arrestata è rappresentata
  dalle offerte respinte alla soglia, senza modellare il nuovo invio del
  produttore o l'isteresi di risveglio. Il controllo di wake è nella fixture.
* `irq` conta le prime cause che programmano un poll, le altre possono
  fondersi prima del servizio. Il tempo dei controlli è nullo e le cause
  autonome R sono opportunità periodiche sintetiche, non una deduzione
  dagli ACK o dai poll TX di H3. `coalfirst` lascia passare la prima notifica
  e ritarda le successive nel periodo, `coal` ritarda già la prima.
  `T` agisce solo su TxBuffer, `both` raggruppa anche END. Nessuna ipotesi è
  dichiarata propria del 6282. `command_reads` e `pointer_reads` sono
  conteggi astratti nel caso di coda disabilitata. Per i costi usare anche
  la fixture e le misure di A.
* `prod` prova il recupero di un quanto dal produttore con soglia in descrittori.
  Il modello conta un ingresso nel recupero, che nel codice richiederebbe
  il riuso del lock già preso. Nessuna acquisizione ricorsiva proposta.
  `quiet` sopprime entrambe le cause TX e ricalcola i poll con RX e un
  controllo residuo a domanda sulla prossima frontiera di tick. Le versioni
  numerate aggiungono il produttore. Il tick ideale è ottimistico, non
  limita il ritardo reale della timer wheel o di un core occupato. Anche
  con questo vantaggio la sola coda di sicurezza può ritardare il rilascio
  dell'ultimo SKB di quasi 10 ms. I byte trattenuti sono cariche ipotetiche
  di 1024 per ACK e payload + 512 per TSO, non valori di sk_wmem_alloc.
* `race.py` separa la corsa sul comando DMA dal calendario del modello.
  P pubblica e abilita, D applica una decisione di arresto precedente, E
  attiva il controllo. L'ordine PDE è il controesempio decisivo. L'oracolo
  di vita del timer assume serializzazione con la coda, annullamento sincrono,
  arresto NAPI e quiescenza DMA prima dello smontaggio. Non prova che tali
  proprietà siano implementate in un nuovo driver. I profili senza interrupt
  restano soltanto modelli.

## Come rigenerare gli oggetti?

Richiede il deposito privato di A con la build preparata H3/96, toolchain
Bootlin originale e sorgenti H3 senza diagnostica, GCC host, patch e qemu-arm.
Non ricompila il kernel in servizio. LAB è la radice locale di lab-results.

```sh
O="$LAB/eth-06/a/napi96/a/obj"
H="$LAB/hr-softirq-01/a/base/src"
U=drivers/net/ethernet/marvell
B=$(mktemp -d)/build
cc=$(head -n1 "$O/$U/.mv643xx_eth.o.cmd" | awk '{print $3}')
python3 -B arm.py "$O" "$H" "$B"
cmp "$B/arm.json" "$E/arm.json"
python3 -B listing.py "$B" | cmp - "$E/listing.json"
python3 -B fixture.py "$B" "$cc" | cmp - "$E/fixture.json"
```

`arm.py` verifica le sorgenti, rigenera i diff, applica senza fuzz, produce
oggetti, disassemblati `code.txt` e simboli per profilo, poi inverte le patch
e verifica la sorgente ripristinata. `fixture.py` estrae sette funzioni C
ed esegue gli stessi casi con GCC host e in user mode ARM926. I sostituti
di MMIO, lock e gestione delle risorse non esercitano il bus o le cache.
Il risultato non certifica un boot, un collegamento o il driver installato.
