# QK-01 · riconciliazione del 20 dicembre 2026

**Il collegamento funzionale e la contabilità per membro sono riproducibili sulla base iniziale r4.** Il replay non è calibrato sul tempo del NAS. Restano separati l'aggiornamento della candidata, la qualifica SATA e la scelta di una politica di manutenzione.

[Comandi](README.md) · [Manifest delle evidenze](evidence/files.json) · [Riepilogo](evidence/report.json) · [Confronto](evidence/comparison.json) · [Controllo esterno](evidence/external.json)

Le aspettative di A3 sono state fissate in `f929a29` prima dei boot. Origine delle acquisizioni `4aa6ddcabd413523ff2b713011ee3bddb0f909bd`. Il pilota e i primi avvii di controllo sono esclusi dalla coppia. Host Linux con QEMU 10.2.1, dtc 1.7.0, Python 3.12.14, pexpect 4.9.0, smbprotocol 1.17.0, pyspnego 0.13.0 e smbclient 4.23.6. Samba guest 4.22.11, backend software. Nessun cambio della build in servizio.

## Catture

| Scenario | Host s | RSS figli KiB | JSON guest B | Richieste NBD | Byte rigiocati |
|---|---:|---:|---:|---:|---:|
| RAID1 rapido 1 | 41,39 | 230168 | 585510 | 3490 | 311545856 |
| RAID1 rapido 2 | 39,91 | 230168 | 587669 | 3503 | 311543808 |
| RAID1 esteso | 60,08 | 274648 | 690235 | 4097 | 368834560 |
| Singolo | 8,40 | 134240 | 48036 | 280 | 9356800 |
| Singolo, sonda spenta | 8,55 | 134648 | 2159 | non raccolte | esclusi |
| RAID0, 2 membri | 8,95 | 139124 | 86237 | 507 | 10183680 |
| RAID5, 3 membri | 10,39 | 146196 | 110898 | 657 | 15555072 |

Una vCPU, un guest per pipeline, affinità host 7 e 15 sullo stesso core fisico, priorità nice 15 e I/O idle, directory temporanea locale in home. Altri lavori funzionali consentiti su core distinti. Tempi monotoni del PC per il tratto acquisizione e riverifica, escluso replay. RSS dei figli è il massimo cumulativo fino a quel punto nel processo di acquisizione. Occupazione finale delle fixture da 426606592 a 498786304 B, senza overlay anonimi. Il picco disco rimane ignoto. Sul disco singolo la sonda aggiunge 45877 B alla cattura. La differenza temporale di circa −0,15 s con una sola osservazione per condizione non permette di stimare il sovraccosto. Le richieste a sonda attiva hanno tutte una risposta, senza perdite segnalate al confine osservato.

### Q0–Q2

Entrambe le immagini base sono rimaste integre. Il guest ha verificato i binari, l'attività dei dischi, gli hash dei file diversi per buffered e direct, l'assenza di errori ext4 e il rilascio del volume. Le prove RAID1 partono da copie vergini. Prima e durante il check si sono completati PUT e GET su due file distinti, uno per protocollo. Ciascuna fase ha consegnato 2097184 B per direzione. La somma dei due protocolli è bilanciata e il residuo applicativo è zero. Verificata la sovrapposizione delle attività in entrambe le repliche.

Il gestore ha ammesso il check nella condizione overdue della fixture. La posizione osservata dopo il secondo carico era 32768 su 262016. Ultima azione check, observer passed, idle, zero discrepanze e zero degrado. Nessuna differenza negli invarianti della coppia. Il confronto eseguito separatamente e quello ottenuto con `--resume` coincidono.

- Nella fase direct entrambe le prove registrano 2048 settori letti su md0 e sul primo membro, zero sul secondo. In scrittura si osservano 2066 settori MD e 2067 su ciascun membro. Duplicare anche le letture avrebbe aggiunto lavoro inesistente.
- Nella fase check ciascun membro legge 262016 settori, mentre md0 non registra letture logiche nella finestra. Il lavoro interno del check spiega perché un modello basato sui soli byte dei client ometterebbe buona parte dell'attività. Le scritture MD sono 4170 e 4168 settori. Ciascun membro registra rispettivamente 4191 e 4189. Non si può attribuire ogni settore aggiuntivo a una specifica operazione di journal.
- Nell'intera prima cattura il modello accetta 1854 e 1636 richieste. Ogni disco ha 61 flush e 50 richieste FUA. Le due repliche divergono di 13 richieste e 2048 B complessivi. Lo stesso pacchetto genera sempre la medesima cronologia virtuale. L'interleaving tra avvii distinti resta libero.

### Q3–Q4

I sei casi estesi includono SMB e NFS isolati, due avvii misti ai lati dell'ammissione del check e due casi misti successivi. Il massimo negoziato è stato raggiunto sul client con 122880 B e 8388608 B. Ognuno dei cinque casi SMB termina con richiesta da 4096 B e risposta di 16 B. Le quattro finestre miste superano il controllo di sovrapposizione. Il generatore NFS locale ha accumulato 34–221 tick nei casi misti. Il traffico lo osservato include il percorso locale e può risentire della cache. L'esercizio RAID0/5 verifica digest, ordine e conservazione delle richieste per membro. Non prova logica di parità o capacità di ricostruzione del simulatore.

