# RAID1-READ-02 · Dove deve vivere il limite?

Kit 1.91 del laboratorio Kirkwood. Il confronto interessa la produzione di domanda su file ordinari. Il guest usa blocchi sintetici. Il modello non calibra gli HDD e la 8139cp non rappresenta il MAC Marvell. Nessun programma qui deve essere lanciato sul NAS.

- [Piano e soglie](PLAN.md) e [premesse READ-01](../raid1read/README.md)
- [Segnali e supervisione futura](SCHED.md)
- [Profili dei servizi e NFS](services/README.md)
- [Geometrie dei dispositivi](layout/README.md)
- [Modello di domanda e capacità](adapt/README.md)

## Replay senza guest

Dalla radice del worktree, Python 3.11 o successivo.

```sh
export E="$PWD/wiki/docs/testing/evidence/raid1-read-02/v1"
cd tools/kirkwood-sim
python3 -B -m raid1read02.reduce "$E"
python3 -B -m unittest raid1read02.test_read
(cd "$E" && sha256sum -c SHA256SUMS.txt)
```

Per gli altri replay usare le istruzioni nelle sottocartelle, confrontando i rispettivi estratti pubblici. I log completi e gli oggetti di build richiedono l'archivio privato. Ogni avvio è una prova funzionale. I tempi dipendono anche da QEMU, dalla macchina ospite e dalle altre attività offline. Le unità interne e i due peer non sono repliche indipendenti.

## Rigenerazione nel laboratorio

Come per READ-01, esportare R e G, usare gli ingressi verificati OPT-01/02 del RAID, l'ambiente GNU ARM e pexpect, un deposito nuovo con permessi 0700 e lo script da questa directory. Kernel Linux 6.12.119 del guest da 256 MiB UP, NFSD integrato. La candidata ha NFSD modulare. Non avviare gli script interni dei guest sull'host.

```bash
set -eu
umask 077
X=$(mktemp -d)
mkdir "$X/boots"
bash guest/build.sh "$X/early" initial
bash guest/build.sh "$X/selected"
for spec in up2:up:early forward:forward:early hints:hints:early \
            a:up:selected b:down:selected pid2:live:selected \
            c:forward:selected d:reverse:selected e:hints:selected; do
    IFS=: read -r n mode version <<< "$spec"
    python3 -B guest/prepare.py "$X/boots/$n" "$X/$version/exp" "$mode"
    (cd "$X/boots/$n"; python3 -B guest.py run:d16:up:rabig)
done
bash guest/volume.sh "$X/selected"
python3 -B guest/voltest.py "$X/boots/vol2" "$X/selected/volume"
(cd "$X/boots/vol2"; python3 -B guest.py run:d16:up:rabig)
bash guest/restrict.sh "$X/selected"
python3 -B guest/retest.py "$X/boots/restricted" "$X/selected/restrict"
(cd "$X/boots/restricted"; python3 -B guest.py run:d16:up:rabig)
```

L'estrazione storica `python3 -B -m raid1read02.reduce "$NEW" --extract "$ARCHIVE/boots"` richiede anche le ricevute delle prove escluse. NEW è una directory vuota. Non ricreare esclusioni artificiali. Per una nuova esecuzione usare `receipt` sulle singole cartelle run e `replay` con i nomi logici di RUNS.

## Come leggere la strumentazione?

NFS ha profili volume:membri:regione:esperimento, i lettori locali modo:volume:esperimento:dose. Tutte le dimensioni in KiB. Valore 1 con strumentazione attiva e politica spenta. I valori 512, 1024 e 8192 sono massimi proposti. Il comando 128 abilita solo la contrazione sperimentale su un marcatore atteso. Il canale è la sonda privata del guest READ-01 e scompare con il kernel di prova. Il caso locale ordinario usa 64 KiB, large usa 1 MiB, confronta tutte le parole, misura anche la residenza via mincore su un mapping privato senza toccare il contenuto. I contatori di residenza rappresentano istanti distinti dalla chiusura e dal drenaggio. Il campo extra_KiB include metadati e può essere negativo con pagine già presenti. Sui salti non misura l'anticipo utile. In NFS la verifica è inclusa nel tempo, il client legge a 1 MiB e il server negozia 256 KiB. Le richieste del server non sono assegnabili automaticamente alle chiamate del client.

