# SMART-FINAL-01 su p1 sperimentale

## 1.91-rc2

Usare la combinata con rinnovo `464d73db` descritta sotto. Servono il verificatore, REVIVAL_SMART_GPG e il profilo adattivo. Il worker energetico nativo resta escluso. Nel percorso generico impostare anche REVIVAL_SMART_VERIFIER. Una composizione senza questi ingressi non equivale alla candidata.

Per isolare il cambio di versione partire dal file privato della combinata verificata. G13 usa il laboratorio ARM926 e la sua immagine precedente. Il comando finale ricontrolla le console conservate.

```sh
python3 -B tools/smart-final-01/rc2.py "$COMBINED_8" "$T/rc2"
python3 -B tools/raid1-bbl-01/g13.py "$LAB" "$PREVIOUS" "$T/rc2/candidate.ext4" "$T/g13" > "$T/g13.json"
python3 -B tools/raid1-bbl-01/g13.py "$T/g13" | cmp - "$T/g13.json"
```

[Esiti e impronte](../../wiki/docs/testing/smart-final-01.md). Ritorno RC2 → RC1 combinata, con manifesti dedicati da firmare prima dell’uso. Le prove seguenti descrivono la preparazione precedente al banco.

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

A verifica base, oggetti, ABI, modalità dei file, identità del journal e copertura parziale. Escludere attività concorrenti di aggiornamento, BBL, gestione layout, nuove partenze, arresti e lettori della dashboard durante le transizioni. Conservare una via di recupero esterna al processo sostituito. Il kit CORE di prima generazione copriva otto file esistenti, con controllo dei byte originari. Le sovrapposizioni sono sequenziali. Il test di laboratorio in check-ram.sh crea risorse sintetiche e non è un lanciatore fisico.

B può valutare una finestra breve dopo revisione indipendente, con un riferimento prima e dopo. Osservare potenza, temperatura per membro, tempi originali, comandi effettivi, continuità del test, ventola, CPU e mancati risvegli. Nessun avvio artificiale o nuova lettura per osservazione. Conservare il secondo disco in standby quando previsto. Il controllo ha durata massima 300 s e ritiro distinto. Mantenere la pipe fino a RESTORED dopo Q, controllare uscita, assenza di processi e mount residui, digest, journal e servizi. Un timeout, un veto o una rimozione incompleta richiedono recupero. Nessuna estensione del TTL per coprire un intero autotest. Il ritorno alla versione precedente richiede la riconciliazione di qualsiasi sospensione amministrativa, sconosciuta alla versione iniziale.

## Revisione del 1 gennaio 2027 · transizione 1/2

Le immagini precedenti alla correzione `f3fafc8d` hanno un veto sulla ripresa. La p1 originale ignora la pausa. Il kit breve CORE attuale comprende **nove** file, con la vista Manutenzione. Il kit di sigillo ha **un solo** file e un custode diverso. Non usare il custode lungo. Non toccare la NOR o il NAS con questi strumenti.

### Riproduzione

Usare la directory `autonomous` della ricetta precedente. Il percorso `renew` è la combinata, `admin` è l'alternativa senza OPT. La directory `pause` è una modifica della sola manutenzione. Tutti i percorsi di uscita devono essere nuovi. Per replicare i kit confrontare con `diff -qr` due staging indipendenti, comprese le immagini derivate e i rispettivi manifesti.

```sh
python3 -B "$d/layer.py" "$LAB" "$T/autonomous/pause" "$T/safe"
for variant in builtin opt pause; do
    python3 -B "$d/ram.py" "$base" "$T/autonomous/$variant" "$T/ram-$variant"
done
for variant in builtin opt; do
    KEEPER="$T/ram-$variant" run_guest "$T/guest-$variant"
done
CHECK_ATA=1 CHECK_ADMIN=1 OLD_ASC="$OLD_ASC" UPDATE="$DB" run_guest "$T/check-all" "$T/renew/candidate.ext4" "$RENEW_SHA"
CHECK_ATA=1 CHECK_ADMIN=1 OLD_ASC="$OLD_ASC" UPDATE="$DB" run_guest "$T/check-admin" "$T/admin/candidate.ext4" "$ADMIN_SHA"
python3 -B "$d/migration.py" "$OUT" "$T/migration" "$T/renew/candidate.ext4" "$T/safe/candidate.ext4" "$T/ram-pause"
python3 -B "$d/verify-turn.py" "$T/migration/report.json"
python3 -B "$d/rollback-test.py" "$base" "$T/renew/candidate.ext4" "$T/safe/candidate.ext4"
s=buildroot/full-system/storage-maintenance/test-scheduler.py
python3 -B "$s" --park-veto
python3 -B "$s" --park-regression
python3 -B "$s" --ram-rollback
python3 -B "$s"
python3 -B "$d/ata_test.py"
python3 -B "$d/ata.py"
```

