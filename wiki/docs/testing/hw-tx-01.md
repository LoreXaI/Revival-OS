# HW-TX-01 · Il 6282 può ridurre le raffiche Ethernet?

**In simulazione sì, a domanda intermittente. Sul NAS resta da identificare il regolatore.** L'archivio fisico del TS-419P+ conferma 200 MHz su GE0 e GE1 nello stesso avvio diagnostico. Manca l'esito del probe per ciascun controller. Conservare il driver della candidata 1.91. Il prossimo passo di ASYM-01 è leggere lo stato software già rilevato da Linux durante una diagnostica prevista.

[Indice](index.md) · [Aggregazione in OPT-02](https://github.com/LoreXaI/Revival-OS/tree/76a75921218feeb6009d4961df27042656a24422/tools/kirkwood-sim/opt02/tx) · [ETH-06 F6](eth06-f6.md) · [Ricevute originali del 94](evidence/eth06/char-94-v1/receipts.json)

## Che cosa sappiamo del 6282?

| Dato | Evidenza e limite |
| --- | --- |
| Clock | ETH-06 91 R4, caratterizzazione 94. Le intestazioni cache91 di 25 posizioni complete per porta riportano direttamente `mp->t_clk=200000000`, 2.000.000 tick per jiffy e HZ 100. Un unico avvio, distinto dalla candidata. |
| Code | H3/96, Linux 6.12.119. Il percorso Device Tree parte da parametri azzerati, imposta la dimensione dell'anello e lascia il numero al valore predefinito. Il driver alloca il supporto per otto code, configura una TX per porta e richiede di pubblicarne una. Il controllo passivo di OPT-02-PHY conferma una sola tx-0 esposta per porta. I 512 descrittori TX di GE0 risalgono a F5. |
| Priorità | Se il probe identifica OLD o NEW, Linux richiede priorità fissa impostando a uno il bit di indice 0 per q0. Nessun uso della costante WRR oltre alla definizione in H3. |
| Layout e registri | Negli archivi ETH-06, H3, PHY-01 e diagnostica, QK-NET, SYS-01, SATA-01-R e OPT-01 consultati manca la lettura di `tx_bw_control`, dei registri di porta e coda e dei crediti correnti. Il driver H3 non espone un dump tramite ethtool. |

Sulla candidata di riferimento `b91e2f8` le note kernel e il DTB corrispondono alla ricevuta di avvio CTR + MC-14. I due controller del DTB H3-01B hanno basi distinte e ciascuno ha un figlio con indice locale zero. Per confrontarli serve il ruolo della porta oltre a `port_num`.

## Come distinguere gli indirizzi e i valori?

La tabella usa gli offset relativi a **ciascun controller**. Per entrambi i figli Linux aggiunge 0x400 alla base condivisa. Il layout NEW corrisponde alle costanti MOVED. Il vecchio offset di priorità coincide con il controllo seriale Kirkwood e il vecchio rate con lo stato di porta nel HAL. Una ricerca alla cieca sarebbe ambigua.

| Funzione | OLD | NEW | Richiesta Linux con 200 MHz e MTU 1500 |
| --- | --- | --- | --- |
| TXQ_FIX_PRIO_CONF | 0x44c | 0x4dc | OR con 1 per q0 |
| TX_BW_RATE | 0x450 | 0x4e0 | 320, passo 3,125 Mbit/s |
| TX_BW_MTU | 0x458 | 0x4e8 | 6 unità da 256 B |
| TX_BW_BURST | 0x45c | 0x4ec | 65.535 unità, 16.776.960 B |
| TXQ_BW_TOKENS(q) | 0x700 + 16q | idem | 0x00500000 all'inizializzazione |
| TXQ_BW_CONF(q) | 0x704 + 16q | idem | 0x03fffd40 |
| TXQ_BW_WRR_CONF(q) | 0x708 + 16q | idem | nessuna richiesta osservata nel codice |
| Credito corrente di porta | ignoto | 0x780 nel HAL | semantica da confermare sul 6282 |

Il [driver Linux](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c) richiede 1 Gbit/s e 16 MiB all'apertura. La capacità satura un blocco prima di 16 MiB. Se il probe restituisce ABSENT, salta rate, MTU, burst e priorità di porta. Le scritture di inizializzazione della coda seguono comunque il loro percorso. L'oggetto ARM della candidata conferma i rami e gli shift. Non si può dedurre il credito corrente dal valore iniziale.

Il [HAL Marvell](https://github.com/MarvellEmbeddedProcessors/u-boot-marvell/blob/7250729a77289e375195264ae9fac3d8ebe3a3e3/board/mv_ebu/common/mv_hal/eth/gbe/mvEthRegs.h#L118-L132) documenta anche il contatore di porta. La [routine di inizializzazione](https://github.com/MarvellEmbeddedProcessors/u-boot-marvell/blob/7250729a77289e375195264ae9fac3d8ebe3a3e3/board/mv_ebu/common/mv_hal/eth/gbe/mvEth.c#L531-L565) assegna alle code usate 0x3fffffff e 0x03ffffff e azzera la soglia MTU per disattivare il limite. È un precedente, senza prova del codice eseguito dal bootloader del NAS.

Le [specifiche 6281, §§8.8.4–8.9](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=146) descrivono soglie e ricarica. Nelle [tabelle 456–459](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=593) la capacità di coda occupa i bit 31–16 e il rate i bit 14–0. Linux colloca la capacità dal bit 10. Anche se il probe restituisse NEW, resterebbe da provare la codifica della coda. Nessuna decodifica automatica con le maschere del 6281.

## Quando si conserva il vantaggio dei lotti grandi?

Modello di [OPT-02](opt02.md) con 8 MiB allineati, lotti fino a 256 KiB, 33 letture, 129 invii e 96 MSG_MORE. Si mantengono le operazioni del produttore e si varia il tempo di uscita delle trame. Il driver segmenta in software i gruppi TSO prima dei descrittori. Nella FIFO ideale cambiare il raggruppamento da 1 a 16 o 22 trame cambia il numero di completamenti ipotizzati senza alterare la durata. Porta e coda devono avere entrambe credito sufficiente. Con una sola coda la durata da sola non identifica quale livello limiti.

| Domanda | Riferimento a 1 Gbit/s | Porta a 900 Mbit/s, 16 KiB |
| --- | --- | --- |
| 90 MiB/s, durata | 88,880 ms | 88,880 ms |
| 90 MiB/s, treno massimo di dati utili | 262.144 B | 140.456–166.520 B |
| Sempre pronta, durata | 71,302 ms | 77,849–79,091 ms |

Controprova con credito all'inizio pieno, soglia stretta oltre 1.536 B, q0 non limitante, ricarica anche durante la trasmissione. A 200 MHz il rate 288 equivale a 288 unità da 1/64 B ogni otto cicli ordinari. Su 40 fasi da un ns la durata satura cambia al massimo di 39 ns a parità di addebito. La variazione maggiore viene da quali byte si scalano per trama, 1.538 o 1.514 a MSS pieno. Nel primo caso la raffica cala del 46,4%, nel secondo del 36,5%. Con lotti da 64 o 128 KiB a 90 MiB/s il limite non interviene nella FIFO di OPT-02. Nessuna stima di CPU risparmiata, occupazione dei descrittori o perdita evitata.

## Cosa confrontare in ASYM-01?

A 900 Mbit/s 16 KiB si ricaricano da zero in circa 145,64 µs di silenzio. La [mediana di 192,471 µs per gruppi di 16 al ricevitore](evidence/phy01/v3/clock.json) include traffico ed è inferiore ai 196,864 µs necessari a serializzare 16 trame piene. I [salti di 9, 9 e 12 MSS del turno 94](evidence/eth06/physical-94-v1/igb.json) distano 567,446 e 1.150,813 µs nello stesso episodio. Questi intervalli non misurano il silenzio del trasmettitore. Anche le 99 ritrasmissioni del [turno 85](evidence/eth06/t0-85-v1/observed.json) sono un'osservazione distinta. Nessuna delle serie permette di attribuire le perdite al regolatore.

Il derivato diagnostico aggiunge un attributo sysfs 0400. Restituisce campi in RAM, compreso l'esito del probe originale. Applicazione, compilazione del singolo oggetto ARM, ispezione e inversione verificate offline. Nessun nuovo accesso al NAS e nessuna modifica a firmware o registri. Al prossimo accesso diagnostico utile B potrà censire le code esportate e, se presente il derivato, leggere una volta il profilo per interfaccia. Con 0 si chiude la pista di porta per quel driver. Con 1 o 2 servono ancora conferma dei campi e prova del comportamento sul filo. In assenza dell'attributo il layout resta ignoto.

[Strumenti e patch diagnostica](https://github.com/LoreXaI/Revival-OS/tree/73f57418624e48b51efdaf6a2a362b4ecf8a1b81/tools/kirkwood-sim/hw-tx-01) · [Clock anonimizzati](evidence/hw-tx-01/v1/clocks.json) · [Calcoli e sensibilità](evidence/hw-tx-01/v1/result.json) · [Manifesto e riproduzione](evidence/hw-tx-01/v1/manifest.json) · [Impronte](evidence/hw-tx-01/v1/SHA256SUMS.txt)

## Quali vincoli trasferiamo ad ASYM-01?

Il [preflight della 1.91](evidence/opt02phy/v1/preflight.json) conferma una sola tx-0 esposta su ciascuna porta, MTU 1500, portante GE0 presente e GE1 assente a quel bordo. Manca hw_tx_profile. Il clock di 200 MHz è quello osservato nel precedente avvio diagnostico. I [28 bordi di SIM-07C](evidence/sim07c/v1/mac.json) hanno contatori PAUSE nulli. La negoziazione attiva resta da accertare. Conservare il riferimento operativo H3 e i replay precedenti.

**Due questioni indipendenti.** La [patch di giugno 2008](https://lists.openwall.net/netdev/2008/06/03/49) precede la [prima revisione B indicata al 18 settembre](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=788). La C del 2 dicembre rivede le descrizioni ai punti 43–44 della tabella 816. Manca la B da confrontare. Nel §8.9 bastano dieci bit per le velocità esemplificate. La tabella 457 assegna quindici bit al rate. Le costanti di inizializzazione vendor e una Gigabit satura non identificano il layout. NETA è una generazione distinta.

- [Doppia decodifica](evidence/opt02phy/v1/layout.json). Per 0x03fffd40 la coppia rate e capacità vale 320 e 16.776.960 B con impacchettamento Linux, 32.064 e 261.888 B con tabella 457, bit riservato 15 valorizzato. La vicinanza a 256 KiB non implica un limite utile a 1 Gbit/s. Per il profilo teorico di coda 900 Mbit/s e 16 KiB, 0x00010120 darebbe invece 256 B nel secondo caso.
- Nella tabella 456 il credito è con segno su 31 bit in unità di 1/64 B. La conversione da 256 B richiede uno shift di 14. Linux usa il rate come operando. Il credito richiesto equivale a 80 KiB a 1 Gbit/s e 72 KiB a 900 Mbit/s, cioè 655,36 µs alla velocità richiesta. La motivazione e la saturazione iniziale sono ignote. Con credito di 72 KiB, soglia stretta di 1.536 B, ricarica ogni otto cicli e dose satura da 8 MiB, la prima pausa arriva dopo 140.456 B utili con taglio immediato a 16 KiB o 680.920 B se l'eccesso si consuma. Sono scenari limite. Con capacità 256 B e soglia 1.536 B il modello può impedire il progresso. La tabella 458 distingue QMTU, quindi si conserva anche la sensibilità a soglia zero.

**EJP.** Il [HAL Marvell](https://github.com/MarvellEmbeddedProcessors/linux-marvell/blob/c8ae519736bba6de02ace596b438f14d168648ae/crypto/ocf/kirkwood/mvHal/mv_hal/eth/gbe/mvEth.c#L2432-L2477) prevede il modo. La [tabella 460](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=595) assegna IPG a Q2 e Q3. Le etichette HI e LO del [HAL](https://github.com/MarvellEmbeddedProcessors/u-boot-marvell/blob/7250729a77289e375195264ae9fac3d8ebe3a3e3/board/mv_ebu/common/mv_hal/eth/gbe/mvEthRegs.h#L136-L137) a 0x7a8 e 0x7b8 sono in ordine inverso rispetto alla priorità descritta. Con clock di sistema ipotizzato a 200 MHz il campo a 14 bit ha passo 5 ns e massimo 81,915 µs. Verificare riferimento temporale, arbitraggio a quattro code, full duplex oltre 10 Mbit/s e assenza di flow control atteso. Q2 da sola resta un'ipotesi.

| Profilo futuro | Vincolo da isolare |
|---|---|
| REF | SW0 verso HW0, regolazione originale. Confrontare prima il limite di porta a registri separati e solo dopo quello Q0 se risolta la codifica. |
| MAP2 | SW0 verso HW2, regolazione originale. Preservare indice software per container_of, lock, anello e SRAM. Tradurre puntatori, comandi, priorità, maschere TX e cause END e DONE. Controllare comando attivo in spazio hardware prima della conversione per NAPI. |
| EJP2 | Stessa mappa di MAP2. Solo dopo verifica di completamenti, TSO, reclaim, bilanci NAPI, errori, reset e riavvio. Misurare prima raffica e regime separatamente. |

[Prototipo offline](https://github.com/LoreXaI/Revival-OS/tree/eae04971c89307a01b80a892004079ae797d9bd2/tools/kirkwood-sim/hw-tx-01) e [8.192 combinazioni](evidence/opt02phy/v1/qmap.json). Verificata la prima azione su eventi sintetici, inclusi bit estranei, credito TX, refill, RX e link. Una causa HW2 grezza selezionerebbe erroneamente l'anello software 2. Il modello non esegue il driver. Conservare per B i soli dati già esposti di code, clock, profilo, PAUSE e link. Crediti, registri e tempi sul filo restano ignoti. Nessun accesso MMIO o attivazione. Replay e impronte in [OPT-02-PHY](opt02phy.md).

## HW-TX-02

**Il risultato è recuperabile in RAM su entrambi i kernel, ma le interfacce già presenti non lo pubblicano.**
La verifica offline riguarda H3 1.91 e RAID1-READ-03B-C, Linux 6.12.119 su Kirkwood.
GE0 e GE1 restano entrambi da osservare. Non caricare il prototipo durante una qualifica che richiede
il kernel intatto. Per una prossima compilazione diagnostica resta preferibile l'attributo di HW-TX-01.

[Esiti e impronte delle due build](evidence/hw-tx-01/passive-v1/result.json) ·
[Manifesto](evidence/hw-tx-01/passive-v1/manifest.json) ·
[Verifica](evidence/hw-tx-01/passive-v1/SHA256SUMS.txt)

### Quale dato conserva il driver?

In `drivers/net/ethernet/marvell/mv643xx_eth.c`, `infer_hw_params()` scrive registri
durante il probe e conserva la classificazione nel controller. Non richiamarlo.
`tx_set_rate()` e `txq_set_fixed_prio_mode()` consumano il campo. Né le operazioni
ethtool della build, né gli attributi sysfs, le code esposte o i contatori pubblicano
questo risultato. Gli indirizzi del DT identificano i controller, senza predire il layout.
Non ricavarlo dal clock, dal numero di code o dal carrier. Nessun accesso ai registri
è necessario per leggere la classificazione software.

| Controller nel DTB SATA-01B | Risorsa descritta | Figlio con reg 0 | Esito fisico |
| --- | --- | --- | --- |
| GE0 | 0xf1072000, 0x4000 byte | ethernet0-port@0 | ignoto |
| GE1 | 0xf1076000, 0x4000 byte | ethernet1-port@0 | ignoto |

L'osservatore distingue i nodi genitore sotto `/ocp@f1000000`. Entrambi i figli hanno
numero di porta locale zero. Prende un riferimento al platform device, tenta il lock
senza attesa, verifica binding completato, nome del driver e risorsa, poi legge una volta
`tx_bw_control` e rilascia tutto. Questo ordine evita di scambiare per esito 0 la memoria
azzerata già pubblicata da `platform_set_drvdata()` prima di `infer_hw_params()`.
Le due osservazioni sono indipendenti. Una sola riga risultante se entrambe valide.
0 significa controllo assente secondo Linux, 1 layout vecchio, 2 nuovo. Resta distinta
la prova del funzionamento sul filo.

### Quanto dipende dalla build?

Riferimento documentale main `64feeda2`, codice su experimental/kirkwood-sim
`f3dc9358`, confronto con il kit congelato `1f98ffba`. Le immagini di ritorno H3
`6f23c4f9` e diagnostica `86dc41a5` contengono ciascuna la propria zImage e il DTB
`5864b79f`. Note diverse, oggetto Marvell identico `79f6b2c8`. La p1 storica
`464d73db` del kit resta separata dalla RC2 `67d1d758`. Nessuna transizione.

Il replay `tools/kirkwood-sim/hw-tx-02/check.py` ricava la dichiarazione dai due
sorgenti fissati e usa le intestazioni generate e gli export di ogni build.
Struttura privata condivisa di 24 byte su ARM, intero a offset 12 confermato da
store del probe nei due vmlinux e load del lettore. Non serve duplicare la struttura
privata di porta. Tutti gli 11 import sono esportati nei due kernel, compresi quelli
GPL. Moduli esterni identici di 4.032 byte, SHA256 abbreviato `6467bba7`.
`CONFIG_MODVERSIONS=n` e vermagic comune non proteggono da altri layout privati.
Una build diversa richiede nuova verifica. Il modulo non attesta da solo l'immagine.
Il replay ARM926 in spazio utente con primitive simulate copre 9 coppie e 28 rifiuti,
compresi nodo o driver assenti, lock occupato, risorsa errata e campo invalido.
Non copre caricamento, gara reale di rimozione o accesso al silicio.

### Quale costo rimane dopo la lettura?

Con `CONFIG_MODULE_UNLOAD=n` un init riuscito resterebbe residente. Il prototipo
restituisce invece deliberatamente `-ECANCELED` dopo la riga completa, senza registrare
callback, timer o file. In `kernel/module/main.c` il ramo di errore di `do_init_module()`
sincronizza RCU e chiama `free_module()`. La verifica è sul sorgente. Un eventuale
riscontro richiederebbe una nuova riga correlata, il ritorno previsto e assenza del modulo
residente. Un errore del caricatore da solo non prova nulla. Nessuna ripetizione automatica.

Il caricamento esterno imposta il flag di taint `O` prima dell'init, anche su un possibile
rifiuto successivo. Restano anche i messaggi del kernel. Solo il riavvio ripristina
una sessione senza quel flag. Nessun invio al banco. Se in futuro il dato diventasse
necessario prima di una ricompilazione, rivalutare con A e B il costo residuo soltanto
a prove concluse e prima di un riavvio già previsto.
