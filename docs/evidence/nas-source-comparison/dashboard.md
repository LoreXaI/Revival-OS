# Dashboard del TS-419P+ · cosa mostrare con una sola lettura

**Priorità alla riga RAID e all’intervallo CPU.** Nella prova locale, tornando in Panoramica dopo dieci minuti, Firefox ha mostrato «RAID Regolare» e «CPU 25 %». Il primo dato proveniva da una rilevazione di dieci minuti prima. Il secondo era la media sull’intera pausa. Entrambi possono essere qualificati nel browser con i dati già disponibili. Seguono due approfondimenti facoltativi per capire se il carico persiste e quale porta sta trasferendo dati.

Confronto tra Revival `d633b8b9388d`, [TrueNAS WebUI TS-27.0.0, 26 novembre 2026](https://github.com/truenas/webui/commit/17cc4bd26e76c73b75f01a5c1da8ab442f8be634) e [OpenMediaVault master, 15 dicembre 2026](https://github.com/openmediavault/openmediavault/commit/f419071e9e76e901a01da866a9a54e2f2f6c612a) con [changelog 8.9.1-1](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault/debian/changelog#L1-L11). Il confronto riguarda i sorgenti. Le prove locali riguardano soltanto Revival.

## Cosa conservare

La [Panoramica](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.html#L84-L103) dà precedenza all’avviso con accesso alla baia, al mount, all’accesso e alla capacità del volume. Le [rotte](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L51-L114) governano visibilità e telemetria. Il [caricatore](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/dashboard-assets.js#L4-L37) deduplica i moduli. Il [ciclo di lettura](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L1677-L1758) condivide la richiesta in corso e sospende le letture a scheda nascosta.

TrueNAS [condivide risposte e sottoscrizioni](https://github.com/truenas/webui/blob/17cc4bd26e76c73b75f01a5c1da8ab442f8be634/src/app/pages/dashboard/services/widget-resources.service.ts#L35-L90). OMV [filtra le opzioni per ruolo e conserva gli identificativi nel browser](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault/workbench/src/app/core/services/dashboard-widget-config.service.ts#L45-L95). Il singolo widget OMV può [richiedere dati via RPC e programmare la propria rilettura](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault/workbench/src/app/core/components/dashboard/dashboard-widget/dashboard-widget.component.ts#L55-L118). Per Revival bastano sezioni native espandibili dopo il volume, con apertura conservata nel documento al refresh. Tutte leggono lo stesso campione. Avviso, volume e RAID restano fissi nell’ordine di lettura.

## Quattro interventi da valutare

### 1 · Distinguere salute, operazione MD ed età

[TrueNAS distingue tipo e fase della scansione e verifica a quale pool appartiene](https://github.com/truenas/webui/blob/17cc4bd26e76c73b75f01a5c1da8ab442f8be634/src/app/pages/dashboard/widgets/storage/widget-storage/widget-storage.component.ts#L277-L307). [OMV mostra lo stato MD e collega il dispositivo al dettaglio](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault-md/usr/share/openmediavault/workbench/dashboard.d/md_devices.yaml#L10-L28). Revival [pubblica già](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/buildroot/full-system/revival-storage-health#L802-L806) `raid.state`, `degraded` e `sync_action` in `storage_health`. La [riga della Panoramica](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L1357-L1380) usa solo lo stato.

Affiancare allo stato l’[operazione riconosciuta](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/buildroot/full-system/revival-storage-health#L91-L107), per esempio «Degradato · Ricostruzione» o «Verifica in corso». Conservare la degradazione anche durante il recupero. Limitare la descrizione all’array gestito. Percentuale e tempo residuo richiederebbero altre informazioni. Calcolare l’età alla ricezione da `uptime_seconds − storage_health.uptime_seconds` con valori finiti, non negativi e schema 1. Se il risultato è negativo o manca un riferimento, indicare «Età sconosciuta». Proponiamo di qualificare come storica una lettura che supera 330 s, per esempio «Ultima rilevazione · Regolare · 10 min fa». La soglia, già usata per [l’alimentazione dei dischi](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L866-L889), va validata per il RAID. Conservare separatamente l’età SMART di ogni baia. Provare anche cache assente, azione sconosciuta e capacità disponibile con RAID indisponibile.

### 2 · Qualificare la CPU dopo una pausa

TrueNAS [rileva la mancata ricezione per singola serie](https://github.com/truenas/webui/blob/17cc4bd26e76c73b75f01a5c1da8ab442f8be634/src/app/pages/dashboard/services/widget-resources.service.ts#L173-L213). La sua soglia di 5 s scadrebbe prima del normale intervallo Revival di 15 s. In Revival il [calcolo CPU](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L1582-L1603) accetta differenze valide fra [contatori cumulativi](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/telemetry.c#L150-L163) anche dopo una lunga sospensione.

Mostrare «CPU 70 % su 15 s» in Panoramica e nel dettaglio Hardware. Oltre 30 s fra campioni NAS o 31 s fra ricezioni, riusare i limiti della [rete](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L1382-L1429) e indicare «In attesa di un secondo campione». Ripartire anche dopo errore, contatori azzerati o cambio sessione. Si perde una media lunga, si evita di attribuirla agli ultimi secondi. Attendere il prossimo GET ordinario e mantenere visibile lo zero valido.

### 3 · Leggere carico e memoria in due righe

OMV confronta [carico a 1, 5 e 15 minuti](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault/usr/share/openmediavault/workbench/dashboard.d/load_avg.yaml#L14-L29) e [memoria totale e disponibile](https://github.com/openmediavault/openmediavault/blob/f419071e9e76e901a01da866a9a54e2f2f6c612a/deb/openmediavault/usr/share/openmediavault/workbench/dashboard.d/memory.yaml#L14-L29). Revival [espone il primo minuto in Hardware e la RAM disponibile in Panoramica](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L1615-L1659). Il [collector](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/telemetry.c#L90-L148) fornisce già tutte le finestre, RAM e swap.

Aggiungere **Carico e memoria** espandibile. Mostrare le medie senza percentuale. Indicare RAM disponibile su totale in MiB e swap usata come totale meno libera, solo se i valori sono coerenti. Provare swap totale zero, campo assente e libera maggiore del totale. Distinguere «Swap assente» da «Dato non disponibile». Una swap occupata da sola non dimostra rallentamenti.

### 4 · Confrontare le porte sullo stesso intervallo

[TrueNAS abbina interfaccia, collegamento e velocità](https://github.com/truenas/webui/blob/17cc4bd26e76c73b75f01a5c1da8ab442f8be634/src/app/pages/dashboard/widgets/network/widget-interface/widget-interface.component.ts#L67-L116). Revival ha già cumulati per porta, velocità aggregata, [grafico e tabella degli intervalli](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.js#L1467-L1494). Aggiungere nel dettaglio Rete le due velocità per porta Ethernet dell’ultimo intervallo confrontabile. Calcolarle prima di sommare le differenze dei [contatori per interfaccia](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/telemetry.c#L277-L287). Bastano due valori per porta. Conservare il limite di 25 punti e 5 minuti per la serie aggregata.

Prova su 15 s con incrementi RX di 15.360 B e 30.720 B, TX invariato. Attesi 1 e 2 KiB/s, aggregato 3 KiB/s, invio zero. Al reset o cambio di porte indicare la lacuna. A 320 px mantenere intestazioni e identificativi nella regione tabellare scorrevole da tastiera.

## Esempio di Panoramica a dettaglio aperto

Valori illustrativi. A 390 × 700 l’avviso e lo stato del volume devono restare nel primo schermo anche con testo su due righe.

```text
Panoramica                            Dati ricevuti alle 14:32   Aggiorna dati
Avviso attivo · Baia 2 · Errori SATA                          Dischi e SMART →

Volume dati    Montato · Lettura e scrittura     1,5 TB disponibili su 2 TB
RAID           Degradato · Ricostruzione · 30 s fa             Volumi e RAID →

CPU 70 % su 15 s   RAM disponibile 236 MiB   SoC 34,3 °C   Tempo di attività 4 g
▾ Carico e memoria
  Carico medio      1 min  0,19       5 min  0,16      15 min  0,12
  RAM disponibile   236 MiB su 506 MiB                 Swap assente
Rete           Ricezione 3 KiB/s · Invio 0 KiB/s     Interfacce e traffico →
```

Usare testo visibile per stato e unità. Annunciare le transizioni significative una volta, con aggiornamenti numerici silenziosi. Tenere il controllo espandibile fuori dai nodi ricreati al refresh. Verificare focus, ritorno dalla baia, zoom 200%, entrambi i temi e lettore di schermo secondo il [design](../../../design.md#composizione-densità-e-accessibilità).

## Prova locale e limiti

Su Firefox 162.0 headless e geckodriver 0.37.1 sono passate le suite [dashboard](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/test-settings.py#L3182-L3194) e [polling](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/test-dashboard-polling.py#L152-L192). Firefox ha segnalato errori interni di `FormHandlerChild` dopo la distruzione dell’oggetto durante la suite dashboard. Entrambi i processi hanno restituito codice 0. Il [banco attuale](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/test-dashboard-polling.py#L418-L431) genera gli asset se si omette `--public`, come nella prova locale. Per ripetere entrambe le suite sugli stessi file da una directory temporanea, eseguire dalla radice del repository

```sh
public=$(mktemp -d)
python3 -B ui/phase4/dashboard_assets.py 1 1 "$public"
python3 -B ui/phase4/test-settings.py --public "$public"
python3 -B ui/phase4/test-dashboard-polling.py --public "$public"
```

Per ripetere la prova mirata aggiuntiva usare la stessa fixture admin in loopback, profilo completo, [sostituzioni della telemetria](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/test-settings.py#L275-L357) e orologio simulato. Impostare per ogni riga uptime, tick occupati e totali e `storage_health` con schema 1 e uptime pari a uptime NAS meno età. Dopo la seconda risposta nascondere la scheda, avanzare di 600.000 ms e renderla visibile. Leggere `#summary` e `#volume-overview` dopo ogni risposta.

| Tempo simulato | Uptime NAS in s | Tick occupati / totali | Stato, azione, età | Resa osservata |
| --- | ---: | ---: | --- | --- |
| 0 s | 1000 | 700 / 1000 | healthy, idle, 30 s | CPU indisponibile · Regolare |
| 15 s | 1015 | 1750 / 2500 | busy, check, 30 s | CPU 70 % · Operazione in corso |
| 615 s | 1615 | 16750 / 62500 | healthy, idle, 600 s | CPU 25 % · Regolare |
| 630 s | 1630 | 16750 / 64000 | busy, resync, 30 s | CPU 0 % · Operazione in corso |

Nessun GET di telemetria durante la pausa. Alla ripresa, controllo di sessione e una lettura. Il 25 % corrisponde a 15.000 tick occupati su 60.000. La prova dimostra l’effetto dei dati sintetici sulla vista. La frequenza di questi casi sul NAS resta da misurare.

## Costo e criteri di accettazione

- **Asset.** Il [benchmark precedente](../../dashboard-plan.md#esito-della-tranche-operativa) su `bc55d58` riporta 201.071 B grezzi, 7 risorse e 81 ms mediani in Firefox. Sul sorgente esaminato la somma statica è **198.120 B**, con 6.680 B di margine sul [tetto di 200 KiB](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/test-settings.py#L1689-L1695). Per ripeterla dalla radice sommare con `wc -c` l’output di `sh buildroot/package/revival-lan-observer/render-index.sh 1 1` (18.224 B) e i [sei file dichiarati](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/observer.html#L8-L13) (179.896 B, con `style.css` in `ui/static` e gli altri in `ui/phase4`). Misurare a parte byte trasferiti e tempi. Conservare al massimo 7 risorse e 300 elementi iniziali.
- **HTTP e CPU.** Obiettivo comune di zero richieste aggiuntive per i quattro interventi. Una lettura avvia la [CGI e il collector](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/buildroot/package/revival-lan-observer/telemetry-cgi#L11-L46), anche se il browser usa solo un campo. Calcoli a costo costante per RAID, CPU e memoria, lineari nel numero di porte per le velocità. Ripetere le due suite e aggiungere i casi proposti. Al massimo quattro GET di telemetria in `[0, 60 s)` a regime, uno in corso per scheda, zero in background e nel profilo file. Contare le verifiche di sessione a parte.
- **Standby.** Nessuna nuova interrogazione SMART, scrittura persistente o processo residente previsto. Il collector consulta anche [statvfs sui mount locali](https://github.com/LoreXaI/Revival-OS/blob/d633b8b9388d798132407d3263877e02d12adcef/ui/phase4/telemetry.c#L265-L272). Il conteggio HTTP da solo non attesta CPU o dischi invariati. Prima di promuovere una candidata applicare il [protocollo fisico](../../dashboard-plan.md#budget-e-protocollo-di-misura) su due root identificate, tre finestre di dieci minuti per condizione, inclusi standby e due client. Richiedere zero risvegli attribuibili alla consultazione e nessuna regressione riproducibile di CPU, RSS e I/O, includendo i processi brevi. Nessun accesso al NAS in questa analisi.
