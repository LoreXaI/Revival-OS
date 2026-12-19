# ETH-00 · contatori del poll mv643xx

Patch isolata per Linux 6.12.119 r4. SHA-256 del driver di ingresso `4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b`. Il simbolo booleano `CONFIG_MV643XX_ETH_POLL_STATS` richiede `MV643XX_ETH` e rimane spento di default. Con il simbolo attivo, `ethtool -S` aggiunge 29 contatori a 64 bit per interfaccia dopo `rx_overrun`. Il profilo LCD Lab può così continuare a fare a meno di TRACEPOINTS. Nessun parametro runtime, evento per pacchetto, identificativo, indirizzo o contenuto del traffico.

Si calcolano differenze fra letture di estremità sulla stessa porta e sulla stessa istanza del driver. Le letture ethtool aggiornano anche i MIB, con il costo e gli effetti MMIO già presenti. Un riavvio o una nuova probe azzera la serie. I contatori sopravvivono allo stop e alla riapertura di una stessa istanza. Niente divisione se il denominatore è zero. Aggregati per porta, senza serie temporali o separazione per coda o flusso.

| Nomi con prefisso comune `poll_` | Unità e limiti |
| --- | --- |
| `count`, `budget`, `returned` | Callback, somma dei budget e somma dei valori restituiti. |
| `zero`, `repoll`, `complete_calls` | Chiamate a budget zero, ritorni pari al budget positivo e tentativi di completamento. Un repoll richiesto non garantisce una successiva esecuzione. Il driver r4 ignora il booleano di `napi_complete_done`. Si conta la decisione prima del rilascio, senza dedurre il successo. |
| `ns`, `max_ns` | Somma e massimo dalla probe. Due `ktime_get_ns()` fra ingresso nel poll e fine della raccolta di lavoro. Includono sonde di ownership e possibili interruzioni, escludono aggiornamento dei contatori, riarmo timer, complete e riabilitazione IRQ. Media di finestra Δns / Δcount. Il massimo non va differenziato. |
| `link`, `tx_kick` | Invocazioni del gestore link e di txq_kick, anche senza riavvio effettivo. |
| `tx_desc`, `tx_skbs` | Descrittori recuperati normalmente e skb realmente estratti e consumati su TX_ENABLE_INTERRUPT. Esclusi recuperi forzati su link down o teardown. Un solo skb TSO può coprire molti descrittori. Non misurano ACK, pacchetti sul filo o esito di trasmissione. |
| `rx_desc`, `rx_gro` | Descrittori consumati inclusi errori, e skb passati a napi_gro_receive. La differenza deriva dal delta unsigned rx_dropped di questa callback. In questo driver solo rxq_process incrementa quel campo, una volta per scarto. Nessuna garanzia di consegna applicativa. |
| `refill_calls`, `refill_attempts`, `refill_ok`, `refill_fail` | Chiamate alla routine, allocazioni tentate, slot ripristinati e allocazioni fallite. Il controllore r4 entra con oom falso e, al primo fallimento, sopprime ulteriori tentativi fino a un altro poll. Il controllo finale di un ring già pieno vale una chiamata e zero tentativi. Escluso il refill di open. |
| `pending_tx`, `pending_kick`, `pending_rx`, `pending_refill`, `pending_link` | Poll con almeno un bit della rispettiva classe osservato in uscita, incluso refill sospeso per OOM. Ogni maschera è letta una volta. Eventi IRQ concorrenti e lavoro apparso nel MAC possono sfuggire. Un bit rimasto dopo un quantum esatto può indicare solo una verifica da ripetere. |
| `repoll_no_rx`, `repoll_tx_only`, `repoll_refill_only` | Ritorni a budget positivo pieno con zero RX consumati. Le ultime due categorie richiedono anche che l'unica classe con lavoro addebitabile sia TX o refill, rispettivamente. Le verifiche a costo contabile nullo e i kick sono compatibili. |
| `ready_in`, `ready_out`, `deferred_rx` | Poll con almeno una testa RX già ceduta dalla DMA all'ingresso o all'uscita. Il terzo richiede almeno una stessa coda in entrambi i campioni e zero descrittori RX consumati su tutta la porta. Comprende teste errate, non identifica ACK, non attesta un ritardo di flusso. Il criterio può perdere rinvii parziali fra code. |

