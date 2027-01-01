# TCP-CREDIT-01 · Contratti H3 e costo ARM

Prototipi per guest isolato su Linux 6.12.119. La configurazione H3 resta invariata. Le due unità IPv4 di riferimento ricompilate con GCC 13.3.0 coincidono byte per byte con gli oggetti del lotto H3. I programmi di prova non cambiano la p1, le route del PC o gli apparati fisici. Il laboratorio conserva gli oggetti e i disassemblati. I due JSON riportano impronte, conteggi e dati ridotti.

## Replay

Dalla radice del worktree del simulatore, con la directory privata di laboratorio disponibile. Usare un nome nuovo per ogni ripetizione. Lo script ricostruisce una vista privata dei sorgenti, ripristina i due originali di READ-03 e usa i comandi Kbuild registrati. La seconda fase riusa questa vista, esegue solo la configurazione alternativa e collega la routine di divisione originale in un eseguibile statico autonomo. Due esecuzioni indipendenti hanno dato JSON identici.

```sh
(
set -eu
umask 077
A="$PWD/tools/kirkwood-sim/tcpcredit/arm"
L="$(git rev-parse --path-format=absolute --git-common-dir)/../out/lab-results"
. "$L/hr-softirq-01/a/env"
export QEMU
D=$(mktemp -d "$L/tcp-credit-01/arm/replay.XXXXXXXX")
nice -n 19 python3 -B "$A/build.py" "$L" "$D/rx" > "$D/final.json"
nice -n 19 python3 -B "$A/pacing.py" "$L" "$D/rx/ref/src" "$D/tx" > "$D/pacing.json"
sha256sum "$D"/*.json
)
```

Per inserire solo il prototipo in una copia privata vergine del guest, usare `python3 -B patch.py ROOT dual`. Sono accettate anche le singole varianti `c1` e `c2`. La trasformazione verifica prima gli SHA di entrambe le unità. Il comando produce solo gli innesti e la funzione di pubblicazione del profilo. Il controllore del guest è separato. Per ritirare il codice scartare la copia privata.

## Apertura e vincoli RX

* In `net/ipv4/tcp_minisocks.c` 413–448 il listener fornisce il clamp, altrimenti vale `RTAX_WINDOW` in byte. Un buffer imposto dall'applicazione può limitarlo ulteriormente. Se il programma BPF non specifica il credito iniziale, vale `RTAX_INITRWND` in segmenti. Il calcolo sottrae 12 byte all'MSS locale in presenza dei timestamp.
* `tcp_output.c` 207–253 limita lo spazio disponibile, lo arrotonda per difetto a MSS se maggiore e applica il limite iniziale. La scala negoziata dipende dal massimo fra spazio, `tcp_rmem[2]` e `rmem_max`, limitato dal clamp. Vale `clamp(ilog2(spazio) - 15, 0, 14)`. Il limite rappresentabile è `65535 << scala`. Il SYN-ACK trasporta al massimo 65.535 byte senza scala. A MSS 1.448, I8/16/32 possono quindi offrire al più 11.584/23.168/46.336 byte. Un mittente a cwnd 10 MSS può spendere al più 14.480 byte del primo volo, salvi gli altri limiti. L'osservazione sul filo rimane necessaria.
* Il figlio eredita scala, finestra, soglia e clamp dalla richiesta (`tcp_minisocks.c` 564–573). `tcp_init_buffer_space` in `tcp_input.c` 575 adegua la disponibilità e la riserva applicativa. Non si rinegozia la scala a ogni RPC. La route iniziale vale per le nuove connessioni.
* Su p1 combined-8 e RC2, `/sbin/ip` punta allo stesso BusyBox 1.37.0. Il ramo metriche che contiene WINDOW e INITRWND è escluso da `#if 0` in `networking/libiproute/iproute.c` 512–662. La guida incorporata cita solo mtu e advmss. Per I/W occorre un client RTNETLINK di laboratorio, su route dedicate a peer isolati.
* `SO_RCVBUF` blocca il budget di memoria contro l'autotuning. Il rapporto fra memoria e dati dipende dalla geometria degli SKB. `tcp_set_window_clamp` (`tcp.c` 3691–3720) adegua anche la soglia e rifiuta zero fuori da TCP_CLOSE. Un cambiamento del rapporto alla crescita dell'MSS osservato (`tcp_input.c` 229–257) e l'aumento automatico del buffer possono sovrascrivere il clamp. Ripristinare alla cieca il vecchio valore o usare zero su connessione viva è scorretto.

