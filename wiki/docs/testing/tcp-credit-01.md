# TCP-CREDIT-01 · Conviene regolare il credito TCP su H3?

**Conservare TCP nativo in entrambe le direzioni sulla 1.91.** Nel guest si può limitare e riaprire la finestra RX di una sessione NFS esistente. Il costo in tempo di completamento impedisce di scegliere questa soluzione. Il pacing TX a 8 MiB/s riduce le pause del concorrente, ma rallenta sistematicamente il trasferimento principale. Tolto il limite rimangono effetti sul socket. Nessuna finalista da portare al banco, nessun intervento su READ-03, SCHED-01, NOR o p1.

Questa pagina distingue vincoli fisici storici, osservazioni nel guest ARM926, costo statico ARM e sensibilità del simulatore. La [seconda verifica](tcp-credit-02.md) isola i timer e valuta se si possa semplificare ancora la decisione.

## Riferimento e domanda

Metodo 1.1 di main `64feeda2`, codice del simulatore [fc654635](https://github.com/LoreXaI/Revival-OS/tree/fc654635a26c185e8367f3255f203ff9f25d2200/tools/kirkwood-sim/tcpcredit), storici del simulatore `90e2d4f4` e [candidata 9427f078](https://github.com/LoreXaI/Revival-OS/tree/9427f078342b52bb1b60de902ff06e583de2ed0a/wiki/docs/testing). H3 Linux 6.12.119, Feroceon 1,6 GHz, 512 MiB, RX128/TX512, moderazione RX nominale 250 µs, TX ordinaria, MTU 1500, MD128, N256. La RC2 `67d1d758` differisce da combined-8 `464d73db` per il solo file di release. OPT-04 Policy, SMART, LCD-EVENT, supervisore C e BBL invariati. [SIM-09 RC2](sim09.md#h3-rc2) conserva le due osservazioni a riposo del 5,11651% e 5,473091%. Non le sommiamo ai costi già inclusivi delle altre campagne.

Le acquisizioni storiche identificano vincoli e controesempi. Nessuna fornisce la risposta controfattuale alla nuova politica. La domanda è se una variazione del credito **a parità di domanda esterna** riduca la coda del servizio sensibile senza rinviare il lavoro del flusso principale.

| Controllo storico | Implicazione |
|---|---|
| GE1 i3 verso NAS, dodici dosi FULL | Per RX128, 160, 256 rispettivamente 59, 77, 143 ritrasmissioni e altrettanti DSACK. I 64, 88, 159 Loss Probe sono globali al mittente. Zero RTO. Separato il turno con 30 errori MAC. |
| GE0 libero nei due versi | In RX 58 repliche, 40 DSACK e 4,849 s su 5,443 di tempo occupato indicato come limitato dalla finestra. Nel verso opposto zero tempo così limitato. Tratto comune 2,497 s, copertura 45,81%, senza prova di capacità duplex. |
| ASYM-01 RX COPY | Il tempo limitato dalla finestra scende da 2,201/2,466 a 1,308/2,843 s, ma la banda scende da 103,65 a 90,03 MiB/s e il p99 sale da 1,007 a 7,405 ms. |
| [SIM-07C](sim07c.md) e [cinque famiglie](tcp-replay.md) | G5 colloca 15 repliche su 15 al bordo del credito, senza stimare la probabilità di replica. Separare fine dati da 376 B, fine credito da 1.448 B, ACK tardivo e chiusura senza dati duplicati. Nel caso estremo 247 → 61 repliche, ma 7,969 → 7,699 MiB/s. |
| READ 47 e B2 | Buchi da 9/9/12 MSS con almeno 1.600.376 B di credito residuo, oppure 526 MSS, 35 fuori ordine, un RTO e zero DSACK. La causa resta aperta. I gruppi a 192 µs riguardano il Ryzen ricevente. |
| [MEM-03](mem03-close.md), [MEM-04](mem04.md) e [TCP](mem04-tcp.md) | Pause SMB anche senza repliche, 448 confronti storici senza vantaggio aggregato dell'offerta ridotta. Due byte di budget TX spostano l'ammissione del primo invio da 46.336 a 65.536 B. Tenere distinti mittente, ricevitore, impulso recuperabile e deficit persistente. |

I tempi di [H3](h3-timing.md), [ETH-06](eth06.md), HR-SOFTIRQ-01, SMART e NFS READ prevalentemente TX sono nel [replay storico](evidence/tcp-credit-01/v1/history.json). Gli intervalli del socket non sono tempi CPU. La differenza fra repliche e DSACK non è una misura delle perdite.

## Apertura e connessioni persistenti

Nel [sorgente Linux](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_minisocks.c#L413-L448) la richiesta passiva combina vincoli del listener, route e spazio iniziale. Il figlio eredita finestra e scala. La scala negoziata rimane quella di apertura. BusyBox 1.37.0 della p1 non abilita le metriche necessarie in ip. Nel solo guest RTNETLINK crea e rimuove route /32 verso il peer isolato. Si confrontano la tabella iniziale e quella finale.

* **RX**. MSS annunciato 1.460, effettivo 1.448 con timestamp. REF offre 65.160 B nel SYN-ACK senza scala, poi scala 5. Con initrwnd 8/16/32 segmenti offre 11.584/23.168/46.336 B. Prima del primo ACK di progresso osserviamo 5.792/7.240/7.240 B contro 5.792 B REF. È l'estremo visto sulla tratta, non un'istantanea del volo al mittente.
* **Route e socket**. Con window 64/128/192/256/512 KiB le scale sono 1/2/2/3/4. I massimi annunciati fra corpo e coda sono 131.070/85.556/178.908/497.864/1.048.560 B. TCP_WINDOW_CLAMP 64 KiB raggiunge 131.070 B e il tentativo di azzerarlo a socket connesso restituisce EINVAL. SO_RCVBUF 64 KiB diventa 131.072 B di buffer e l'ultima offerta è 88.384 B. Il ricalcolo del rapporto dati/memoria e l'autotuning possono riscrivere il clamp. Nessun tetto persistente affidabile da queste sole opzioni.
* **TX**. Con initcwnd nativo, 4 e 16, tcp_init_transfer imposta 10/4/16 segmenti nella prova. Il primo volo osservato raggiunge 5.792/2.896/11.584 B con entrambi i kernel. Nel percorso attivo tcp_ack precede tcp_finish_connect. Nel passivo il rate viene aggiornato anche subito dopo l'inizializzazione in assenza di cong_control. I parametri di pacing del listener passano al figlio. Cambiare il listener in seguito non modifica i figli esistenti.

### RX durante una pausa

C1 campiona il profilo dopo il filtro RTT di tcp_rcv_space_adjust, prima del confronto fra consumo netto e riferimento precedente. C2 usa direttamente la parola precomputata in __tcp_select_window. Entrambi lasciano a Linux il massimo ammissibile, il credito residuo, l'arrotondamento, le soglie di riapertura e il percorso di emergenza per memoria. Nessun ACK forzato e tcp_shrink_window resta zero. La selezione interna partecipa anche alla decisione di inviare l'ACK.

Il lettore è stato trattenuto dopo 1 MiB di riscaldamento, prima del primo recv della fase regolata. In 109.070 µs C1 registra 32 selezioni ma nessun adjust. In 112.173 µs C2 riduce 178 delle 184 selezioni, anche qui senza adjust. Sono occasioni interne, non 178 ACK modificati. Nella serie con pausa successiva, C1 e C2 mostrano entrambe finestra zero, riapertura, ultima offerta del corpo a 65.536 B e coda libera rispettivamente a 982.656 e 1.496.896 B. Nessun arretramento del bordo destro in queste due connessioni.

### NFS WRITE N256 su tmpfs

Una connessione per avvio con due worker, riscaldamento di 256 KiB e cinque dosi da 4 MiB con fsync, chiusura e confronto sul server. **80 WRITE oltre il riscaldamento per avvio, nessuna ritrasmissione RPC nelle dosi**. Il consumo da sock_recvmsg attraverso inet_recvmsg e tcp_recvmsg_locked precede la persistenza. In nf1 con C1, 55 chiamate TCP comprendono 27 letture del marcatore e 28 del record, 8 parziali sul record, zero PEEK. Avanzano 80 + 4.196.516 B, compresi i dati di protocollo. Le chiamate non equivalgono a RPC né a segmenti.

| Ordine con cattura | ACK con offerta 64 KiB / annunci | Dal primo ACK della fase alla prima offerta esatta | Offerta dopo l'ultimo ritiro |
|---|---:|---:|---:|
| C1 poi C2 | 177/184 e 158/169 | 102,620 e 108,139 ms | 1.501.152 B |
| C2 poi C1 | 224/241 e 177/200 | 92,464 e 104,617 ms | 1.503.968 B |

Una sola apertura in ciascuna traccia e nessun arretramento del bordo destro. Il tempo include il consumo del credito preesistente. Manca un clock comune fra setter e ricezione dell'ACK remoto. La prima C1 conta 57,25 ingressi adjust, 7,75 superamenti RTT, 0,25 ingressi nel ramo di crescita, zero aumenti del buffer e 109,75 selezioni per MiB. Rispettivamente 1.047,4, 141,8, 4,6, zero e 2.007,9 al secondo di scrittura incluso drenaggio. Nelle serie senza cattura le quattro dosi regolate richiedono 182,091–190,669 ms contro 158,761–172,872 delle sei REF. Nessun incentivo a procedere su SMB o HTTP.

## Pacing TX e ritorno effettivo

Su H3 ordinaria HZ100 periodico, HIGH_RES_TIMERS, TICK_ONESHOT e NET_SCHED sono disattivati. La [variante HR](evidence/tcp-credit-01/v1/pacing.json) conserva HZ100 periodico e abilita anche TICK_ONESHOT e SCHED_HRTICK. Il clockevent Orion supporta la modalità one-shot. La configurazione e gli oggetti H3 ricostruiti dimostrano fattibilità di compilazione. L'attivazione in esecuzione è stata verificata solo sul guest, con risoluzione dichiarata da 10 ms a 1 ns.

SO_MAX_PACING_RATE imposta un massimo in B/s. tcp_update_pacing_rate tiene conto di MSS, RTT, congestion window e volo. Il rate entra anche nel dimensionamento TSO e in TSQ. Senza sch_fq, tcp_pacing_check può arrestare l'invio in attesa del timer interno. ACK, limiti del ricevitore e segmentazione possono cambiare il lavoro anche a parità di byte. Un ritardo del riscontro finale può coincidere con il Loss Probe del mittente. Qui non attribuiamo singole repliche a TLP.

| Cap 8 MiB/s, 4 MiB tracciati | Addebiti SKB ordinario / HR | Callback ordinario / HR | Ricezione MiB/s ordinario / HR |
|---|---:|---:|---:|
| Listener prima di accept | 223 / 223 | 201 / 222 | 1,989 / 8,042 |
| Connettore prima di connect | 223 / 223 | 194 / 222 | 2,061 / 8,039 |
| Socket già caldo | 65 / 65 | 64 / 64 | 6,239 / 8,091 |

Nelle tre coppie, 2.897 segmenti dati per corpo e zero ingressi nel ramo TSQ strumentato. I callback sono eventi TCP, non conteggi di IRQ timer o di risvegli di processo. All'apertura il limite influenza anche la geometria dei lotti. La prova a socket caldo separa in parte questa dipendenza.

**Ritiro incompleto su TX.** A socket caldo, impostare il massimo a 0xffffffff lascia il rate immediato a 8.388.608 B/s e lo stato SK_PACING_NEEDED. Nella coda da 1 MiB si osservano ancora 3 armamenti su base e 22 su HR. Gli ACK possono ricalcolare il rate, ma TSQ e HyStart continuano a vedere lo stato di pacing. Per tornare alla REF usare nuovi socket e ricreare l'eventuale listener modificato. La prova finale usa una nuova connessione con stato NONE. Zero non è il comando di ritiro.

## Criterio sul servizio e risultati

Quindici avvii ARM926, con le serie invasive separate. Su un secondo socket, 160 eco da un byte. Per superare il [piano](https://github.com/LoreXaI/Revival-OS/blob/fc654635a26c185e8367f3255f203ff9f25d2200/tools/kirkwood-sim/tcpcredit/guest/PLAN.md) il p99 deve migliorare più del massimo scarto A/A assoluto e il massimo e la durata del fondo non devono peggiorare oltre le rispettive fasce. Servono entrambi gli ordini. Differenze rispetto alla REF adiacente sul lato esterno della coppia, in millisecondi, primo e secondo ordine. Un valore negativo indica una riduzione.

| Azione | Δ p99 eco | Fascia p99 | Δ completamento con drenaggio | Fascia completamento |
|---|---:|---:|---:|---:|
| RX C1 64 KiB | +0,332 / +0,371 | 3,948 | +24,725 / −6,536 | 7,074 |
| RX C2 64 KiB | −0,245 / −0,215 | 3,948 | +60,916 / +22,303 | 7,074 |
| TX 8 MiB/s base | −6,165 / −7,091 | 1,528 | +406,417 / +409,115 | 7,209 |
| TX 32 MiB/s base | −2,104 / +2,710 | 1,528 | −1,146 / −5,452 | 7,209 |
| TX 8 MiB/s HR | −8,689 / −6,488 | 2,215 | +278,834 / +280,818 | 3,942 |
| TX 32 MiB/s HR | −1,312 / −1,195 | 2,215 | −6,446 / +10,836 | 3,942 |

I due estremi condividono CPU e memoria. L'8139cp virtuale ha scarti RX, ad esempio 587 su eth0 nell'intero rx1 e 676 su eth1 in tw0. Gli scarti per avvio non localizzano la causa delle ritrasmissioni per dose. La sovrapposizione TX è misurata, almeno 122,848 ms nelle dosi concorrenti. In RX è provato l'avvio congiunto ma manca l'intervallo comune esatto. Le poche A/A descrivono variabilità, senza inferenza statistica. I tick includono entrambi i lati, preparazione e tutte le fasi. Nessuna previsione di banda, IRQ, perdita o costo Feroceon da questi tempi.

## Costo e semplificazione

Gli oggetti IPv4 REF ricompilati coincidono con quelli H3. C1 aggiunge 536 B di text e 20 di bss, C2 236 e 12. C2 predecodificata richiede 168 B di text e 4 di dati. tcp_sock rimane di 1.728 B. La semplificazione riduce il codice rispetto a C1 ma lascia una lettura globale sul percorso disarmato. Nel laboratorio C1 usa un solo slot per servizio e C2 una parola comune. Perdita del produttore e profili scaduti sono modellati, senza TTL nel prototipo kernel. Ritiro esplicito, poi distruzione del guest. Nessuna installazione di questi controlli su H3.

Le 9.600 verifiche per architettura dei quattro helper, su host e ARM, e le 28 divisioni con resto distinguono lavoro statico e cammini effettivi. Nel replay della routine ARM H3, per divisori effettivi da 64 e 128 MiB/s si visitano 13 istruzioni contro 270 a 80, 96, 110 e 112 MiB/s nei casi provati. Sono conteggi di esecuzione emulata. La divisione al ricalcolo sugli ACK può esistere già in REF. A 1,6 GHz un costo **ipotetico** di 50 cicli per 79.658 eventi/s varrebbe 0,249 punti di CPU, a 4.000 eventi/s 0,0125 punti. Il ritmo di moderazione non determina le decisioni. Il costo di un produttore esterno reale resta ignoto.

## Decisione fuori campione

Il modello a ciclo chiuso ricalcola invio, serializzazione, DMA e ring, NAPI, memoria, consumo, ACK e credito. La coda TX usa un'approssimazione per byte, con ipotesi su TSQ, descrittori e latenza. Non replica il MAC, l'intera politica di recupero né il persist timer. Le scale dei costi derivano dagli storici. Restano ipotesi gli ACK raggruppati, il lavoro del concorrente, la disponibilità gratuita del profilo e il ripristino del rate al primo ACK. Il modello non è calibrato per stimare il p99 fisico.

Otto scenari di sviluppo, sei controprove escluse dall'apprendimento, due fasi per famiglia. Apertura, prima richiesta e variazione di contesa sono confronti distinti. Niente RTT futuro nel SYN. A 20 ms si usano solo coda RX, progresso del lettore e volo TX osservabili in quell'istante. Si confrontano costante, regola manuale e albero potato a una soglia. Il ritiro normale è a 55 ms, quello per scadenza a 25 ms. La durata include il lavoro residuo. **Tutti e cinque gli alberi scelgono REF**, in RX, TX e duplex con entrambe le configurazioni timer applicabili. La verifica indipendente conferma l'esclusione. Nessuna regola C3 da introdurre.

Riaprire con una pressione distinta e misurabile che offra un miglioramento oltre A/A senza danno al fondo, scadenza sicura e rientro dimostrabile. Il regolatore Marvell e EJP restano riferimenti [HW-TX](hw-tx-01.md). Nessun piano fisico prima di tale discriminante.

## Evidenze e riproduzione

[Storici](evidence/tcp-credit-01/v1/history.json) · [15 avvii e selezione](evidence/tcp-credit-01/v1/guest.json) · [ARM RX](evidence/tcp-credit-01/v1/arm.json) · [ARM TX](evidence/tcp-credit-01/v1/pacing.json) · [Simulazione RX](evidence/tcp-credit-01/v1/screen.json) · [Cinque politiche](evidence/tcp-credit-01/v1/learning.json) · [Manifesto](evidence/tcp-credit-01/v1/manifest.json) · [Impronte](evidence/tcp-credit-01/v1/SHA256SUMS.txt)

Da `tools/kirkwood-sim` con Python 3.11 o successivo e gli oggetti Git dei due rami. Usare nuove destinazioni per le due simulazioni.

```sh
python3 -B -m unittest tcpcredit.guest.test_replay tcpcredit.history.test_history tcpcredit.model.test_loop
python3 -B -m tcpcredit.history > /tmp/tcp-history-replay.json
python3 -B -m tcpcredit.model /tmp/tcp-screen-replay
python3 -B -m tcpcredit.model.learning /tmp/tcp-learning-replay
```

Per ripetere le compilazioni e la riduzione completa vedere [ARM](https://github.com/LoreXaI/Revival-OS/tree/fc654635a26c185e8367f3255f203ff9f25d2200/tools/kirkwood-sim/tcpcredit/arm) e [guest](https://github.com/LoreXaI/Revival-OS/tree/fc654635a26c185e8367f3255f203ff9f25d2200/tools/kirkwood-sim/tcpcredit/guest). I grezzi privati stanno in `out/lab-results/tcp-credit-01`. Le impronte distinguono script, console, PCAP, oggetti e moduli. La riduzione pubblica verifica il verdetto senza rieseguire i guest. Ricostruire gli ACK richiede le catture. Il ramo non distribuisce firmware.
