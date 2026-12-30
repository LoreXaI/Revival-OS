# Quando l'attività intensa giustifica di contenere l'anticipo?

**Due servizi in progresso con CPU al 96% non bastano per dedurre scarsità.** Al produttore servono domanda ancora valida, progresso utile e costo del ritardo. Alla VM si può chiedere un segnale di rischio globale. Nessun contatore qui identifica il file responsabile.

## Cosa esiste sulla candidata?

[observe.c della 1.91](https://github.com/LoreXaI/Revival-OS/blob/a6c926c692ec84652811d394b080033b810ccab5/buildroot/full-system/workload/observe.c) legge MemTotal e MemAvailable, CPU, eventuali PSI, stato MD e statistiche dei membri. Valida la generazione e intervalli da 2 a 600 secondi. Il limite CPU è 90%, la memoria bassa sotto il 10%. Non legge vmstat. La persistenza in workload.previous rende una nuova invocazione inadatta a una raccolta passiva. Riusare il campione esistente se pertinente, senza modificare schema, serializzazione o calendario. Un intervallo di manutenzione non governa la latenza del prossimo MiB.

In H3 CONFIG_PSI è assente, quindi PSI sconosciuto, mai zero implicito. CONFIG_PROC_FS e CONFIG_VM_EVENT_COUNTERS sono attivi, le etichette sotto sono presenti in [vmlinux](elf.json). Verifica statica, non lettura sul NAS.

| Segnale da /proc/vmstat | Interpretazione e limite |
|---|---|
| Δworkingset_refault_file | Pagine file ritrovate dopo espulsione con traccia riconosciuta. Non tutte le mancanze in cache. |
| Δpgscan_kswapd | Scansione di fondo. Può accompagnare un flusso sano che avanza. |
| Δpgscan_direct, Δpgsteal_direct | Pagine scandite e liberate in recupero diretto. Valutare il rapporto solo con scansioni positive. Non descrivono il tempo perso. |
| Δallocstall_normal e Δallocstall_movable | Eventi di ingresso nel recupero diretto per zona nel kernel H3. Sommare delta validati separatamente. Non sono millisecondi o pagine. |
| nr_dirty, nr_writeback | Livelli in pagine da 4 KiB ai bordi. Aiutano a riconoscere pressione di scrittura. Non sommarli come scritture completate. |

Una lettura aggiuntiva completa per bordo, se necessaria e autorizzata. In mm/vmstat.c:1848–1912 ogni avvio della sequenza prepara un array di unsigned long con allocazione GFP_KERNEL, percorre gli stati globali, calcola le soglie dirty e aggrega gli eventi. Selezionare cinque righe dopo la lettura non elimina questa preparazione. Conservare la sorgente anonima, tempi e unità. Confrontare prima una coppia A/A con e senza osservatore. Il costo in CPU e il massimo ritardo sono ignoti. Non leggere a ogni rinnovo o RPC. Scartare l'inferenza al cambio di boot, alla perdita del bordo, su campo mancante o contatore regredito, incluso wrap su ARM32.

## Controprova sintetica

[pressure.py](pressure.py) genera [14 casi](pressure.json) con due secondi ipotetici, 512 MiB nominali, CPU 96% e occupazione membro 95%. available in MiB, reclaim indica Δpgscan_kswapd, refault e direct i rispettivi delta di pagine, stolen le pagine liberate nel recupero diretto, stalls e movable gli eventi nelle due zone, dirty e writeback i due livelli istantanei, progress e second_progress i MiB utili nell'intervallo. I valori omessi hanno i default di examine. Per mantenere il criterio esistente usare MemAvailable effettiva × 10 < MemTotal, non una quantità fissa per il NAS.

- La sola scansione di fondo a memoria bassa produce lo stesso segnale con il lettore principale saturo e il secondo senza domanda. Per rilevare un secondo servizio fermo serve sapere se ha davvero lavoro in attesa. Una dipendenza remota genera il medesimo indizio della contesa locale.
- Con poca memoria, refault e scansione insieme anticipano di una finestra il recupero diretto nella coppia costruita traccia_0/1. Il caso con refault estraneo genera lo stesso allarme e il caso improvviso non dà preavviso. Due secondi sono una scelta della fixture, nessuna previsione di anticipo reale.
- Interpretare un allarme isolato come motivo per non crescere. Confermare con ritardo del secondo servizio o pressione ripetuta prima di ridurre il credito futuro. In recupero diretto sospendere solo la speculazione. Preservare letture dovute, completamenti, recovery e progresso degli altri utenti. Nessun timer, daemon o controllo live aggiunto. Se i contatori non discriminano oltre il progresso utile, mantenere il solo segnale applicativo.
