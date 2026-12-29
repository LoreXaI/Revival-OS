# Chi lavora dopo il drenaggio di RAID1?

Laboratorio RAID1-OPT-01, Metodo 1.1, solo ARM926 UP usa e getta. Base Git `99a1ac61`, strumenti precedenti `745777e`, main verificato `9b23c442`. C coordina e verifica le tracce. Controverifiche indipendenti di soglie, percentili e percorsi scheduler. La decisione e i confronti sono nella wiki del ramo, pagina sui drenaggi. Ogni iniezione opera soltanto su copie del kernel del laboratorio. Nessuna patch installabile.

## Disegno e invarianti

Leggere [piano iniziale](../PLAN.md), [soglie](../DEPTH.md), [previsioni fisiche precedenti](../PHYSICAL.md), [cronologia](PLAN.md), [ripartenza](RAMP.md), [rivalutazione](RECHECK.md) e [destinatario](TARGET.md). Le ultime quattro previsioni sono successive alle prime evidenze su GRID e precedenti ai rispettivi avvii. RAMP comprende anche RECHECK. Due ordini speculari, dose comune 1.023 blocchi da 128 settori di check e lettore O_DIRECT su ext4, 64 richieste da 128 KiB verificate byte per byte. Stessi moduli REF/C4 verificati prima del boot e in guest. Solo due membri sintetici RAID1 metadata 1.0, niente bitmap, array sano. Il runner precedente controlla payload, smontaggio, riassemblaggio e filesystem. Le prove estese di guasto e altre personalità restano quelle dei moduli originari. Questo codice non qualifica i kernel diagnostici per altri array.

| Serie | Avvii | Fasi | Confronti |
|---|---:|---:|---|
| grid | 4 già in v4 | 48 | Soglie 1, 2, 4, 8, nativo e frazionario |
| resume | 4 | 36 | REF e C4, D4 azioni 0/1/2, D2 e riporto come controlli |
| ramp | 4 | 48 | REF e C4, D4 azioni 0/3/4 e D2, riporto anche con azioni |
| target | 2 | 24 | C4 D4 libero, azioni 0 e 5–9 |

Unica occasione per decisione di contesa, mai per avanzamento periodico o termine. Azione 0 prosegue. 1 esegue `yield`, 2 `cond_resched`, 3 abbassa la soglia alla prima interrogazione successiva e riparte a 4 salvo nuovo drenaggio. 4 osserva le stesse sorgenti di 0009 senza scrivere le baseline. Cede una volta se rimane I/O, progrediscono altre partizioni oppure manca avanzamento del volume. In TARGET azione 5 conserva il destinatario e osserva soltanto. Azioni 6/7/8/9 eseguono rispettivamente `cond_resched`, `schedule`, `yield` se non soli e `yield_to` se esiste il riferimento. Poi leggono il rilevatore, senza ulteriore azione. Il flag preempt=false di yield_to riguarda la CPU remota. Nessuna aspettativa di ricevere servizio per correttezza, nessun ciclo di cessione.

Confrontare ogni azione col proprio zero, stesso kernel, ordine, modulo, regolatore e livello di osservazione. Il criterio originale su CPU riguarda REF. Anche il confronto più severo col solo C4 rimane visibile. Il registro spento elimina campionamento e tracce, ma rimangono i rami aggiunti e la verifica di sync_action dopo ogni lettura. Con campionamento attivo l'intervallo inizia a lettore pronto. Altrimenti parte prima del check. `aligned_p95_ms` è la sensibilità a questa scelta. Il p99 coincide col massimo. CPU = tick occupati globali da 10 ms a lavori conclusi, senza sommare di nuovo IRQ. Il denominatore è il MiB logico RAID a lavoro concorrente costante. Nessuna stima di cicli fisici per operazione dal guest.

## Come leggere i risultati offline

Da questa directory, `P` indica il deposito privato originale `out/lab-results/raid1-opt-01/c/pacing`. Il replay pubblico richiede solo i file del ramo e Python 3.11 o successivo.

```sh
E=$(realpath ../../../../../wiki/docs/testing/evidence/raid1-opt-01/v6)
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B publish.py replay "$E/samples.json" | cmp - "$E/summary.json"
# Con l’archivio privato
OPT_PACING="$P" python3 -B -m unittest -v test_resume
python3 -B publish.py reduce "$P" | cmp - "$E/samples.json"
```

`samples.json` conserva la provenienza per boot, i singoli intervalli, i traguardi, i riepiloghi e gli eventi per drenaggio. Per decodificare una riga di `events` applicare `dict(zip(data["columns"], riga, strict=True))`. Il replay pubblico ricalcola i contrasti, controlla dose, ordine dei bordi e p95. L'accoppiamento degli eventi grezzi richiede le console. `summary.json` esprime speed_match entro ±5%, raid almeno 95%, service entro +5% su p95 e durata, cpu almeno 5% di risparmio. Ordinamento e denominatori specifici per serie. Confronti fra fasi dipendenti, nessuna estrapolazione di significatività.

