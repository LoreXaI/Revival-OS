# DIAG-V3 · La crescita in quattro parti conserva i controlli locali?

La prova ARM926 confronta la crescita interlacciata [senza plug comune](../../../../../../wiki/docs/testing/evidence/diag-v3/v2/unroll.json) e [con plug comune](../../../../../../wiki/docs/testing/evidence/diag-v3/v2/plug.json) sullo stesso kernel. Riusa il [protocollo](../README.md) e i programmi del [riferimento precedente](../../../../../../wiki/docs/testing/evidence/diag-v3/v2/ra.json), che aveva un altro kernel. Si verificano i controlli locali. Restano aperti banda, costo CPU, distribuzione sui membri e confronto con la variante lineare.

## Perimetro

Immagine 5af02769, configurazione da0aea5b, mm/readahead.c 7127aa07. La crescita V3_GROW rimane attivata per inode con il modo 1 di revival_ra. Il nuovo parametro separato v3_order parte da 0. La fixture scrive e rilegge 2 oppure 3, verifica il valore prima e dopo ciascuna prova e torna a 0 dopo la chiusura del controllo. Il guest usa md0 RAID1 1.0, due dischi temporanei sintetici da 64 MiB, ext4, BDI iniziale 128 KiB, RAM 128 MiB e nessuna interfaccia di rete.

Il codice divide la concessione da 256 pagine in quattro richieste da 64 pagine secondo l’ordine 0, 2, 1, 3. In modo 3 la funzione racchiude le quattro richieste tra blk_start_plug e blk_finish_plug. In modo 2 non aggiunge il plug esterno. Solo l’ultima porta il marcatore a 32 pagine dalla fine. Un cambiamento della finestra nominale o un avanzamento incompleto può interrompere la sequenza. Il contatore di concessioni precede le richieste. Non si può dedurre quante parti siano arrivate al dispositivo o in quale ordine. Gli osservatori di MD e SCSI restano inattivi.

## Riscontri senza plug comune

I digest dei tre programmi di lettura coincidono con quelli dei rispettivi avvii di riferimento. Prima di attivare l’ordine, il generatore confronta anche le tre sorgenti della fixture per caso con i relativi digest. Cambiano esclusivamente il guest e le istruzioni della shell per l’ordine.

- EIO confermato sullo stesso blocco dei due membri sintetici con bad_blocks. Sullo stesso descrittore seguono 20 MiB sani, zero concessioni e 322 interruzioni cumulative su 322 ingressi. Restano 16 pagine oltre il consumo. Dopo DONTNEED e NORMAL il controllo dello stesso tratto produce quattro concessioni, prima pagina 7.216. Non è un errore SCSI o una prova di retry su uno specchio.
- Il conflitto BDI sospende la crescita dopo due concessioni e resta attivo fino al reset. SEQUENTIAL e RANDOM non concedono crescita. NORMAL e WILLNEED insieme ne concedono due. Due aperture distinte avanzano per 20 e 18 MiB in 18 turni, con 145 ingressi da altra apertura e quattro concessioni. Il controllo registra progressi, senza stabilire simultaneità o equità.
- Dopo SIGKILL del custode fra due tratti, il padre conserva il descrittore dati, trova il controllo a zero e osserva 32 pagine future dopo 4 MiB. Il riarmo per altri 4 MiB non ottiene crescita. La prova non attesta la cancellazione delle richieste già ammesse.
- Con 76 e 92 MiB anonimi si osservano 23 concessioni. A 92 MiB i delta globali sono 7.935 pagine esaminate da kswapd e 251 direttamente, 7.721 e 251 recuperate, 28 refault file, zero OOM kill. MemAvailable a fine lettura vale 17.536 KiB. I contatori di memoria differiscono fra i due guest. Non si dimostra alcun risparmio. Anche con questo ordine resta necessario il controllo esterno della pressione.

I tre avvii hanno letto di ritorno la sequenza 0 → 2 → 0, ripristinato il BDI e arrestato md0. Tutte le letture degli otto campi di revival_ra, versione inclusa nel controllo della fixture, coincidono con quelle dei casi corrispondenti nel riferimento. La prova non include NFSD o accesso al banco.

## Ordine interlacciato con plug comune

[Ordine 3](../../../../../../wiki/docs/testing/evidence/diag-v3/v2/plug.json).
Gli altri tre avvii confermano i medesimi stati del controllore, inclusi
EIO, riapertura del credito solo dopo reset esplicito, secondo lettore e
chiusura del custode. A 92 MiB anonimi, 7.950 e 253 pagine esaminate,
7.737 e 253 recuperate, 26 refault file, zero OOM kill e 17.440 KiB
disponibili al termine. Nessun veto interno di pressione. Le misure di
sovrapposizione usano il [protocollo separato](../../fronts/README.md).

## Riproduzione

Dalla directory unroll, il controllo dell’estratto non richiede un guest. Per il replay completo impostare ARCHIVE e PLUG ai due depositi privati unroll e plug sotto out/lab-results/diag-v3/c/ra-final.

```sh
python3 -B test_unroll.py
V3_UNROLL_RAW="$ARCHIVE" V3_PLUG_RAW="$PLUG" python3 -B test_unroll.py
python3 -B replay.py reduce "$ARCHIVE" | diff -u ../../../../../../wiki/docs/testing/evidence/diag-v3/v2/unroll.json -
python3 -B replay.py --plug reduce "$PLUG" | diff -u ../../../../../../wiki/docs/testing/evidence/diag-v3/v2/plug.json -
```

Per una nuova qualifica usare solo una finestra autorizzata, la ricetta guest interlacciata e gli ingressi della fixture precedente. K indica il relativo zImage e BUILD la sua ricevuta build.json. Usare percorsi assoluti. Il parametro e l’iniezione di blocchi difettosi sono destinati esclusivamente al guest sacrificabile isolato. Nuove esecuzioni possono generare nuovi digest e contatori. La ricetta seguente sceglie il modo 3. Omettere --plug in entrambi i comandi replay.py per il modo 2, sempre con una nuova destinazione.

```sh
set -eu
umask 077
export TMPDIR="$(mktemp -d /dev/shm/v3-unroll.XXXXXXXX)"
mkdir "$NEW"
cp "$BUILD" "$NEW/build.json"
for k in eio local pressure
do
    nice -n 19 python3 -B replay.py --plug run "$k" "$NEW/$k" "$candidate" "$images" "$qemu" "$K" "$cc"
done
nice -n 19 python3 -B replay.py --plug reduce "$NEW" > "$NEW/observed.json"
```
