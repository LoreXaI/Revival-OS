# XOR-DMA-01 · Linux MD in ARM926

La domanda verificabile è se MD rimane operativo con la ricerca DMA attiva e nessun canale disponibile nel guest. La selezione di un canale compatibile e il comportamento del 7042 o di Marvell XOR richiedono prove distinte. La macchina virtuale rimane VersatilePB, ARM926, 256 MiB e nessuna rete. I moduli di laboratorio dipendono dal proprio kernel. Non installare questo profilo su un NAS.

## Risultati ARM926

**24 avvii di prova su 24 completati** con la stessa root r4 e due build Linux 6.12.119 distinte. La classe DMA era vuota all'inizio e alla fine di ogni prova. La copertura riguarda l'avanzamento software in assenza di canale. Non misura la velocità sul Kirkwood e non attesta che un determinato helper sia stato chiamato.

| Verifica | OFF | ON |
|---|---:|---:|
| Casi della matrice | 12 | 12 |
| Digest di payload confrontati | 63 | 63 |
| Controlli e2fsck superati | 12 | 12 |
| Riassemblaggi MD in sola lettura | 11 | 11 |
| Check MD a zero mismatch | 11 | 11 |
| Membri sostituiti su tre array | 4 | 4 |
| zImage, byte | 3.853.800 | 3.853.848 |

Il [rapporto riconciliato](report.json) conserva i digest di input, build, dati e log per ciascun caso. I settori, da 512 B, includono eventuali metadati. Nei due RAID5 e nel RAID6 il check dopo la riparazione ha letto 60.416 settori da ciascun membro. Le nuove partizioni hanno ricevuto da 60.436 a 60.437 settori. I valori variano con la geometria. Non si presume una replica multipla in lettura.

La versione della matrice è `76e6faaae5b42b93ca6789915f252c42326e31d3`. La replica della build effettuata da A0 in checkout pulito a `1cc2d9d60e43b19789fff39cbc44b0726d6bfd8c` ha riprodotto per ciascun profilo zImage, configurazione, header generati, Module.symvers, undici moduli e import. Gli strumenti di riconciliazione e l'adattamento per il recupero sono registrati in `f5b64c1813308371b688904305e12d38ba5a46e5`. Applicare il confronto ai contenuti, perché UUID e metadati del contenitore ext4 sono volatili.

### Dove differiscono le build

Sul profilo originario il menu DMA è spento. Abilitandolo su entrambe le configurazioni si aggiungono `DMA_OF=y`, `DMA_ENGINE=y` e anche `SERIAL_8250_DMA=y` per il default di `drivers/tty/serial/8250/Kconfig`. La console di prova resta ttyAMA0. Il delta residuo fra i due profili è solo `ASYNC_TX_DMA`.

Passando da OFF a ON, `async_tx.ko` importa anche `dma_find_channel`, `dmaengine_get` e `dmaengine_put`. Fra gli altri dieci moduli cambia soltanto `async_raid6_recov.ko`, che contiene controlli diretti di disponibilità PQ. In `drivers/dma/dmaengine.c`, `device_has_all_tx_types()` richiede anche `DMA_INTERRUPT` quando il simbolo è abilitato. In questa build ARM la distanza tra i simboli `dma_async_device_register` e `dmaenginem_async_device_register` passa da 1.076 a 1.088 byte. Non è un conteggio di istruzioni eseguite.

## Riproduzione

Usare un checkout completo del solo ramo sperimentale, Python 3.11 o successivo con pexpect, e2fsprogs, kmod, tool di compilazione Linux e gli ingressi locali del banco r4. `LAB` è la directory `out/` già verificata. La build usa le sorgenti Linux 6.12.119 di `r4-root-md/lcd-lab/source` comprensive delle correzioni MD r4, il file `r4-root-md/kernel/.config` del guest, la toolchain Bootlin e gli strumenti Bison e M4 di quel banco. Non serve una compilazione LCD per eseguire il replay. Conservare artefatti, log e immagini fuori da Git. In una finestra di calcolo libera, dalla radice del checkout,

```bash
set -eu
umask 077
T=tools/async-tx-dma/md
D="$PWD/out/xor-md"
mkdir -p "$D"
for mode in OFF ON; do
    JOBS=2 bash "$T/build.sh" "$LAB" "$D" "$mode" >"$D/$mode.log" 2>&1
    python3 -B "$T/matrix.py" "$LAB" "$D" "$mode"
done
bash "$T/rescue.sh" "$LAB" "$D"
python3 -B "$T/summary.py" "$D" > "$D/report.json"
```

Per riprendere da un caso usare gli identificativi della matrice storica come argomenti aggiuntivi, ad esempio `python3 -B "$T/matrix.py" "$LAB" "$D" ON raid5-3 raid6-4`. Ogni caso riparte da immagini pulite e rifiuta di sovrascrivere una ricevuta positiva. Il confronto richiede tutte le ricevute, log integri, profili coerenti e digest dei dati uguali. Il controllo rescue è indicato separatamente se manca. Per confrontare i digest delle console occorrono i log privati della singola campagna.

## Confine e controlli

