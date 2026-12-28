# MEM-04 · Quale memoria è spendibile dal NAS?

## Piano prima della riduzione

Metodo Revival 1.1, main 6e61704 verificato sul remoto, simulatore 8dccbd9. Solo archivi già raccolti. Separare TS-419P+ H3 e P4, diagnostiche 85 e 91 R4, composizione 96 e revisioni successive. I dati QEMU, di laboratorio PC e di altre versioni possono servire a controllare il riduttore, senza accorparli alla memoria del NAS. Sono note le dimensioni nominali di [MEM-02](../qk01/mem02/ethernet/README.md).

1. Cercare fotografie con unità e ordine verificabili, da riposo o bordo iniziale a carico e rientro. Conservare MemTotal, MemFree, MemAvailable, cache, slab, recuperabile, sporco, writeback, socket, pressione e swap quando presenti. Le quantità sovrapposte non si sommano. Non usare l'assenza come zero. Distinguere il minimo campionato dalla memoria garantita.
2. Confrontare gli estremi per lo stesso avvio e la stessa prova. Ci aspettiamo che libera e disponibile possano divergere. Verificare anche la direzione opposta e l'eventuale persistenza al rientro. Se mancano interni o controlli separati lasciare aperto il picco o il ritorno. Nessuna riserva fissa dedotta da un caso o dai 512 MiB nominali.
3. Separare addebito e occupazione dei ring per porta aperta, dati già in volo, socket, carico per servizio e costo delle sonde. Confrontare configurazione e sorgenti effettivi. Conservare per le connessioni gli intervalli di sensibilità dove il dato diretto manca. Evitare di sottrarre due volte la memoria già attribuita in MemAvailable.
4. Distinguere polling o risvegli degli osservatori SYS-01, costo di acquisizione e traffico di servizio. Il controllo minimo per riaprire una decisione richiede stesso profilo e stessa domanda, un intervallo di drenaggio e prova che l'eventuale riserva non sottragga cache utile o impedisca manutenzione, standby e avanzamento concorrente.

## Risultati

**Conservare il recupero nativo di Linux e i ring di serie.** Una riserva fissa richiederebbe una misura in carico delle pagine effettivamente sacrificabili. Nel lotto fisico H3 di BUS-01 il recupero diretto ha scandito 1.106 pagine durante una finestra in cui MemAvailable è persino aumentata di 316 KiB. I dati dei singoli processi indicano invece dove sperimentare un limite al lavoro in anticipo.

### Quanto si può recuperare?

La fotografia passiva H3 riporta in KiB 514.616 totali, 5.852 liberi, 476.752 disponibili stimati, 300.124 in Cached e 2.812 in Shmem. Dirty, Writeback e SwapTotal valgono zero. I 470.900 KiB di scarto fra disponibile e libera comprendono stime di recuperabilità e riserve. Sommare cache, Shmem o slab a MemAvailable produrrebbe doppi conteggi. La fotografia non identifica la cache utile, il costo del suo ricaricamento o il margine minimo.

[BUS-01](../qk01/ram/README.md), H3, due matrici verificate, variazioni globali fra i bordi. La colonna scansioni conta finestre con almeno un incremento. Le altre due contano pagine scandite, anche ripetutamente. Mancano pagine effettivamente liberate, responsabile e durata delle attese.

| Carico | Finestre | Δ MemAvailable mediana KiB | Scansioni | pgscan_direct | pgscan_kswapd | pgmajfault |
|---|---:|---:|---:|---:|---:|---:|
| SSH RX su tmpfs | 3 | −24.556 | 2 | 552 | 5.447 | 0 |
| SSH TX anche con CESA o copia | 9 | −72 | 0 | 0 | 0 | 0 |
| SATA anche con TX, CESA o copia | 12 | −542 | 4 | 1.154 | 6.806 | 2 |

