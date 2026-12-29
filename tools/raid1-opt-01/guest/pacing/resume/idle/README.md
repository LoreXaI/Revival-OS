# RAID1-OPT-01 · opportunità di servizio dopo il drenaggio

Estensione v8 per Linux 6.12.119-opt01 ARM926 UP, esclusivamente su copie sintetiche del laboratorio. I moduli C4 restano quelli qualificati. Nessun caricamento sulla candidata. Vedere [piano iniziale](PLAN.md) e [controllo adattivo](ADAPT.md). Il riferimento interno è C4 senza interventi sulla nuova immagine di ciascuna coppia di ordini. Non confrontare come se fossero appaiate due immagini con strumentazione diversa.

## Riproduzione

Dalla radice del ramo, i soli allegati bastano per rifare i confronti e la deduplicazione della v6. I tempi originali sono in ns del guest, gli intervalli indicati in ms o µs riportano l'unità nel nome. L'ordine di ogni coppia nel riepilogo è andata, ritorno. I p95 usano il rango 61 su 64. La velocità RAID divide il volume logico per la durata fino alla rilevazione di idle. In MIX il termine include l'eventuale lavoro applicativo residuo. I tick occupati sono globali. Il rapporto per MiB logico di check include il lavoro concorrente.

```sh
I=tools/raid1-opt-01/guest/pacing/resume/idle
E=wiki/docs/testing/evidence/raid1-opt-01
(cd "$E/v8" && sha256sum -c SHA256SUMS.txt)
python3 -B "$I/report.py" replay "$E/v8/samples.json" | cmp - "$E/v8/summary.json"
python3 -B "$I/test_idle.py"
```

Per ricalcolare i campioni dai sei avvii serve la radice privata di pacing con credit, adaptive e mix. Il comando è `python3 -B "$I/report.py" collect "$H" | cmp - "$E/v8/samples.json"`. Le ricevute verificano console, configurazione di avvio, programma, modulo, matrice e fine della verifica del filesystem. Il validatore v6 viene riutilizzato su una vista che conserva solo la presenza del sottocontrollo R. Prima della proiezione si verifica il selettore reale di ogni azione E7. Le colonne delle altre azioni sono conservate a parte.

### Rigenerare i guest

Solo dopo il coordinamento del PC. Usare una nuova radice OUT privata con ingressi e percorsi compatibili con [pacing](../../PLAN.md) e il simulatore SIM-08, mai i nomi di sessione già consumati. Non usare hard link ai sorgenti. La base ramp è quella di [resume](../README.md). Ingresso con zImage e oggetti del guest di riferimento già costruiti. Controllare i due pin immagine prima di ogni avvio. Il lavoro viene interrotto fra guest se compare STOP in c o pacing.

```sh
set -eu
I=$(realpath tools/raid1-opt-01/guest/pacing/resume/idle)
J=$(realpath "$I/../..")
Z="$OUT/lab-results/raid1-opt-01/c"
tmp=$(mktemp -d)
cp -a "$Z/build/linux-6.12.119" "$tmp/linux"
(cd "$tmp/linux" && sha256sum --quiet -c "$Z/build/SHA256SUMS")
python3 -B "$J/control.py" "$tmp/linux" "$SIM/tools/kirkwood-sim/sim08/release"
python3 -B "$I/../inject.py" "$tmp/linux"
python3 -B "$I/../ramp.py" build "$tmp/linux"
bash "$I/build.sh" "$OUT" "$tmp"
cmp "$I/idle.sha256" "$tmp/idle.sha256"
python3 -B "$I/trial.py" "$OUT" "$tmp"
bash "$I/adapt.sh" "$OUT" "$tmp"
cmp "$I/adapt.sha256" "$tmp/adapt.sha256"
python3 -B "$I/series.py" "$OUT" "$tmp"
python3 -B "$I/mix.py" "$OUT" "$tmp"
```

