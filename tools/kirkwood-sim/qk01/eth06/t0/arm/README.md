# ETH-06 F2 · oggetto ARM del driver H3 e sonda ETH-T0 v4

Su Linux 6.12.119 il driver H3 ricompilato coincide byte per byte con l'oggetto di riferimento archiviato. La v4 con diagnostica inclusa compila per H3. Con NETPOLL compila solo la variante senza diagnostica, come previsto dal controllo esplicito del sorgente. Verifica sperimentale offline di singola unità di compilazione. Restano aperti il collegamento del kernel, il confronto su hardware e il costo di esecuzione. Nessuna immagine generata.

## Replica

Riferimento della fixture t0 su experimental/kirkwood-sim 7f4d88a002b721b95aec9897e8a9fe3c31ffff5f. Preparare TREE, HISTORIC e H3 come nel README di quella fixture, verificarne i manifest e usare percorsi assoluti. Esportare FIXTURE per la sua radice e BUILD per l'output Kbuild ARM originale, compilato con W=1. Occorrono l'archivio fidato di build, l'albero Linux associato e la stessa toolchain GNU Buildroot 13.3.0 con i percorsi della build ancora validi. In particolare si riusano .config, include generati, scripts/kconfig/conf e drivers/net/ethernet/marvell/.mv643xx_eth.o.cmd. Il file di comando determina compilatore e opzioni. Risultato senza percorsi privati in result.json, con impronte di controllo. La sola fixture pubblica permette la replica host ma non ricostruisce l'archivio ARM.

Dalla directory di questa prova eseguire i seguenti comandi con Python 3.10 o successivo, locale C e ambiente Kbuild pulito. WORK è una directory vuota sacrificabile. Eseguire la replica C su una copia scrivibile della fixture.

```sh
sha256sum -c SHA256SUMS
export LC_ALL=C
HERE=$PWD
(cd "$FIXTURE" && sh verify.sh) >"$WORK/host.txt"
cmp "$WORK/host.txt" "$FIXTURE/REPLAY.txt"
(cd "$WORK" && python3 -B "$HERE/arm.py") >"$WORK/replay.json"
cmp "$WORK/replay.json" result.json
```

L'output host coincide con REPLAY.txt. Copre 1.750 tracce Orion e 2.688 casi ring con 30.762 callback, casi TX e reclaim, raccolte simultanee, pagine e decoder. I tempi e l'hardware di queste fixture sono simulati. Il replay ARM riprende la riga di compilazione storica con -Werror, reindirizza l'output, elimina la dipendenza generata e aggiunge -fstack-usage. Normalizza i prefissi dei percorsi temporanei con -fmacro-prefix-map. Nel primo confronto esplorativo il nome del sorgente originale riportato dalle direttive #line conservava il prefisso privato. Mappati tutti i prefissi, il confronto si ripete in directory indipendenti.

* original usa H3 senza patch. SHA256 ec2da70490dd3e97508f5230b799f371b9983ebf0ff86177cd1e7cedab1edc49 confermato anche con cmp sull'oggetto H3 archiviato.
* raw-off applica la patch senza definire CONFIG_MV643XX_ETH_T0. Le nuove posizioni nel file incidono sul codice generato. off ripristina le coordinate originali per le righe in comune tramite #line. Solo quest'ultima normalizzazione produce l'oggetto originale identico.
* active definisce CONFIG_MV643XX_ETH_T0 e include le due banche e i riferimenti a ktime_get. A runtime la cattura parte spenta. La stessa variante include il codice attivabile con passo positivo.
* netpoll- seleziona NETCONSOLE=y con olddefconfig e syncconfig in spazio separato. Il confronto delle definizioni generate ammette solo NETCONSOLE, NETPOLL e NET_POLL_CONTROLLER aggiunte. Si antepone il relativo include e si verifica il simbolo del controller. Anche qui off coincide con original. La combinazione active con NETPOLL è rifiutata dal preprocessore. Questi controlli usano gli altri header della build H3.

## Ingombro e prova successiva

| Byte | H3 | v4 inclusa | Differenza |
| --- | ---: | ---: | ---: |
| GNU size text, inclusi dati di sola lettura | 21436 | 28040 | +6604 |
| Sezione .text | 16468 | 22248 | +5780 |
| GNU size data | 270 | 270 | 0 |
| GNU size bss | 16 | 95600 | +95584 |
| File ELF | 34988 | 43664 | +8676 |

Le due banche occupano 95536 B anche a cattura spenta. La sezione .text è già compresa in text. Le dimensioni del file oggetto non prevedono la dimensione compressa in NOR. I frame statici GCC in byte passano da 16 a 48 per collect_events e da 144 a 152 per xmit. IRQ resta a 24 e reclaim a 64. Poll da 96 passa a un wrapper da 56 con corpo separato da 112. Per il picco di stack servono catena di chiamata effettiva e interruzioni.

Prima del turno occorrono build pulite, controllo del collegamento e dei limiti dell'immagine, regressioni dei servizi su guest, rientro qualificato e consenso con operatore e responsabile. L'eventuale turno deve cominciare con soccorso RAM, smoke TX/RX e guardie. Verificare sorgente e frequenza f del clock attivo. Con timer0 Orion seguire monotonicità per oltre due giri del contatore grezzo da 32 bit (periodo 2³²/f secondi). Riportare numero di coppie di letture, quota di delta zero, minimo positivo e quantili.

Con domanda, ordine dei dati e configurazione invariati, confrontare H3 prima e dopo, poi sul kernel diagnostico alternare cattura spenta e accesa a due passi coprimi in ordine bilanciato e inverso. Fissare passi, repliche, limiti di rumore e soglie di arresto prima dei risultati. Registrare per finestra integrità, servizio utile, CPU, IRQ, ritrasmissioni, attese e perdite di campioni. Mantenere separati i delta a cattura spenta rispetto a H3 e quelli a cattura accesa rispetto a spenta. Il campionamento più rado continua a contare tutte le cause. Se l'ordine cambia o mancano campioni, limitare le conclusioni alla copertura e agli intervalli sostenibili. Nessuna stima di tempi di DMA o costi per evento dai soli dati statici.