Controlli sui delta per ETH-00, con prefisso `poll_` omesso.

- `count = zero + repoll + complete_calls`.
- `returned = link + tx_desc + rx_desc + refill_ok` nel poll r4. Una variante che forza il ripoll oppure separa le quote cambia questa identità.
- `refill_attempts = refill_ok + refill_fail`, `tx_skbs ≤ tx_desc`, `rx_gro ≤ rx_desc`.
- `deferred_rx ≤ min(ready_in, ready_out)`. Può esserci una testa pronta anche senza il bit software RX.

## Concorrenza e costo

Il campione è locale alla callback. Il temporaneo che conta gli skb TX è privato del NAPI della porta, azzerato all'ingresso e aggiornato solo nel reclaim non forzato. Il ramo di link down resta distinto. Nessuna lettura aggiuntiva di stato dopo `napi_complete_done`. La patch conserva il comportamento di riabilitazione IRQ di r4 e il suo limite preesistente. Un lock dedicato con salvataggio IRQ protegge aggiornamento e copia del gruppo di contatori in ethtool anche su ARM32, senza coprire MMIO, i gestori o l'elaborazione dei pacchetti. La coerenza garantita riguarda il solo gruppo `poll_*`. L'ownership delle teste RX è campionata per budget positivo usando esclusivamente la parola cmd_sts di uno slot pubblicato per coda. La guardia acquire/release rende visibili i ring solo dopo l'inizializzazione completa, necessaria perché open abilita NAPI in anticipo. Stop cancella la guardia dopo napi_disable, prima di liberare i ring.

Ogni poll strumentato paga due letture del clock, fino a due letture di ownership per coda, contabilità locale e una breve sezione critica con IRQ disabilitate. Le misure di costo reale richiedono due build appaiate. Nessun risultato runtime sul NAS. Nessuna modifica dell'ordine di servizio, del budget, dei timer, delle transizioni DMA o della politica di completamento.

## Verifiche locali

`git apply --check --verbose` con ricerca del repository limitata al tree kernel, `patch --dry-run -p1` e `scripts/checkpatch.pl --no-tree` puliti. Se il tree Linux è annidato sotto un altro repository, impostare `GIT_CEILING_DIRECTORIES` alla directory genitore del tree e verificare che entrambi i file risultino controllati.

`python3 test-eth00.py <driver-patchato.c>` compila il poll e i suoi helper diagnostici estratti dal sorgente usando stub host per scheduler, code, DMA, clock e lock. Copre TX 64 seguito da RX, scarto con wrap unsigned, link e kick, errore di refill immediato o parziale, retry, quantum esatto, budget zero, guardia ring e ownership senza bit software. I rami reali di mapping, concorrenza IRQ e hardware richiedono verifica separata.

Cross-compilazione dell'oggetto con GCC ARM 13.3.0, flags della ricostruzione r4 da Kbuild con percorsi adattati alla copia, `-fstack-usage` e simbolo esplicito solo per il caso attivo. Valori in byte.

| Oggetto | .text da objcopy | text da GNU size | mv643xx_eth_poll da nm -S | Stack statico del poll | Chiamate ktime_get |
| --- | ---: | ---: | ---: | ---: | ---: |
| r4 | 15992 | 20968 | 1348 | 88 | 0 |
| ETH-00 spento | 15988 | 20964 | 1348 | 88 | 0 |
| ETH-00 attivo | 17424 | 23676 | 2644 | 136 | 2 |

Il codice complessivo degli oggetti è diverso anche a diagnostica spenta, incluse costanti di riga per WARN. Il disassemblato ARM del solo poll coincide fra r4 e spento dopo aver rimosso indirizzi di riga, indirizzi numerici prima dei simboli e codifica binaria delle BL relative, conservando operandi, nomi simbolici e rilocazioni. 360 righe con SHA-256 `066bad781218088985e08b3b279fe7031ecaab13d4253931aba7276ad3f0b725` senza newline finale.
