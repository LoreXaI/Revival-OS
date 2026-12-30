# HR-SOFTIRQ-01 · DIAG v2

Kit di laboratorio TS-419P+, ARM UP little endian, Linux 6.12.119,
HZ_PERIODIC a 100 Hz e PREEMPT_NONE. Il [piano](../../tools/hr-softirq-01/PLAN.md)
fissa le decisioni prima del banco. I file qui non entrano nella serie di
produzione. Il riferimento è `95fa192`, p1 N256, H3 con riarmo condizionale.
Le sonde derivano da PHY-01 `01728f3`. La codifica dei campi è cambiata.

## Riproduzione privata da checkout pulito

Servono Git con l'oggetto `9f4f3725`, toolchain Bootlin ARM di H3 e
`CROSS_COMPILE` assoluto, tar.xz Linux, configurazioni e ingressi regolari
della [composizione](../candidate-191/README.md). Usare una directory OUT
privata già predisposta e figli nuovi. Le impronte del kernel e delle
configurazioni sono vincolate in build.py e nella ricetta incorporata.
BASE96 indica la directory pair-forward qualificata, con il suo manifesto.
P1 indica l'immagine ext4 N256 di 128 MiB. Non fornire dispositivi.

```sh
d=kernel/hr-softirq-01
bash kernel/candidate-191/build.sh "$LINUX" "$H3_CONFIG" "$OUT/base" trial
python3 -B "$d/build.py" "$LINUX" "$H3_CONFIG" "$OUT/target"
python3 -B "$d/build.py" "$LINUX" "$H3_CONFIG" "$OUT/replica"
python3 -B "$d/package.py" "$OUT/base" "$OUT/target" "$OUT/replica" \
  "$BASE96" "$DTB" "$P1" "$OUT/kit"
python3 -B "$d/build.py" "$LINUX" "$VERSATILE_CONFIG" "$OUT/guest" --guest
python3 -B "$d/guest.py" "$IMAGES" "$QEMU_SYSTEM_ARM" \
  "$OUT/guest/obj/arch/arm/boot/zImage" "${CROSS_COMPILE}gcc" "$OUT/run"
cc -Wall -Wextra -Werror -O2 "$d/test_decision.c" -o "$OUT/check"
"$OUT/check"
"${CROSS_COMPILE}gcc" -O2 -Wall -Wextra -Werror -static "$d/test_decision.c" -o "$OUT/check.arm"
"$QEMU_ARM" "$OUT/check.arm"
"${CROSS_COMPILE}gcc" -Os -Wall -Werror -static -s "$d/collect.c" -o "$OUT/collect.arm"
(cd tools/hr-softirq-01 && python3 -B -m unittest discover)
for file in "$OUT"/run/*.bin; do
  python3 -B tools/hr-softirq-01/trace.py "$file" > "$file.json"
done
```

IMAGES ospita la root ext4 di prova e il DTB VersatilePB. Il guest usa
socket di loopback e dischi temporanei. Non misura il MAC Marvell.
Il pacchetto produce due coppie, con la stessa RootFS1 e la stessa p1.
La simulazione dei prefissi con riempimento FF non descrive il padding
a zero del writer QTS. Il kit non programma la NOR. Distinguere il
ripristino a H3 dalla semplice chiusura del descrittore di controllo.

## Contratto di acquisizione

`collect MASK MODE CAPACITY MS` è il processo proprietario. Un solo
descrittore O_RDWR privilegiato di `/proc/revival_hr` per sessione.
Attendere READY su stderr, inviare il singolo byte S su stdin dopo il
carico, archiviare lo stdout binario e controllare STOPPED, uscita zero
e copertura dei marcatori. EOF, morte del proprietario, tempo esaurito
o saturazione non qualificano una prova. La chiusura finale libera lo
stato. Alla scadenza anche il percorso HR senza eventi ripiega sulla
decisione nativa al controllo. Il lavoro differito di sicurezza resta
separato dalla scadenza di 2 ms.

- REF ha dispositivo chiuso, oppure modo 0 senza bit 512 per le sole sonde.
- OBS ha modo 1 e bit 512. La decisione resta quella a jiffies.
- HR ha modo 2. Per il confronto senza eventi usare maschera 0 e capacità 1.
- I bit 1, 2, 64, 128, 256 e 512 abilitano rispettivamente S1, S2, S7,
  S8, S9 e S7.10/11. Massimo 65.535 record, 4 MiB inclusa intestazione,
  30.000 ms. La maschera completa è 963. Abbinare S1 e S9 per la raccolta TX.
