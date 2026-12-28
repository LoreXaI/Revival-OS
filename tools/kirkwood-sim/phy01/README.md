# PHY-01 · Quali risultati si trasferiscono al Kirkwood?

Questo pacchetto contiene la riduzione offline. L'acquisizione richiede un custode separato. Leggere il [dossier](../../../wiki/docs/testing/phy01.md) e le [misure differite](../../../wiki/docs/testing/phy01-sonde.md). Per le istruzioni seguenti partire da tools/kirkwood-sim del ramo experimental/kirkwood-sim. Usare Python 3.11 o successivo.

## Come si verificano gli estratti pubblici?

```bash
set -eo pipefail
E=../../wiki/docs/testing/evidence/phy01/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B -m unittest discover -s phy01 -t .
python3 -B -m phy01.freeze | cmp - "$E/prior.json"
python3 -B -m phy01.transfer | cmp - "$E/transfer.json"
python3 -B -m phy01.md --verify "$E/md.json"
python3 -B -m phy01.period | cmp - "$E/period.json"
python3 -B -m phy01.contrast
```

Le impronte dei sorgenti nel piano precedono il primo carico. Il confronto con le dimensioni statiche è un derivato successivo, ancora prima del traffico. Nessuna modifica ai coefficienti SIM-07. In period.py il controllo numerico usa Random.sample del Python del laboratorio. Il conteggio esatto indipendente non richiede un generatore casuale.

## Come si risale ai dati privati?

Le variabili R3, F1 e OFF identificano rispettivamente il deposito della comparativa MD r3, i quattro blocchi ETH-06 network-repeats e la radice delle acquisizioni PHY-01 di B. Nessuno script seguente esegue il codice degli archivi.

```bash
python3 -B -m phy01.md --extract "$R3" | cmp - "$E/md.json"
python3 -B -m phy01.windows "$OFF/phy01-tx-off-01" 982a91d81d5e507719f64928c82d603be2cd90cdcb614d6907388997361cdc04 | cmp - "$E/off01.json"
python3 -B -m phy01.windows "$OFF/phy01-tx-off-02" a90d20a33fdfc4241f423da7ca093cd4451904a4e6b36cac3c6fe1f697322f21 | cmp - "$E/off02.json"
python3 -B -m phy01.contrast "$F1" | cmp - "$E/contrast.json"
```

Le finestre di acquisizione TCP_INFO e delle guardie hanno estremi diversi. Le statistiche globali includono il costo dei controlli. Le differenze di segmentazione non identificano pacchetti persi. Il residuo R è rx_packets del destinatario meno segs_in del suo unico socket di prova. Il rapporto dati/ritorno include eventuali segmenti di controllo. Una cattura aggiuntiva richiederebbe la validazione della direzione del SYN per il listener locale e la copertura temporale del flusso.

Per le verifiche di compilazione occorrono il kit 96 con i due alberi oggetto, il sorgente H3 con le dipendenze verificate, la toolchain originale e una directory privata nuova fuori dagli ingressi. I probe non vengono collegati al kernel. Il file di configurazione del guest deve appartenere alla build MEM-04.

```bash
python3 -B -m phy01.layout96 "$KIT96" "$H3" mem04/layout.c "$NEW"
cmp "$NEW/result.json" "$E/layout96.json"
python3 -B -m phy01.memory "$NEW/result.json" "$KIT96/a/obj/.config" "$GUEST_CONFIG" | cmp - "$E/memory.json"
```

## Quale preparazione storage si può riprodurre?

monitor96.py riduce un intervallo omogeneo JSONL md-sample già acquisito. Oltre ai dati storici esige boot_sha256, guard_verified, forced_shutdown, sync_min e sync_max. L'opzione historical è riservata ai vecchi archivi. Non decide ammissione o arresto. Il rapporto CPU lorda per MiB include tutti gli utenti del core. Per confrontarlo con la previsione di SIM-07B occorrono anche fondo e misure dei membri prima della finestra SMB.

