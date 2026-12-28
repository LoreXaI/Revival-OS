# Quale segnale CPU può usare MD sul single-core?

**Nel punto in cui il thread del check è in esecuzione, `!single_task_running()` può indicare che un altro task è pronto.** Potrebbe essere proprio il worker che deve terminare il lavoro RAID già emesso. Per SCHED-01 conviene provare il segnale prima di ammettere altro lavoro, preservando il drenaggio e misurando la latenza effettiva dei concorrenti. Nessuna soglia è qualificata per la candidata.

Audit offline secondo il Metodo 1.1 di main `6e61704`, simulatore `41ee111`, Linux 6.12.119. [Regolatore e build](../AUDIT.md) · [Barriere e proprietà dei buffer](UPSTREAM.md) · [Qualifica virtuale](../../../../wiki/docs/testing/sim08.md). R4 usa ARM926 virtuale e MD integrato. La 96 usa Feroceon e MD modulare. Le osservazioni sui simboli riguardano i prodotti di compilazione archiviati.

## Quali contatori sono veramente presenti?

| Segnale | Semantica verificata e limite |
| --- | --- |
| [single_task_running](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L5385-L5403) | Controlla se la runqueue locale ha esattamente un task runnable. Simbolo esportato in entrambi i kernel. Nel contesto normale del thread MD che sta eseguendo, quel task comprende MD stesso. Un esito falso indica altra domanda runnable in quel campione, senza identità né durata. |
| [nr_running](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L5370-L5384) | Somma le runqueue delle CPU online. In queste build uniprocessore osserva la stessa coda. Simbolo presente in entrambi i kernel, senza esportazione per `md-mod.ko`. Un uso compilabile nel guest integrato può quindi fallire nel modulo della 96. |
| [need_resched](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/sched.h#L2136-L2139) | Legge il flag di richiesta di ripianificazione del task corrente. Può esserci un altro task pronto prima che sia dovuto un cambio. Un flag positivo da solo non quantifica il ritardo, né identifica chi otterrà il core. |
| [procs_running](https://github.com/gregkh/linux/blob/v6.12.119/fs/proc/stat.c#L170-L184) | `/proc/stat` invoca `nr_running()` durante la lettura. Il lettore stesso è runnable. Con un processo di misura aggiuntivo il campione rappresenta un sistema diverso. È un livello istantaneo, non un contatore da differenziare tra due osservazioni. |
| [PSI CPU](https://docs.kernel.org/6.12/accounting/psi.html) | Il campo `some total` accumula microsecondi con almeno un task in attesa della risorsa. CONFIG_PSI disabilitato su R4 e 96. Il mancato campione resta sconosciuto. |
| [run_delay](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/stats.h#L234-L275) | Con SCHED_INFO, la seconda colonna di [schedstat per task](https://github.com/gregkh/linux/blob/v6.12.119/fs/proc/base.c#L504-L522) espone tempo cumulato in coda, in ns. È aggiornato su arrivo o rimozione dalla coda. CONFIG_SCHED_INFO assente in entrambi gli autoconf, SCHEDSTATS e TASKSTATS spenti. Non è utilizzabile sui due riferimenti. In una build diversa controllare anche `sched_info_on()`, perché il lettore può restituire tre zeri. |

La [documentazione di proc](https://docs.kernel.org/6.12/filesystems/proc.html) include tra i runnable i thread in esecuzione e quelli pronti. Un task bloccato su I/O, lock o timer può avere una latenza alta pur lasciando un solo runnable. Il campione può cambiare per un interrupt anche sul single-core. Leggere in contesto di task prima di un'attesa, fuori da sezioni che vietano la schedulazione. Il contatore non costituisce una garanzia per il successivo accesso alle risorse.

Gli IRQ hardware e i [softirq serviti in linea](https://github.com/gregkh/linux/blob/v6.12.119/kernel/softirq.c#L628-L687) possono consumare tempo senza aggiungere un task. Se il lavoro passa a [ksoftirqd](https://github.com/gregkh/linux/blob/v6.12.119/kernel/softirq.c#L939-L999), il thread pronto diventa visibile. Anche `raid1d`, un kworker, il server SMB e il lettore delle statistiche possono produrre lo stesso esito. Su entrambi i kernel TICK_CPU_ACCOUNTING è abilitato, IRQ_TIME_ACCOUNTING disabilitato e HZ vale 100. Le differenze di tick sono adatte a finestre aggregate. I costi IRQ brevi possono sfuggire al campionamento. Evitare di sommare nuovamente IRQ e softirq già inclusi nell'attivo.

## Dove si può già cedere il core?

Il [ciclo di md_do_sync](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L9333-L9367) richiama `cond_resched()` sia quando la finestra non è raggiunta o si è alla fine, sia nel percorso `repeat` dopo la verifica di interruzione, prima del calcolo di velocità. In R4 con le patch storiche le righe sono 9408 e 9436. La seconda può ripetersi dopo il sonno senza una nuova emissione. Contare separatamente richieste, giri di controllo e rientri.

Su PREEMPT_NONE [la macro](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/sched.h#L2073-L2096) arriva a [__cond_resched](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L7287-L7309). Se `should_resched(0)` è vero e gli IRQ sono abilitati, chiama `preempt_schedule_common()` e ritorna 1. Questo attesta un ingresso nello scheduler. Per dimostrare un cambio effettivo servono le transizioni dei task. Ritorno zero non esclude un ritardo precedente. Nel percorso senza ripianificazione resta possibile il servizio di RCU.

Controverifica privata con i percorsi e le impronte riportati nei due audit collegati sopra. R4 contiene due chiamate a `c039e684` e `c039e6e0` nel vmlinux. La 96 build a ha due rilocazioni ARM a `df5c` e `dfec` nel modulo.

```sh
r=out/r4-root-md/kernel
n="$LAB_RESULTS/eth-06/a/napi96/a/obj"
for k in "$r" "$n"
do
    grep -E '^#define CONFIG_(HZ |SMP |PREEMPT_NONE |TICK_CPU_ACCOUNTING |IRQ_TIME_ACCOUNTING |SCHED_INFO |SCHEDSTATS |TASKSTATS |PSI )' "$k/include/generated/autoconf.h"
    grep -E ' (single_task_running|nr_running|__ksymtab_single_task_running|__ksymtab_nr_running|__cond_resched)$' "$k/System.map"
done
"${CROSS_COMPILE}objdump" -d --disassemble=md_do_sync "$r/vmlinux" | grep __cond_resched
"${CROSS_COMPILE}objdump" -dr --disassemble=md_do_sync "$n/drivers/md/md-mod.ko" | grep __cond_resched
```

## Perché il 60% della manutenzione e il carico pubblicato differiscono?

**Ammissione della candidata.** La [policy](../../../../buildroot/full-system/storage-policy/defaults.tsv) propone 60% e la [configurazione](../../../../buildroot/full-system/storage-policy/storage-settings.sh) può sostituirlo entro 10–95%. Il runtime fisico non è stato letto. [quiet_load e quiet_cpu](https://github.com/LoreXaI/Revival-OS/blob/ad9648d/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L492-L536) leggono i primi otto campi della riga aggregata CPU attorno a un sonno di due secondi e ai controlli concomitanti. Se T è la somma dei delta, rifiutano quando `100 × (T − idle) >= T × soglia`. Iowait e steal partecipano al numeratore. Un campione mancante, regressivo o con T nullo non supera il controllo.

[Il preflight della 96](https://github.com/LoreXaI/Revival-OS/blob/ad9648d/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L734-L790) rilascia i lock durante il campionamento e rivalida protezioni e identità al rientro. Il ramo del simulatore ha lo stesso calcolo di carico ma una guardia precedente. La 96 tratta anche il fallimento della guardia e il cambio del token tra le due verifiche. La finestra CPU e rete riguarda check e SMART esteso finché non sono [overdue dopo sette giorni](https://github.com/LoreXaI/Revival-OS/blob/ad9648d/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L1092-L1110). SMART breve e modalità overdue mantengono le verifiche dei dischi. [ready_after_quiet](https://github.com/LoreXaI/Revival-OS/blob/ad9648d/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L1357-L1369) richiede anche il marcatore coerente da almeno 300 s. Non è una misura continua di quei 300 s. [Il check già avviato](https://github.com/LoreXaI/Revival-OS/blob/ad9648d/buildroot/full-system/storage-maintenance/revival-storage-maintenance#L1746-L1766) prosegue per `poll_check`. Il 60% non è una regolazione in corso d'opera.

**Osservazione.** [observe.c](../../../../buildroot/full-system/workload/observe.c) coincide con il sorgente a `ad9648d`. Il [servizio](../../../../buildroot/full-system/storage-maintenance/revival-storage-maintenance) programma la pubblicazione su uscita dopo un aggiornamento valido dello stato primario, fuori dallo stop e con binario disponibile. L'osservatore conserva il campione precedente in RAM e accetta la stessa sessione di boot e una differenza di uptime intero da 2 a 600 secondi. Calcola `cpu_pct` su T escludendo dal numeratore idle, iowait e steal. Pubblica iowait separato e, se presente, il delta di PSI some sul tempo della finestra. I valori indisponibili sono null. Soglie CPU 90% o PSI CPU 10% alimentano l'indicatore. Durante check ha precedenza `maintenance` e l'attribuzione rimane sconosciuta. Usare i campi numerici quando disponibili.

Controllo offline della sola funzione `quiet_cpu` estratta dal commit della 96, con shell host, soglia 60 e contatori sintetici. Gli esiti dell'osservatore qui sono calcolati dalla formula, senza eseguirne la pubblicazione.

| Delta di 200 tick | Ammissione CPU osservata | cpu_pct previsto | iowait_pct previsto |
| --- | --- | ---: | ---: |
| 119 user, 81 idle | supera | 60 | 0 |
| 120 user, 80 idle | rinvia | 60 | 0 |
| 80 user, 80 idle, 40 iowait | rinvia | 40 | 20 |

Nel primo caso il confronto opera su 59,5%, mentre il JSON arrotonda a 60. Anche T nullo e iowait decrescente sono stati respinti. La documentazione di proc avverte che iowait può diminuire. La ricostruzione dell'ammissione richiede i contatori e la policy effettivi.

## Come evitare un falso segnale per SCHED-01?

Nel guest, confrontare con e senza concorrente lasciando identici check, geometria e backend. Distinguere il segnale **prima** di `cond_resched`, la decisione e il tempo trascorso al rientro. Separare i campioni per richiesta dai campioni a tempo fisso. Un campione per emissione sovrarappresenta le raffiche e ignora le sospensioni. Confrontare tracce disattivate e attive. Correlare disponibilità dei task, confronto delle copie in `raid1d`, progressione logica, latenza del servizio e ritorno al core. Un altro runnable frequente anche nel check isolato è un controesempio all'attribuzione automatica ai client. Evitare il polling veloce di proc e il rinvio indefinito del lavoro che sblocca un concorrente. Ogni ipotesi di limitazione richiede confronto a dose completa e rispetto delle protezioni di ingresso esistenti.

## Controllo separato di A

Le due rilevazioni S7 di SIM-08 a configurazione nativa non dispongono
di run_delay. A ha comunicato una controprova su un'altra immagine
virtuale con SCHEDSTATS compilato e sched_schedstats=0. I digest dei
tre ingressi sono stati ricontrollati. Il riscontro di A, 360 punti
con altra domanda su 376 e 246,092 ms di coda ricostruita da S7
contro 247,105 ms dal task, resta esterno al punteggio. Il suo 5.12
ha schema differente e non va letto come credito. Nessuna dipendenza
di SIM-08 da quella configurazione o da una misura sul banco.

| Ingresso privato | SHA-256 |
| --- | --- |
| plus.img | aafa74e142622b0d94559617040cd72d29be261da13ecbf053b70f1c8ce29423 |
| config-plus | 67bec6d91aa947470429f5c3b33566a02e4a5524fd3ab40ec24448127cdeddd4 |
| plus/check.bin | 09882ab280555815e80c5a1a78a28ecbff3b615480b4cd7e33f7eebaf44752ff |