Per l'ultima prova servono i riferimenti Git di [contabilità ATA](ata.md). Le console private originali sono necessarie solo per ricostruire gli estratti dai tracciati. Per le prove di Health e amministrazione usare `storage-health-native/test-thermal.py`, `storage-health-native/test-bbl.py`, `storage-maintenance/test-observation.py` e la [ricetta di rinnovo](../../buildroot/full-system/smart-admin/README.md). La dashboard è verificabile con `ui/phase4/test-smart-final.py --public DIRECTORY --screenshots NUOVA_DIRECTORY` sui file di p1 estratti.

### Cosa dimostra la prova

La fixture riusa i servizi e il kernel funzionale ARM926. Ricrea sul PC un disco MBR sintetico con p1 da 128 MiB e riporta per intero la p2 ext4 da 24 MiB da un avvio al successivo. Verifica p1 e mappa delle partizioni, boot ID distinti, montaggio protetto, giornale, syncfs, lettura dopo smontaggio ed e2fsck. Controlla in Python scadenza, generazione volatile, identità ordinate e le due impronte del sigillo intermedio. I tempi, la topologia MD, le risposte ATA e i fattori di ammissione sono sintetici. S46 viene invocato dalla fixture con il percorso dello scheduler reindirizzato. I tick sono espliciti. Il taglio interrompe il processo dopo syncfs. Non si simula un guasto elettrico, una GPT reale, il writer del soccorso o il boot completo dei servizi Kirkwood.

Il controllo negativo `rollback-test.py` esegue il ramo decisionale finale di maintenance-worker su file regolari. Simula installazione interrotta dopo 8 MiB e recupero della sorgente con uscita zero. A 1/2 sono entrambe inammissibili sia una scrittura incompleta sia la sorgente originale ripristinata. Non basta il risultato del programma di aggiornamento.

### Vincoli di consegna ad A e B

1. Confermare ora UTC attendibile, stessa p1, boot, p2, generazioni, identità ordinate, piano, scadenza e risultato del solo primo ruolo. Escludere attività o intenti su tutti i volumi, BBL, operazioni di layout, manutenzione concorrente, aggiornamenti, riavvii dello scheduler e shutdown imminente. Se il secondo test è già partito, preservarne l'esecutore. Le vecchie osservazioni non attestano il presente.
2. Finestre RAM singole con confronto prima e dopo, mai sovrapposte. CORE non installa il broker ADMIN, smartd, la rimozione della tabella o gli strumenti di rinnovo. Verificare che non partano autotest durante le transizioni. Il custode prende in ordine scheduler, campione e RAID, li libera subito dopo la transizione. L'operatore deve garantire l'esclusione anche fra queste sezioni. TTL massimo 300 s, ritiro fino a 35 s per tentativo, supervisore con scadenza aggiuntiva di 40 s e proprio tentativo di ritiro. Non è un limite rigido per I/O bloccante. Dopo Q tenere aperta la pipe fino a RESTORED. Ogni ritorno anomalo richiede controllo indipendente di processi, mount, file e consumatori.
3. Per la sola migrazione fermare S46 nativo prima di armare il kit pause. Ricontrollare tutti i volumi. La CLI dedicata `certify-long` richiede il marcatore stopping. Un nuovo start lo cancella ed è vietato. Rileggere indipendentemente piano, members, generazione RAM, park e pause dopo il sigillo e dopo il ritiro. Non riavviare né proseguire se la prova non è completa. Conservare il blocco durante tutto il vecchio boot, anche se il custode termina.
4. La p1 precedente non è un'inversa operativa a 1/2. Serve la procedura di soccorso di B isolata dai dischi, senza passaggio automatico alla root dopo errore. Verificare prima di qualsiasi avvio il contenuto effettivo della p1, lo stato della transazione e la conservazione di GPT e p2. L'alternativa protetta include il solo scheduler corretto e mantiene la pausa con il vecchio spazio utente. Richiede verifica indipendente di compatibilità e firma. In dubbio restare in soccorso.
5. Il nuovo boot rispetta la pausa prima di accodare lavori. Riprendere esplicitamente solo dopo nuova verifica. Un riavvio fra ripresa e ammissione lascia il turno senza legame volatile. Con identità, orologio e prove ancora validi servono nuova pausa e nuova ripresa. Non rimuovere i file a mano. Per il turno previsto del 1 gennaio alle 03 UTC la riassociazione scade l'8 gennaio alle 03 UTC escluse. Una prova scaduta o incoerente richiede riconciliazione separata. Il termine non è la soglia di sorveglianza del test lungo.
6. Inversa ordinaria solo dopo 2/2 confermato da log e copertura, senza job, pause o intenti irrisolti. Conservare il giornale avanzato, mai ricopiarvi quello di partenza. Attestare servizi, supervisione, standby, temperature, BBL e notifiche. Le coppie firmate e la procedura fisica rimangono a cura di A e B.