## Consumo, decisione e annuncio

`net/sunrpc/svcsock.c` 1232, 1132, 409 e 366 collegano il marcatore di record di quattro byte e i frammenti di messaggio su pagine RPC a `sock_recvmsg(MSG_DONTWAIT)`. I parziali riusano lo stato del trasporto. Il percorso TCP ordinario passa da `inet_recvmsg` e `tcp_recvmsg_locked` (`tcp.c` 2797–2810), che contabilizza la porzione copiata e chiama `tcp_rcv_space_adjust` anche più volte per richiesta. Un PEEK può attraversare questo punto avanzando una sequenza locale. Non è il percorso ordinario di WRITE NFSD. I conteggi distinguono consumo TCP e completamento del filesystem.

In `tcp_input.c` 748–807, l'assenza di una stima RTT o un intervallo inferiore a `rtt_us >> 3` impediscono la decisione C1. Segue il calcolo firmato dei byte avanzati meno la coda residua. C1 campiona il profilo dopo questa sottrazione e prima del salto per mancata crescita. Linux aumenta il buffer soltanto con moderazione attiva, senza blocco utente e con nuovo valore superiore al corrente entro `tcp_rmem[2]`. Il riferimento di tempo e sequenza viene rinnovato anche senza crescita dopo il filtro RTT. A lettore completamente fermo C1 può restare senza occasione di attivazione.

Entrambi i profili applicano il minimo tra finestra nativa e tetto al ritorno ordinario di `__tcp_select_window` (`tcp_output.c` 3100–3208). Restano i controlli su memoria libera, MSS, 1/16 dello spazio consentito, soglia e arrotondamento. Se la finestra nativa è zero, rimane zero. I tetti sono multipli di tutte le unità di scala possibili. Con scala zero nessuno può ridurre il massimo rappresentabile sul filo. La via separata con shrink consentito e scala non nulla resta intatta. H3 predefinita ha `tcp_shrink_window=0`.

* `tcp_select_window` 260–310 preserva di norma il credito residuo riallineandolo verso l'alto, limita il risultato rappresentabile e lo scala. Rimane il percorso esplicito di finestra zero per ICSK_ACK_NOMEM. Il primo ACK dopo la decisione può ancora annunciare oltre il limite.
* `__tcp_cleanup_rbuf` 1459–1508 in `tcp.c`, in assenza di altro motivo di ACK, richiede copia positiva, ricezione aperta e doppio del credito corrente entro il clamp prima di valutare il nuovo credito. Per l'ACK di aggiornamento serve un valore positivo almeno doppio del residuo.
* Anche `__tcp_ack_snd_check` in `tcp_input.c` 5823 confronta la selezione interna con la finestra precedente nel percorso che decide il ritmo degli ACK. Restano quickack, ACK_NOW e l'eventuale rinvio per backlog. Una selezione può cambiare il momento dell'ACK anche prima di produrre un cambiamento visibile sul filo. Le decisioni e la costruzione del pacchetto rileggono separatamente il profilo. Nessun ACK è forzato dal controllore.

## Limiti del prototipo

Un solo scrittore chiama `revival_tc_set(mode, bytes)`. 0 disarma, 1 sceglie C1, 2 C2. I tetti ammessi sono 64, 128, 256 e 512 KiB. Un dato invalido disarma. Una parola a 32 bit pubblica generazione, modo e limite. C2 agisce alla prima selezione utile. C1 richiede anche il passaggio dal filtro RTT con quella generazione. La rinuncia è immediata alla prima lettura del profilo libero, senza scritture negli stati di autotuning. Il ritorno sul filo dipende dalle opportunità di annuncio.

Solo IPv4, locale 198.18.0.1 porte 4224 e 2049, remoto 198.18.0.2. Non esiste un filtro separato di namespace o interfaccia. Il guest usa un'unica coppia privata. C1 ha uno slot per servizio con porta remota e generazione a 16 bit, azzerato alla pubblicazione e all'inizializzazione della connessione. Ammettere un solo flusso per servizio in C1. Due client concorrenti sullo stesso servizio potrebbero invalidarsi a vicenda. La qualifica di una politica generale richiederebbe stato per socket, scadenza del profilo e recupero alla perdita del produttore. Nessun TTL è incluso in questo costo. Il guest richiede disarmo esplicito o ritiro della sessione di prova. Il limite C2 è comune a tutti i socket ammessi.

