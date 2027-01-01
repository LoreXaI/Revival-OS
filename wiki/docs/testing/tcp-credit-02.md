# TCP-CREDIT-02 · Quale lavoro si può evitare prima di regolare TCP?

**Resta preferibile la configurazione H3 ordinaria.** Nel perimetro di [TCP-CREDIT-01](tcp-credit-01.md), neppure una scelta a posteriori con conoscenza dei risultati recupera un vantaggio a regime. La domanda più utile per il futuro è se, prima di preparare una risposta, il servizio possa distinguere lavoro già svolto, riuso possibile e lavoro ancora da eseguire.

Revisione offline per la 1.91 del ramo del simulatore, [codice 3bc22eaa](https://github.com/LoreXaI/Revival-OS/tree/3bc22eaa3ca2013e7d5b12c8d7ef2508174b264d/tools/kirkwood-sim/tcpcredit/review02). Nessuna nuova sessione sul banco, dipendenza a runtime o modifica al kernel.

## Serve un classificatore più potente?

La [seconda riduzione](evidence/tcp-credit-02/v1/ablation.json) riusa le cinque simulazioni sigillate da [learning.json](evidence/tcp-credit-01/v1/learning.json). Per ogni famiglia valuta tutte le scelte disponibili a regime, mantenendo domanda, perturbazioni e vincoli. Per misurare il limite del classificatore concede poi persino azioni diverse nelle due fasi conoscendone gli esiti. È una verifica a posteriori impossibile nell'uso reale.

| Direzione | Regressioni su alternative | Regressioni con regola manuale | Con soglia a 128 KiB |
|---|---:|---:|---:|
| RX | 13/28 | 9/14 | 9/14 |
| TX, per ciascuna configurazione timer | 26/28 | 13/14 | 12/14 |
| Duplex, per ciascuna configurazione timer | 59/84 | 13/14 | 13/14 |

**183 regressioni e 69 risultati entro i margini su 252 confronti correlati.** Nessuna azione a regime supera il criterio congiunto di latenza, avanzamento, scarti e completamento. La soglia sulla coda RX o sul volo TX risparmia una regressione per timer soltanto nello sviluppo. In apertura RX il caso di sovraccarico migliora, dieci casi peggiorano e tre restano nella fascia. Alla prima richiesta RX tutti e quattordici restano nella fascia. L'apertura e la prima richiesta TX e duplex peggiorano in tutti i casi del modello.

Per le azioni esplorate si possono eliminare tutti gli ingressi della regola aggiuntiva. Non servono letture di stato, rami, timer o notifiche in produzione. Questo limite riguarda il campione discreto, non tutte le politiche TCP concepibili. L'albero di verifica riconosce un controllo sintetico separabile. La mancata selezione non è dovuta all'impossibilità di rappresentare una soglia.

## Quanto cambia con i soli timer ad alta risoluzione?

[Discriminante su 24 dosi REF](evidence/tcp-credit-02/v1/timers.json), quattro avvii ARM926 in ordine base, HR, HR, base. Stesso HZ100, socket nuovi senza richiesta di pacing. Mediane per avvio e differenze HR meno base. Il riferimento A/A è descrittivo. Con concorrente si usano coppie adiacenti, da soli le due REF che racchiudono i limiti.

| Indicatore | Prima coppia | Seconda coppia | Scarto interno massimo |
|---|---:|---:|---:|
| 16 dosi concorrenti, CPU in tick | −0,5 | 0 | 4 |
| Completamento in ms | −5,354 | −5,962 | 7,209 |
| p99 dell'eco in ms | +1,900 | −0,847 | 2,215 |
| 8 dosi singole, CPU in tick | 0 | +1 | 2 |
| Completamento in ms | −3,804 | +2,840 | 13,498 |
| p99 del corpo in ms | +0,536 | +8,800 | 4,004 |

Il p99 su 64 passi coincide con il massimo. Un solo peggioramento supera la fascia. Nessun vantaggio robusto con HR da sola. I tick comprendono le due estremità e tutte le fasi. Rimangono ignoti costo inattivo, IRQ, puntualità e impatto Feroceon. La prova HR-SOFTIRQ-01 variava la durata delle softirq e non isola questi effetti.

In Linux 6.12.119 [HIGH_RES_TIMERS seleziona TICK_ONESHOT](https://github.com/gregkh/linux/blob/v6.12.119/kernel/time/Kconfig#L191-L197) ed è compatibile con HZ_PERIODIC. [Orion](https://github.com/gregkh/linux/blob/v6.12.119/drivers/clocksource/timer-orion.c#L93-L106) dichiara entrambe le modalità. La precisione nel leggere l'ora e la capacità di programmare una scadenza sono proprietà distinte. [highres=off](https://github.com/gregkh/linux/blob/v6.12.119/kernel/time/hrtimer.c#L711-L760) agisce solo sul kernel predisposto. H3 forza la riga compilata con CONFIG_CMDLINE_FORCE. Gli argomenti esterni sono sostituiti anche nel [percorso DT](https://github.com/gregkh/linux/blob/v6.12.119/drivers/of/fdt.c#L1063-L1064). L'alternanza col solo bootloader non è quindi praticabile sulla H3 attuale. Non risulta una misura fisica che dimostri l'ottimalità della scelta storica.

## Cosa insegnano i precedenti?

| Fonte | Idea da verificare su Revival | Limite |
|---|---|---|
| [ICTCP, CoNEXT 2010](https://sigcommconfs.hosting2.acm.org/co-next/2010/CoNEXT_papers/13-Wu.pdf) | Concedere incrementi tenendo conto del traffico aggregato sulla stessa porta e dell'RTT. | La quota di rete può esserci anche a core saturo. Manca una prova di molti mittenti sincronizzati sulla stessa porta. |
| [Remy, MIT](https://web.mit.edu/remy/) | Conservare ipotesi e obiettivi, valutare famiglie intere fuori dall'ambiente di progetto. | L'esito dipende dalle azioni disponibili e dal modello. |
| [Symbolic Distillation, NeurIPS 2022](https://papers.neurips.cc/paper_files/paper/2022/hash/4574ac9854d4defe3bf119d07b817084-Abstract-Conference.html) | Ridurre la decisione a regole interpretabili e confrontare con l'euristica. | Qui la ricerca discreta consente già di escludere un guadagno aggiuntivo a regime. |
| [Breakwater, OSDI 2020](https://www.usenix.org/conference/osdi20/presentation/cho) | Misurare il ritardo fra richiesta pronta e inizio del lavoro sul server. | Trasportare crediti nelle RPC richiederebbe client cooperanti. Una finestra TCP non misura il lavoro di una RPC. |
| [Planter](https://arxiv.org/abs/2205.08824) e [SENIC](https://cseweb.ucsd.edu/~ssradhak/Papers/senic-nsdi14.pdf) | Separare generazione e applicazione, misurare costo di tabelle e regolatori. | Switch programmabile e NetFPGA hanno capacità diverse dal MAC Kirkwood. |
| [Envoy](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/adaptive_concurrency_filter.html) e [NGINX](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html) | Distinguere il limite al lavoro simultaneo da un limite di frequenza per chiave. | Un client può avere più connessioni e richieste di costi diversi. |
| [Ceph mClock](https://docs.ceph.com/en/latest/rados/configuration/osd-config-ref/) | Separare riserva, peso e limite per lavoro applicativo e manutenzione. | Una quota di IOPS non rappresenta anche il tempo sul core. Le protezioni restano prioritarie. |
| [CAKE](https://www.bufferbloat.net/projects/codel/wiki/CakeTechnical/) | Valutare equità e ritardo di coda nella direzione in cui si controlla l'uscita. | H3 è senza NET_SCHED. Nessuna equivalenza dimostrata con l'ammissione applicativa. |

La [lettura integrale di ICTCP](https://github.com/LoreXaI/Revival-OS/blob/3bc22eaa3ca2013e7d5b12c8d7ef2508174b264d/tools/kirkwood-sim/tcpcredit/review02/ICTCP.md) distingue quota per interfaccia, decisioni su ACK e verifica di equità. Nel lavoro originale, con quattro mittenti da 256 kB e prima del collasso, il controllo riduce il risultato da 879 a 607 Mbit/s. Per riaprire questa pista serve un peggioramento dell'ultimo completamento con più peer sincronizzati rispetto alla stessa domanda sfalsata. Separare scarti a monte, ricezione locale e ritardo del servizio. Un limite interno non restituisce capacità su una tratta già satura a monte.

## Quale informazione arriva prima del costo?

Sul solo Linux del PC, due aperture indipendenti dello stesso inode e un file distinto di contenuto uguale, 1 MiB ciascuno. Con anticipo inibito sui descrittori sintetici e intervalli da 512 KiB sfalsati di 256 KiB, mincore osserva i seguenti gruppi di pagine da 4 KiB.

| Stato | Prefisso | Intersezione | Coda | Stessa posizione su altro inode |
|---|---:|---:|---:|---:|
| Prima delle letture | 0 | 0 | 0 | 0 |
| Dopo la prima | 64 | 64 | 0 | 0 |
| Dopo la seconda | 64 | 64 | 64 | 0 |

Il kernel condivide già le pagine residenti. Il nome del file da solo non prova che l'intervallo sia presente. Un riferimento in cache può inoltre richiedere lavoro successivo per copia, firma, cifratura e invio. Questa controprova misura la residenza locale, senza inferire latenze o operazioni disco su H3.

Una futura prova di ammissione dovrebbe considerare la prima richiesta decodificata, il volume e l'intervallo, la classe e il ritardo prima di iniziare. Per flussi persistenti rivalutare solo al cambio di domanda. Usare eventi già presenti e restituire il percorso ordinario quando i dati mancano o scadono. Evitare scansioni della cache e delle connessioni. Confrontare intervalli sovrapposti, lontani e su inode distinti alla stessa domanda, controllando il ritardo del servizio prioritario e il completamento di tutti i lettori. Nessun demone, intervento sui dischi o nuova campagna richiesti.

## Replay

[Timer](evidence/tcp-credit-02/v1/timers.json) · [Scelte e cache](evidence/tcp-credit-02/v1/ablation.json) · [Manifesto](evidence/tcp-credit-02/v1/manifest.json) · [Impronte](evidence/tcp-credit-02/v1/SHA256SUMS.txt)

Da `tools/kirkwood-sim`, con LEARN impostata sulla directory prodotta da tcpcredit.model.learning. L'ultimo comando con directory locale opzionale esegue il controllo su due soli file temporanei. Senza secondo argomento ripete solo il confronto delle azioni. Nessuna invalidazione globale della cache.

```sh
python3 -B tcpcredit/review02/timers.py
python3 -B -m unittest tcpcredit.review02.test_ablate
python3 -B -m tcpcredit.review02.ablate "$LEARN" "$DIRECTORY_LOCALE_PRIVATA"
```
