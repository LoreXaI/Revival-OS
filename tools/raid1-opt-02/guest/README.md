# RAID1-OPT-02 · Controlli preventivi ARM926

**Guest Linux 6.12.119 su VersatilePB, ARMv5, 256 MiB e due membri sintetici per i confronti.** Questo banco verifica le patch R e U prima di qualsiasi scelta fisica. I dati sono separati dai risultati sul Kirkwood. Non caricare i moduli guest sulla 96. A cura la verifica di `md-mod.ko` e `raid1.ko` per H3, B ha l’esclusiva del NAS.

## Quali versioni vengono eseguite?

Base candidata b79d163, metodo di main 9b23c442bbd9886ce3a7eca41c83107bad93c1a0. La matrice e le previsioni sono in [FORECAST.md](FORECAST.md), sigillo del piano `d9685ed900812f9be074af9546c9158c1a7cf2c2bf2f268e9409f7f9701dac85`. Restano distinti i precedenti 877b5ef e bfaff82. I kit precedenti restano intatti. Nel guest il codice MD comune è integrato nella zImage. Il file di configurazione è fissato in build.sh. I tre moduli originali sono recuperati per digest. La ricompilazione di C4 e LDMIA deve essere identica byte per byte.

| Composizione | zImage | raid1.ko |
|---|---|---|
| REF, C4, LDMIA | native | rispettivo modulo originale |
| C4-R, LDMIA-R | R | C4 o LDMIA originale |
| LDMIA-U | native | U su LDMIA |
| LDMIA-R-U | R | U su LDMIA |
| AUDIT | R | diagnostica separata di U |

R rivaluta la domanda dopo il drenaggio per contesa di un check. Concede al massimo una volta se il progresso è assente, c'è I/O ordinario pendente o sono aumentati i settori delle altre partizioni rilevati dal controllo. Il confronto usa i contatori nativi e non modifica le baseline. Nessuna garanzia di servizio a un destinatario specifico, nessun ciclo di attesa. I contatori a 32 bit possono avvolgersi e la fotografia può cambiare durante la lettura. Il suggerimento resta indipendente dalla correttezza. U aggiunge fino a 32 elementi di quattro slot da 64 KiB, ossia 8 MiB di pagine più le strutture, con profondità interna 32 e soglia 0009 invariata. Il solo produttore di sincronizzazione preleva in anticipo sopra la scorta originale. In mancanza di surplus ripercorre l'allocazione nativa, che può usare la riserva. La verifica di questa ipotesi va riaperta se cambiano i consumatori del pool.

## Che cosa controlliamo?

- Sette avvii funzionali. Per ogni composizione differenze su quattro unità, check senza riparazione e repair, annullamento, ripartenza, degradato, recupero, riassemblaggio. L'ultima unità di 4 KiB da `sync_min=130936` è confrontata anche sui membri. Il controllo finale comprende payload e filesystem con e2fsck in sola lettura.
- Dodici geometrie storiche con zImage R. Solo RAID1 carica il modulo U. Il livello e la geometria abilitano o escludono l'ottimizzazione. Rifiuti SHA e ABI, modulo mancante e risoluzione modprobe nei casi RAID1 previsti.
- Per ciascuna delle quattro nuove combinazioni, due avvii con errore di lettura temporaneo sui lati opposti, uno scrittore buffered con fsync, uno O_DIRECT con O_DSYNC, un avvio con SMB 3.1.1 e NFSv3. Le scritture attraversano ext4 prima dell'annullamento, con verifica dopo smontaggio. Il controllo diretto scrive 64 × 128 KiB e controlla che il check sia ancora attivo dopo fsync. La prova verifica il contratto di apertura e persistenza. Non misura quante richieste il filesystem indirizzi effettivamente al percorso diretto. I trasferimenti sono funzionali, il progresso del check fra due letture del contatore può essere nullo.
- Un avvio AUDIT con contatori a uso esclusivo del laboratorio UP a un solo array. Il modulo conta allocazioni, riferimenti, ritorni e chiusure individuali. Controlla prima di ogni put delle pagine private che il conteggio valga uno. Il rifiuto della crescita è simulato saltando resize. Il guasto parziale prende il ramo di errore prima di allocare la sesta pagina del 37° oggetto, dopo cinque allocazioni riuscite. Nessuno dei due equivale a forzare un OOM globale. La lettura avviene a ciclo terminato. Il valore 4294967295 nel minimo indica assenza di prelievi anticipati. Gli altri casi restano privi di sonde.
- Quattordici avvii di confronto, ordine inverso nella seconda serie. Ciascuno misura check, repair, check con limite nominale 16 MiB/s e check con lettore verificato di 8 MiB in 64 intervalli. Il denominatore CPU è sempre la dose RAID di 130944 settori da 512 B. I tick occupati comprendono tutto il guest, anche il lettore. P95 di rango 61, massimo, frequenze sopra 16 e 100 ms. La durata del check e il tempo fra i bordi dei contatori hanno definizioni distinte. Le medie delle richieste sono ricavate dai membri e comprendono il lettore nel misto. I confronti sono appaiati per ordine. La comparabilità al 3% riguarda la velocità effettiva nella stessa fase. Verificare anche la distanza dal bersaglio prima di parlare di parità a 16.

## Come si riproduce?

Il deposito pubblico contiene `samples.json`, `report.json` e `SHA256SUMS.txt`. Da questa directory, `python3 -B report.py "$PUBLIC"` ricostruisce le metriche e controlla l'inventario. I controlli funzionali sui log completi e i sigilli delle console richiedono l'archivio privato di C. Le righe di misura e il registro delle pagine sono inclusi nell'estratto. Non distribuire immagini del firmware o console integrali.

