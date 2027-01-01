# RAID1-READ-03 · Quanto dura la crescita dell’anticipo?

**Portare GROW512 e ADAPTIVE al confronto con MD128 sulla stessa immagine.** La prima conserva il vantaggio della semplicità. La seconda può riprendere prima dopo una discontinuità locale e limita la prima coda. A regime, nel modello, la coda media è identica. Decidono la continuità del servizio, il costo delle protezioni e i byte inutilizzati al taglio.

Preselezione offline per Revival 1.91 H3, Linux 6.12.119, Kirkwood 88F6282. La p1 di destinazione è `464d73db`. Le misure fisiche sono di campagne precedenti. Nessuna qualifica della nuova composizione è implicita. [Indice dei collaudi](index.md) · [Letture e layout](raid1-read-01.md) · [Anticipo individuale](raid1-read-02.md) · [SIM-09](sim09.md) · [DIAG v3](diag-v3.md).

## Perché GROW512 si ferma dopo 117 MiB?

Nella [singola lettura NFS storica ARM926](evidence/diag-v3/final-v1/duration.json) le concessioni cumulative raggiungono 0, 160, 192, 200 e 202 a 16, 96, 112, 116 e 117 MiB. Restano 202 fino a 264 MiB. Sono 101 MiB nominali di finestre aggiunte, il 38,26% della dose. La copertura utile può essere inferiore.

Dopo il marcatore a pagina 292016, il selettore attende 292144. Osserva tre rifiuti a 292176, 292144 e 292192. Riparte a 292208. Il contatore dei rifiuti da solo non rivela la perdita di una sequenza quando un ingresso valido cambia indice. Il replay ricostruisce le sequenze dal valore atteso e dall’inizio effettivo nella console `bridge3`. Ogni passo successivo nelle 40 sequenze dopo l’ultima concessione misura 32 pagine. La più lunga copre una distanza di 3424 pagine. Così nessuna raggiunge la soglia storica di 4096. Il vincolo di riconoscimento spiega il mancato ritorno sulla traccia. Rimangono da attribuire le interruzioni originarie fra ordine di emissione, marcatori e cache del guest.

Con una ripresa a 512 pagine, **23 sequenze** hanno distanza sufficiente, 12 arrivano a 1024. I 170 scarti ai rifiuti e alle ripartenze, calcolati rispetto al prossimo indice o in sua assenza all’ultimo osservato, stanno fra −80 e +80 pagine. Due superano ±64, nessuno supera ±96. Questi sono candidati alla ripresa. La console non ha un orologio per evento, quindi il limite di due secondi resta indeterminato. Dopo la prima concessione cambierebbero anche i marcatori. Evitare di sommare questi casi come nuove concessioni previste.

## Il limite segue la RAM del guest?

**Sì, nelle quattro dosi il punto di perdita della crescita cambia con la memoria e con il rilascio delle pagine client.** Su ARM926, p1 `464d73db`, RAID1 ext4, MD128 e GROW512, un solo worker NFSD riproduce la discontinuità. Client e server condividono la RAM. La lettura NFSv3 N256 è di 264 MiB a passi di 128 KiB dall’offset 1 GiB. La seconda dose di ogni avvio applica `POSIX_FADV_DONTNEED` agli ultimi 8 MiB del client ogni 8 MiB dopo il consumo. Ordine fisso, server riavviato fra le dosi. È una controprova del laboratorio, senza proposta di modifica ai client.

| RAM nominale | Rilascio client | Primo aumento pgscan, MiB | Primo deficit di concessioni, MiB | Concessioni finali | READ client |
|---|---|---:|---:|---:|---:|
| 256 MiB | Ordinario | 112–120 | 117–118 | 225 | 2115 |
| 256 MiB | Ogni 8 MiB | 216–224 | 224–240 | 426 | 2115 |
| 160 MiB | Ordinario | 64–72 | 64–80 | 200 | 2115 |
| 160 MiB | Ogni 8 MiB | 120–128 | 144–160 | 320 | 2114 |

Gli intervalli vanno dall’ultimo bordo senza scarto al primo con scarto. Il deficit è rispetto a due concessioni per MiB dopo 16 MiB. La prima scansione è un incremento di `pgscan_kswapd` o `pgscan_direct` sull’intera macchina. A 64 MiB l’incremento di `nr_inactive_file` per pagina utile vale 2,008 in entrambe le letture ordinarie, 1,008 con rilascio. Il raddoppio è compatibile con le due cache. La scansione può precedere di più bordi il primo deficit. Il cambio di memoria non isola la causa di ogni singolo marcatore perso.

Si osservano anche riprese. A 256 MiB ordinari le concessioni a 118 e 224 MiB sono 203, a fine dose 225. Con rilascio alla stessa RAM la massima distanza fra concessioni è solo di 128 pagine, eppure dall’ultimo marcatore al termine rimangono 9040 pagine, circa 35,3 MiB. **Misurare anche il tratto finale** oltre alla distanza massima. La distanza dall’ultimo marcatore include la sua finestra, quindi non coincide con i byte privi di anticipo.

### Sensibilità separata dalle osservazioni