- Header ARM LE `<8I4Q`, eventi `<QIHH12I` di 64 byte. Modello in
  [trace.py](../../tools/hr-softirq-01/trace.py). Verificare anche la
  provenienza della cattura e la ricetta dei carichi prima di interpretare
  i risultati. Un gruppo non attivo non offre una misura di zero eventi.

## Interpretazione

S7.10 conserva in ordine origine e checkpoint (coppie basso/alto in ns),
scadenza e jiffy attuale, vettori serviti e pendenti, passaggi residui
incluso quello attuale, motivi di decisione, ordinale e modo. I bit in
[decision.h](decision.h) conservano anche i motivi simultanei. Confrontare
le due regole a ogni punto e, separatamente, alla prima divergenza per
ciclo. Oltre quella divergenza il comportamento alternativo è ignoto.
S7.11 attesta un tentativo di risveglio. Il passaggio al task, l'esecuzione
di un ciclo e lo smaltimento di un vettore sono osservazioni distinte.

S8 delimita l'aggiornamento periodico, non l'arrivo elettrico dell'IRQ.
Per RX84 usare `--rx84 record.json` sul record già convalidato con
`start_mono_ns` nello stesso avvio. Escludere l'avvio fino al primo blocco.
Per `--tid` occorre il PID del ricevitore verificato per tutta la finestra.
L'intervallo in cui il processo è corrente include lavoro in interrupt.
Il tempo fuori CPU prima del risveglio non identifica da solo il socket.

Su COPY o FULL monothread con S7 completo, `--rx84 record.json --infer-current`
controlla che l'origine, la prima ricezione e tutti i completamenti di
64 KiB ricadano nello stesso task su UP. Richiede una creazione osservata,
cambi di contesto coerenti prima e dopo, nessun marcatore a pari tempo
con uno switch o interno a un'azione softirq. Il TID è inferito. Quando
disponibile, `--tid` aggiunge il confronto con un'identità esterna.
Il riduttore separa per intervallo il tempo bloccato, eseguibile in attesa
e corrente sul core, e verifica che la somma coincida con la durata.
NET_RX può sovrapporsi a ciascuno di questi stati. Tenerlo fuori dalla
somma. Se l'inferenza è indeterminata, conservare il replay senza
`--infer-current` per le altre conclusioni.

S1.9 e S1.7 conservano ingresso e cause dopo gli acknowledge. La raccolta
durante il poll registra soltanto cause non vuote. S1.16 distingue coda
attiva, puntatore uguale e comando di riattivazione emesso. La durata
comprende lock, preemption da IRQ e costo della sonda. Un comando emesso
non dimostra avanzamento. S2.10 filtra ERROR_SUMMARY, con sottotipo
storico da confermare sul 6282. S9 conserva lavoro e durata per poll.
[reclaim.py](../../tools/hr-softirq-01/reclaim.py) separa cause miste,
poll di prosecuzione e bordi incerti. I recuperi osservati in un poll
iniziato con sola causa RX non stimano gli IRQ evitabili a completamenti TX
disabilitati. Nessuna lettura aggiuntiva dei registri del MAC.

## Come si identifica la prima DIAG v3-TX?

La coppia sperimentale TX deriva dalle due compilazioni di C nel ramo
`experimental/kirkwood-sim`, revisione `9c1265ca`, directory
`tools/kirkwood-sim/diagv3`. Conservare il pacchetto di ingresso generato
con la ricetta v2. Il suo manifesto ha impronta `bdd81c71…` e la sua
intestazione U-Boot identifica ancora v2. Per il primo profilo TX produrre
una nuova directory privata con il nome esplicito.

```sh
python3 -B kernel/hr-softirq-01/package_tx.py "$J/kit" "$OUT/v3-tx"
python3 -B -m unittest discover -s tools/hr-softirq-01 -p test_package_tx.py
```

La trasformazione accetta il solo manifesto fissato nel codice, verifica
entrambe le coppie e modifica il nome U-Boot e il CRC dell'intestazione.
Il payload comincia al byte 64 e rimane identico. Il nuovo manifesto ha
SHA-256 `377a61ca5cb926fc5e712fa9f07065fe8caa5df3d1050d1aefd8b98e2cd54271`.
Restano invariati le note `7fdcfd28…`, RootFS1, il DTB SATA-01B, N256 e
la coppia H3 di ripristino `ec53dde3…`. Le altre varianti sperimentali
richiedono una valutazione separata. Questo passaggio prepara solo file
di laboratorio e non esegue operazioni sulla macchina.