Il controllo RX trasferisce 24 MiB a 2 MiB/s offerti e conserva il file in tmpfs fino alla pulizia prima del ciclo successivo o alla chiusura (`bus_matrix.sh`, righe 27, 129–174). Dopo il calo di 25.648 e 24.556 KiB nei primi due cicli, i bordi iniziali successivi recuperano 23.248 e 23.536 KiB. Il terzo cala di 23.212 KiB senza scansioni e manca una misura dopo la pulizia finale. Il file spiega la scala del calo, attribuirlo al socket sarebbe improprio. Dirty e Writeback nulli ai bordi e nessun aumento di nr_written nelle 12 finestre SSH su tmpfs. Nel lotto SATA nr_written cresce di 9 e nr_dirtied di 18. Il controesempio iniziale è sata-tx-cesa-copy-r1. I due fault maggiori appartengono invece a sata-tx-r1.

### Quanto costa il servizio?

12 GET per serie. Differenze appaiate di MemAvailable in KiB rispetto alla rispettiva baseline, una connessione e un albero SMB ai due bordi attivi, zero al rientro. Le osservazioni di gruppo durano fino a diversi secondi. Il marcatore active precede il trasferimento. Il picco globale durante il GET resta ignoto. RSS di gruppo può ricontare pagine condivise. VmHWM è il massimo residente storico del singolo worker verificato ai due estremi.

| Serie | Minimo osservato | Δ attivo mediano | Δ dopo GET mediano | Δ rientro min / mediana / max | Δ VmHWM mediano |
|---|---:|---:|---:|---:|---:|
| MEM03-close H3 | 416.424 | −914 | −1.002 | −2.032 / −246 / +1.092 | +16.532 |
| SYS-01 e08 OFF | 412.028 | −728 | −752 | −960 / −240 / +1.244 | +16.492 |

Rientro sotto baseline in 10/12 e 9/12. Né un singolo residuo né il marcatore cold dimostrano perdita di memoria o cache fredda. RSS mediano del gruppo al bordo iniziale 23.282 e 23.034 KiB rispettivamente.

H3/P4 Direct120 su D per 49 MiB, ordine 8/1/1/8 MiB e profondità uno. Δ VmHWM **+8.384 / +1.152 / +1.088 / +8.384 KiB**. Col client predefinito +16.496 a 8 e +5.260 a 1. Limite server, buffering client e concorrenza sono da controllare insieme. Il caso B2 da 526 ritrasmissioni e il controllo igb OFF finale senza eventi condividono +1.088 KiB. Δ MemAvailable di B2 ai bordi +128 KiB. Non si può localizzare da questi campioni un picco di socket o una pausa TCP. Esclusi i tentativi incompleti B1 precedenti a r3.

**Sensibilità separata.** Un addebito aggiuntivo ipotetico di 64–1.024 KiB complessivi per socket NAS comporta 256–4.096 KiB per quattro connessioni e 1–16 MiB per sedici. Non identifica limiti TCP, memoria occupata o pagine uniche. Contare a parte solo copie private simultanee effettive. Non cumulare tale ipotesi con RSS o pagine già addebitate senza verificare durata e proprietari.

### Capacità, occupazione e sonde

Linux 6.12.119 H3, MTU 1500, ARM 32 bit. Valori predefiniti del sorgente `H3.c` (171–177, 1661–1684, 1954–2011, 2063–2125, 3014–3035) e [layout MEM-02](../qk01/mem02/ethernet/README.md), configurazione ref 96, MAX_SKB_FRAGS 17. Una coda per verso in assenza di override di piattaforma. Nessuna lettura ethtool aggiuntiva.