### Come controllare il recupero del turno su p2?

A copertura 1/2 bloccare il percorso ordinario di aggiornamento. Il gestore può restituire zero dopo il ripristino automatico della sorgente, anche se la p1 prevista non è installata. La p1 originale non interpreta la pausa persistente. Per la revisione di A e B tenere separati recupero protetto, rilettura di p1 e verifica dello stato del turno. Il ritorno operativo ordinario qui verificato presuppone 2/2 e assenza di pausa.

Replay esclusivamente offline, un guest alla volta. Servono i tre file p1 di laboratorio, la RootFS1 H3, la fixture GPT di RAID1-OPT, le immagini di stato e il rapporto dei sei avvii di migration.py. OUT indica la directory out della radice principale. NEW deve essere una directory inesistente. Per la sola verifica delle ricevute già archiviate utilizzare NEW uguale a "$F/c/receipts/final8/recovery-3" e saltare rescue-turn.py.

```sh
F="$OUT/lab-results/smart-final-01"
MIG="$F/c/receipts/final8/migration"
d=tools/smart-final-01
nice -n 19 python3 -B "$d/rescue-turn.py" "$OUT" "$MIG" "$NEW"
nice -n 19 python3 -B "$d/verify-rescue.py" "$MIG" "$NEW" "$F/b/gpt-8"
```

La prova conserva la geometria GPT sintetica del writer e colloca il filesystem ext4 da 24 MiB nella partizione p2 da 256 MiB con coda azzerata. PID 1 è di laboratorio, il kernel VersatilePB ha i driver USB integrati. Il ciclo iniziale della RootFS1 termina dopo il primo rifiuto senza supporti e omette l'attesa di enumerazione di dieci secondi. Il passaggio alla root è sostituito da un errore esplicito. Solo dopo il consumo della richiesta QMP collega il file USB. Senza rete né supporti dati, il guest verifica UUID, provenienza USB, modalità di mount, integrità e registri dopo smontaggio. I due primi avvii condividono il medesimo disco. I tre successivi usano copie pulite delle istantanee SMART.

Il vero strumento di H3 respinge il pacchetto assente in entrambi i versi. Per esercitare il ramo di ripristino riuscito si simulano solo gli esiti delle chiamate a tool nel secondo avvio. Il coordinatore scrive realmente i record su p2. Nessuna firma o scrittura di p1 in questa prova. Il verificatore incrocia anche le tre ricevute del writer di B e le console, compreso l'ordine della corruzione fra le due riletture. Quelle prove hanno una propria p2 sintetica. Perdita di alimentazione, supporto USB reale e sequenza completa con firma di dispositivo restano fuori copertura.