Con `TCP_CREDIT_TRACE` il guest fornisce sette contatori u32 nel seguente ordine.

| Indice | Evento nel perimetro ammesso |
|---|---|
| 0 | Ingresso in adjust |
| 1 | Filtro RTT superato |
| 2 | Ramo copied sopra il riferimento |
| 3 | Aumento reale di sk_rcvbuf |
| 4 | Campionamento C1, anche se il profilo è invariato |
| 5 | Ingresso nel selettore interno |
| 6 | Riduzione interna prima del pavimento sul credito già concesso |

Contatori diagnostici semplici per guest mono-core. Non attribuire a 6 il numero degli ACK modificati. Il test indipendente `fixture.c` verifica i corpi C degli helper su host e ARM926 con socket fittizio, 2.400 vettori per variante e architettura, incluso ritiro, filtri di indirizzo e porta, profilo invalido e riarmo C1. Il comportamento di TCP completo richiede il guest del dossier.

## Costo RX

Somma delle due unità, delta rispetto alla REF. GNU size include le sezioni in sola lettura in text. Conteggi statici da objdump escludendo i letterali. Le stime non includono il controllore esterno o la produzione della decisione di contesa.

| Variante | Δ text B | Δ data B | Δ bss B | setter | adjust | selettore interno |
|---|---:|---:|---:|---:|---:|---:|
| REF | 0 | 0 | 0 | — | 110 | 113 |
| C1 | 536 | 0 | 20 | 28 | 139 | 158 |
| C2 | 236 | 0 | 12 | 24 | 110 | 143 |
| dual | 552 | 0 | 20 | 32 | 139 | 158 |
| dual con sonde | 980 | 0 | 20 | 32 | 223 | 179 |
| direct C2 predecodificata | 168 | 4 | 0 | 15 | 110 | 136 |

`direct` usa una parola di limite già pronta, libera a ~0U. È una controprova di semplificazione, senza modifica alla dual del guest. La strumentazione richiede inoltre i 28 byte di contatori forniti altrove. `__tcp_transmit_skb` resta a 604 istruzioni statiche. Il selettore interno passa da 25 load a 40 in C1, 35 in C2, 34 in direct, sempre due store. Il prologo salva anche r3 e sl. Adjust conserva il suo prologo, le load passano da 26 a 35 in C1. Gli accessi condizionali effettivi dipendono dal cammino. Resta almeno il costo della lettura della parola globale anche sul ritorno ordinario disarmato.

La struttura `tcp_sock` resta di 1.728 byte, allineata a 32 byte come le linee L1. Il filtro usa il primo blocco di 32 byte. Clamp, finestra e `rcvq_space` sono rispettivamente a 1.204, 1.232 e 1.344 byte. Il collocamento relativo delle variabili globali dopo il link e i miss fisici non si deducono dai singoli oggetti.

La sensibilità è `100 × somma(eventi/s × cicli incrementali) / 1.600.000.000` in punti di CPU. Con 50 cicli ipotetici, 4.000 eventi/s costerebbero 0,0125 punti, 79.657 eventi/s 0,249. Queste frequenze sono esempi indipendenti. Sommare gli eventi dei socket, distinguere setter, decisioni e applicazioni e considerare anche il costo disarmato. Il conteggio IRQ non identifica la frequenza di selezione.

## Pacing TX · dipendenze e rientro

Nessuna patch TCP richiesta per il controllo per socket. H3 ordinaria ha CUBIC, PREEMPT_NONE, tick periodico a 100 Hz, HIGH_RES_TIMERS e NET_SCHED disattivati. Senza sch_fq il socket che richiede pacing usa il percorso interno. L'alternativa HR in `pacing.py` parte dalla configurazione H3 e con `olddefconfig` abilita solo HIGH_RES_TIMERS, TICK_ONESHOT e SCHED_HRTICK. Restano HZ100 e HZ_PERIODIC, HRTICK e HRTICK_DL disattivati come funzionalità scheduler di default (`kernel/sched/features.h` 66–67).

