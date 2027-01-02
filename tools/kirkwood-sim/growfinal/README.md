# GROW-FINAL-01 · Dalla patch al confronto

**[Esito GROW-PHY-01](../../../wiki/docs/testing/grow-threshold-01.md#grow-phy-01)** · E256 semplice è la M16 qualificata sulla candidata. Per le build correnti usare la ricetta della candidata. Gli esperimenti seguenti rimangono riferiti alla base G512.

Esperimento esclusivamente lato NAS per Linux 6.12.119 H3 UP a pagine da 4 KiB. [Decisione e scheda A/B](../../../wiki/docs/testing/grow-final-01.md), [modello](MODEL.md), [costo A32](COST.md), [guasti MD](md.md).

## Applicazione e ritorno

La base è il kernel della candidata `48dbb568ffedd322ef8634f4c25f8de92a6c4c49` **dopo** la sua `kernel/grow512-191/grow512.patch` (SHA-256 `08ccdc9a5d92f95678966b2bb2cf433a0e9936edf4267929c474e54f24cb6616`). Le tre differenze sono alternative. Per valutare il recupero da solo scegliere [G512-R](patches/G512-R.patch), per il rinnovo anticipato [E256](patches/E256.patch), per entrambi [E256-R](patches/E256-R.patch). Nessuna sonda nelle patch. `K` indica questo checkout sperimentale, `SRC` una copia di lavoro privata del sorgente kernel predisposto. Eseguire i comandi su alberi separati dalla candidata.

~~~sh
set -eu
d="$K/tools/kirkwood-sim/growfinal/patches/E256.patch"
cd "$SRC"
printf '%s  mm/readahead.c\n' 24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def | sha256sum -c -
git apply --check "$d"
git apply "$d"
sha256sum mm/readahead.c
git apply -R --check "$d"
git apply -R "$d"
printf '%s  mm/readahead.c\n' 24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def | sha256sum -c -
~~~

[guards.json](../../../wiki/docs/testing/evidence/grow-final-01/v1/guards.json) identifica anche il sorgente applicato. [build.sh](build.sh) esegue separatamente l'intero ciclo di compilazione. Riparte dal tar Linux con gli script della candidata, controlla il G512 ricostruito, ricollega ogni alternativa singolarmente, inverte il delta e ricompila il ritorno. Controlla configurazione, simboli e inventario dei moduli. Le immagini nude e gli oggetti restano nel deposito privato `out/lab-results/grow-final-01/target`. [matrix.json](../../../wiki/docs/testing/evidence/grow-final-01/v1/matrix.json) riporta lunghezze e impronte nella voce `linked`. Il controllo `delivery` confronta anche l'oggetto isolato ottenuto dal comando della build originale.

La nuova zImage richiede il confezionamento di A. In `tools/grow512-191/build/package.py` della candidata il controllo del disassemblato identifica ancora 128/32, con impronte della vecchia composizione. Per E256 verificare nella chiamata argomenti 128/64 e il riallineamento al ritiro, conservare inventario dei 50 moduli, RootFS1, DTB e p1, aggiornare i pin del contenitore e verificare separatamente il ritorno al **G512 installato**. Il test di ritorno qui è binario su PC. Nessun writer, aggiornamento NOR o avvio fisico fa parte di questi strumenti.

## Verifica riproducibile

Da `tools/kirkwood-sim` con Python 3, NumPy e compilatore C host. Il primo blocco utilizza solo dati pubblicati. Il modello riusa la griglia C e i calendari di ALIGN. I confronti temporali non hanno soglie di ammissione nel replay.

~~~sh
set -eu
V=$(realpath ../../wiki/docs/testing/evidence/grow-final-01/v1)
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B -m growfinal.model | cmp - "$V/model.json"
python3 -B -m unittest growfinal.test_delivery growfinal.test_model
~~~

Per una ricostruzione nuova nel laboratorio con gli ingressi privati di [PIPELINE-01](../pipeline01/README.md), [ALIGN-01B](../align01/admission/README.md) e [MD](md.md), usare la toolchain e gli strumenti di `local/BUILD.md`. Avviare la shell a priorità nice 19 e i guest in serie. La root principale serve da sorgente in sola lettura al commit indicato. I grezzi ufficiali sono in `$L/grow-final-01`, separati dalle nuove esecuzioni.

~~~sh
set -eu
R=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/..")
L="$R/out/lab-results"
B="$L/grow512-191/build/target2"
F=$(mktemp -d "$L/grow-final-replay.XXXXXXXX")
PY="$R/out/smb-191-server/env/bin/python"
python3 -B -m growfinal.variants objects "$B" "$F/obj" > "$F/arm.json"
python3 -B -m growfinal.boundaries "$F/obj" > "$F/guards.json"
python3 -B -m growfinal.cost "$F/obj" > "$F/cost.json"
python3 -B -m growfinal.model > "$F/model.json"
bash growfinal/build.sh "$R" "$F/target"
for m in G512 G512-R E256 E256-R; do
    python3 -B -m growfinal.variants build "$R" "$F/$m" "$m"
    "$PY" -B -m growfinal.suite "$R" "$F" "$m" test1
    "$PY" -B -m growfinal.sustained "$R" "$F" "$m" large
    python3 -B -m growfinal.persistence build "$R" "$F/watch" "$m"
    "$PY" -B -m growfinal.persistence record "$R" "$F/watch" "$m"
    "$PY" -B -m growfinal.md boot "$R" "$F" "$F/md" "$m"
done
python3 -B -m growfinal.md report "$F/md" > "$F/md.json"
python3 -B -m growfinal.reduce "$F" > "$F/guest.json"
python3 -B -m growfinal.delivery "$F" > "$F/matrix.json"
~~~

Per il replay privato porre `F=$L/grow-final-01` e confrontare direttamente l'uscita degli ultimi tre comandi con i rispettivi JSON pubblicati tramite `cmp`. In un nuovo avvio possono cambiare gli intervalli, i contatori, l'ordine dei worker e le impronte delle console.

## Lettura degli estratti

* `test1` contiene 34 dosi per variante, `large` cinque, `record` quattro. Ogni avvio riparte in isolamento. Il confronto dei byte usa un riferimento da 8 MiB ripetuto e include la verifica di ogni blocco utile. Il pattern ripetuto non distingue uno scambio di periodi interi. Per MD si verificano anche le copie dei membri e le impronte del volume sintetico.
* `edge` 1–4 copre 512 KiB, 16 MiB, 16 MiB + 256 KiB e 40 MiB fino a EOF. Seguono pressione con 211 MiB toccati e riletti, offset di 4 e 128 KiB, lettore da 32 blocchi da 4 KiB, scrittura sullo stesso file con descrittore mantenuto aperto, mapping condiviso scrivibile, riapertura, salto, FADV_NORMAL, veto di pressione forzato al secondo rinnovo e troncamento a 18 MiB con ripristino a 40. Il mapping può mantenere anche il riferimento dello scrittore. La prova scalare separa i due veti.
* `perm` 0–7 usa NFSv3 TCP in loopback e FADV_RANDOM sul solo client per isolare l'ordine. La sequenza è ordinata, scambio 79/80, 79 differito fino al termine, salto di due blocchi, scambio 133/134, doppio scambio 17/18 e 79/80, popolamento indipendente lontano e sul prossimo marcatore. `seq` lascia l'anticipo ordinario al client. In `long.c` la dimensione fissata è quella di pread. Si verificano a parte conteggio e byte delle READ, che possono frammentarsi.
* Gli eventi `I B P` riguardano inizializzazione, lettura buffered e splice. `S` è l'ingresso sincrono, `X` il marcatore inatteso, `T` il tentativo R sul tratto corto, `C` un incremento, `G` una concessione, `L` un veto dopo maturazione. Le righe `breaks` sono eventi candidati, anche transitori. Non sommarle come azzeramenti certi. `record` registra decisioni e inizializzazioni su file da 272 MiB. `after_117` conta i marcatori da pagina 29952 inclusa, anche dopo una ripresa.
* Le BIO PLX sono quelle iniziate fra le pagine 3968 inclusa e 4864 esclusa del file da 40 MiB. Nelle dosi miste `bio_pages_with_seed` include il popolamento separato, perciò la matrice lascia la voce BIO vuota. I contatori di dispositivo partono dopo il popolamento e includono l'eventuale lavoro accessorio della finestra. Nel caso lungo mancano le BIO PLX. `large` non registra neppure le decisioni. Una voce nulla significa non osservata.
* Tempi in nanosecondi per intervalli grezzi, microsecondi per CPU del processo e tick a 100 Hz per il lavoro globale del guest. `rate` include il primo MiB, `last232` esclude i primi 32 MiB e il p99 prende il rango superiore sugli intervalli dopo il primo. La CPU include anche il client NFS, il confronto e i servizi del guest. Non convertire questi tempi in prestazioni fisiche.
