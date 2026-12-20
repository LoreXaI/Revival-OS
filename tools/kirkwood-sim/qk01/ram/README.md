# BUS-01 · Banda utile e lavoro concorrente su Kirkwood

La campagna confronta lo stesso lavoro su memoria privata a diverse dimensioni, poi con le periferiche attive. Il primo riferimento è H3/r5 del TS-419P+. Le prove funzionali ARM926 verificano strumenti e integrità. Le durate del guest restano escluse dalle stime fisiche.

## Misure e confini

- **RAM.** Lettura con quattro accumulatori, scrittura tramite `memset` e copia tramite `memcpy`. Ogni punto opera su 32 MiB dopo inizializzazione e riscaldamento. Taglie per buffer di 16, 256, 1.024 e 8.192 KiB. La copia usa due buffer disgiunti. Tre rotazioni per taglia. I controlli fuori misura verificano contenuti e somma di lettura.
- **Accessi dipendenti.** Un ciclo pseudocasuale attraversa una volta ogni nodo da 32 byte prima di tornare al primo. Seguono 1.048.576 letture dipendenti, una parola per nodo. Confrontare tutte le taglie adiacenti entro la stessa replica. Cache, traduzione degli indirizzi e costo del ciclo concorrono agli scalini. Verificare le capacità L1/L2 indipendentemente prima di dare un nome agli scalini.
- **Copia.** Chiamate libc da 64, 1.500, 4.096, 122.880 e 1.048.576 byte, origine e destinazione su due aree da 4 MiB. Gli offset 0/0, 0/1 e 1/1 si riferiscono a basi allineate a 64 byte. Ogni blocco riparte allo stesso allineamento. Controllare anche gli spazi fra blocchi, senza includere la verifica nel tempo.
- **Unità.** Banda utile = byte logici / secondi / 2²⁰. Per una copia la domanda logica di memoria è doppia. La CPU processo in ns per byte esclude il lavoro esterno al processo. Indicatore di punta = massimo delle mediane per operazione con la taglia indicata. La conferma sostenuta è una serie distinta di tre rotazioni con buffer da 8 MiB e 64 passaggi, 512 MiB per operazione. Riportare mediana e intervallo. Gli estremi del clock CPU e del clock monotono vengono campionati in sequenza. Conservare anche differenze negative di pochi microsecondi fra tempo trascorso e CPU. Nessuno dei due è un contatore del bus DDR. Nessuna conversione automatica in coefficienti di `core-v1`.

## Riproduzione

Dalla directory `tools/kirkwood-sim/qk01`, con compilatore ARM Linux compatibile nel campo CC e una directory privata nuova in OUT. Gli eseguibili sono destinati a prove locali su dati sintetici. Non includere chiavi, host, dump o credenziali nei risultati.

```sh
flags="-std=c11 -O2 -Wall -Wextra -Werror -march=armv5te -marm -mfloat-abi=soft -static -s"
"$CC" $flags ram/probe.c -o "$OUT/probe"
"$CC" $flags ram/sustain.c -o "$OUT/sustain"
"$CC" $flags -fno-builtin-memcpy -ffunction-sections -Wl,--gc-sections ram/cache.c -o "$OUT/cache"
python3 -B -m ram.study > "$OUT/ram-plan.json"
python3 -B -m ram.sustain > "$OUT/sustain-plan.json"
python3 -B -m ram.cache_report > "$OUT/cache-plan.json"
python3 -B -m unittest test_ram test_cache_report
```

Per ogni punto RAM usare `probe OP SIZE_KiB TOTAL_MiB SEED`, per la conferma `sustain OP SIZE_KiB TOTAL_MiB SEED`, per cache `cache` seguito dai singoli argomenti di `argv`. Tenere separati i piloti. I tre riduttori accettano come argomento un file JSONL con i soli record della rispettiva serie completa, nell'ordine fissato. Richiedere anche uscita zero dei processi, stesso avvio, nessuna anomalia del sistema e rimozione verificata delle fixture. Conservarne la prova separata. Registrare arresti e casi incompleti con il loro identificativo originale.