Il modello valuta ogni 8 MiB il primo superamento di un budget ipotetico pari alle pagine libere iniziali meno 0, 8 o 16 MiB. Per una dose D la domanda cumulata, prima di riuso o recupero, è 2D sul loopback ordinario, D + min(D, 8 MiB) al picco prima del rilascio, D con memoria client separata. Per esempio con 128 MiB di budget i primi superamenti cadono rispettivamente a 72, 128 e 136 MiB. Questi valori esprimono una sensibilità alle copie residenti. Il kernel può recuperare altre pagine e il filesystem può conservarne di ulteriori. Sul Feroceon il client è remoto e rimane da misurare la pressione effettiva.

[Quattro dosi](evidence/raid1-read-03/cache-v1/arms.json) · [Sensibilità](evidence/raid1-read-03/cache-v1/sensitivity.json) · [Manifesto](evidence/raid1-read-03/cache-v1/manifest.json) · [Impronte](evidence/raid1-read-03/cache-v1/SHA256SUMS.txt)

Da `tools/kirkwood-sim` eseguire `python3 -B -m raid1read03.cache` e `python3 -B -m unittest raid1read03.test_cache`. Il [riduttore](https://github.com/LoreXaI/Revival-OS/blob/e4900741eeb1759d9df032aadc1db71b294d1749/tools/kirkwood-sim/raid1read03/cache.py) accetta anche `--guest` con il percorso locale di `cache-public.json` di RAID1-READ-03, SHA-256 nel manifesto. La prima matrice v1 resta invariata.

## Che cosa cambia sui tagli e sotto pressione?

Il [modello dei marcatori](https://github.com/LoreXaI/Revival-OS/blob/4acb27f9389edd4f12b175f3a5e0ca88bc3c6d87/tools/kirkwood-sim/raid1read03/policy.py) riusa la crescita di SIM-09. Pagine da 4 KiB, lettura a freddo, prima posizione eleggibile 32, dimensione minima del file 32 MiB. A ogni rinnovo si aggiunge il passo e resta una coda nativa di 32 pagine. GROW512 e GROW1024 richiedono 4096 pagine consecutive e spazio per coda e passo fino a EOF. ADAPTIVE richiede 4160 pagine, passa a 256 KiB e dopo altre 512 pagine sale a 512 KiB. Dopo una concessione, una ripartenza vicina richiede 512 pagine consecutive per il primo gradino. Oltre 96 pagine di distanza o 200 tick a HZ100 riparte da freddo.

| Caso ideale | MD128 | GROW512 | GROW1024 | ADAPTIVE |
|---|---:|---:|---:|---:|
| Coda a 16 MiB, KiB | 128 | 128 | 128 | 128 |
| Coda a 16 MiB + 192 KiB, KiB | 192 | 576 | 1088 | 192 |
| Media di 64 tagli da 16 a meno di 20 MiB, KiB | 160 | 350 | 606 | 270 |
| Media di 16 tagli da 48 a meno di 49 MiB, KiB | 160 | 352 | 608 | 352 |
| Massimo sui tagli a regime, KiB | 192 | 576 | 1088 | 576 |

Tagli equidistanti di 64 KiB, stesso peso per tutte le posizioni. ADAPTIVE lascia più byte di GROW512 in 13 tagli su 64 durante la transizione e in 8 su 16 a regime. Il riallineamento dei passi può spostare il costo sul lettore successivo. Nella misura **fisica** a 16 MiB, MD128, MD512 e MD1024 globali lasciavano rispettivamente 192, 960 e 1984 KiB. La coda simulata esclude metadati, avvio reale e fusioni.

La [matrice](evidence/raid1-read-03/v1/matrix.json) confronta otto varianti in 22 scenari, alcuni equivalenti per geometria. `ADAPTIVE-open` è la controprova senza gli intervalli di contrazione imposti. Le aperture concorrenti sullo stesso inode, gli scrittori, la memoria insufficiente o la manutenzione MD sono rappresentati da intervalli di veto sul lettore principale. Dopo il veto riparte da freddo. La simulazione non misura la durata della contesa, la memoria liberata o i tempi del secondo lettore. Con pressione da 96 a 144 MiB la prima nuova concessione cade a pagina 41024. Il tetto di 256 KiB evita il secondo gradino. A 128 KiB torna il comportamento nativo. PAUSE resta una sensibilità separata di SIM-09 per il drenaggio sotto pressione.

Un autotest SMART autonomo può essere attivo con zero operazioni del sistema operativo. Lo scenario senza pressione mantiene la stessa geometria locale, lasciando da misurare la contesa meccanica. I nomi NFS, HTTP, ReadyMedia e SMB cifrato indicano ipotesi su `req_count` interno. Una READ N256 non determina il valore di questo parametro. Oltre 32 pagine manca l’eleggibilità e la matrice omette la geometria nativa. Le finestre globali assumono la fase a regime. I conteggi di pagine utili da 256 e 512 KiB riguardano solo i rinnovi, escludono l’apertura. Le prove oltre RAM non simulano espulsioni. Per i salti si impone un solo spostamento del marcatore presso 117 MiB. I passi non sono BIO, letture dei membri o interrupt.

Il riuso del modello di layout con chunk 512 KiB e `io_opt` dei membri nullo mostra un limite di 128 KiB per singolo, lineare e RAID1 a 2–4 membri. RAID0/5/6/10 possono avere un limite nativo già superiore per effetto della stripe. Verificare sempre quello effettivo. Il diagnostico resta circoscritto al file ext4 autorizzato su md0. RR-LBA, scelta HDD e modifiche alle altre personalità restano fuori.

## Quale beneficio deve sopravvivere al costo dei servizi?

Nei [28 campioni storici](evidence/h3-timing/v1/storage.json) la lunga locale da 264 MiB passa da 75,10 a 99,36 MiB/s e da 78,48 a 102,60 nell’ordine inverso. Il 75% del margine equivale a 93,30 e 96,57 MiB/s. La differenza A/A di 18,88 MiB/s supera il solo guadagno richiesto in entrambe le direzioni. Ricostruire il confronto sulla stessa immagine e nello stesso stato operativo prima di attribuire il risultato.

Supponendo che una frazione dei byte costi esattamente quanto su MD512 e il resto quanto su MD128, si sommano i **tempi** per byte. Per arrivare al traguardo occorrono il 79,88% e il 79,68% a costo ridotto. La traccia locale ideale di GROW512 assegna ai rinnovi da 512 KiB 63424 pagine utili su 67584, ADAPTIVE 62848. Addebitando il gradino intermedio al costo MD128, il margine residuo prima di mancare il traguardo è 119,9/112,0 ms e 112,6/105,2 ms rispettivamente. È una sensibilità condizionale per l’intera dose. Nessuna stima di banda viene assegnata a un servizio di rete.

NFS singolo con MD512 globale ha perso 9,69/5,64 MiB/s e aggiunto 201,45/10,87 ms al p99. In parallelo sono scesi gli IRQ 7042 di 1582/1583 e sono salite le attivazioni NET_RX di 1287/1599 e NET_TX di 811/479. Con il secondo lettore il segno della variazione di banda si inverte fra gli ordini. La CPU della cornice include il dopo dose. Mantenere separati i tempi di servizio e i contatori globali.

[OPT-04 e SMART](opt-04.md) cambiano il carico di fondo. Su H3 precedente `bfbc1f3f` a dashboard chiusa furono misurati 692/12045 tick occupati. Nelle prove RAM separate su dischi in standby, il totale Health per due sonde era 680/400/670 ms con OPT al centro. Con BUILTIN il solo costo per sonda era 175/15/175 ms, quattro sonde per tratto. L’assenza di un testimone PID limita l’attribuzione e il veto successivo sul PIC resta distinto dalla contabilità. Nessun costo viene sottratto alla lettura. Il fondo della nuova p1 rimane da misurare. Conservare separatamente il costo dell’autotest e le acquisizioni complete sintetiche ARM926.

## Come ridurre il turno fisico?

1. A e B possono iniziare da A/A MD128, lunga locale in ordini opposti con riferimento MD512 e le due finaliste, quindi tagli a 16 MiB e 16 MiB + 192 KiB. Valutare il guadagno oltre la variabilità, senza promozioni dal solo numero di richieste.
2. NFS N256 oltre 117 MiB è la discriminante di continuità. Registrare per tratto concessioni, ultima posizione, massima distanza e riprese insieme a tempo al primo MiB, p99, massimo, secondo lettore, CPU, rete e settori extra. Ricavare i bordi dalle acquisizioni già disponibili. Se manca un bordo resta aperta la sola durata in quel tratto.
3. Favorire GROW512 a parità di efficacia e correttezza. Richiedere ad ADAPTIVE una ripresa o una contrazione utile senza regressioni ripetibili. Conservare MD128 al rientro. Nessun cambiamento a NOR o banco è autorizzato da questo replay.

## Replay e provenienza

[Ingressi ridotti](evidence/raid1-read-03/v1/inputs.json) · [Confronti e limiti](evidence/raid1-read-03/v1/report.json) · [Matrice](evidence/raid1-read-03/v1/matrix.json) · [Manifesto](evidence/raid1-read-03/v1/manifest.json) · [Impronte](evidence/raid1-read-03/v1/SHA256SUMS.txt)

Da `tools/kirkwood-sim` su `experimental/kirkwood-sim`, Metodo Revival 1.1 di main `cde24dfb`, codice `4acb27f9` e [riduttore](https://github.com/LoreXaI/Revival-OS/blob/4acb27f9389edd4f12b175f3a5e0ca88bc3c6d87/tools/kirkwood-sim/raid1read03/__main__.py).

```sh
python3 -B -m raid1read03
python3 -B -m unittest raid1read03.test_read03
```

Per l’estrazione indipendente aggiungere `--lab` con il deposito privato `out/lab-results`. Le impronte dei quattro originali sono negli ingressi ridotti. Per generare un confronto separato usare `--out` con una directory nuova. Senza opzioni il replay verifica i tre allegati byte per byte. Al consolidamento A riconcilia la pagina con il laboratorio di main, mantenendo distinti i limiti storici.
