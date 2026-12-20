# Passaggio A → B e scelta della futura candidata

Questo è un piano per una finestra futura. **Nessun cambio durante la chiusura Samba.** [decision.json](decision.json) mantiene esplicitamente aperti il verdetto di B, la ripetibilità e l'autorizzazione tecnica. [plan.py](plan.py) emette solo fogli TSV da completare su una copia di lavoro. Nessun comando di rete o di installazione.

## Prima della finestra

1. Congelare [manifest e immagini di ritorno](../inventory/RECOVERY.md), stack Samba di controllo, binari, GnuTLS, librerie, configurazione, provider richiesto ed effettivo, modalità di firma e cifratura, NAS, client, porte, MD, MTU, frequenza, memoria, termica e servizi. Conservare SHA-256 per ogni artefatto. Distinguere il provider dei READ da quello dei messaggi di controllo. Documentare versioni, byte realmente serviti, byte di fallback, dimensioni dei messaggi, numero di worker, compatibilità, RSS e PSS di ogni worker con frequenza di campionamento. Non classificare il provider dal solo IRQ CESA.
2. Verificare che entrambe le Gigabit siano presenti e che la seconda conservi il suo stato atteso. Confermare quattro baie PCIe 7042, RAID1 completo e idle, stesso DTB, stessa ABI e root. Leggere RX/TX 250/0 µs, una coda RX da 128, MTU 1500 e impronta delle sonde. Nessuna riscrittura automatica. Escludere SATA-01, SIM-07, manutenzioni e carichi concorrenti estranei al piano.
3. Stabilire prima dei confronti offerta e tolleranza su byte, frame, istogramma di taglia, durata, ordine e cache. Usare fixture dedicate, precondizionamento uguale e verifica SHA-256 sullo stesso intervallo. Confrontare anche il prefisso completato al taglio di una prova a tempo. Distinguere freddo e caldo, conservare arresti, retry e prefissi. I dati dei controlli storici C2+C0 rimangono separati.
4. Si propone una fase A/A con almeno sei coppie R0 per carico in ordine bilanciato. Registrare per ogni metrica la massima differenza assoluta interna alle coppie e la risoluzione di misura. Congelare il maggiore dei due valori come soglia di distinguibilità in unità della metrica. Fissare anche le soglie operative di B e le tolleranze del carico, senza allargarle per assorbire rumore. Se la dispersione supera i limiti operativi, sospendere quel confronto. Archiviare gli hash del piano e delle soglie prima della prima alternativa. Le soglie sono proposte da A e richiedono la review comune.

## Immagini e avvii

Ogni ingresso in un kernel diverso vale una transizione, partendo dal C2+C0 di B. Un ritorno al controllo già caricato costa zero. Il recupero vendor e gli avvii intermedi della procedura reale vanno preventivati a parte.

| Passaggio | Domanda | Transizioni aggiuntive |
|---|---|---:|
| C2+C0 → R0 OFF | Quanto cambia togliere C0 sullo stesso stack? Rimisurare il controllo corrente se è comparabile | 1 |
| R0 → ETH-H → R1 | Effetto delle guardie e poi del solo allocatore | 2 |
| R1 → ETH-H → R0 | Conferma a ordine inverso e deriva dei controlli | 2 |
| Solo due avvii disponibili, R0 → R1 partendo da B | Screening congiunto. Un vantaggio resta da disaggregare | 2 totali |
| R1 → R1-hist → R1 | Distribuzione dei turni, costo di compilazione e di cattura. Solo se autorizzato | 2 |
| R1 → R1B → R1 | Contesto valutato una volta per chiamata. Solo se informativo | 2 |
| R0 finale → selezionata OFF | Invarianza con stack fisso e confronto Samba senza altri cambi di driver | 0 o 1 |
| Selezionata → R0 → selezionata | Ripetere confronto Samba sul controllo se il ritmo TX cambia | 0 o 2 |
| Ritorno a r4 storica o al C2+C0 concordato | Recupero o chiusura del banco | 1 se diverso |

Il minimo ordinario di tre avvii separa i due effetti ma lascia confuso l'ordine. Per decidere si propongono cinque transizioni con repliche interne. Le varianti H1–H3, C1, R1B-hist, ETH-T0 e MEM-T0 sono escluse dal piano ordinario. Se cambia la composizione finale delle guardie o la build, ripetere il confronto interessato sull'immagine effettiva.

```sh
python3 plan.py --screen > screening.tsv
python3 plan.py > driver.tsv
# Esempio di piano completo solo se in seguito viene scelta R1 e cambia il ritmo TX
python3 plan.py --selected R1 --tx-shift > interazione.tsv
```