## Concorrenza

Prima qualificare ciascun produttore isolato a domanda fissa. Confrontare con partner concorrente sulla stessa geometria e su intervalli del clock monotono del NAS. Identificare i provider e la copertura prima di confrontare le durate. Tenere separati i tempi di verifica, conteggiare una volta sola IRQ e settori, distinguere volume MD e membri. Il tratto comune va da max(inizi) a min(fini) quando è positivo. Dividere per la durata di ciascun produttore e riportare entrambe le coperture. Un intervallo comune di processi indica coattività del carico, senza provare contemporaneità dei trasferimenti DMA. Durata meno CPU include prelazioni, attese e lavoro di altri contesti.

Per XOR distinguere la copia su singolo canale, la parità e le richieste effettive di Linux MD. Nel kernel H3 mancano dmatest, Async TX DMA e rimozione dei moduli. La prova diretta richiede un banco dedicato con recupero, driver e strumenti verificati. Riprendere i riferimenti di XOR-DMA-01. Misurare separatamente preparazione, invio, completamento e costo CPU per taglia contro software a pari dati. Ripetere per canale, poi insieme e con CESA. Non dedurre la latenza di attivazione da un singolo punto a 4 KiB.

### Sensibilità e riferimenti storici

Da questa directory il comando seguente rigenera tre profili con lo stesso lavoro, prezzi CPU invariati e banda ipotetica di 128, 256 e 512 MiB/s. Il caso centrale deve riprodurre le impronte già pubblicate. Il secondo comando usa gli oggetti Git delle misure storiche S12. Occorre la storia del ramo Ethernet al commit 389ded37. Il controllo dei digest precede l’estrazione. Le letture sono attribuite ai membri del 7042, senza attribuzione fisica alle baie.

```sh
python3 -B ram/sensitivity.py "$OUT/sensitivity.json"
python3 -B ram/history.py "$OUT/history.json"
```

Per ripetere una riduzione dai dati pubblici usare `python3 -B -m ram.evidence FILE.json`. Le colonne sono il tempo di partenza relativo alla prima misura della stessa serie, le durate osservate e i contatori. Si ricostruiscono solo la geometria fissata dal piano e gli estremi ridondanti. La verifica di integrità e la provenienza delle singole esecuzioni richiedono le ricevute originali, controllate prima dell’estrazione. Il registro pubblico non conserva PID, nomi utente o epoche del sistema.

### Intervalli delle applicazioni

