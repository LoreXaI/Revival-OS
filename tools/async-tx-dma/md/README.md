# XOR-DMA-01 · Linux MD in ARM926

La domanda verificabile è se MD rimane operativo con la ricerca DMA attiva e nessun canale disponibile nel guest. La selezione di un canale compatibile e il comportamento del 7042 o di Marvell XOR richiedono prove distinte. La macchina virtuale rimane VersatilePB, ARM926, 256 MiB e nessuna rete. I moduli di laboratorio dipendono dal proprio kernel. Non installare questo profilo su un NAS.

## Riproduzione

Usare un checkout completo del solo ramo sperimentale, Python 3.11 o successivo con pexpect, e2fsprogs, kmod, tool di compilazione Linux e gli ingressi locali del banco r4. `LAB` è la directory `out/` già verificata. La build usa le sorgenti Linux 6.12.119 di `r4-root-md/lcd-lab/source` comprensive delle correzioni MD r4, il file `r4-root-md/kernel/.config` del guest, la toolchain Bootlin e gli strumenti Bison e M4 di quel banco. Non serve una compilazione LCD per eseguire il replay. Conservare artefatti, log e immagini fuori da Git. In una finestra di calcolo libera, dalla radice del checkout,

```bash
set -eu
umask 077
T=tools/async-tx-dma/md
D="$PWD/out/xor-md"
mkdir -p "$D"
for mode in OFF ON; do
    JOBS=3 bash "$T/build.sh" "$LAB" "$D" "$mode" >"$D/$mode.log" 2>&1
    python3 -B "$T/matrix.py" "$LAB" "$D" "$mode"
done
bash "$T/rescue.sh" "$LAB" "$D"
python3 -B "$T/summary.py" "$D" > "$D/report.json"
```

Per riprendere da un caso usare gli identificativi della matrice storica come argomenti aggiuntivi, ad esempio `python3 -B "$T/matrix.py" "$LAB" "$D" ON raid5-3 raid6-4`. Ogni caso riparte da immagini pulite e rifiuta di sovrascrivere una ricevuta positiva. Il confronto richiede tutte le ricevute, log integri, profili coerenti e digest dei dati uguali. Il controllo rescue è indicato separatamente se manca.

## Confine e controlli

- Il profilo ARM926 precedente ha `DMADEVICES` spento. Abilitandolo su entrambe le configurazioni, la presenza di OF consente a `DMA_OF` di selezionare `DMA_ENGINE`. Il confronto rifiuta variazioni ulteriori fra OFF e ON dopo `olddefconfig`. Vengono controllati anche i due header generati e gli import di `async_tx.ko`.
- Nel guest mancano il provider `MV_XOR`, `DMA_ENGINE_RAID` e la commutazione di canale. Nel ramo ON di `include/linux/dmaengine.h` questa combinazione cerca `DMA_ASYNC_TX`. Sul profilo Kirkwood la ricerca con `ASYNC_TX_ENABLE_CHANNEL_SWITCH` usa il tipo richiesto. Con il flag OFF la ricerca ordinaria restituisce NULL. Dipendenze precedenti compatibili possono seguire un altro percorso. L'assenza di canali viene controllata in sysfs prima e dopo il carico. Non ci sono sonde per contare le chiamate intermedie.
- Il runner riusa definizione dei moduli, funzioni di salute e attesa, shell e dischi MBR di [test-native-raid-modes-qemu.py](../../../buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py). `candidate.ext4` r4 è il disco di sistema in snapshot. Gli undici moduli e gli indici generati con depmod sono su una nuova immagine separata, in sola lettura. Il runner verifica i digest nel guest e il caricamento delle dipendenze pertinenti. Due alberi con lo stesso suffisso di release hanno staging e SHA separati. La release non prova l'intercambiabilità.
- Le dodici geometrie e i metadata provengono dalla [matrice 6.12.119](../../../docs/evidence/v1.91-rc1/storage-concurrency-data/arm926-6.12.119.tsv). I dischi virtuali sacrificabili sono da 32 MiB. Si esegue un boot per caso. Il numero di comandi e il traffico del journal possono differire dalla matrice storica. Non si confrontano tempi né prestazioni.
- Prima della creazione ext4, la scrittura diretta di 384 KiB dall'offset zero copre esattamente tre stripe dati da 128 KiB o due da 192 KiB in parità con chunk da 64 KiB. Segue una sovrascrittura di 4 KiB al secondo blocco. Entrambe hanno digest atteso ricostruito sull'host, fsync e rilettura diretta. Si verifica la copertura logica degli intervalli. Aggregazione interna, letture parziali e selezione di algoritmi MD restano ignote.
- Su ext4 si verificano 4 MiB con pagine numerate, aggiornamento della pagina 17, rilettura diretta, e2fsck, arresto, riassemblaggio MD in sola lettura e digest dopo rimontaggio. Su livelli ridondanti si richiedono completamento del check e zero mismatch. In parità si controllano anche i dati raw prima di ext4. Per RAID5 si rimuove un membro, per RAID6 due. Il digest in modalità degradata è verificato prima di aggiungere supporti nuovi. Si richiedono ritorno a zero membri degradati, stato in_sync, scritture sulle nuove partizioni, letture di check sui membri correnti e nuovo digest. I settori sono unità da 512 B e possono includere metadata.
- La regressione rescue usa [il runner ufficiale](../../../buildroot/full-system/test-usb-release-rescue-qemu.py) e due copie sacrificiali delle immagini storiche r3 e r4. Le chiavi sono effimere. La prova copre il meccanismo SWUpdate, preparazione e recupero. Non qualifica il caricamento di un nuovo kernel nel firmware. Il controllo della composizione LCD resta nel dossier della build ARM.

Il riepilogo non contiene chiavi, payload o log seriali. Gli SHA dei log e del volume ext4 dei moduli identificano la singola acquisizione e possono variare. Per la riproducibilità si confrontano i digest di configurazione, zImage, albero dei moduli, dati prima e dopo le sovrascritture e gli esiti funzionali.