- Il profilo ARM926 precedente ha `DMADEVICES` spento. Abilitandolo su entrambe le configurazioni, la presenza di OF consente a `DMA_OF` di selezionare `DMA_ENGINE`. Il confronto rifiuta variazioni ulteriori fra OFF e ON dopo `olddefconfig`. Vengono controllati anche i due header generati e gli import di `async_tx.ko`.
- Nel guest mancano il provider `MV_XOR`, `DMA_ENGINE_RAID` e la commutazione di canale. Nel ramo ON di `include/linux/dmaengine.h` questa combinazione cerca `DMA_ASYNC_TX`. Sul profilo Kirkwood la ricerca con `ASYNC_TX_ENABLE_CHANNEL_SWITCH` usa il tipo richiesto. Con il flag OFF la ricerca ordinaria restituisce NULL. Dipendenze precedenti compatibili possono seguire un altro percorso. L'assenza di canali viene controllata in sysfs prima e dopo il carico. Non ci sono sonde per contare le chiamate intermedie.
- Il runner riusa definizione dei moduli, funzioni di salute e attesa, shell e dischi MBR di [test-native-raid-modes-qemu.py](../../../buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py). `candidate.ext4` r4 è il disco di sistema in snapshot. Gli undici moduli e gli indici generati con depmod sono su una nuova immagine separata, in sola lettura. Il runner verifica i digest nel guest e il caricamento delle dipendenze pertinenti. Due alberi con lo stesso suffisso di release hanno staging e SHA separati. La release non prova l'intercambiabilità.
- Le dodici geometrie e i metadata provengono dalla [matrice 6.12.119](../../../docs/evidence/v1.91-rc1/storage-concurrency-data/arm926-6.12.119.tsv). I dischi virtuali sacrificabili sono da 32 MiB. Si esegue un boot per caso. Il numero di comandi e il traffico del journal possono differire dalla matrice storica. Non si confrontano tempi né prestazioni.
- Prima della creazione ext4, la scrittura diretta di 384 KiB dall'offset zero copre esattamente tre stripe dati da 128 KiB o due da 192 KiB in parità con chunk da 64 KiB. Segue una sovrascrittura di 4 KiB al secondo blocco. Entrambe hanno digest atteso ricostruito sull'host, fsync e rilettura diretta. Si verifica la copertura logica degli intervalli. Aggregazione interna, letture parziali e selezione di algoritmi MD restano ignote.
- Su ext4 si verificano 4 MiB con pagine numerate, aggiornamento della pagina 17, rilettura diretta, e2fsck, arresto, riassemblaggio MD in sola lettura e digest dopo rimontaggio. Su livelli ridondanti si richiedono completamento del check e zero mismatch. In parità si controllano anche i dati raw prima di ext4. Per RAID5 si rimuove un membro, per RAID6 due. Il digest in modalità degradata è verificato prima di aggiungere supporti nuovi. Si richiedono ritorno a zero membri degradati, stato in_sync, scritture sulle nuove partizioni, letture di check sui membri correnti e nuovo digest. I settori sono unità da 512 B e possono includere metadata.
- La regressione rescue usa [il runner ufficiale](../../../buildroot/full-system/test-usb-release-rescue-qemu.py) e due copie sacrificiali delle immagini storiche r3 e r4. Le chiavi sono effimere. Il percorso base verifica installazione e ritorno alla root precedente. La preparazione SWUpdate viene esercitata separatamente con il solo adattamento di laboratorio descritto sotto. Non qualifica il caricamento di un nuovo kernel nel firmware. Il controllo della composizione LCD resta nel dossier della build ARM.

Il riepilogo non contiene chiavi, payload o log seriali. Gli SHA dei log e del volume ext4 dei moduli identificano la singola acquisizione e possono variare. Per la riproducibilità si confrontano i digest di configurazione, zImage, albero dei moduli, dati prima e dopo le sovrascritture e gli esiti funzionali.

Per rigenerare l'estratto della wiki da una copia del rapporto già riconciliato, usare `python3 -B "$T/excerpt.py" "$D/report.json" > "$D/excerpt.json"`. Il campo `source_sha256` identifica il rapporto completo. I digest delle console richiedono l'archivio privato e non certificano la ripetibilità temporale.

## Aggiornamento e ritorno alla root precedente

Il controllo indipendente del meccanismo storico utilizza un kernel di soccorso ARM926 6.12.119, immagini r3/r4 attestate e copie temporanee della USB con tabelle GPT e p2. Non trasferisce alcun modulo OFF o ON nella root r4. Il runner base senza preparazione SWUpdate ha superato installazione, rilettura di p1, ritorno a r3 e confronto dell'intero disco. Il kernel NOR rimane fuori dal perimetro.

Il primo tentativo di aggiungere la preparazione SWUpdate al runner storico senza adattamenti si è fermato al montaggio di p2 su `/newroot/state`, perché la root r3 esatta usa `/var/lib/revival-state`. È un'incompatibilità della fixture. La prova non aveva raggiunto l'installazione. La [variante di laboratorio](rescue-r4.patch) riprende il banco r4 e si applica senza fuzz a una copia temporanea. Usa il mountpoint della root reale, chiavi pubbliche di prova su p2 e strumenti in tmpfs. Toglie il bundle già preparato solo dalla copia usa e getta per il preflight e richiede il formato Samba 2 per entrambe le immagini.

`rescue.sh` richiama prima il runner originale, poi la variante. L'ingresso `out/` deve conservare i kit di soccorso r4 e le due immagini i cui digest sono fissati nello script. Alla chiusura del test le immagini di lavoro vengono eliminate. Un errore lascia i log nella directory riservata e impedisce l'emissione della ricevuta positiva. Per annullare gli esperimenti basta non riutilizzare i relativi output. Il riscontro fisico, l'installazione di una coppia kernel/moduli nuova e il recupero del NAS richiedono un mandato separato.

Le due prove sono concluse. Anche il secondo percorso ha verificato la preparazione SWUpdate, il rifiuto della firma errata, il formato Samba 2/2, l'installazione e il rollback con disco identico all'originale. I digest delle due esecuzioni sono in `rescue` nel rapporto. I due percorsi condividono il kernel di soccorso e non costituiscono un confronto prestazionale.