I fogli sono alternativi. Il piano esteso include la parte driver e non va sommato al precedente. Con R1B la sequenza simmetrica aggiunge due transizioni. L'eventuale istogramma e il ritorno alla selezionata restano registri separati. Un indice step ripetuto identifica lo stesso avvio.

## Acquisizione, criteri e arresti

- Per avvio e per carico registrare almeno tre repliche dopo stabilizzazione. Separare upload RX sostenuto, download ricco di ACK, bidirezionale e uso leggero. Alternare l'ordine dei carichi fra avvii e registrare l'ordine effettivo. Acquisire delta coerenti sullo stesso clock. Conservare dati grezzi e denominatori per ogni finestra. Non sottrarre clock diversi. Escludere contatori regressivi con motivo. I campi mancanti restano vuoti con `missing_reason`.
- CPU NAS in ms occupati su intervallo a domanda uguale, con convenzione fissa sullo iowait. Dividere per frame MAC **buoni** ricevuti e separatamente per MiB utile completato. Riportare anche MiB/s, IRQ/MiB e poll/MiB. Un rapporto con denominatore zero è indisponibile. Segregare le taglie e le direzioni. Descrittori RX, frame MAC, SKB dopo GRO e byte applicativi descrivono popolazioni diverse. I contatori privati assenti in OFF restano ignoti. Non attivare sonde per completare una riga OFF.
- Raccogliere pause, p95, p99, massimo e numerosità, memoria disponibile, pressione RAM, drop, overrun, IRQ Ethernet/SATA/CESA, ritrasmissioni e dashboard. Con pochi campioni riportare anche la serie ordinata. Tracciare l'andamento del controllo tra inizio e fine. Deriva superiore alla soglia A/A, cache diversa o domanda sbilanciata rendono il risultato inconcludente. Ripetere su nuove coppie. Non correggere la deriva a posteriori.
- Sospendere al primo errore di integrità, DMA, watchdog, OOM, stallo, perdita di link inattesa, anomalia MD o guardia di servizio violata. Conservare i dati parziali e seguire il [rientro](../inventory/RECOVERY.md). Le allocazioni fallite isolate richiedono analisi del recupero e del debito. Una coda bloccata invalida il profilo.
- Richiedere direzione concorde in entrambi gli ordini e vantaggio mediano oltre la soglia nella metrica primaria CPU/frame su upload a parità di domanda, senza peggiorare oltre soglia le altre classi, memoria, integrità, servizi o code di latenza. Altrimenti conservare la variante più semplice che soddisfa la correttezza. ETH-H può meritare una correzione selettiva anche se R1 è neutra. L'effetto dell'allocatore richiede sempre il contrasto R1 meno ETH-H.
- Per R1B partire dalla [sonda separata](../lab/README.md). Per il Page Pool conservare soltanto il contratto di telemetria. Nessuna variante R2–R4C nel piano.

## Samba dopo la scelta

[Campagna precedente di B, f5d0fb1](https://github.com/LoreXaI/Revival-OS/blob/f5d0fb125865539cc2de4867d8305f29dbcf39e2/docs/evidence/v1.91-rc1/smb-8m-results.md). Su C2+C0 la diagnosi attribuiva a CESA 137 risposte dati a 120 KiB. I READ pieni da 128 KiB e 8 MiB del percorso considerato usavano Nettle. Il confronto software stream32 a 8 MiB e NFS limitato riduceva le pause massime di 0,4–1,9 s in tre coppie, con variazioni di CPU NAS di segno diverso. Gli esiti del listener e i fault in spazio utente non misurano il costo dei buffer RX. Questo lotto storico è distinto dalla chiusura in corso e resta escluso dal fit.

Sul kernel selezionato OFF mantenere il provider fisso per tutta la parte Ethernet. Solo dopo, confrontare stack fisso e finalista di B su SMB, NFS a 8 MiB/s e libero, due client e dashboard, con quattro coppie per classe e sequenza AB, BA, BA, AB. Ripetere su R0 se i delta nella cadenza TX superano la ripetibilità A/A. Confrontare i delta di stack sui due driver, per evidenziare eventuale interazione. Registrare la verifica di compatibilità con i client previsti, errori, firma, cifratura, fallback e casi residui. Se il backend cambia, rinnovare l'attribuzione fuori dalle finestre di costo. ETH-H riguarda Ethernet. SMB-H identifica solo l'eventuale backend hardware incrementale. Promuovere alla review comune esclusivamente una combinazione verificata con sonde spente.
