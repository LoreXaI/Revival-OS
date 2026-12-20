# RC-INT-01 · Ethernet TS-419P+

Il [manifest](series.json) seleziona la catena senza sonde di [8862a08](https://github.com/LoreXaI/Revival-OS/tree/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation) sulla candidata `71e1978`. Gli identificativi rappresentano sorgenti. Per avviare un profilo servono kernel, moduli, DTB e root corrispondenti della [build](../kernel/ethernet.sh). Tutti e tre usano il profilo MD di base. La r4 storica, il controllo in servizio con C0 e R0 sulla nuova root sono riferimenti distinti.

| Profilo | Dipendenza e modifiche al solo `mv643xx_eth.c` | Ritorno sorgenti |
|---|---|---|
| R0 | Linux 6.12.119 con patch scheda 0001–0009, poi C1 e C2. Credito TX 64, budget RX assegnato da NAPI con peso nominale 64, credito refill 64 tentativi | stock |
| ETH-H | R0 seguito da H1, H2, H3, H4 nell'ordine | R0 |
| R1 | ETH-H seguito da H-to-R1, solo scelta dell'allocatore | ETH-H |

## Prova e riproduzione

Usare un clone con gli oggetti Git di `8862a08`, `389ded37` e `29214f1`, Python 3, GNU patch, tar e GCC host con ASan e UBSan. `LINUX` è il sorgente r4 dopo la serie di scheda con driver intatto. `MAINLINE_C` è la copia locale di [mv643xx_eth.c al commit 1e61db4](https://github.com/torvalds/linux/blob/1e61db4fe7c354e8414e0ea90424301678ab0d41/drivers/net/ethernet/marvell/mv643xx_eth.c), fotografia di controllo congelata al consolidamento. `OUT` deve essere nuovo. Per una copia estratta senza .git aggiungere `--repo "$REPO"` puntando al clone.

```sh
D=tools/rc-int-01/ethernet
python3 -B "$D/verify.py" "$LINUX" "$MAINLINE_C" "$OUT"
cmp "$OUT/summary.json" "$D/evidence/summary.json"
```

Per la build usare un albero privato `SRC`. L'esempio compie l'andata e il ritorno solo sul sorgente. L'applicatore verifica gli SHA-256 a ogni passo, rifiuta input intermedi, drift, offset e fuzz. Sostituisce il file alla fine preservando gli eventuali altri hard link. La replica verifica i 16 passaggi fra profili noti, incluse le identità, e tre rifiuti. Non installa nulla sul NAS.

```sh
from=stock
for to in R0 ETH-H R1 ETH-H R0 stock; do
    python3 -B "$D/apply.py" "$SRC" "$to" --require "$from" || exit 1
    from=$to
done
```

## Sette verifiche su Linux originale

Le [varianti U](https://github.com/LoreXaI/Revival-OS/tree/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation/upstream) riguardano il driver originale, con provenienza storica e limiti di ciascuna proposta. Il replay compila nove controlli per versione, su 6.12.119 e sulla fotografia mainline. U6 richiede U5 nella prova. Nella serie Revival si applicano soltanto i delta H dopo C2.

| Origine | Prerequisito su Linux | Passo Revival | Osservazione differenziale nelle fixture |
|---|---|---|---|
| U1 | originale | H1 dopo R0 | OOM al primo o quarto buffer in open. Dopo il timer senza nuovi pacchetti gli slot occupati passano da 0 o 3 a 128 |
| U2 | originale | H1 | Con retry pendente il poll a budget 0 conserva timer e stato OOM |
| U3 | originale | H1 | Se `txq_init` fallisce dopo un refill parziale, nessun timer RX rimane armato |
| U4 | originale | H1 | Stop dopo poll pieno e nuova apertura, nessun bit RX ereditato |
| U5 | originale | H2 dopo H1 | Iniezione di mapping rifiutato, nessuna pubblicazione al DMA e recupero dopo il timer |
| U6 | U5 | H2 | Chiusura del ring pieno, da 128 mapping residui a 0 nella contabilità simulata |
| U7 | originale | H3 dopo H2 | Conteggi 1, 19, 1541 intercettati prima di `skb_put`, da 3 chiamate invalide a 0. Si evita la sottrazione sotto 2 in `rx_bytes` |

H4 dopo H3 estrae l'helper, generalizza il puntatore e anticipa la riserva dei due byte. Serve per riprodurre esattamente il controllo ETH-H di MEM-01. H4, il modello di crediti C1/C2 e la selezione R1 sono specifici di Revival. U4 e U7 sono precauzioni. La frequenza dei difetti su hardware è ignota. Servono ancora prove della quiescenza DMA prima del rilascio, del riarmo con interrupt concorrenti e del recupero in pressione di memoria. Un errore DMA persistente resta distinguibile da OOM solo con telemetria aggiuntiva.

## Risultati e limiti

Il [riepilogo](evidence/summary.json) registra hash e conteggi. La suite rigenera i profili storici anche per controllare i diff cumulativi. Nessuna variante di laboratorio entra nella catena di build.

- C2 riproduce 8.575 carichi e 65.318 callback a budget positivo. Dopo 4.096 poll pieni il debito di refill 0 o 64 si esaurisce rispettivamente in uno o due giri. La prova include 256 fallimenti, TX continuo e code concorrenti. Il riarmo della maschera dopo un completamento NAPI rifiutato resta un comportamento ereditato.
- R0, ETH-H e R1 producono le stesse 1.750 righe Orion ciascuno, entro le ipotesi del modello IRQ. [netpoll.c](netpoll.c) combina gli estratti effettivi `mv643xx_eth_netpoll`, `poll_one_napi`, IRQ e poll con registri e primitive simulati. Verifica ripristino della maschera, cause RX e TX, rifiuto con NPSVC già impostato e il successivo budget zero. Solo ETH-H e R1 preservano il retry in questo caso. Tutti e tre lasciano TX pendente a budget zero.
- Nei 32 poll pieni contemporanei la suite registra 2.048 frame RX e 2.048 descrittori TX per profilo, checksum uguale. R1 usa 2.048 volte la via NAPI nel caso idoneo. In apertura da processo, con IRQ disabilitati o con `NET_IP_ALIGN=0` rimane il percorso ordinario. La prova di riapertura copre MTU 1500, 3772, 3773, 9500, 1500.
- [alloc.c](alloc.c) compila lo stesso helper ETH-H/R1 per entrambe le configurazioni di allineamento e isola i tre predicati. Il numero di contesto è la somma di 1 in softirq, 2 con IRQ locali disabilitati, 4 in hardirq. Si verificano anche combinazioni artificiali. Solo R1 con allineamento 2 e contesto 1 richiede l'allocatore NAPI. Le 96 prove includono successo, allocazione fallita e mapping fallito, senza ritentare con un secondo allocatore.
- A MTU 1500 il modello ARM usa pad 32, riallineamento DMA nullo e una coda RX da 128. ETH-H richiede 1536 B e riserva altri 2 B oltre al pad. R1 chiede 1534 B a `napi_alloc_skb` che comprende i 2 B di allineamento. Entrambi mantengono gli offset DMA 32, payload Ethernet 34 e intestazione IP ordinaria 48. Il mapping, l'unmap e le barriere restano. La capacità effettiva oltre il minimo dipende dall'allocatore.
- La serie modifica esclusivamente il driver. Peso NAPI, crediti, default RX/TX 250/0 µs e dimensione del ring restano invariati. Il DTB è esterno alla serie e richiede confronto dell'immagine da parte della build. Verificare anche la configurazione effettiva dei dispositivi al banco. Questi risultati host non assegnano un guadagno CPU a R1.

## Utilizzo della matrice

[plan.py](bench/plan.py) e [decision.json](bench/decision.json) sono copie storiche immutate. Il secondo contiene campi ancora vuoti, da valorizzare in una decisione separata e condivisa con B. Il primo genera fogli di lavoro alternativi. La replica ne verifica le righe e i digest. `fixed` indica S0 e `B` deve essere associato esplicitamente alla distinta di S1.

- Senza opzioni si ottengono 60 righe per R0, ETH-H, R1, ETH-H, R0. Per ciascun passaggio 3 repliche di upload, download ricco di ACK, bidirezionale e traffico leggero. Alternare l'ordine effettivo dei carichi. Separare frame piccoli e grandi e conservare digest, domanda e byte utili per direzione.
- `--selected R1` genera 92 righe, comprese le prime 60. Le 32 aggiuntive sono 4 coppie AB, BA, BA, AB per ognuno dei 4 scenari Samba. Usare il profilo effettivamente scelto. `--tx-shift` aggiunge altre 32 righe sul controllo se la cadenza TX cambia oltre la ripetibilità e il selezionato differisce da R0. Pianificare queste coppie al primo avvio R0 utile se il confronto è già necessario. Ripristinare S0 prima del cambio di driver. Registrare ordine e avvii effettivi, evitando doppioni. Non usare screening o R1B in questa sequenza.
- Prima della prima alternativa concordare A/A su R0/S0, soglie operative, tolleranze di domanda, stop e ordine su un registro distinto. Il piano originale propone almeno 6 coppie per carico e come soglia di distinguibilità il massimo fra risoluzione e scarto massimo entro coppia. Se la dispersione supera i limiti operativi il confronto resta inconcludente. Mantenere separati i costi per MiB RX e TX, i tempi di coda, la memoria, le pause, i timeout e le guardie di servizio. Un contatore assente resta ignoto.
- ETH-H richiede stabilità entro i margini. Per R1 servono beneficio fisico ripetibile rispetto a ETH-H nei due ordini e assenza di regressioni. Il confronto crescente da solo non basta. Senza prova sicura il verdetto MEM-01 rimane incompleto.