Per rigenerare da ingressi locali verificati, usare un laboratorio libero e una directory temporanea nuova. Rispettare gli STOP di A e B. Occorrono la catena Bootlin, QEMU, le immagini e le fixture congelate di [RAID1-OPT-01](../../raid1-opt-01/guest/README.md), pexpect e i programmi indicati in local/BUILD.md. La cartella $LAB è out della radice principale. Il comando di verifica dei pin precede gli avvii.

```bash
set -eu
umask 077
tmp=$(mktemp -d /tmp/opt02-c.XXXXXXXX)
mkdir "$tmp/runs"
nice -n19 bash build.sh "$LAB" "$tmp" ..
nice -n19 bash audit-build.sh "$LAB" "$tmp"
cc="$LAB/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-gcc"
"$cc" -O2 -Wall -Wextra -Werror -static -marm -march=armv5te -mfloat-abi=soft direct.c -o "$tmp/kit/direct"
here=$PWD
(cd "$tmp/kit" && sha256sum -c "$here/pins.sha256" "$here/audit.sha256" "$here/direct.sha256")
sha256sum FORECAST.md sources.sha256 pins.sha256 launch.py tail.sh > "$tmp/freeze"
nice -n19 python3 -B launch.py "$LAB" "$tmp/kit" "$tmp/runs" functional fault0 fault1 compat writer services audit
nice -n19 python3 -B direct.py "$LAB" "$tmp/kit" "$tmp/runs"
nice -n19 python3 -B launch.py "$LAB" "$tmp/kit" "$tmp/runs" perf
python3 -B report.py "$tmp/public" --archive "$tmp"
python3 -B -m unittest test_opt02
```

Il replay è locale e i tempi sono variabili. La validazione rilegge i risultati già chiusi. Per un avvio interrotto conservare la cartella esclusa a parte. Alla fine si spengono i guest e si conservano manifesti, kit, log ed estratti. Il ritorno al controllo usa kernel native e modulo REF.

## Esito del primo lotto

54 avvii verificati. Le 40 prove funzionali e diagnostiche includono i controlli di integrità sopra descritti. Su sdb e sdc i due guasti transitori producono rispettivamente 768 e 128 settori di mismatch per ciascun profilo e nuovo check pulito. In AUDIT con 144 MiB trattenuti in tmpfs, MemAvailable passa da 220348 a 70736 KiB, poi 208896 KiB. Ogni giro sano completo conta 4096 rilasci per 4096 pagine. Con crescita rifiutata il bilancio è 67520/67520, con errore parziale 4037/4037, minimo della scorta dopo prelievo rapido 32. Il rischio di reclaim diretto in mempool_resize con GFP_KERNEL resta aperto. Valutare ambito memalloc_noio_save/restore prima della promozione, ripetendo le prove. Nessuna prova di tenuta a esaurimento globale.

| Ordine | Profilo | Tick libero | MiB/s libero | Tick limite | MiB/s limite | Lettore MiB/s | p95 ms | Max ms | MD misto MiB/s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | REF | 57 | 95,97 | 64 | 19,86 | 40,00 | 4,584 | 13,588 | 78,15 |
| 1 | C4 | 18 | 208,57 | 20 | 18,88 | 41,78 | 5,689 | 15,962 | 153,36 |
| 1 | LDMIA | 21 | 195,14 | 21 | 18,88 | 34,15 | 14,179 | 16,026 | 156,57 |
| 1 | LDMIA-R | 22 | 210,48 | 20 | 18,93 | 46,03 | 3,817 | 13,981 | 145,81 |
| 1 | LDMIA-U | 15 | 252,14 | 13 | 19,27 | 44,04 | 6,102 | 14,760 | 169,61 |
| 1 | LDMIA-R-U | 16 | 264,58 | 14 | 19,33 | 50,38 | 3,275 | 14,208 | 174,31 |
| 1 | C4-R | 25 | 186,12 | 22 | 18,98 | 46,90 | 5,909 | 15,165 | 153,18 |
| 2 | C4-R | 23 | 186,16 | 24 | 18,87 | 48,38 | 3,501 | 15,574 | 153,50 |
| 2 | LDMIA-R-U | 17 | 237,46 | 19 | 19,38 | 48,57 | 3,161 | 12,495 | 169,41 |
| 2 | LDMIA-U | 17 | 244,79 | 14 | 19,32 | 44,33 | 6,385 | 12,901 | 169,39 |
| 2 | LDMIA-R | 20 | 203,28 | 17 | 18,87 | 45,99 | 3,663 | 14,009 | 143,10 |
| 2 | LDMIA | 22 | 182,64 | 25 | 18,88 | 42,36 | 6,676 | 14,104 | 149,87 |
| 2 | C4 | 24 | 193,65 | 18 | 18,92 | 44,39 | 4,652 | 8,988 | 153,93 |
| 2 | REF | 63 | 94,83 | 62 | 19,68 | 40,25 | 4,505 | 11,813 | 82,36 |

LDMIA-R-U rimane finalista. Contro LDMIA-R, U risparmia il 27,3% e il 15% dei tick liberi e riduce il p95 del 14,2% e 13,7%. Massimo +1,6% e −10,8%. A velocità limitata lo scarto fra profili resta entro il 3% ma il risparmio CPU cambia segno, da 20 a 14 e da 17 a 19 tick. Il limite nominale è superato in tutte le finestre brevi. Il primo intervallo del lettore include l'avvio del check e i successivi includono verifica dei dati e osservazione dello stato. I risultati TCG non quantificano il margine sul silicio. Nessuna promozione automatica.