GROW riporta limite di prova, callback attese esaminate, concessioni di crescita, prima pagina ammessa e verifiche della storia. Il conteggio callback può includere altri mapping. Una concessione alza il limite nella decisione, senza garantire che tutti i dati corrispondenti siano emessi. TRACE e DISK sono le sonde READ-01, incluse letture di metadati. I byte di DISK provengono dai settori da 512 B e il conteggio riguarda BIO al livello MD. Le letture dei membri derivano invece dalle statistiche dei dispositivi. Le colonne `both_pct` misurano il tempo comune diviso per l'unione degli intervalli con BIO pendenti, non la frazione di tempo del servizio né l'attività simultanea delle testine. I contatori CACHE della dose lunga sono delimitati prima del flusso e prima della coppia, dopo sync e drop_caches nel guest. I rilasci della cache NFSD possono dipendere dalla pulizia sperimentale.

## Comandi interni del guest volume

Lo stesso campo GROW, chiamato cap_KiB nel replay storico, qui trasporta **codici**, privi di unità. Ogni azzeramento delimita una fase di osservazione e non riapre il file.

| Codice | Effetto sul file ordinario del volume sintetico |
|---|---|
| 10128 | Lascia il riferimento da 128 KiB |
| 11024 | Consente 1 MiB per apertura ordinaria idonea |
| 20128 | Ritorno a 128 KiB con contrazione sul marcatore atteso |
| 20000 | Sospende l'anticipo automatico nei due punti di controllo della prova |
| 30001 | CAP, minore fra parametro corrente e valore individuale |
| 30002 | LIVE, sostituzione diretta per controprova |
| 30003 | CAP con richiamo della riduzione EIO sul primo rinnovo della fase |

Per questi codici scans conta le contrazioni e first_index non descrive una scansione. Il richiamo della funzione di riduzione è sintetico e non genera errori di I/O. Le pagine residenti e le operazioni precedentemente avviate restano valide. Il caso con limite zero controlla l'avanzamento sul percorso richiesto. Non assicura cancellazione di ogni fonte di anticipo, in particolare degli ordini espliciti del chiamante. Il confronto interessa le aperture di file ordinari sul solo md0 del guest. Non caricare questo kernel in produzione.

## Tetto temporaneo indipendente

Il quarto kernel sostituisce le regole del terzo nel solo guest, con BDI 1 MiB costante. 10128 e 20128 significano ora tetto 128 KiB con contrazione, 30001 limita a 256 KiB, 11024 disattiva il tetto, 30003 applica una riduzione del limite individuale e 20000 sospende. Le aperture bound ed eio nascono con restrizione già selezionata. Ciascuna fase copre 8 MiB consecutivi. I profili NFS usano tre tratti da 88 MiB, separati da attese strumentali. Ignorare i tempi dei tratti. La lettura della sonda disarma l'osservazione fino alla fase successiva. Le richieste tra i bordi possono sovrapporsi e il client può leggere avanti.

Per il solo confronto statico ARM, usare `python3 -B arm.py "$O" "$T" "$NEW"` con O directory degli oggetti H3/96, T albero Linux di costruzione di RAID1-OPT-01 e NEW percorso inesistente. Usare solo archivi verificati, poiché la riga di compilazione è ricostruita dal file .cmd. Gli include generati H3 hanno precedenza sugli include del guest. La coincidenza binaria dell'oggetto originale è obbligatoria. Il delta generato `cap.diff` isola il costo di un limite disabilitato, senza comando di attivazione, osservatore o setter. Non è una patch per installazione. L'oggetto e il disassemblato restano nel deposito privato. Verificare arm.json e cap.diff rigenerati.

Le tracce storiche includono il motivo di ogni esclusione. Una prima compilazione del lettore è stata fermata da -Werror prima del boot. Il controllo PID iniziale ha sovrascritto la variabile shell della classe di servizio, invalidando il sigillo di chiusura. La replica pid2 usa una variabile distinta. La prima estrazione ARM con precedenza degli header generati del guest ha fallito l'identità binaria ed è esclusa.
