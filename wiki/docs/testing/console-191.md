# Dashboard sperimentale 1.91

La proposta sul ramo `experimental/dashboard-191` riunisce informazioni già pubblicate dal NAS. Il primo accesso mantiene sette risorse statiche e una richiesta di telemetria. Il codice di riferimento è `a20428d`, basato su [candidata 96](p4.md) a `fae71d4`. Le immagini e i tempi di attività rappresentano un NAS simulato. Il ramo non è installato sul TS-419P+.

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