* Tempi evento e intervalli in ns monotoni del guest, durate derivate con suffisso, picchi in blocchi da 64 KiB. La sonda usa `ktime_get_mono_fast_ns`, le chiamate MD `ktime_get_ns`, il lettore CLOCK_MONOTONIC. Verifiche di monotonia e allineamento. A parità di timestamp fra decisione e chiamata successiva prevale l'ordine del codice. Il conteggio delle chiamate precedenti deve essere pari e la differenza tra chiamate e completamenti deve riprodurre tutti i settori pendenti.
* PAIR contiene due flussi cumulativi distinti, ingresso a sync_request e ingresso a md_done_sync. Nessun identificativo di comando fisico. Il passaggio a zero è registrato dopo la sottrazione e prima della chiamata a wake_up. Solo GRID usa come approssimazione l'ultima callback cumulativa prima della ripresa, con zero controllato alla successiva chiamata. `to_detector_blocks` conta gli invii attraverso la prima interrogazione ammessa, anche se oltre la fine del lettore. `deliveries_to_detector` della fase usa soltanto finestre complete. Le chiamate prima della consegna misurano tentativi, i completamenti sono separati. Le finestre fino alla prima consegna possono sovrapporsi.
* DEC è una decisione del rilevatore. Esito 0 sotto soglia, 1 prosecuzione dopo verifica, 2 drenaggio. `during` seleziona gli zeri tra lettore pronto e ultima consegna. `live` in samples conta i DEC nel lettore, in summary gli zeri. Il tempo fino alla nuova chiamata include eventuali altre ragioni di sospensione. `last_wake` è l'ultima transizione del produttore a runnable tra ingresso nell'attesa e ritorno. `wake` considera solo quelle da zero in poi. `back` è il primo switch al produttore da zero. Né la chiamata a wake_up né il valore di cond_resched certificano un cambio di task.
* E 1/2/3 risveglio, uscita con stato, ingresso produttore. E 11/12/13 lettore. E 4 zero, 5/6/7 attesa, ritorno e fine intervento. E 14 submit al volume. Due E 15 per richiesta in questo scenario seriale, clone contabile e BIO originale nel percorso md_account_bio → md_end_clone_io. Si usa il secondo. Verifica di cardinalità, dimensione e ordine prima del ritorno di read. `after_endio` è tra questo punto software e il clock appena dopo la syscall. `between` può includere l'osservatore. Lo stato bloccato con BIO pendente è compatibile con attesa I/O, senza prova del motivo del sonno. La fase identifica la posizione, non l'urgenza.
* E 20/21 e 22/23 attorno ai due cond_resched preesistenti. E 30 costo trascorso della rilettura inclusi clock e possibili IRQ. E 31 bit 1 avanzamento MD ordinario, 2 pendente, 4 altre partizioni. E 40/41 stato e ritorno API, 42 ingressi durante la chiamata. `first` 0 nessun cambio, 1 lettore registrato, 2 produttore, 3 nome contenente raid1, 4 idle, 5 altro. `api` 1 positivo, 2 negativo, 0 zero o procedura void. Nessun PID pubblicato. TARGET riconosce il primo submit di 128 KiB da timeline nel laboratorio monovolume, prende un riferimento a task_struct e lo rilascia a fine finestra. Un riferimento vivo non garantisce lavoro utile. Il nome non identifica un mandante in produzione.

## Rigenerare su ingressi indipendenti

Solo in nuova radice privata del laboratorio stabilita dal [runner originale](../../README.md), con `LAB` che termina in out, albero e moduli verificati. Non riusare i depositi o gli scratch storici. Ogni fase richiede il successo di quella precedente.

```sh
set -eu
umask 077
P="$LAB/lab-results/raid1-opt-01/c/pacing"
mkdir "$P"
tmp=$(mktemp -d)
cp PLAN.md "$P/RESUME.md"
cp RAMP.md RECHECK.md TARGET.md ../DEPTH.md "$P/"
nice -n 19 bash ../build.sh "$LAB" "$tmp"
nice -n 19 python3 -B ../experiment.py "$LAB" "$tmp" ascending ascending REF C4
nice -n 19 python3 -B ../experiment.py "$LAB" "$tmp" descending descending C4 REF
for stage in resume ramp target; do
    nice -n 19 bash build.sh "$LAB" "$tmp" "$stage"
    script=$stage
    if test "$stage" = resume; then script=launch; fi
    nice -n 19 python3 -B "$script.py" "$LAB" "$tmp"
done
```

Sorgenti e zImage controllati con i tre inventari SHA-256. I tempi delle repliche possono variare. Per l'ispezione RESUME usare l'objdump ARM con `-dr drivers/md/md.o` prima di RAMP. L'originale privato `md.s` ha SHA-256 `a6ce791f90d69b24b03c585207fbb017fa303f441fb540ed335287c60eed1b9f`. Nel primo lancio RAMP un percorso linux duplicato ha fermato la preparazione prima della scrittura. La prima compilazione TARGET si è fermata per l'include sched/stat.h mancante. Correzioni precedenti agli avvii delle rispettive serie. Controllo successivo di rigenerazione dei nove sorgenti contro gli hash delle build eseguite. Nessuna esclusione di avvii nelle tre serie. STOP sotto P o il suo genitore inibisce il boot successivo. Il ripristino consiste nel terminare il guest e scartare esclusivamente la copia temporanea, conservando console e ricevute. Nessun accesso al banco.