### Q5 · isolamento dei guasti

[Guasti in QEMU](evidence/faults.json). Dispositivo assente, interruzione forzata e timeout hanno prodotto tre rifiuti con pulizia verificata. Le [mutazioni dei pacchetti](evidence/negative.json) collaudano separatamente il validatore. Nessun errore intenzionale viene interpretato come una misura.

## Modello ed esperimenti discriminanti

Nella coppia rapida il modello H0, con costi ipotizzati, contabilizza 3368 e 3381 callback IRQ, 21,016 e 21,097 ms di CPU simulata e latenza p99 per richiesta di 5,062 e 5,112 ms. Si tratta di tempi virtuali riferiti al solo percorso modellato. Gli intervalli fra gli ingressi mantengono le influenze del PC e della limitazione del disco emulato. Non rappresentano la durata che si avrebbe cambiando scheduling o hardware.

[Mutazioni e sensibilità](evidence/negative.json). Traslare l'origine host o comprimere i tempi delle risposte di backend lasciando fissi gli ingressi non cambia la cronologia modellata. Passando da 5000 a 10000 ns per settore, nella prima replica il servizio disco cresce di 1536700000 e 1505740000 ns sui rispettivi membri. Integrità e lavoro restano invariati. Un costo di flush inattivo non incide sul controllo sintetico. In QK-01B triplicare l'intervallo nominale tramite un servizio da 3000 ns sposta l'ultimo rilascio da 3000 a 9000 ns solo per il generatore dipendente. Nessuna retroazione raggiunge il guest.

## Registro sperimentale

La dimostrazione di [qk-cal-v1](calibration/README.md) riproduce il deposito delle previsioni, il confronto con storico e baseline, una verifica indipendente sintetica e il ritorno esplicito al profilo iniziale. Testati anche mancato miglioramento, regressioni, prova incompleta, cambio di unità, riutilizzo della sessione madre o della riserva e manomissione del registro. Il digest dopo il ripristino è `230e864db2bfdf18ec9224a06d79ce3ac99cb371568aee473c3150bc01ccac2b`. Il simulatore continua a usare i propri parametri esplorativi. Non è stato applicato alcun fit.

## Verifica esterna e storica

Il [catalogo](evidence/catalog.json) conferma l'archivio di 870 prove, 99 fisiche e 771 simulate, e i 13 flussi della migrazione. I sei lotti K6 provider includono 35 successi, quattro timeout, un arresto e due casi senza telemetria. Il confronto retrospettivo accetta pause-02 in sostituzione di pause-01, senza sommarli. La richiesta da 8 MiB del guest ha un riscontro in r1-1 con SMB isolato e in r1-3, r1-6 e r1-7 con NFS limitato. I sei casi s12 condividono la classe 120 KiB con NFS limitato. Differiscono durata, lavoro, macchina, cache e percorso del client. Lo stato MD fisico idle non convalida la fase check. Nessuna sottrazione di clock tra ambienti e nessuna taratura. Le riserve restano escluse.

Per decidere se il modello seriale sia trasferibile, il prossimo confronto deve osservare simultaneamente richieste pendenti prima del backend e completion per membro. A pari lavoro e geometria, un cambio di graduatoria dovuto alla profondità, alla cache o al feedback del client smentirebbe l'uso del replay a ingressi fissi per quella decisione. [Domini e passaggio](HANDOFF.md).

## Replica da checkout indipendente

Al commit `4aa6ddc`, A3 ha ripetuto i due boot da un altro checkout con il client sigillato e le [librerie private della stessa versione](audit/README.md#riprodurre-il-client-del-banco). Il [confronto originale](audit/independent.json) ha SHA-256 `ba81fd09cf923ffb19774a855e3d1a5870e200961eaa8ca3bea5ebc4bf6e3af8`. Entrambi i check sono terminati in idle, senza membri degradati o mismatch. Per ciascun membro si osservano 262016 settori letti durante il check, con 63 flush e 52 FUA sull'intero avvio. Il secondo boot sposta 106496 byte di letture da sdc a sdb a totale invariato. La sequenza delle richieste non è un invariante fra boot. I tempi di acquisizione host sono 37,485 e 39,435 s. Si tratta di una replica funzionale della stessa famiglia di sviluppo.

La prima invocazione autonoma del runner servizi ha restituito zero con cinque messaggi PASS. Il nostro controllo ne aspettava quattro e ha respinto l'acquisizione. Al commit `7df0657` il wrapper verifica anche il quinto risultato, integrità della root, e la presenza esatta di ogni tipo di controllo. I runner storici sono immutati.

La replica dei [due runner autonomi](evidence/legacy.json) dopo la correzione ha superato un controllo MD e cinque controlli sul banco servizi. Il confronto aggiuntivo fra la prima cattura e la seconda di A3 mantiene uguali gli invarianti. I dieci test del contratto e del registro, le prove di mutazione e il replay dei due pacchetti compressi sono passati. L'ultimo [scambio con B](HANDOFF.md#ultimo-scambio-fisico-ricevuto) è registrato separatamente.