reader/ contiene un lettore su descrittore 3, un generatore e un test **solo locale su PC**. Copiare reader in una directory privata nuova, su filesystem locale con almeno 150 MiB liberi. ARM_CC e QEMU sono i percorsi assoluti del compilatore ARM Bootlin verificato e di qemu-arm. Il test richiede fd 3 libero. Eseguire in quella copia `bash build.sh v2` e `python3 -B selftest.py v2`, poi cambiare v2 in v3. Dalla radice del simulatore, `python3 -B -m phy01.reader_report "$COPY/v2" "$COPY/v3"` produce il riepilogo. Le impronte delle singole sessioni cambiano con l'orologio.

Il lettore non crea né sceglie file. Per il ferro occorrerebbero fixture privata sintetica da 128 MiB sotto custodia, verifica di dispositivo e inode, file pulito senza alias, modo 0400 o 0600, proprietario del processo, apertura indipendente O_RDONLY|O_NOFOLLOW|O_NOATIME, uscita su pipe, assenza di altri utilizzatori e di handle residui. Ciascun braccio verifica il contenuto e la chiusura. Cold e warm richiedono residenza iniziale rispettivamente nulla o completa. La prova host usa solo il proprio file temporaneo. Il programma PID 1 del guest MEM-04 non è un esecutore per il NAS.

## Come verificare le nuove finestre SMB e la regressione MD?

SMB usa il manifesto del lotto privato e i manifesti di ciascuna finestra. Si ricostruiscono sessione, profondità e consegne da CSV, tempi del proxy e contatori da due estremi. La funzione contrast accetta soltanto quattro tracce distinte, 8/1/1/8 a QD1. Il veto termina il lotto e lascia il confronto nullo. Le due serie da 1 MiB costituiscono una famiglia indipendente di 36 test di ricorrenza. I tempi fra invio e intestazione al proxy includono sia lavoro a monte sia trasporto. Le misure della CPU globale abbracciano una finestra più lunga del GET.

```bash
python3 -B -m phy01.smb "$OFF/$LOT" "$SHA256_MANIFEST"
python3 -B -m unittest phy01.test_smb
python3 -B -m phy01.guest "$MD_GUEST"
```

Per MD_GUEST usare la cartella privata con inputs, md.console e run.log. inputs contiene le impronte di zImage, versatile-pb.dtb, rootfs.ext4, wrapper qemu-system-arm, compilatore ARM e cinque sorgenti. La proiezione conserva solo nomi di base, posizioni, contatori e marcatori. Il controllo guest è test-md-load-qemu.py di candidate/1.91 c2d0cab, su due dischi temporanei limitati a 32 MiB/s ciascuno, con codice di controllo e osservatore della candidata. Il caso usa overdue sintetico. La velocità del guest, la politica di ammissione e i suoi interventi sugli array effimeri non si trasferiscono al banco. Per una replica funzionale da checkout della candidata con immagini, wrapper e toolchain corrispondenti usare una destinazione nuova.

```bash
python3 -B buildroot/full-system/storage-maintenance/test-md-load-qemu.py "$IMAGES" \
    --qemu "$QEMU_SYSTEM_ARM" --cc "$CC" --console "$NEW/md.console" > "$NEW/run.log"
```

## Come si verifica la cadenza dei gruppi e degli ACK?

La soglia fissa di 12.057 ns separa i gruppi per singola READ. Sono esclusi il primo e l’ultimo gruppo. Sui gruppi interni da 16 si esamina il solo ACK cumulativo nel tratto fra due inizi successivi. La regola richiede che copra esattamente i byte contigui del gruppo, a MSS pieno, dopo il suo ultimo segmento. Un gruppo non pieno resta nel denominatore ACK, ma esce dalla stima del periodo a segmenti pieni. clock.py non ricava la soglia dal nuovo traffico. L'esercizio del vecchio archivio è solo una regressione.

