# Dashboard sperimentale 1.91

La proposta sul ramo `experimental/dashboard-191` riunisce informazioni già pubblicate dal NAS. Il primo accesso mantiene sette risorse statiche e una richiesta di telemetria. La prima prova fa riferimento a `a20428d`, basato su [candidata 96](p4.md) a `fae71d4`. Le immagini e i tempi di attività rappresentano un NAS simulato. Il ramo non è installato sul TS-419P+. Vedi anche [il modello locale e le baie](#cosa-sa-il-browser-dopo-il-primo-accesso).

[Prima](evidence/dashboard/console-v1/base.png) · [Panoramica](evidence/dashboard/console-v1/home.png) · [Telefono](evidence/dashboard/console-v1/mobile.png) · [Volumi](evidence/dashboard/console-v1/volumes.png) · [File](evidence/dashboard/console-v1/files.png) · [Permessi](evidence/dashboard/console-v1/rights.png) · [Pianificazione](evidence/dashboard/console-v1/schedule.png)

![Panoramica con frontale interattivo, capacità e attività](evidence/dashboard/console-v1/home.png)

## Come orientarsi

La lente e Ctrl K cercano fra le pagine del ruolo corrente. Da 1320 pixel il menu si apre nella barra, nelle finestre intermedie rimane a lato. Sul telefono si usa Menu. Console conserva tema, password, uscita e alimentazione quando ammessi. Il tema predefinito è scuro, la scelta salvata ha precedenza.

* **Dischi e volumi** riunisce panoramica, SMART, gestione RAID, manutenzione ed eventi. Una baia attestata apre il dettaglio. Sul produttore nativo il primo campione riporta i dischi senza numero fisico. Una visita alla pagina dei volumi consente di riusare i numeri SATA dell'inventario già letto, se identità e porta coincidono. La sigla ataN non basta. Selezionare un volume evidenzia i membri e mostra le dipendenze disponibili. Le azioni restano soggette ai piani del controller.
* **Esplora file** offre griglia, elenco, percorso, filtro e cestino per voce con conferma definitiva. Si possono eliminare cartelle vuote. Il filtro opera sulle voci già caricate. Altri dischi usa l'ultima lettura amministrativa, con orario. Non identifica con certezza il trasporto USB o eSATA. Restano navigabili solo le radici autorizzate sotto Dati.
* **Permessi per cartella** incrocia persona, gruppi e regole SMB dei percorsi superiori. L'accesso finale dipende dal protocollo e dai permessi del filesystem. NFS usa la politica per client.
* **Rete** separa traffico totale e singole interfacce sui campioni già raccolti. **Hardware** genera sul PC un JSON di valori selezionati con anteprima. I log filtrati hanno un'esportazione separata e possono contenere dati personali. **Aggiornamenti** distingue le immagini di sistema dal ritorno di un'applicazione.
* **Download Station** conserva l'avvio automatico e l'importazione selettiva. Non cambia il motore BitTorrent. I dettagli delle porte aMule restano nella pagina distribuita con l'app.

## Quali limiti sono emersi?

Nella prova della terza baia il disco libero è riconosciuto, selezionato in SMART e ispezionabile. Con il RAID1 esistente il controller simulato restituisce `existing_data_policy` per `single-ext4`. Questa preparazione non registra un volume indipendente. La creazione aggiuntiva di un array richiede almeno due candidati. Non smontare Dati per tentare di aggirare il vincolo. I test delle condivisioni sono separati e riguardano il primario.

Il registro aiuta a collegare dischi, partizioni, array, UUID e volumi. La telemetria aggiunge mount, spazio e dipendenze. Il browser non può dedurre dal solo mount una radice apribile, un diritto effettivo o un percorso multivolume per le applicazioni. Non c'è sincronizzazione istantanea fra sessioni. Prima di ampliare il contratto servono prove di isolamento, sostituzione del disco, revoca, riavvio e ritorno.

Per il dettaglio del ramo consultare nel repository [il confronto dei 24 punti](https://github.com/LoreXaI/Revival-OS/blob/experimental/dashboard-191/docs/dashboard-audit-191.md) e [l'inventario delle pagine](https://github.com/LoreXaI/Revival-OS/blob/experimental/dashboard-191/docs/dashboard-inventory-191.md). I percorsi locali sono `docs/dashboard-audit-191.md`, `docs/dashboard-inventory-191.md` e i dossier `dashboard-storage-191`, `dashboard-files-191`, `dashboard-rights-191` e `dashboard-report-191` nella stessa directory. I collegamenti al ramo richiedono la sua pubblicazione.

## Quanto costa il primo accesso?

Chromium su loopback, sessione amministrativa sintetica, pacchetti e Media abilitati. Somma delle dimensioni su disco dei file richiesti, prima di compressione e intestazioni. Nessun aggiornamento manuale incluso nel primo accesso.

| Misura | Base 96 | Proposta |
| --- | ---: | ---: |
| Risorse statiche iniziali | 7 | 7 |
| Byte iniziali | 204 419 | 202 480 |
| GET sessione, ruolo, telemetria | 1 + 1 + 1 | 1 + 1 + 1 |
| Byte di tutti gli asset generati | 743 299 | 813 138 |

Le tabelle SMART e lo storico vengono caricati con il modulo storage esistente. Lo stile delle operazioni RAID segue il relativo foglio differito. Il primo ingresso risparmia 1 939 byte. L'insieme dei file cresce di 69 839 byte. Il browser conserva al massimo 25 campioni in cinque minuti per i nuovi grafici. La sequenza si interrompe con campioni non confrontabili. Nessun timer aggiuntivo per i grafici. Le misure non quantificano CPU a riposo, risvegli fisici o latenza sul NAS.

## Valutazione delle schermate

Sono state confrontate la barra orizzontale e quella laterale sulla stessa coppia di dischi. La lettura indipendente ha preferito la barra orizzontale sui monitor larghi. La vista unisce elenco e comandi di A, spazio disponibile e azione principale di B, selezione con dettaglio di C e palette, frontale e tipografia di D. Il tetto e il fianco condividono la proiezione. Sotto i 1320 pixel il menu laterale conserva spazio per le etichette.

| Viste | Giudizio dopo il confronto |
|---|---|
| Accesso, Console e Panoramica | Il contrasto caldo porta lo sguardo al volume. Il grafico usa l'intervallo osservato. Manca un nome macchina affidabile nella prima risposta. Sul telefono l'avviso precede il frontale. |
| Volumi, SMART e Gestione RAID | La selezione collega i membri al volume. I numeri di porta restano distinti dalle baie. Le tabelle tecniche più larghe richiedono scorrimento. |
| Manutenzione, eventi, energia e protezione | Soglie e rinvii sono leggibili separatamente. La pianificazione per compito riduce il peso dei moduli lunghi. Gli identificativi delle soglie specifiche restano laboriosi. |
| File, permessi, utenti Linux e Samba | La griglia favorisce il riconoscimento, l'elenco confronta dimensioni e date. La vista per persona dà una lettura trasversale. Le aree private richiedono ancora un passaggio dedicato. |
| Traffico, IPv4, HTTPS, SSH e SFTP | I controlli delle prove sono separati da stato e certificati. La tabella di rete resta densa sul telefono. Il percorso SFTP è testuale. |
| Download, Media e servizi | Coda e catalogo hanno azioni contestuali. La tabella torrent resta più densa delle altre viste. Le impostazioni di rete, banda e indicizzazione hanno gruppi distinti. |
| Hardware, configurazioni, identità, ventola e LCD | Le sezioni del catalogo sono selezionabili per intero. I moduli brevi lasciano spazio libero su monitor larghi. Comando ventola e risposta del PIC restano da esporre. |
| Log, aggiornamenti e pacchetti | Il filtro precede l'estratto. L'identità delle immagini aiuta il confronto, ma i prefissi non descrivono da soli la composizione del firmware. |

## Prove e riproduzione

[Risultati](evidence/dashboard/console-v1/results.json) · [Manifesto dei sorgenti e delle schermate](evidence/dashboard/console-v1/manifest.json) · [Impronte](evidence/dashboard/console-v1/SHA256SUMS.txt)

Da `ui/phase4` con Python 3, Firefox e geckodriver disponibili, Playwright Python con Chromium per la comparativa. Usare directory di destinazione nuove. Per confrontare la base generare i suoi asset in un checkout separato di `fae71d4` con lo stesso comando, poi usare lo stesso test-console.py del ramo su quella directory. La variabile CHROMIUM permette di indicare l'eseguibile.

```sh
out=$(mktemp -d)
python3 -B dashboard_assets.py 1 1 "$out/public"
python3 -B test-console.py "$out/public" "$out/review"
python3 -B test-settings.py --public "$out/public" --screenshots "$out/firefox"
for test in dashboard-polling login files share-permissions storage-bays storage-counters
do
    python3 -B "test-$test.py" || exit 1
done
```

Le 34 viste esplicite sono state aperte a 1440, 390 e 320 pixel CSS. I test coprono clic, tastiera, primo accesso senza baia, associazione SATA dopo la visita a Storage, menu, revoca, ruoli e letture sospese. Le prove su dati sintetici non dimostrano l'esecuzione di ogni combinazione del broker. La compilazione con `sh build.sh "$out/native" "$ARM_CC"` e `python3 -B test.py "$out/native" --emulator "$QEMU_ARM"` ha verificato telemetria, IPC e viewer su host e singoli eseguibili ARMv5. Restano aperti guest ARM926 completo e confronto fisico con servizi attivi. Per il ritorno rigenerare tutti gli asset dal riferimento base. Non mescolare shell e moduli di revisioni diverse.

## Cosa sa il browser dopo il primo accesso?

**Revisione del ramo `17a4170`, prima dell'integrazione.** La Panoramica usa la telemetria già ricevuta. Alla prima visita che richiede l'inventario, Volumi o Gestione RAID aggiungono le informazioni riservate all'amministratore. SMART e Panoramica possono quindi distinguere le porte SATA. Esplora file può mostrare l'ora e i dischi esterni dell'ultimo inventario. Le radici autorizzate restano quelle di `/api/files`.

[Volume aggiuntivo](evidence/dashboard/resources-v1/archivio-1280.png) · [Sul telefono](evidence/dashboard/resources-v1/archivio-320.png) · [Prove](evidence/dashboard/resources-v1/results.json) · [Fonti](evidence/dashboard/resources-v1/manifest.json) · [Impronte](evidence/dashboard/resources-v1/SHA256SUMS.txt)

| Fonte | Identità e durata | Quando manca un dato |
|---|---|---|
| `observedStorage` | Una base per campione con tempo locale di ricezione, uptime NAS e uptime salute. Salute utilizzabile entro 330 s. | Nessuna associazione SMART da nome Linux, modello o ruolo MD. |
| Inventario amministrativo | Una risposta intera per revisione e istante di ricezione. La topologia dinamica vale meno di due periodi di telemetria, 30 s. La politica di lettura del recupero rimane separata. | Nessun precaricamento. Gli elementi riservati decadono con il ruolo o la sessione, il rifiuto della lettura e l'invalidazione dell'inventario. Un regresso dell'uptime scarta la copia. |
| `resourceSlots` e `bayModel` | L'identità SMART univoca e la stessa porta ATA permettono di riusare il numero SATA dopo i 30 s. Un conflitto di collegamento invalida l'associazione fino al prossimo inventario. | Un'assenza di identità non dimostra lo scambio di due dischi. La telemetria ordinaria non espone il codice dell'inserimento né l'ID del boot. Un riavvio a uptime già superiore al precedente non è distinguibile con questo confronto. |
| `storage_protection.volumes` | Schema, generazione valutata, uptime della valutazione. Per l'arricchimento si richiedono età entro 330 s incluso il tempo nel browser e telemetria ricevuta da non oltre 31 s. | Sono soglie di presentazione prudenti. Una decisione ancora valida nel NAS può essere più vecchia. Nessuna sonda per aggiornarla. |

Il limite di `finish_response` è 8 192 byte, compreso il caso di uguaglianza. La fixture usa serializzazione compatta ASCII e riempimento sintetico. La seconda versione da 7 996 byte perde `smart_identity` e `sata_port` su tutti i dischi. Anche con la stessa revisione rimpiazza la prima. Il registro resta visibile. Se la telemetria dichiara posizioni fisiche, si mantengono le posizioni senza trasferire membri MD o comandi verso dischi privi di corrispondenza. Il test riproduce le risposte nel browser. Non esegue il serializzatore C.

### Perché Archivio mostra solo una percentuale?

`mounted_filesystems()` osserva esplicitamente `/` e `/srv/revival/data`. Per Dati le misure in byte richiedono il mount e la sorgente giusti. La protezione usa il nome kernel `md0`, il mount usa `/dev/md0`. La vecchia fixture usava il prefisso in entrambe le fonti e mascherava la perdita dei servizi associati.

Per un volume aggiuntivo la vista incrocia ID del registro, UUID MD univoco, percorso `/srv/revival/volumes/<id>`, array montato, punto di mount attestato, dispositivo e valutazione delle protezioni. Con due soli mount in telemetria, Archivio mostra 61% occupato, sola lettura e Revival Media. La percentuale non consente di calcolare i byte liberi. La visualizzazione non concede diritti sulle cartelle. Un dato assente, ambiguo o scaduto toglie l'arricchimento interessato. Un recupero può indicare l'accesso riportato per il percorso univoco anche prima di conoscere i membri. Registro e protezione non hanno una revisione atomica comune. Il riciclo contemporaneo di percorso e device fra due letture resta un limite.

### Cosa dimostra la ricerca sulle baie del TS-419P+?

La scheda del banco è **QU43 V1.3, 88F6282 A0** secondo [archivio HW1 di main](https://github.com/LoreXaI/Revival-OS/blob/6e617046795c67d2855106d51abc57a8c45a60d4/wiki/docs/testing/archivio-hw1.md). Il backplane ha una revisione propria, ancora ignota. La [documentazione Debian sulla seriale](https://www.cyrius.com/debian/kirkwood/qnap/ts-41x/serial/) riporta QU43 V1.3 anche sul modello rack. Una chiave basata sulla sola serigrafia confonderebbe varianti con LED diversi.

| Porta 7042 in sysfs | Osservazioni Revival | Host QTS 2.6.33 → 3.4.6 atteso | Posizione logica dedotta | GPIO errore desktop per quel comando | Vassoio fisico |
|---|---|---|---|---|---|
| 1 | Presente, identità verificata | 2 → 0 | HDD1 | 49 | Da qualificare |
| 2 | Presente, identità verificata | 3 → 1 | HDD2 | 48 | Da qualificare |
| 3 | Canale disponibile | 4 → 2 | HDD3 | 47 | Da qualificare |
| 4 | Canale disponibile | 5 → 3 | HDD4 | 46 | Da qualificare |

**Provato nelle acquisizioni.** SATA r4 e BAY-01 conservano due dischi su `ata1` e `ata2` del 7042. Il riscontro di `4ea6c1b` verifica due porte e due identità. Il ricordo di due guasti in baia 3 non identifica i dischi. Il turno 85 conferma quattro porte PCI e due SoC senza dischi nel relativo controllo. Il 94 conferma la stessa topologia con SATA-01B. Il 96 conferma i due membri RAID. Il DTB H3-01B della 96 identifica la famiglia TS419. MPP15/16 riguardano il SATA integrato. Mancano nel DTB la revisione del backplane e una permutazione dei vassoi.

**Provato nel software.** Linux 6.12.119 assegna l'indice nel controller in `libata-core.c` e pubblica `port_no + 1` in `libata-transport.c`. Il percorso di `storage-layout.c` controlla il 7042 gestito da `sata_mv` ed esclude USB. Riusa `display.json` per l'identità di inserimento, verifica `diskseq` e pubblica la chiave derivata dal WWID quando unica. `revival-storage-health` espone l'identità, `ata_port` globale e `bay: null`. Il BDF PCI e gli indici ATA globali possono variare tra kernel.

* Nel kernel QTS 2.6.33.2 della NOR, base 0xc0008000, la tabella all'offset 0x1edcd4 manda gli host 2–5 al ramo 0x1edd0c che sottrae due. Il percorso nominale inizializza prima i due canali integrati. Il salto 6282 in `set_hd_error_led_on` usa la tabella 0x1ce258 indicizzata per numero LED meno uno. Le quattro destinazioni 0x1ce2e0, 0x1ce268, 0x1ce2f8, 0x1ce2c8 selezionano 49, 48, 47, 46. La lettura in ordine di disassemblato 48, 46, 49, 47 era errata.
* Nel GPL QNAP 3.4.6, `drivers/ata/sata_mv.c` 4692–4700 registra PCI prima della piattaforma. `drivers/scsi/sd.c` 3207–3232 assegna gli host 0–3 ai quattro indici e 4–5 a eSATA. `drivers/qnap/pic-arm.c` 159–210 distingue il codice rack 1 con GPIO 46–49 dal percorso desktop 49–46 attivo basso. Il kernel QTS 4.2.5 conferma le due tabelle LED a 0x1acbe8 e 0x1acb7c e il nuovo ordine host a 0x1bcd28. Questi sono LED di errore. L'attività SATA è distinta.
* Il [log Debian P+](https://www.mail-archive.com/debian-arm@lists.debian.org/msg22093.html) mostra host 0–3 PCI e 4–5 SoC. Il [porting TS41x](https://github.com/torvalds/linux/blob/v3.12/arch/arm/mach-kirkwood/ts41x-setup.c#L93-L117) annota i pin nella configurazione MPP. Per l'ordine dei comandi prevale il codice eseguibile QNAP. La [tabella dei modelli](https://www.cyrius.com/debian/kirkwood/qnap/) distingue P con 6281 da P+ e P II con 6282. Il [riscontro sul P II](https://aphnetworks.com/reviews/qnap_ts_419p_ii/2) corrobora la divisione dei controller. Nessuno di questi precedenti attesta il cablaggio di questo esemplare.

**Deduzione e decisione.** Con inizializzazione ordinaria, porte registrate in ordine e nessun host interposto, i due percorsi QTS convergono sull'ordine logico 1–4. Resta indeterminata la catena porta → connettore → vassoio → LED fisico. Per qualificare una tabella statica serve una fonte che leghi tutti e quattro i canali a frontale e backplane dello stesso modello e revisione, oltre a un'identificazione attendibile del profilo in uso. Il raccordo locale può riusare l'inventario dopo la visita a Storage. Al primo ingresso, o con la risposta compatta, manca il numero relativo al controller. Nessuna conversione automatica da `ataN`, ruolo MD o `sdX`. Nessun cambio del backend, accesso al NAS o azionamento dei LED.

### Come verificare questa revisione?

Usare i comandi della prova precedente sul commit `17a4170`, aggiungendo `python3 -B test-storage-bays.py --screenshots "$out/baie"`. Il manifesto riporta i riferimenti delle acquisizioni e i limiti di replica privata. Da questa cartella degli allegati eseguire `sha256sum -c SHA256SUMS.txt`. Per tornare allo stato precedente rigenerare insieme gli asset di `4cb4814`. Nessuna migrazione di dati.

Il primo carico passa da 202 480 a 203 310 byte in sette asset, sotto il limite di 204 800. Tutti gli asset passano da 813 138 a 818 058 byte. Le prove locali conservano la cadenza e una sola lettura dell'inventario nel percorso Panoramica → Volumi → Panoramica → SMART. Nelle immagini da 320 e 1 280 pixel la percentuale resta accanto alla barra. Il dettaglio separa età della valutazione e servizi. Lo stato RAID regolare può convivere con un filesystem in sola lettura. Resta da misurare il comportamento sul sistema completo e il costo sul NAS contro la candidata 96.
