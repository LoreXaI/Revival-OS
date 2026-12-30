# Dashboard candidata 1.91

La dashboard integrata nei sorgenti `candidate/1.91` da [`experimental/dashboard-191`](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58) riunisce informazioni già pubblicate dal NAS. Il primo accesso mantiene sette risorse statiche e una richiesta di telemetria. La prima prova fa riferimento a `a20428d`, basato su [candidata 96](p4.md) a `fae71d4`. Le immagini e i tempi di attività rappresentano un NAS simulato. La nuova dashboard non è installata sul TS-419P+. [Identifica disco e guida ai LED](#come-identificare-un-disco-e-verificare-i-led). Vedi anche [il modello locale e le baie](#cosa-sa-il-browser-dopo-il-primo-accesso).

[Prima](evidence/dashboard/console-v1/base.png) · [Panoramica](evidence/dashboard/console-v1/home.png) · [Telefono](evidence/dashboard/console-v1/mobile.png) · [Volumi](evidence/dashboard/console-v1/volumes.png) · [File](evidence/dashboard/console-v1/files.png) · [Permessi](evidence/dashboard/console-v1/rights.png) · [Pianificazione](evidence/dashboard/console-v1/schedule.png)

![Panoramica con frontale interattivo, capacità e attività](evidence/dashboard/console-v1/home.png)

## Come orientarsi

La lente e Ctrl K cercano fra le pagine del ruolo corrente. Da 1320 pixel il menu si apre nella barra, nelle finestre intermedie rimane a lato. Sul telefono si usa Menu. Console conserva tema, password, uscita e alimentazione quando ammessi. Il tema predefinito è scuro, la scelta salvata ha precedenza.

* **Dischi e volumi** riunisce panoramica, SMART, gestione RAID, manutenzione ed eventi. Una baia attestata apre il dettaglio. Sul produttore nativo il primo campione riporta i dischi senza numero fisico. Una visita alla pagina dei volumi consente di riusare i numeri SATA dell'inventario già letto, se identità e porta coincidono. La sigla ataN non basta. Selezionare un volume evidenzia i membri e mostra le dipendenze disponibili. Le azioni restano soggette ai piani del controller.
* **Esplora file** offre griglia, elenco, percorso, filtro e cestino per voce con conferma definitiva. Si possono eliminare cartelle vuote. Il filtro opera sulle voci già caricate. Altri dischi usa l'ultima lettura amministrativa, con orario. Non identifica con certezza il trasporto USB o eSATA. Restano navigabili solo le radici autorizzate sotto Dati.
* **Permessi per cartella** incrocia persona, gruppi e regole SMB dei percorsi superiori. L'accesso finale dipende dal protocollo e dai permessi del filesystem. NFS usa la politica per client.
* **Rete** separa traffico totale e singole interfacce sui campioni già raccolti. **Hardware** genera sul PC un JSON di valori selezionati con anteprima. I log filtrati hanno un'esportazione separata e possono contenere dati personali. **Aggiornamenti** distingue le immagini di sistema dal ritorno di un'applicazione.
* **Download Station** conserva l'avvio automatico e l'importazione selettiva. La [modifica delle richieste dei magnet](rtorrent.md#richieste-dei-magnet-nella-candidata-191) è stata integrata successivamente nella libreria di rTorrent. I dettagli delle porte aMule restano nella pagina distribuita con l'app.

## Quali limiti sono emersi?

Nella prova della terza baia il disco libero è riconosciuto, selezionato in SMART e ispezionabile. Con il RAID1 esistente il controller simulato restituisce `existing_data_policy` per `single-ext4`. Questa preparazione non registra un volume indipendente. La creazione aggiuntiva di un array richiede almeno due candidati. Non smontare Dati per tentare di aggirare il vincolo. I test delle condivisioni sono separati e riguardano il primario.

Il registro aiuta a collegare dischi, partizioni, array, UUID e volumi. La telemetria aggiunge mount, spazio e dipendenze. Il browser non può dedurre dal solo mount una radice apribile, un diritto effettivo o un percorso multivolume per le applicazioni. Non c'è sincronizzazione istantanea fra sessioni. Prima di ampliare il contratto servono prove di isolamento, sostituzione del disco, revoca, riavvio e ritorno.

Per il dettaglio del ramo consultare nel repository [il confronto dei 24 punti](https://github.com/LoreXaI/Revival-OS/blob/2d94409a38f9999394d4b56b8c815c400da238a5/docs/dashboard-audit-191.md) e [l'inventario delle pagine](https://github.com/LoreXaI/Revival-OS/blob/2d94409a38f9999394d4b56b8c815c400da238a5/docs/dashboard-inventory-191.md). I percorsi locali sono `docs/dashboard-audit-191.md`, `docs/dashboard-inventory-191.md` e i dossier `dashboard-storage-191`, `dashboard-files-191`, `dashboard-rights-191` e `dashboard-report-191` nella stessa directory.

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

## Come identificare un disco e verificare i LED?

**Prima versione, codice `8b29e06`.** Il pulsante apriva la registrazione di un collaudo. Chi voleva individuare un disco si trovava davanti a una richiesta di file. Nella revisione successiva il lettore di registrazioni si trova solo in **Dettagli RAID e filesystem → Verifica baie**.

[Disco selezionato](evidence/dashboard/identify-v1/identify.png) · [Guida a 320 pixel](evidence/dashboard/identify-v1/empty.png) · [Risultati](evidence/dashboard/identify-v1/results.json) · [Manifesto](evidence/dashboard/identify-v1/manifest.json) · [Impronte](evidence/dashboard/identify-v1/SHA256SUMS.txt)

### Quale comportamento è previsto dopo la qualifica?

**Candidata 1.91, codice a2618a8.** Il comando richiede una sessione amministrativa nativa, un RAID1 primario montato e una porta qualificata sull’esemplare QU43 V1.3. Il profilo generico resta spento. La [prova fisica](#si-puo-fare-lampeggiare-il-verde-leggendo-un-disco-in-rotazione) riguarda il ritmo e la posizione delle spie. La qualifica del comando completo su p1 comprende anche il percorso HTTPS e la verifica dei tempi reali.

[Disco attivo](evidence/dashboard/identify-v2/active.png) · [Conferma in standby](evidence/dashboard/identify-v2/standby.png) · [Esiti](evidence/dashboard/identify-v2/results.json) · [Manifesto](evidence/dashboard/identify-v2/manifest.json) · [Impronte](evidence/dashboard/identify-v2/SHA256SUMS.txt)

| Stato al momento del comando | Comportamento previsto |
| --- | --- |
| Disco attivo, identità e porta confermate | Un clic avvia la sequenza. Il frontale evidenzia la spia durante la richiesta. L’animazione indica l’attesa della risposta, senza misurare gli istanti dei singoli lampi. |
| Disco in standby | Prima di qualsiasi lettura mostrare «Identificare questo disco potrebbe risvegliarlo. Vuoi continuare?». Procedere solo con **Identifica disco**. **Annulla** lascia il disco a riposo. |
| Vano vuoto confermato | Mostrare la posizione sul frontale. Nessuna lettura e nessun lampeggio. |
| Stato energetico incerto, identità cambiata o posizione ambigua | Sospendere la richiesta e spiegare quale informazione manca. Un disco non rilevato non dimostra che il vano sia vuoto. |

Il browser usa la stessa risposta storage e la telemetria già ricevuta. Se il budget JSON impone di eliminare le identità, sparisce anche la capacità. Il POST `/api/storage-layout?action=identify` porta solo revisione, identità del disco e consenso al risveglio. Una sostituzione invalida la scelta. Il servizio ricontrolla il membro, la protezione, lo stato termico e l’alimentazione ATA. Un passaggio in standby richiede conferma anche se la pagina mostrava ancora il disco attivo.

Il processo esegue al massimo otto letture dirette da 4 KiB a distanza nominale di 100 ms sulla terza partizione di un solo membro. Un risveglio autorizzato può aggiungere 4 KiB. Limite tra gli avvii di 15 s, stato temporaneo in RAM. Chiudere la pagina lascia terminare il comando delimitato dal server. Nessun servizio residente, nuova richiesta periodica o intervento sulla NOR.

Per una p1 dedicata, solo dopo riscontro visivo concorde sulla singola unità, `REVIVAL_IDENTIFY_PORTS` in fase di installazione storage ammette `1`, `2` o `1,2`. Verificare in immagine il profilo `/etc/revival/storage-identify` root:root 0600 e il marcatore LCD A125. La maschera compilata limita il profilo. Escludere il profilo dai modelli condivisi. Per ritirare la funzione ricostruire senza variabile e senza profilo oppure rientrare alla p1 precedente.

Riprodurre con `test-identify.py` accanto al sorgente C e con `test-console.py` sugli asset generati. Le prove in memoria simulano gli interblocchi e il browser usa risposte sintetiche. Restano da verificare sul firmware completo il comando ATA, la concorrenza, il risveglio e la latenza del broker.

Il pilotaggio dei LED rossi è rinviato a una futura revisione della gestione hardware e degli allarmi. La guida manuale rimane disponibile per il laboratorio. La qualifica della dashboard prosegue senza interventi sulla NOR.

### Si può fare lampeggiare il verde leggendo un disco in rotazione?

Una lettura diretta su un membro può generare attività visibile. Leggere il volume MD lascerebbe al RAID la scelta del membro. La cache del disco, la temporizzazione dell'indicatore e il traffico concorrente rendono incerto il risultato visivo. `O_DIRECT` evita la cache delle pagine del sistema operativo. Può spostare il termine dello standby o risvegliare il disco. Anche dopo una verifica ATA riuscita il firmware può cambiare stato prima della lettura. Per questo la prova controllata resta esterna alla dashboard e alla p1. Un vincolo assoluto di zero risvegli esclude la prova attiva.

**Prove fisiche interrotte prima delle letture.** B ha registrato `HOLD power` in entrambi i turni. La sequenza richiede che entrambe le conferme siano recenti entro 1,20 s alla partenza e restino sotto 15 s a ogni bordo. Nessun impulso, nessuna porta qualificata. RAID, servizi, protezioni e termica regolari ai controlli finali. Le [ricevute ridotte](evidence/dashboard/identify-v2/results.json) conservano separati i risultati del browser e quelli del NAS.

| Turno | Attesa prevista | Intervallo osservato da B | Età del campione al ricontrollo finale | Dischi |
| --- | ---: | ---: | ---: | --- |
| Primo | 31 s | 31,593 s | 31,20 s | Entrambi in rotazione |
| R2 | 75 s | 76,354 s | 11,00 s | Entrambi in rotazione |

Le due osservazioni finali non ricostruiscono le età durante l’attesa. Il secondo esito lascia aperta la causa. L’operatore ha sospeso la qualifica fino alla revisione del protocollo. Nessun rilievo successivo delle cache è stato avviato.

**Come osservare il banco.** Solo durante una finestra concordata con B e guardiano presente, guardare da sinistra a destra le quattro spie verdi. Annotare la posizione per ciascuno dei tre gruppi di lampi, senza consultare prima l'ordine atteso. Segnalare subito attività durante le pause, più spie o un risultato incerto. Lasciare tutti i dischi inseriti. Nessuna prova si avvia aprendo questa pagina.

**Come leggere il risultato.** Dopo i controlli finali di B, aprire il JSON privato prodotto da `led.py` con **Apri file della prova**. Occorrono l'inventario già consultato e le due identità SMART coerenti con le rispettive porte. Il confronto non certifica l'autenticità del file. Il browser accetta anche una posizione inattesa, scarta i duplicati e mostra il risultato solo nella finestra. **Riproduci sul frontale** usa il primo e l'ultimo inizio di lettura di ciascun gruppo. I tempi della luce effettiva non sono misurati. La chiusura, il cambio di vista o la sospensione della sessione interrompono il replay. Nessuna scelta di membri, autorizzazione o modifica automatica di `bay`.

**Come controllare la prova.** La [procedura per B](https://github.com/LoreXaI/Revival-OS/blob/8b29e065118d6c5cbf47646b90be5228896f5d58/tools/dashboard-191/sata02/README.md) riprende i bordi temporali e i cinque gruppi di contatori SATA-02, con un nuovo generatore di tre impulsi ancora da qualificare. Ogni impulso comprende 8 letture dirette da 4 KiB, ogni 100 ms. Totale massimo pianificato 96 KiB. Ogni esecuzione del generatore copre un solo impulso sotto concessione separata. Il lock sullo stesso oggetto sysfs MD esclude altre copie del generatore. L'esclusione degli altri carichi resta responsabilità del guardiano. Verificare su entrambi i membri rotazione, identità, generazione, stato del RAID, termica, servizi e protezioni prima e dopo, anche dopo uno stop. Nessun altro impulso se i delta non coincidono, se il disco è fermo o incerto o se il presidio viene meno. Una lettura già entrata nel kernel può superare la scadenza. Nessun automatismo di ripetizione. Non esiste un orchestratore installato sul NAS per questa prova.

### Come verificare i quattro LED rossi?

1. La [tabella QNAP](#cosa-dimostra-la-ricerca-sulle-baie-del-ts-419p) identifica i comandi logici. Il codice GPL desktop indica uscite attive basse. Nella 96 manca una conferma del mux, della proprietà esclusiva, della direzione e del livello al momento dell'uso. La guida permette di annotare osservazioni manuali di un banco indipendente quando disponibile.
2. Partire da frontale in quiete e senza allarmi. Tenere separata questa sessione dalla prova verde. Solo dopo qualifica del driver e del profilo si potrà comandare un singolo LED alla volta, anche con il vano vuoto. In **LED rossi → Annota osservazioni** indicare la posizione vista per ciascun comando HDD, attendendo ogni volta il ripristino. Annotare il risultato prima di chiudere. In caso di segnale doppio, ripetuto, assente o incerto fermarsi. Non trasferire queste posizioni alle porte SATA.
3. Per abilitare il comando servono un proprietario unico del segnale e la verifica del profilo fisico, polarità, mux e stato di partenza. La priorità dell'allarme deve essere garantita dal proprietario, anche durante il lampeggio. Richiesti arresto autonomo con durata massima, ripristino senza cancellare allarmi sopravvenuti, gestione della disconnessione e prova dei guasti prima di qualunque abilitazione. Il browser non può fornire queste garanzie.

### Perché la p1 non comanda i GPIO sulla 96?

Controllati la configurazione effettiva e il DTB H3-01B decompilato, distinti dai frammenti di configurazione sperimentali. Sono presenti GPIOLIB, GPIO_MVEBU e PINCTRL_KIRKWOOD. Mancano NEW_LEDS, GPIO_CDEV, GPIO_SYSFS, ENCLOSURE_SERVICES, OF_OVERLAY, DEBUG_FS e DEVMEM. Il nodo gpio1 a 0x10140 ha 18 linee. Gli offset 14–17 coprono MPP46–49. Il DTB non dichiara un consumatore LED per queste linee. Ciò non garantisce che siano libere. MPP49 offre solo uscita in modo 0 e ha una funzione alternativa PCIe. Richiedere la linea può già modificare il mux, impostare l'uscita può disattivare il blink hardware. L'inizializzazione alta dedotta da U-Boot non è un riscontro in esecuzione.

Linux 6.12.119, `drivers/pinctrl/mvebu/pinctrl-kirkwood.c`, `pinctrl-mvebu.c`, `drivers/pinctrl/pinmux.c` e `drivers/gpio/gpio-mvebu.c` descrivono questi limiti. I moduli sono abilitati senza MODULE_UNLOAD. Un modulo aggiunto alla p1 richiederebbe una qualifica kernel e il riavvio per rimuoverlo. Il PIC del telaio gestisce allarmi generali e ventola. Nessun uso sostitutivo del PIC, accesso diretto ai registri, cambiamento di kernel, DTB o NOR.

### Quali verifiche sono ripetibili?

Usare i comandi della dashboard indicati sopra sul checkout completo di `8b29e06`. In `tools/dashboard-191/sata02` eseguire `python3 -B test-pulse.py` e `python3 -B -m unittest test_led`. La pipeline `python3 -B test_led.py | python3 -B led.py` usa solo dati sintetici con ruoli MD invertiti. Il binario ARM del generatore è stato compilato senza esecuzione. Il collaudo QEMU user-mode riguarda il viewer e la telemetria, non simula i LED. Mancano avvio completo della nuova p1, confronto fisico con la 96, convalida del percorso del guardiano e osservazione dell'operatore. Per rimuovere soltanto la guida rigenerare gli asset di `2d94409`. Per tornare alla UI preintegrazione usare quelli di `fae71d4`. Non occorre migrare dati.

Nella revisione `8b29e06` il primo carico usa 203 300 byte e sette asset. Il codice della guida viaggia nel modulo Storage su richiesta. Nessun polling, processo residente o accesso al disco per la visualizzazione. Nella prima resa il LED verde era poco distinguibile. L'area luminosa più alta e il riflesso lo rendono visibile anche sul frontale ridotto. La guida a 320 pixel conserva i quattro riferimenti su righe separate. La riproduzione rimane distinta dal comando fisico.

Nella revisione `a2618a8` Chromium carica sette asset per 203 680 byte e una sola risposta di telemetria all’apertura. La variazione di 380 byte rispetto alla prima guida è in `settings.css` della base rTorrent. **Identifica disco** si carica con Storage. A 390 px la cornice ambra distingue il vano anche con la spia spenta. Nella vista attiva l’indicazione del LED resta in una riga. In standby il testo precede le due azioni affiancate e il fuoco iniziale va ad **Annulla**. La visibilità del lampo fisico resta da valutare.

Per i 54 controlli in memoria eseguire `python3 -B buildroot/full-system/storage-layout/test-identify.py` con le intestazioni di Jansson disponibili tramite `REVIVAL_IDENTIFY_INCLUDE`. Eseguire anche i test C del CGI e del broker. Il comando simulato verifica il passaggio della risposta di conflitto fino al broker. Il test di Chromium intercetta il POST locale e controlla la richiesta di conferma durante una transizione in standby. I test ARM in modalità utente non coprono il boot, l’aggiornamento e il rientro di una p1 completa.
