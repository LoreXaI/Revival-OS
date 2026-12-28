# SIM-07 · Concorrenza su un core

Il modello confronta la consegna di un servizio con il lavoro che gli altri riescono a completare nello stesso intervallo. È pensato per il laboratorio sperimentale Kirkwood. Le cifre di capacità hanno valore di scenario. Il [dossier con i verdetti](../../../wiki/docs/testing/sim07.md) separa controlli ARM926, archivi fisici già noti e ipotesi.

## Come si riproduce un contrasto?

Dalla directory `tools/kirkwood-sim` con Python 3.11 o successivo, senza privilegi e senza accesso al NAS, eseguire

```sh
python3 -B -m sim07 --case '{"primary":"smb1","disk":"raid1","rival":"nfs"}'
python3 -B -m sim07 --case '{"primary":"smb1","disk":"raid1-check","rival":"nfs"}'
python3 -B -m sim07 --case '{"primary":"smb8","disk":"raid1-check","rival":"nfs"}'
python3 -B -m sim07 --verify --jobs 4
python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
```

La prima coppia aggiunge il check a parità di lettura. La seconda varia la dimensione della READ. Il comando di verifica confronta i digest e rigenera le tabelle della [serie v1](../../../wiki/docs/testing/evidence/sim07/v1/manifest.json) dai sorgenti nel checkout. Non riavvia le sessioni già consumate. `python3 -B -m sim07.matrix --jobs 4` rende il JSON di tutta la matrice su stdout. `python3 -B -m sim07.score` ricalcola i verdetti per le prime due sessioni ARM e lo storico 92.

## Qual è il contratto di calcolo?

- La [configurazione Case](model.py) usa di norma 49 MiB, GE0, RAM, READ cifrata da 1 MiB QD1 e costo di base. Il concorrente usa GE1 salvo `other_port="GE0"`. I valori di `rate` sono MiB/s offerti al concorrente, zero per la domanda libera. Con ritmo imposto il primo blocco parte subito e le scadenze successive decorrono dall'origine. [Prezzi di rete](NETWORK.md) e [lavoro MD](STORAGE.md) dichiarano dati e ipotesi.
- La CPU segue il calendario intero di [SIM-05](../core/clock.py). Un evento IRQ è atomico, la NAPI e il lavoro differito hanno priorità sui task. Il quanto dei task è 2 ms. I prezzi dei servizi sono in µs. Per ciascun tratto sospeso il residuo ritorna in coda. Le risorse autonome di uguale nome sono FIFO. Le direzioni di ogni MAC sono separate, DMA è condiviso, i trasferimenti possono procedere mentre il core serve altri produttori. Il lavoro IRQ è aggregato per gruppi di trasferimento. La granularità di questi eventi non permette di dedurre la latenza del singolo interrupt.
- Le fasi sincrone di un blocco sono seriali. Per misurare la causalità modellata guardare `path_us` nella matrice. CPU propria, attesa della CPU comprese le preemption, servizio dei dispositivi, loro code e ritardi imposti ricostruiscono esattamente il tempo del primo servizio. La vista `cpu_by_actor_us` suddivide la stessa CPU per produttore, quella per contesto comprende anche il riposo. Non sommare le due viste. `completed` conta solo operazioni di blocchi completati. Il servizio CPU già consumato da operazioni pendenti resta addebitato.
- Si termina con l'ultima consegna primaria. `max_gap_us` include l'attesa della prima, `tail_unfinished_us` è il tempo trascorso dall'ultima consegna osservata alla fine. Le code del concorrente e del controllo non vengono drenate. `bytes_at_2s` consente di confrontare lo stesso orizzonte anche se cambia la durata del GET. Vale null se il primario è già finito prima. `switches` conta i cambi di flusso ai traguardi di un MiB, non i context switch del kernel.
- I profili di fondo impongono 0, 21, 12 o 9 ms ogni 100 ms. La dashboard opzionale è un impulso ogni 15 s. `phase_us` sposta anche la fase del fondo periodico. `wake_us` avvia con ritardo solo gli accessi a disco. `recovery_us` è un ritardo imposto alla pubblicazione che raggiunge metà volume. `cache_penalty_pct` aumenta il prezzo CPU del worker. Nessuna di queste variabili misura lo stato interno del silicio.
- `variant` varia simultaneamente più costi. I tre valori low/base/high sono punti di sensibilità, senza probabilità assegnata. I limiti del calendario sono 120 s simulati e tre milioni di eventi. Il superamento termina la simulazione con errore. L'alternativa `serial_rx` trattiene il secondo flusso fino alla fine del primo, per controllare una spiegazione estrema della banda aggregata.

## Cosa si può riusare?

Il [censimento](COVERAGE.md), le [regressioni storiche](HISTORY.md) e i [due controlli di meccanismo](guest/README.md) documentano cosa sostiene ciascuna conclusione. La prima verifica indipendente è interna al guest. Rimangono fuori dalla qualifica quantitativa il MAC reale, l'arbitraggio del bus, il costo esatto degli osservatori, cache e dischi, la concorrenza ordinaria e il trasferimento dei coefficienti dalla P4 alla 96. Un nuovo uso predittivo richiede una sessione indipendente con criteri fissati in anticipo.

## Un limite di offerta aumenta la somma dei byte utili?

`python3 -B -m sim07.offered --jobs 4` confronta 44 offerte per profilo, compresa la domanda libera, a parità di geometria. Il primario SMB è sempre disponibile. Si limita solo il concorrente RX oppure NFS. Gli intervalli (0,6], (1,6], (0,5] s condividono la stessa origine e terminano prima che si esaurisca il GET. Il controllo addebita al massimo un blocco pendente per flusso e per bordo in entrambe le alternative, 4,25 MiB complessivi di margine conservativo. È un filtro per la discrezione delle consegne. Non misura la variabilità del banco. I punti di parità esatta delle tre finestre sono distinti dai massimi grezzi. Il controllo successivo del caso NFS a prezzo alto include altri quattro percorsi da 400 MiB su 40 s.

`break_even_ms_per_s` è il divario di banda fra domanda libera e ultimo limite sotto la parità, diviso per la banda libera e moltiplicato per 1000 se positivo. Indica quanta capacità aggiuntiva dovrebbe perdere il solo caso libero per annullare il vantaggio, ipotizzando produttività costante e nessun costo in più nel limitato. Non equivale a millisecondi di CPU o ad attesa TCP osservata. Il modello non inietta una probabilità di perdita crescente e non contiene il controllo di congestione Linux. Non può né stabilire né escludere una soglia fisica.

Il [riesame TCP](tcp.py) distingue contatori del mittente, del destinatario e globali, oltre alle due cronologie su orologi separati. La coppia fisica del turno 84 ha due soli livelli a pari dose. La famiglia RX misura anche i DSACK. I conteggi TX non dimostrano l'origine dei buchi. La [prova applicativa su ext4](guest/b03/README.md) e la [verifica in tmpfs](guest/b04/README.md) non misurano il recupero TCP.