Per la prova CESA usare la sonda standalone e il validatore di [Samba 138d4fc](https://github.com/LoreXaI/Revival-OS/tree/138d4fc84636ec1a53ae347e3f36a475d4835ae0/tools/smb-datapath/backend-close/native), modalità `nettle 120 full` o `marvell 120 full`. Il messaggio da 8 MiB + 80 B è il denominatore. Le 69 richieste per ciascuna delle due fasi descrivono lavoro richiesto al provider. La quantità trasferita fra periferica e memoria rimane ignota. La finestra TX va da `snap a` a `snap b`. Conservare separatamente il blocco da `b` a `c`, che include la verifica Nettle anche nel caso Marvell. Nessuna quota di CPU o byte interpolata nelle intersezioni. Il rapporto CPU/durata usa il solo contesto indicato, con eventuali scarti di lettura conservati.

```sh
python3 -B -m unittest test_bus
python3 -B -m ram.coactivity ../../../wiki/docs/testing/evidence/qk01/bus-v1/pairs.json
```

Per ogni serie `bus-pairs-v1` i tempi in ns condividono il clock monotono del NAS entro la prova, con origine traslata all'inizio del primo carico. Lo stesso identificatore `work` richiede stessa operazione, geometria e domanda. Gli intervalli di controllo sono distinti da quelli in concorrenza. Ogni rapporto divide la mediana delle prove con intersezione positiva per la mediana di tutti i controlli corrispondenti. Il campo `coverage` segue l'ordine dei carichi. Per `after_tx` il primo denominatore è il blocco di verifica e il secondo il carico associato. `within_tx` verifica il contenimento completo. Nessun campione senza intersezione viene perso, ma la sua durata resta fuori da quel confronto. Non sommare tempi CPU di scope sovrapposti, né convertire il calo di throughput in un contatore di contesa MBus.

Per tornare ai profili precedenti basta usare gli allegati `core-v1` e `dma-v1`. BUS-01 non aggiorna coefficienti, firmware o servizi. Conservare soltanto aggregati e tempi relativi nella wiki, controllando digest, piano e integrità sui grezzi privati. Gli script di analisi non contattano il banco.

Con due contesti distinti su un core si può delimitare la CPU della copia dentro il TX. Siano `I` la durata comune, `C` e `T` i tempi CPU di copia e thread TX, `Wc` e `Wt` le rispettive durate. Fuori dal TX si possono consumare al massimo `Wc − I` unità di CPU della copia. Dentro il TX, al massimo `Wt − T`. Quindi l'intervallo condizionato ai campioni è

```text
max(0, C − (Wc − I)) ≤ CPU copia durante TX ≤ min(C, I, Wt − T)
```

Gli estremi presuppongono clock esatti e finestre CPU coincidenti con quelle monotone. Le chiamate di lettura avvengono in sequenza. Segnalare casi incompatibili e non interpretare scarti dell'ordine del campionamento. Una quota positiva dimostra disponibilità del core per altro lavoro durante la richiesta, senza misurare il tempo di attività autonoma del motore. Un limite inferiore nullo lascia la domanda aperta.

### Rete e storage a domanda limitata

Per riprodurre le mediane usare `python3 -B -m ram.matrix ../../../wiki/docs/testing/evidence/qk01/bus-v1/matrix.json` e `python3 -B -m unittest test_matrix`. Le prove cambiano l'ordine dei carichi fra le rotazioni. I valori sono descrittivi. Una velocità vicina alla domanda massima imposta indica che il produttore è riuscito a seguirla. Per stimare capacità e latenza di servizio occorrerebbero altre misure.

- Ogni finestra SSH trasferisce 24 MiB sintetici con digest e un'offerta di 2 MiB/s. TX indica dati inviati dal NAS, RX ricevuti dal NAS. Comprende client, server, socket, copie, pacing e cifratura SSH. Il costo CPU del solo percorso NIC rimane nullo nel senso di dato mancante (`null`). Il tempo dell'host resta separato.
- Le letture da Linux MD sono dirette, blocchi da 1 MiB e offerta da 8 MiB/s per dieci secondi. Il lettore verifica ogni blocco e contabilizza i byte completati. La finestra include le pause del generatore. Le differenze di settori degli endpoint esterni comprendono anche traffico di sistema. MD e membri descrivono gli stessi dati a due livelli. I totali dei due membri non distinguono attività simultanea da accessi in sequenza fra porte.
- I tempi monotoni delle singole sonde hanno la stessa origine relativa entro la prova. Le marche NIC e gli estremi esterni usano separatamente `/proc/uptime` sul NAS, a passi di 10 ms. I due domini non vengono sottratti. Il supervisore attende la marca di inizio NIC prima di avviare gli altri carichi. Il termine della rete può precedere la fine del loro intervallo comune. Sottrarre al massimo la distanza fra fine NIC e campione esterno finale, maggiorata di un passo, deducendo da questa distanza la coda monotona osservata dopo l’intervallo comune. Un limite inferiore zero lascia aperta la simultaneità. Questi limiti descrivono finestre dei programmi, indipendentemente da quando sono servite le singole richieste.
- Per ripetere una prova fisica serve una nuova autorizzazione alla fixture su RAID. La serie è circoscritta a un file sintetico da 768 MiB su RAID1, creato in directory privata esclusiva, controllato per identità e SHA-256 prima e dopo, poi rimosso. Nessun dispositivo grezzo, file utente o cambio firmware. Le sole prove di rete usano memoria temporanea.

`cpu_ticks` contiene i primi otto delta della riga aggregata di `/proc/stat`. La quota occupata esclude idle e iowait. Include sistema, processi concorrenti, campionamento e verifica successiva. Non va sommata alle misure per thread.