Dalla radice del simulatore, con OFF uguale al deposito privato di B e V alla cartella di evidenze phy01/v3, usare i seguenti comandi. I test su ETH-06 e scorecard funzionano anche senza dati privati.

```bash
python3 -B -m unittest phy01.test_clock phy01.test_igb
python3 -B -m phy01.scorecard | cmp - "$V/scorecard.json"
BLOCK="$OFF/phy01-igb96-01"
PIN=6e16f752076ebce3858405c7eed38695f15ec9cf4e962cc3fe64433c2099f100
ON=deb3003f02557bfd843ab9ad780a32eb52b5de4a42dca189513a84b6cc999992
python3 -B -m phy01.igb "$BLOCK" "$PIN" | cmp - "$V/igb.json"
python3 -B -m phy01.clock --block "$BLOCK" --block-sha256 "$PIN" \
    --session "$BLOCK/phy01-igb96-01-on" --session-sha256 "$ON" \
    --observer on-status.json | cmp - "$V/clock.json"
```

igb.py rilegge l'intera sequenza di autorizzazione, geometria e integrità e confronta i due controlli. clock.py richiede anche la copertura del socket e i sei file di configurazione restano nel blocco privato. Il confronto del tempo ON con il punto medio dei controlli è descrittivo. Preservare separatamente primo sink, massimo fra sink successivi e massimo compreso il primo.

## Come verificare la ripresa sulla 96?

Un secondo blocco usa l'ordine 1/8/8/1, con nuovo congelamento delle previsioni. L'originale 8/1/1/8 resta incompleto. Ogni contrasto usa la READ da 8 MiB del proprio lato. I contatori comprendono l'intero trasferimento fra le due letture TCP_INFO. Una stima per dimensione del frame applicativo arrotonda separatamente per MSS. Lo scarto rispetto ai segmenti ricevuti può dipendere dalla segmentazione. Il costo di riferimento usa la riga senza costo supplementare per READ del precedente replay transfer-v1, senza regolazione sui campioni nuovi.

~~~sh
E=../../wiki/docs/testing/evidence/phy01/resume-v1
python3 -B -m phy01.resume | cmp - "$E/freeze.json"
python3 -B -m phy01.reevaluate | cmp - "$E/score.json"
python3 -B -m unittest discover -s phy01 -t .
~~~

Con il deposito privato di questa seconda fase, `python3 -B -m phy01.inverse "$LAB/phy-01-r2" | cmp - "$E/report.json"` verifica anche bordi, catena dei manifesti, profilo e corrispondenza tra le risposte osservate e l'intervallo dei contatori. I percorsi di laboratorio rimangono esterni. Nessun comando di acquisizione.

## Cosa copre il guest con la seconda custodia?

In `custody/custody-v2.c` il supervisore richiede un adattatore dedicato in tmpfs. Non distribuirlo come servizio. Il controllo di ammissione e gli accessi fisici sono esterni. `reader/keeper.c` è il prototipo separato per un solo inode senza nome su ext4 di laboratorio. Il derivato del lettore originale accetta soltanto nlink zero e riapertura RO del descrittore privato via procfs. Il primo lettore rimane invariato. Eseguire i replay dei depositi privati senza accedere a un array.

~~~sh
A="$LAB/phy-01-r2/a"
python3 -B phy01/custody/review.py "$A/custody" | cmp - "$E/custody.json"
python3 -B phy01/reader/audit.py "$A/mem96/v3" | cmp - "$E/reader.json"
~~~

Per la riproduzione integrale usare le fixture isolate dei due depositi, la versione p1 indicata nel manifesto e una destinazione nuova per boot. Le console contengono i risultati dei singoli guasti. Il riduttore per la custodia conserva il digest del riduttore privato originario. Nel caso lettore l'input sintetico è il file 1, epoca 0 di MEM-04. L'ordine N/N poi N/S/S/N va verificato separatamente per residenza iniziale. Il controllo a freddo usa DONTNEED sul solo file di prova già sincronizzato e privo di altri utilizzatori. I due programmi C richiedono un ambiente di laboratorio esterno per autorizzazione, sicurezza, trasporto e rientro. L'esito del guest riguarda il protocollo, senza stime di velocità del NAS.