Il timer Orion offre clocksource e clockevent periodico e one-shot (`drivers/clocksource/timer-orion.c`). L'attivazione HR richiede anche clocksource valida per alta risoluzione e disponibilità del one-shot durante l'avvio (`kernel/time/tick-sched.c` 1682, `hrtimer.c` 1944). Il delta di configurazione dimostra fattibilità, senza attestare attivazione o costi di IRQ sulla macchina. È una proprietà generale dei timer del kernel, distinta dal limite di durata softirq sperimentato in HR-SOFTIRQ-01.

1. `net/core/sock.c` 1242 imposta `SO_MAX_PACING_RATE` in byte/s, 32 bit su H3. Usare un massimo strettamente positivo e finito. Qualunque valore finito, zero compreso, porta NONE a NEEDED e abbassa immediatamente il rate corrente se il nuovo limite è minore. Zero può sopprimere la divisione di pacing mentre altera ancora gli altri vincoli. Evitarlo.
2. La copia del listener in `sk_clone_lock` tramite `sock_copy` conserva i campi di pacing esterni all'intervallo sk_dontcopy. `inet_csk_clone_lock` e `tcp_create_openreq_child` portano la configurazione sul figlio. Agire sul listener dopo la creazione del figlio non lo aggiorna. Un servizio che non espone il socket, come NFSD ordinario, richiederebbe una propria integrazione. La disponibilità del controllo nell'applicazione di laboratorio non prova che sia distribuibile a tutti i servizi.
3. `tcp_input.c` 6344 imposta la cwnd iniziale in `tcp_init_transfer` da `tcp_init_cwnd`, con eccezione a 1 per più ritrasmissioni e undo_marker, e inizializza il controllo di congestione e i buffer. Sul lato attivo il SYN-ACK passa da `tcp_ack` prima di `tcp_finish_connect` (6571, 6612). Quest'ultima inizializza il trasferimento senza richiamare direttamente il calcolo del rate. Sul lato passivo ordinario `tcp_rcv_state_process` lo ricalcola esplicitamente dopo l'inizializzazione se manca cong_control (6901 e 6922).
4. Gli ACK che raggiungono `tcp_cong_control` con CUBIC ricalcolano il rate **anche in REF**. `tcp_update_pacing_rate` 952 calcola `mss_cache × 80000 × ratio × max(cwnd, packets_out)`, divide per srtt_us quando disponibile (RTT in microsecondi moltiplicato per 8) e limita al massimo del socket. Il rapporto predefinito è 200 sotto metà ssthresh, 120 altrimenti. Non tutte le elaborazioni di ACK raggiungono questa funzione.
5. `~0U` rimuove il massimo senza ripristinare NONE, senza alzare subito il rate e senza azzerare il debito. `getsockopt` restituisce il massimo. TCP_INFO espone rate e massimo con il valore illimitato esteso a 64 bit (`tcp.c` 4095–4101). Nessuno dei due prova da solo il ritorno allo stato iniziale. Per A/B/A indipendenti chiudere i figli e ricreare anche il listener se toccato. Una sequenza sullo stesso flusso misura il solo rilascio del massimo.

### Spaziatura, TSO, TSQ, ACK e TLP

`tcp_output.c` 1307 distingue il precedente tempo obiettivo e `max(precedente, tcp_clock_cache)` sul clock monotono. La contabilità aggiorna data_segs_out con il numero di segmenti dell'SKB prima della coda. Sul successo con originale conservato (1482), `tcp_update_skb_after_send` 1251 opera se stato diverso da NONE, rate diverso da 0 e ~0UL e contatore cumulativo almeno 10. **È incluso l'intero SKB che attraversa la soglia**. L'intervallo è la parte intera di `payload_B × 10^9 / rate_Bps` in ns. Il credito di ritardo rispetto al precedente obiettivo ne assorbe al massimo metà. Sul percorso speciale di ritrasmissione da copia (3439) l'aggiornamento avviene separatamente con credito nullo. Gli ACK puri senza originale non pagano questa divisione.

`tcp_pacing_check` 2579 verifica NEEDED e obiettivo futuro. Se il timer non è già in coda, arma un hrtimer assoluto pinned soft e trattiene un riferimento. `tcp_pace_kick` 1240 richiama la gestione TSQ e rilascia il riferimento. La verifica precede cwnd, snd_wnd e TSQ nel ciclo ordinario di `tcp_write_xmit` (2790) e si ripete in `tcp_xmit_retransmit_queue` (3513). Senza HR il timer viene servito alla granularità del tick periodico. Una nuova chiamata di invio, un ACK o TSQ possono offrire un'altra occasione dopo la scadenza logica prima della callback. Non si può assumere una pausa fissa di 10 ms a ogni SKB. Con HR restano i ritardi del software, le code e il lavoro concorrente.

