# TCP-CREDIT-02 · Timer ad alta risoluzione senza pacing richiesto

**Mantenere H3 ordinaria.** Nelle sole 24 dosi R già acquisite in ARM926, il passaggio ad alta risoluzione non mostra un vantaggio di servizio ripetibile oltre la dispersione interna. Questa analisi a posteriori non stabilisce equivalenza, costo a riposo o latenza sul Feroceon.

## Confronto

Riprodurre dalla radice del simulatore con `python3 -B tools/kirkwood-sim/tcpcredit/review02/timers.py`. Un eventuale argomento specifica il percorso di [guest.json](../../../../wiki/docs/testing/evidence/tcp-credit-01/v1/guest.json), SHA-256 `486ae4a100022a563c1d3dff2aedc53fe131f6e3fd5387f3fa902426bbd9dad8`. Il programma legge soltanto l'allegato.

Ordine degli avvii tx0, tx1, tx2, tx3 secondo le console archiviate. Base, HR, HR, base. HZ100 per tutti. Le configurazioni del guest hanno prefissi 50f26a7e e 4a250b7d. `clock_getres(CLOCK_MONOTONIC)` restituisce rispettivamente 10.000.000 e 1 ns. Il valore esprime la risoluzione dichiarata, senza misurare la puntualità delle scadenze. Il ricevitore e il mittente condividono la stessa CPU e lo stesso kernel emulati.

Ogni R crea un nuovo listener e una nuova connessione passiva senza impostare SO_MAX_PACING_RATE ([pacing.inc](../guest/pacing.inc)). Il massimo è 0xffffffff nei tre riscontri. Resta il calcolo del rate nativo. Esclusi TCP con tetti espliciti, tracce invasive e PCAP. Nel singolo avvio quattro R con treno concorrente e due R singole, COPY da 64 KiB, corpo da 4 MiB tra due fasi da 1 MiB. Il completamento include conferma di integrità e attesa del treno concorrente quando presente. I tick provengono dal delta globale /proc/stat al netto di idle e iowait sull'intera prova, inclusi riscaldamento, ritorno ed estremi di misura. Un tick vale 10 ms contabilizzati. Evitare di dividerli per il tempo del solo corpo.

La tabella confronta le mediane delle dosi R per avvio. Le differenze sono tx1 meno tx0 e tx2 meno tx3. Lo scarto è il massimo assoluto entro avvio delle due R adiacenti previste per il concorrente, iniziali nel primo ordine e finali nel secondo. Per la prova singola le due R racchiudono altre dosi, quindi il loro scarto è solo descrittivo. p99 e massimo sono calcolati prima per dose, poi aggregati per mediana.

| Metrica | tx0 | tx1 | tx2 | tx3 | Δ primo | Δ secondo | Scarto |
|---|---:|---:|---:|---:|---:|---:|---:|
| Concorrente, tick CPU | 54,5 | 54 | 54 | 54 | −0,5 | 0 | 4 |
| Concorrente, tick softirq | 9 | 7 | 9 | 8 | −2 | +1 | 3 |
| Concorrente, completamento µs | 283076,5 | 277722,5 | 275624,5 | 281586 | −5354 | −5961,5 | 7209 |
| Eco p99 µs | 9449 | 11348,5 | 9091 | 9938 | +1899,5 | −847 | 2215 |
| Eco massimo µs | 11250,5 | 12337,5 | 14033 | 10607 | +1087 | +3426 | 6544 |
| Singola, tick CPU | 43 | 43 | 43 | 42 | 0 | +1 | 2 |
| Singola, completamento µs | 174678 | 170874,5 | 169366 | 166526 | −3803,5 | +2840 | 13498 |
| Singola, corpo p99 µs | 6807,5 | 7343,5 | 13649,5 | 4850 | +536 | +8799,5 | 4004 |

Con concorrenza la riduzione del tempo finale resta entro i 7.209 µs A/A e il segno del p99 cambia. Da sola la coda del corpo peggiora oltre la fascia descrittiva una volta. Con 64 campioni il p99 del corpo coincide con il massimo. I drop RX per avvio di eth1 comprendono tutte le dosi, quindi non sono attribuibili alle sole R. Ritrasmissioni e ricambio dello stato TCP limitano l'interpretazione. Non ci sono dati per attribuire il costo a timer, IRQ Orion o driver Marvell.

## Applicabilità di highres=off

La [verifica Kconfig H3](../arm/README.md) parte da e6f1dd08, HIGH_RES_TIMERS disattivata, HZ100 periodico. La variante da olddefconfig 2f32de28 abilita HIGH_RES_TIMERS, TICK_ONESHOT e SCHED_HRTICK. L'esperimento comprende questi effetti di compilazione. Il limite di durata softirq sperimentato in HR-SOFTIRQ-01 è un'altra variabile.

In Linux 6.12.119 `kernel/time/hrtimer.c` 711–760 e 1944–1974, solo una build con HR include il gestore iniziale di `highres=off`. Il parametro disabilita il passaggio all'alta risoluzione all'avvio senza rimuovere le differenze di configurazione. Il passaggio richiede comunque una clocksource valida e un clockevent one-shot. H3 usa `CONFIG_CMDLINE_FORCE=y` e la riga compilata non contiene quel parametro. `drivers/of/fdt.c` 1063–1064 sostituisce la riga del DT con quella compilata. Anche `arch/arm/kernel/atags_parse.c` 127 ignora gli argomenti esterni in modalità forzata. Di conseguenza i soli bootargs del loader non offrono un confronto on/off sulla stessa H3. Nessun cambiamento di avvio o prova fisica richiesti.