## Come verificare le acquisizioni RAID fuori linea?

Da `tools/kirkwood-sim`, con il manifesto della ripresa, usare la riduzione del registro anche senza il deposito privato. Per le osservazioni di B occorre la sequenza originale, comprese le esclusioni.

~~~sh
python3 -B -m phy01.register2 | cmp - "$E/register.json"
MD="$LAB/phy-01-r2/physical/md96"
python3 -B -m phy01.native96 edges "$MD"/survey-*.json | cmp - "$E/edges.json"
~~~

Per un blocco completo, `python3 -B -m phy01.native96 check "$ARCHIVE" "$MANIFEST_SHA" "$GATE_SHA"` richiede sia l'impronta del manifesto sia quella dell'autorizzazione esterna. Il criterio di ammissione metrica è fissato da plateau.screen. Richiede 2/9/2 campioni di fondo, check e ritorno, almeno 40 secondi al netto della risoluzione e dell’ampiezza dei campioni, intervalli entro 9 secondi, progresso in ogni tratto e bilancio dei membri entro il 2%. Il riduttore espone anche i contatori di scrittura e limita l'inferenza di isolamento alle porte 445 e 2049 campionate. Custodia e identità precedono il giudizio sulle metriche. Un avvio incerto o una cancellazione priva di conferma non producono una velocità. Le letture della temperatura rimangono distinte dagli aggiornamenti degli attributi.

Il primo avvio è stato escluso prima dell'operazione MD. La ricevuta del successivo rilascio resta distinta dall'esito del supervisore.

~~~sh
python3 -B -m phy01.native96 veto "$MD/phy01-r2-md96-solo-01" \
    98e22daf47796211308ade75bafceb777009fb0a8dbb224a81e86fc9ebda9cae \
    4cf4ada172bfdb2cdabf916e53fc4fbeafedac3b593843af82f5e95adf2cd589 | cmp - "$E/start-veto.json"
~~~

Per una ricevuta positiva con inventario esteso, usare `python3 -B -m phy01.queues96 "$RECEIPT"`. Il programma conserva i selettori completi, i campi assenti e i conteggi per ordine di buddyinfo. Con la pagina da 4 KiB della 96, un blocco di ordine k rappresenta 4 × 2^k KiB. La disponibilità istantanea non consente di identificare le pagine assegnate ai BIO. L'appendice segue il controllo termico e la misura di quiete.

Il secondo tentativo si ferma dopo la verifica di ammissione dei membri e prima del comando. La ricevuta del rilascio contiene anche il secondo campione di buddyinfo.

~~~sh
python3 -B -m phy01.queues96 "$MD/survey-09.json" | cmp - "$E/queues.json"
python3 -B -m phy01.native96 veto "$MD/phy01-r2-md96-solo-02" \
    b07270505b1fdc29baad86b6386c36be057faf7a758ad9f40835920b31b0e496 \
    1e58355549e849680ae1f2b4aae7e8208480a6a2c9c67c9f3c6f818c904d7b72 | cmp - "$E/budget-veto.json"
~~~

Per l'unica misura isolata sulla 96, da `tools/kirkwood-sim` con MD ed E come sopra, usare l'intero archivio immutato.

~~~sh
python3 -B -m phy01.native96 check "$MD/phy01-r2-md96-solo-03" \
    64b4d4ee0208acbb3140aecacf90b36c80b67763c2b0fc75573862974b0dd871 \
    14e9fafd8f278b765a737d16b766d2c3e52d204fe9a288d9047df16b0bb13e7e | cmp - "$E/solo.json"
~~~

