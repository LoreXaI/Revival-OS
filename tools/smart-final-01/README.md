# SMART-FINAL-01 su p1 sperimentale

Base H3 candidata `0e5b5064`, USB `bfbc1f3f`. Tutti i comandi operano su normali file del laboratorio. I percorsi di uscita devono essere nuovi. Le immagini sono prive di firma di installazione. Il banco fisico è riservato a B.

## Comporre e riprodurre

Usare la toolchain ARM della release, CC per Buildroot, XCC per il wrapper dei servizi, JA per la radice con lib/libjansson.a, HEADERS per Nettle e ROOTFS per le librerie del target. LAB contiene i depositi storici di RAID1-BBL-02 e ETH-06. Usare i due eseguibili BUILTIN smartmontools 7.4 ottenuti senza drivedbdir, gli ingressi verificati di [SMART-ADMIN](../../buildroot/full-system/smart-admin/README.md) e le fixture SAT di SMART-01. GNU tar, debugfs e Python 3.11 o successivo sul PC. `T` è uno spazio di lavoro privato. Eseguire dalla radice.

```sh
d=tools/smart-final-01
sh "$d/build.sh" "$TARBALL" "$T/build"
sh "$d/stage.sh" "$T/layers" "$T/build/adaptive" "$BUILTIN" "$VERIFIER"
for layer in builtin core opt combined native; do
    python3 -B "$d/layer.py" "$LAB" "$T/layers/$layer" "$T/$layer"
done
REVIVAL_SMART_GPG="$GPG_INPUTS" sh "$d/stage.sh" "$T/autonomous" "$T/build/adaptive" "$BUILTIN" "$VERIFIER"
python3 -B "$d/layer.py" "$LAB" "$T/autonomous/combined" "$T/renew"
cp -a "$T/layers/core" "$T/over-core"
cp -a "$T/autonomous/admin/." "$T/over-core/"
python3 -B "$d/layer.py" "$LAB" "$T/over-core" "$T/admin"
base="$LAB/raid1-bbl-02/a/v2/candidate.ext4"
python3 -B "$d/ram.py" "$base" "$T/layers/core" "$T/ram-core"
```

Le directory `normal`, `passive`, `stock` e `admin` di staging sono ingressi parziali. La composizione ADMIN copre CORE. OPT è separabile, E5 nativo è confinato a native. Le due ricostruzioni indipendenti di CORE e della combinata con rinnovo vanno confrontate con cmp. Controllare i manifesti p1.json, i digest H3 e la disponibilità del rollback. La ricostruzione deriva la p1 esistente, senza ricompilare l'intera distribuzione.

## Guest

La directory SAT deve contenere reply.so e count.so. DB è la tabella grezza 6398 conservata insieme a drivedb.h.raw.asc e official.in. OLD_ASC è il certificato storico. OUT è la directory che contiene lab-results e worktrees. CORE_SHA e RENEW_SHA provengono dal manifesto approvato. Usare la fixture isolata ARM926 su dispositivi sintetici, senza interfaccia di rete.

```sh
run_guest() {
    dest=$1
    shift
    python3 -B "$d/guest.py" "$OUT" "$dest" "$T/build/adaptive/smartctl" "$SAT" "$BUILTIN/smartctl" "$@"
}
UPDATE="$DB" run_guest "$T/guest-core" "$T/core/candidate.ext4" "$CORE_SHA"
CHECK_ADMIN=1 OLD_ASC="$OLD_ASC" UPDATE="$DB" run_guest "$T/guest-renew" "$T/renew/candidate.ext4" "$RENEW_SHA"
KEEPER="$T/ram-core" run_guest "$T/guest-keeper"
```

I test di amministrazione verificano il ripristino su p2 sintetica. Il download manuale è testato separatamente. La qualifica del ritorno dell'intero NAS e delle protezioni sotto carico rimane fisica.

## Riesame A e B

A verifica base, oggetti, ABI, modalità dei file, identità del journal e copertura parziale. Escludere attività concorrenti di aggiornamento, BBL, gestione layout, nuove partenze, arresti e lettori della dashboard durante le transizioni. Conservare una via di recupero esterna al processo sostituito. Il kit CORE copre otto file esistenti, con controllo dei byte originari. Le sovrapposizioni sono sequenziali. Il test di laboratorio in check-ram.sh crea risorse sintetiche e non è un lanciatore fisico.

B può valutare una finestra breve dopo revisione indipendente, con un riferimento prima e dopo. Osservare potenza, temperatura per membro, tempi originali, comandi effettivi, continuità del test, ventola, CPU e mancati risvegli. Nessun avvio artificiale o nuova lettura per osservazione. Conservare il secondo disco in standby quando previsto. Il controllo ha durata massima 300 s e ritiro distinto. Mantenere la pipe fino a RESTORED dopo Q, controllare uscita, assenza di processi e mount residui, digest, journal e servizi. Un timeout, un veto o una rimozione incompleta richiedono recupero. Nessuna estensione del TTL per coprire un intero autotest. Il ritorno alla versione precedente richiede la riconciliazione di qualsiasi sospensione amministrativa, sconosciuta alla versione iniziale.