Il rate incide anche su tre percorsi fuori dal timer.

* TSO (`tcp_output.c` 2020) parte da rate spostato di sk_pacing_shift, normalmente 10 bit, e aggiunge `sk_gso_max_size >> (min_rtt_us >> 9)` se lo shift è rappresentabile. Applica poi tetto GSO, divisione per MSS corrente, minimo normalmente 2 segmenti e limite sk_gso_max_segs. Ridurre il massimo non garantisce burst più piccoli, soprattutto a basso RTT.
* TSQ (2621) usa il massimo fra due truesize e rate spostato. Solo con NONE vale anche il limite tcp_limit_output_bytes, di default 1 MiB. Il limite raddoppia nel percorso di ritrasmissione. Restano l'eventuale compensazione di tx_delay e l'eccezione per coda di ritrasmissione vuota o con un solo SKB.
* In CUBIC HyStart (`tcp_cubic.c` 375–415), la compensazione della soglia sui treni di ACK può già dividere per il rate. La soglia è dimezzata soltanto con NONE. Il ritiro del massimo non annulla questo cambiamento.

TLP (`tcp_output.c` 2888–3000) richiede fra l'altro SACK, pacchetti in volo, early_retrans 3 o 4 e stato Open o CWR. Quando c'è RTT, parte da circa due RTT con aggiunta del minimo RTO se resta un solo segmento e di TCP_TIMEOUT_MIN_US altrimenti. Limite sul RTO residuo, conversione a jiffies e possibile ritardo di pacing in `tcp_reset_xmit_timer` (`include/net/tcp.h` 1416). Il probe di dati nuovi con push_one=2 incontra ancora il controllo di pacing prima dell'eccezione cwnd. La ritrasmissione diretta della coda segue un percorso diverso, con controllo dei dati ancora nell'host. Tenere separati probe, repliche di dati, DSACK e RTO.

### Divisioni su ARMv5TE

Il disassemblato di H3 conta 57 istruzioni statiche in tcp_update_pacing_rate, 65 in tcp_update_skb_after_send, 34 in tcp_pacing_check, 16 in tcp_pace_kick. Il post-invio passa da `div_u64_rem` a `__do_div64` con parte alta del dividendo diversa da zero, altrimenti può usare `__aeabi_uidivmod`. Il ricalcolo sugli ACK passa per `__div64_32` o `__aeabi_uidiv`.

`pacing.py` collega l'oggetto H3 `arch/arm/lib/div64.o` senza ricompilarlo. In QEMU ARM926 user-mode verifica quoziente e resto, traccia un'istruzione per blocco tradotto e conta le visite PC nel solo intervallo di `__do_div64`, comprese istruzioni predicabili. Esclusi chiamante, timer, code, cache, IRQ e costo della strumentazione. Le visite non misurano cicli né durata Feroceon.

| Divisore effettivo | 1.448 B | 28.960 B | 65.160 B |
|---|---:|---:|---:|
| 64 o 128 MiB/s | 13 | 13 | 13 |
| 80, 96, 110 o 112 MiB/s | 270 | 270 | 270 |
| 100 MB/s decimali | 243 | 227 | 243 |
| 125 MB/s decimali | 227 | 211 | 227 |

Il percorso rapido per le potenze di due è esplicito in `arch/arm/lib/div64.S`. Conta il **rate effettivo**, che può scendere sotto il massimo impostato. A 110 MiB/s un SKB di 65.160 byte genera una spaziatura teorica di 564.921 ns prima del credito. Un SKB di 1.448 byte genera 12.553 ns. Per le divisioni sugli ACK, a MSS 1.448, cwnd 10, massimo fra cwnd e pacchetti in volo 10 e rapporto 200, i divisori 2.000 e 2.048 danno 195 e 13 visite. Questo costo può esistere già in REF. La proiezione deve quindi separare il numero di SKB addebitati, i ricalcoli su ACK, il tasso di richiamo del timer e i segmenti effettivi sul filo.
