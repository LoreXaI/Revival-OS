# G7 · Scatta lo stesso timer?

## Previsioni prima del riscontro

Stessa matrice di [G6](MSS.md), coppia di guest distinta. Kconfig ARM926 del laboratorio, riproduzione della base prima di strumentare il solo kernel temporaneo. Preparazione in spazio volatile e nessuna installazione. Il costo dei marcatori può cambiare la frequenza e gli orari. Il primo obiettivo è il riconoscimento del ramo nel mittente. Non si presume che cambiando il buffer siano identici i dati in volo.

1. Ogni replica da fine scrittura con ACK trattenuto e ogni replica a fine credito con lettore fermo che condividono il meccanismo TLP devono mostrare, per lo stesso intervallo e su clock del mittente, armamento effettivo di LOSS_PROBE, scadenza, ramo di ritrasmissione riuscito sull'ultimo segmento e riscontro. Correlare la copia al ponte e al DSACK. Conservare casi contrari inclusi ACK prima dello scatto, ritrasmissioni senza TLP, timeout e DSACK che non raggiungono il ramo di classificazione TLP. Non richiedere la stessa durata del timer. L'ACK originario trattenuto può arrivare prima del DSACK.
2. Alla scadenza per esaurimento dei dati prevediamo write_seq = snd_nxt = fine della quarta scrittura. Per limite di credito a lettore fermo prevediamo write_seq > snd_nxt e spazio residuo inferiore a un MSS, da confrontare con il bordo esterno di G6. Non usare soltanto il resto di divisione per riconoscere il limite. Prevediamo code da 376, 736, 1.024 B per 64 KiB allineati e finali pieni da 1.448, 1.200, 1.024 B sul confine di credito allineato. Mantenere visibili i tagli precedenti che violano l'allineamento.
3. Il contatore delle sonde può aumentare senza ritrasmissione, in particolare a lettore fermo con buffer ampio. Cercare esplicitamente il ramo di trasmissione di dati nuovi. Distinguere PROBE0, RTO, REO e TLP. Nessuna attribuzione se manca la registrazione sul mittente, se il buffer diagnostico trabocca o se falliscono integrità e contabilità. Nessun recupero di episodi mancanti da una serie diversa.

## Contrasto aggiuntivo dopo G6 e prima di G7

Nei 24 casi hold di G6 le quattro assenze di copia coincidono con un solo segmento ancora da confermare al bordo visibile. Su G7 verificare sull'ultimo armamento di quella coda prima dell'ACK finale se con un solo segmento il termine si estende oltre i 60 ms del ponte, mentre con più segmenti può scadere prima. HZ=100 nel guest. Il termine effettivo in jiffies comprende il limite RTO e l'eventuale pacing. Nessuna imposizione del numero di casi per classe. Distinguere variazioni della storia di ACK fra i due avvii.

## Risultati

Il piano fino alla riga precedente il separatore bianco ha SHA-256 d2c374bd3e57efb98ea926dd47a911468ae0d4099e57322a8ca1dc577d9972dc. Il file [timers.py](timers.py) contiene gli identificativi delle due zImage. Nessuna installazione e nessuna modifica al kernel di riferimento.

Il guest uniprocessore registra 33.447 eventi complessivi, con un buffer statico di 2.048 righe per connessione, una sola connessione attiva e lettura a drenaggio avvenuto. Evitare con concorrenza, porte diverse, altro sistema o altro kernel. Ogni W marca l'ingresso in sendmsg_locked. A segue l'armamento, F il dispatch del timer, R la replica riuscita e N l'invio nuovo. K marca il percorso ACK con bit DSACK. D, U, L e P distinguono la classificazione TLP con DSACK, dato nuovo, perdita o puro dupack. In events le colonne sono elencate in fields. Ordinali da zero, ns e tick relativi, sequenze in byte dal primo invio, srtt in ottavi di µs, out in segmenti. Sono pubblicati i tratti continui pertinenti e i conteggi completi. Per verificare l'assenza di altri intervalli serve il log privato.

Tutti i 64 F hanno numero 5, scadenza raggiunta, azione e verdetto. Diciotto R con ACK trattenuto hanno dati esauriti, credito residuo, K senza DSACK poi K con DSACK e D. Ventisette R con lettore sospeso hanno dati accodati oltre il confine, credito residuo nullo, K con DSACK e D. Nelle altre 19 sonde out raggiunge cwnd, il ramo N avanza esattamente di un MSS e termina in U. Zero scatti RTO osservati. Non se ne deduce l'assenza di armamenti. Con ACK trattenuto, sei armamenti con un solo segmento e termine a 21 tick evitano la copia. Gli altri 18, con più segmenti e termine a un tick, producono la replica. Il periodo dei tick è 10 ms, la fase è ignota. Gli esiti fra G6 e G7 possono differire anche per la strumentazione.

## Riproduzione diagnostica

Usare un albero temporaneo della sorgente ARM926 r4 ripristinato dal registro locale dati-26 tramite kernel.py con argomenti 0, percorso della sorgente nuova e archivio. Linux 6.12.119 tar.xz 143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333 più delta r4, albero d5c1b014910a90367ca8860c9e1e81463355fe7eeca73b18db7511f75fb966d7. Con il compilatore ARM 13.3.0 del laboratorio verificare prima la base. NEW indica la radice temporanea, con linux appena ripristinata.

```sh
set -eu
. "$LAB/r4-root-md/env"
mkdir "$NEW/build"
cp "$LAB/r4-root-md/kernel/.config" "$NEW/build/"
make -C "$NEW/linux" O="$NEW/build" LOCALVERSION=-arm926-md-lab -j10 olddefconfig
make -C "$NEW/linux" O="$NEW/build" LOCALVERSION=-arm926-md-lab -j10 zImage
ZIMAGE_G7="$NEW/build/arch/arm/boot/zImage"
echo "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819  $ZIMAGE_G7" | sha256sum -c -
patch -d "$NEW/linux" -p1 < sim07c/arm926.patch
make -C "$NEW/linux" O="$NEW/build" LOCALVERSION=-arm926-md-lab -j10 zImage
echo "fd597df2996d7ed1b8886d647bbe3d17f5a7aafb0d2ebe825ecf815e800b25a8  $ZIMAGE_G7" | sha256sum -c -
```

La patch di acquisizione con una riga di contesto ha impronta 0db6152c indicata in sources. La versione pubblicata senza contesto è stata riapplicata alla base, verificando con cmp i quattro sorgenti risultanti. Usare esclusivamente quella base. Per il ritorno chiudere il guest e usare la zImage di riferimento del laboratorio. Nessuna modifica persistente.
