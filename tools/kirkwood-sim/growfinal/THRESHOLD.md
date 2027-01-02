# GROW-THRESHOLD-01 · Quale soglia portare al confronto con G512?

**[Esito fisico GROW-PHY-01](../../../wiki/docs/testing/grow-threshold-01.md#grow-phy-01)** · La candidata usa E256-M16. La procedura M2 qui sotto riproduce solo il confronto storico. [Dossier e decisione](../../../wiki/docs/testing/grow-threshold-01.md) · [Delta unico su G512](patches/M2.patch) · [Oggetto ARM](THRESHOLD_ARM.md) · [Arresti e Pareto](GRID.md) · [Secondo lettore](PEER.md) · [MD e doppia Gigabit](MD_THRESHOLD.md).

## Applicazione e rientro

Lavorare in una copia isolata di Linux 6.12.119 predisposta dalla ricetta G512 al commit 48dbb568ffedd322ef8634f4c25f8de92a6c4c49. K è il checkout del simulatore, SRC la copia. Applicare solo M2.patch. Il delta comprende il rinnovo E256, senza R. Da una copia già E256 tornare prima alla base. I soli parametri di credito modificati rispetto a E256 sono i due confronti con 512, l'assegnazione e il controllo del rinnovo a 544 pagine. Nessuna modifica al selettore, alla frequenza di campionamento o ai servizi.

~~~sh
set -eu
d="$K/tools/kirkwood-sim/growfinal/patches/M2.patch"
cd "$SRC"
printf '%s  %s\n' 0cc9a034ce8945f53d41f084d34a9f3aee0e92655f65316057715354ce71431c "$d" | sha256sum -c -
base=24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def
printf '%s  mm/readahead.c\n' "$base" | sha256sum -c -
git apply --check "$d"
git apply "$d"
printf '%s  mm/readahead.c\n' 0f893c4bf622425d1cd9d4c95ef52052ca4d8ad11ef7e832c86ac419991ff7eb | sha256sum -c -
git apply -R --check "$d"
git apply -R "$d"
printf '%s  mm/readahead.c\n' "$base" | sha256sum -c -
~~~

La ricetta completa sotto applica e inverte autonomamente la patch. I binari di produzione rimangono nel laboratorio, separati dalle sonde del guest. La confezione fisica e i suoi controlli spettano ad A, come nella [procedura di integrazione](README.md). Il controllo di package.py della candidata riconosce 128/32. Occorre verificare invece 128/64, credito 512/544, ritiro e impronte del contenitore. Mantenere i vincoli su moduli, RootFS1, DTB e p1, predisporre il ritorno G512 corrispondente al kit effettivamente installato. Il ritorno provato qui riguarda sorgenti, oggetti e zImage.

## Replay pubblico

Da tools/kirkwood-sim, Python con NumPy e compilatore host per il motore ALIGN. Non richiede connessioni al NAS. L'allegato guest.json conserva i tre nuovi profili e le sequenze di tutti e sei. Integra i dati di GROW-FINAL-02 verificando i digest di brief.json e use.json.

~~~sh
set -eu
i=../../wiki/docs/testing/evidence/grow-threshold-01/v1
(cd "$i" && sha256sum -c SHA256SUMS.txt)
python3 -B -m unittest growfinal.test_threshold_{arm,grid,peer,md,replay}
python3 -B -m growfinal.threshold_grid | cmp - "$i/grid.json"
python3 -B -m growfinal.threshold_peer | cmp - "$i/peer.json"
python3 -B -m growfinal.threshold_md | cmp - "$i/multi.json"
python3 -B -m growfinal.threshold_replay "$i/guest.json" | cmp - "$i/replay.json"
~~~

Per unittest usare Bash. Per il replay si confrontano gli stessi ingressi congelati. Un nuovo boot può produrre percorsi diversi, non ha obbligo di identità temporale. Le finestre sono osservate in pagine, senza assegnare alle concessioni un tempo di permanenza in RAM. Ogni episodio riparte da un residuo nativo di 32 pagine. Le posizioni successive in assenza di interruzione avanzano di 128 pagine di invio. La prima distanza fra marcatori E256 è 96. Le emissioni strette colmano gli intervalli residui in lotti fino a 32 pagine. Si mantengono volume, numero di comandi e posizioni delle finestre larghe. Il costo dei comandi viene distribuito sui lotti attivi. Questa approssimazione non ricostruisce le singole latenze delle BIO.

Il motore muove le dipendenze in pagine da 4 KiB e la consegna in celle da 64 KiB. Ogni marcatore richiede inserimento della pagina e progresso precedente, senza aspettare a priori il completamento della propria folio. I lavoratori rilasciano al termine dell'accodamento, il cliente riutilizza la posizione alla consegna. Per la sensibilità a cache parziale le fasce già residenti non occupano servizio disco. La coda a fine dose è contabilizzata anche quando viene drenata fuori dal tempo applicativo. Il p99 è il terzo maggiore dei 263 intervalli dopo il primo MiB. Il tempo di attesa sommato sui worker può sovrapporsi. Le prove ideali verificano dodici coppie banda, operazioni e coda contro il motore ALIGN originale.

## Ricostruzione privata

Da tools/kirkwood-sim, shell Bash nice 19, un guest alla volta. Ingressi come in [NATIVE](NATIVE.md) e [MD](md.md), F e N sono gli archivi precedenti. I prodotti del turno sono sotto out/lab-results/grow-final-02/m1-review. Usare un'uscita nuova. Gli hash delle console restano nelle riduzioni. I tempi di QEMU includono client e server della macchina emulata.

~~~sh
set -eu
R=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/..")
L="$R/out/lab-results"
F="$L/grow-final-01"
N="$L/grow-final-02"
PY="$R/out/smb-191-server/env/bin/python"
X=$(mktemp -d "$L/threshold.XXXXXXXX")
mkdir -p "$X/scope"
python3 -B -m growfinal.threshold_arm "$L/grow512-191/build/target2" "$X/arm-review" >"$X/arm.json"
bash growfinal/build.sh "$R" "$X/target" M2
python3 -B -m growfinal.threshold_link "$X" >"$X/build.json"
for cmd in md cut; do
    "$PY" -B -m growfinal.m1_guest "$cmd" "$R" "$F" "$N" "$X"
done
for m in M2 M4 M8; do
    python3 -B -m growfinal.threshold_guest build "$R" "$X" "$m"
    for cmd in brief use cut; do
        "$PY" -B -m growfinal.threshold_guest "$cmd" "$R" "$X" "$m"
    done
done
"$PY" -B -m growfinal.threshold_guest md "$R" "$X" M2
python3 -B -m growfinal.threshold_data "$F" "$N" "$X" >"$X/guest.json"
python3 -B -m growfinal.threshold_guest extras "$R" "$X" all >"$X/extras.json"
python3 -B -m growfinal.threshold_replay "$X/guest.json" >"$X/replay.json"
~~~

Guasti e ripristino interessano esclusivamente i dischi sintetici. Le righe 1, 2 e 3 di extras.brief rappresentano otto letture da 1.536 KiB su regioni disgiunte con riapertura, seek permutati sullo stesso descrittore e riaperture sullo stesso prefisso. Il delta in KiB è riferito al totale consumato. In presenza di riuso confrontare i settori con i byte unici. I codici delle altre dosi e l'ordine dei contatori sono quelli di [GROW-FINAL-01](README.md) e [GROW-NATIVE-01](NATIVE.md).