I nuovi avvii generano misure diverse. Un hash della console non è una previsione. Il ripristino consiste nel terminare il guest e scartare la sola copia privata al termine delle verifiche. La serie del firmware e le sorgenti di riferimento non cambiano.

## Azioni locali

Solo dopo contesa, drenaggio e ripresa del check sano. La soglia ordinaria resta quattro blocchi da 128 settori di 512 byte, con rivalutazione ogni due blocchi. Il codice sperimentale è limitato a questa geometria. Il credito indica una rivalutazione temporanea, non un tetto stabile. A fine volume può non esserci lavoro sufficiente a raggiungerla. Un eventuale nuovo drenaggio rinnova il riferimento.

| ID | Intervento |
|---|---|
| 0 | Prosecuzione nativa |
| 4 | R, rilettura di settori e I/O pendente senza consumare le basi 0009, una sola yield se opportuno |
| 10, 11 | Un controllo dopo 1 o 2 blocchi. Se ancora al limite, flush del plug e attesa del proprio lavoro fino a scendere sotto limite o a interruzione |
| 12 | Prima 1, poi 2 se i settori ordinari non sono cambiati. Se c'è progresso rimuove il vincolo |
| 13 | R poi 10 |
| 14 | Come 10 con solo flush |
| 15 | Un controllo dopo 1–4 blocchi secondo la stima adattiva |
| 16 | R poi 15 |
| 17 | Una sola yield se ci sono letture sincrone segnalate da iomap ancora da riprendere |

Il controllo del credito può attendere i completamenti MD già in corso. Non attende il lettore, non trattiene un nuovo BIO in barriera e non applica ritardi ai completamenti. Il limite funziona sul lavoro logico ammesso, non sui tag SATA. Nessuna garanzia di latenza in caso di guasto. Gli avvii sintetici non qualificano una patch per le matrici di recovery o errore.

La variante 15 parte a 1. Campiona ai drenaggi l'intervallo in unità di 1024 ns per unità intera di 256 settori ordinari completati dalla rilevazione precedente. Tralascia il resto e non aggiorna la media se mancano unità complete. Taglia a 16384, aggiorna con peso 7/8 alla media precedente, aumenta di uno fino a 4 oppure scende di uno fino a 1 se raggiunge 1,5 volte il minimo storico della media. Il minimo proviene dallo stesso carico e non è una misura indipendente senza interferenza. È un'approssimazione per brevi finestre, non un estimatore per lunghi intervalli o cambi di regime. L'unità non identifica una singola richiesta, include scritture e può sommare più consumatori.

## Osservazione

Le righe signal sono triple tempo, codice, valore. E11/12/13 marcano risveglio, uscita e scelta del lettore timeline. E50 contiene i settori iniziali, E51 i settori al controllo con bit basso di progresso ordinario, E52 il limite al flush, E53 i settori rimasti, E55 la media. E60 e E61 riportano il saldo dopo ingresso e uscita, E62 il saldo osservato al punto decisionale. In 16 si osserva dopo R. La cronologia usa un solo lettore, identificato per nome unicamente dal verificatore indipendente del segnale. La scelta 17 non consulta né nome né PID. Tutte le celle della seconda immagine sostengono il costo della strumentazione iomap anche a cronologia spenta.

MIX usa ext4 montato in scrittura su md0, carico isolato (0), lettore con pausa richiesta di 2 ms ogni otto operazioni (1), due lettori in versi opposti (2), lettore e scrittore inverso con fsync ogni otto e confronto finale (3), lettore con slice fair locale di 250 µs verificata (4). Ogni flusso richiede 64 operazioni dirette da 128 KiB. Il p95 dei singoli job parte dall'inizio del ciclo e comprende le eventuali pause fra operazioni. La durata del job parte invece dall'avvio comune. La quota di sovrapposizione osservata è il numero di controlli non idle alle consegne. Il secondo job del tipo 3 è uno scrittore. L'ordine inverso controlla solo in parte riscaldamento e attività del journal. La verifica di annullamento con scrittore viene eseguita a parte col selettore 15, seguita dalle verifiche del percorso ordinario.