Il rapporto separa i delta nelle finestre dai due intervalli senza campioni interni. I settori sono da 512 B. I valori di `sync_speed` in KiB/s sono stime del kernel. La velocità logica è il delta KiB da mdstat diviso per la durata e per 1.024. I due dischi eseguono ciascuno il confronto sullo stesso volume logico. Evitare di sommarli per ricavare banda utile. Le catture ai bordi e le letture di /proc comprendono il lavoro del banco. I tempi delle fasi di ammissione e rientro sono riportati separatamente. La serie contiene un solo check interrotto su richiesta con doppia attestazione finale.

Le durate del blocco SMB isolato e del controllo MD isolato si combinano solo per stimare il tempo richiesto al banco. Con il deposito privato eseguire `python3 -B -m phy01.mixed96 "$LAB/phy-01-r2/physical" "$E" | cmp - "$E/mixed.json"`. Le proiezioni ignorano i costi di transizione e non qualificano una prova simultanea.

### SATA-MV nella 96 e limiti di S5

Da `tools/kirkwood-sim`, solo offline. `DIAG` è il checkout verificato di
`experimental/phy01-diag` a `08b8e18`. Il percorso privato facoltativo
`SOLO` è la cartella sigillata di `phy01-r2-md96-solo-03`.
Il confronto usa il modello temporale della campagna SATA A–E già in
`docs/evidence/v1.91-rc1/sata-mv/performance/study.py`. Il comando di
estrazione controlla l’intero turno prima di restituire i soli delta aggregati.

```sh
E=../../wiki/docs/testing/evidence/phy01/sata-v1
python3 -B -m phy01.sata96 --extract "$SOLO" | cmp - "$E/deltas.json"
python3 -B -m phy01.sata96 | cmp - "$E/comparison.json"
python3 -B -m phy01.test_sata96 "$DIAG/kernel/phy01" | cmp - "$E/witness.json"
python3 -B -m unittest phy01.test_sata96
```

Per una futura cattura integra, usare `phy01.crpb.drains(header, rows, ports)`
sull’uscita di `decode` del riduttore DIAG v1. Accettare solo un contesto
esterno verificato, letture NCQ, due porte locali univoche, nessun altro host
attivo, nessuna anomalia libata o perdita. I limiti sul numero di chiamate
presuppongono il normale percorso IRQ, una visita per porta in ordine crescente.
Gli intervalli sono tra osservazioni software. Il programma non identifica
la stessa porzione del mirror né il fronte hardware. Il contenuto di
`sata96-params.sh` è un frammento di sola lettura per il prossimo inventario
passivo di B, con `sys` già verificata. Non apre alcuna sessione.

#### Costo della notifica SATA e perturbazione

Da `tools/kirkwood-sim`, con E come sopra, usare i cinque sorgenti Linux
6.12.119 identificati da `arm.json` in un albero LINUX, GCC ARM 13.3.0
(variabile CC, toolchain statica del laboratorio), nm e qemu-arm 10.2.1.
La prova riusa l’estrattore con digest di SATA-MV, senza accessi al banco.

```sh
python3 -B phy01/sata_cost/measure.py "$LINUX" "$CC" qemu-arm | cmp - "$E/arm.json"
python3 -B phy01/sata_cost/interpret.py "$E" | cmp - "$E/cost.json"
python3 -B -m unittest phy01.test_sata_cost
```

Per ogni profilo si contano i passi fra le etichette `cost_first` inclusa e
`cost_last` esclusa su due percorsi ARM926 uguali. Il conteggio comprende
gli slot condizionali e i sostituti RAM delle primitive reali. Versioni o
allineamenti diversi possono cambiare anche i blocchi di codice visitati.
`irq_off`, `irq` e `irq_tags` appartengono al prototipo compatto. `events_off`
ed `events` isolano un esempio di append in RAM con i campi S5.21–23.
Sono confronti della fixture. Mancano il percorso IRQ generico, il clock
reale, la sincronizzazione, la coda del completamento, i costi della cache
e del bus. Nessun formato qui proposto è accettato dal decoder PY01 v1.
Per i limiti e le prove risolutive vedere la wiki PHY-01, sonde SATA.