- RX per slot 16 B descrittore + 4 B puntatore + 2.016 B truesize iniziale. Il mapping DMA di 1.536 B fa già parte dei 1.824 B del frammento, oltre ai quali si contano 192 B di testa. TX 16 B descrittore + 1 B tipo mapping + 256 B intestazione TSO. Con 128/512 risultano **391 KiB logici per porta aperta**, 782 per due. Allineamento, arrotondamento, SRAM eventuale, frammenti trattenuti dopo consegna e payload TX in volo impediscono di identificarli con RAM fisica netta.
- RX massimo ethtool 4.096. TX riserva 2 × 100 + 17 descrittori, limite 434–4.096, stop 295 e ripresa 147 a 512. Scendere a 434 ridurrebbe la richiesta di appena 21.294 B per porta e cambierebbe le soglie. Raddoppiare entrambi aggiungerebbe 391 KiB per porta. Picchi TX in descrittori su GE0 di 114 (85 singolo), 93 e 95 (94 singolo e doppio sulla stessa porta). Questi profili limitati non qualificano una riduzione sotto raffiche libere.
- T0 85, 14 finestre ammesse, MemAvailable ai bordi 475.076–476.660 KiB. R4 94, 8 finestre a traffico su una porta 473.132–476.484, 40 su due 472.976–476.708. Una porta silente può restare aperta. Si conserva il modo delle sonde. F2.5 può mantenere 8 MiB allocati anche se spenta. La variante cache 91 richiede 944 B aggiuntivi per porta nel blocco netdev (2.800 → 3.744 B, classe nominale 4.096 invariata). Vietato dedurre il costo delle sonde per sottrazione fra avvii o riutilizzare queste validazioni per taratura.

### Osservatori e limiti di trasferimento

H3 con NFS montato, circa 300 s, CPU globale 21,094%, 10.484 creazioni di task, otto verifiche di potenza per disco, zero nuovi SMART e risvegli registrati. Riposo puro escluso. Sulla composizione 96 una scheda in primo piano e 150,95 s riportano 10,157% globale. Mancano qui controlli appaiati per attribuire la differenza e un profilo RAM completo di 96.

Nel confronto fisico ON meno OFF della dashboard di benchmark, guardiano sempre attivo, la CPU occupata cambia di +3,29 / −1,48 / +1,49 / +2,50 s. La pausa 4→5 aumenta in tutte le coppie, da +0,388 a +1,555 s. Massimo di 20 risposte 1,576 s. Segnale secondario, nessun effetto primario stabile. Su QEMU SYS-01 il controllo LAN/TLS passa da 36 a 30 creazioni per ciclo, 1.956 evitate a cicli comuni nelle tre fasi di 300 s. Le 1.485 termiche sono un'alternativa distinta, subordinata alle protezioni. Non trasferire queste stime alla CPU fisica.

Solo il controllo QEMU 93 offre qui 16 fotografie complete per 8139cp e virtio, RAM guest 251.900 KiB, slab 3.388–3.560, SReclaimable 772–788, SUnreclaim 2.616–2.776, Dirty 32–96 KiB. La sovrapposizione di KReclaimable e SReclaimable impedisce di sommarli. Slab, PSS, pagine dei socket, PSI e riuso della cache sul NAS rimangono lacune.

Per una verifica minima autorizzata da B riusare i bordi esistenti, includere un campione in carico e uno dopo drenaggio, prima a costo di osservazione confrontato. Leggere insieme MemAvailable, scan e steal, refault, Dirty, Writeback, slab e pagine TCP aggregate. Confrontare stessa dose e profondità, consegne e lavoro concorrente a parità di build. Per SCHED-01 un calo transitorio da solo richiede di verificare il recupero. Se scansioni dirette o refault persistono con rallentamento sospendere nuovi anticipi e restituire gli oggetti liberi, rispettando DMA, dati sporchi e proprietà. Nessuna soglia fissa, nuovo polling persistente o accesso al banco.

## Replica

Piano iniziale SHA-256 `852612f93390c08a41c02712299f79453b08645598e52b3a45b33684e5db8d0f`, fino alla riga vuota esclusa prima dei risultati. `memory.json` conserva 283 impronte relative, con prefisso public per i documenti ETH-06 del ramo. I grezzi restano privati. Dalla radice del simulatore, indicando l'estratto con FILE e la radice privata lab-results con LAB solo per la verifica integrale.

```sh
python3 -B -m unittest mem04.test_memory
python3 -B - "$FILE" <<'PY'
from mem04 import memory
import json, os, sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_bytes())
if os.getenv("LAB"):
    assert memory.extract(Path(os.environ["LAB"])) == data
print(json.dumps(memory.report(data), sort_keys=True, allow_nan=False))
PY
```
