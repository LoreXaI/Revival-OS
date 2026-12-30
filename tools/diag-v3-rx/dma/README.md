# DIAG-V3-RX · Una copia breve può lasciare la coda al DMA?

**Sì, nel percorso software verificato.** Su H3/96, Linux 6.12.119 e MTU 1500, la copia consegnata è indipendente dalla finestra RX originale. Due varianti solo oggetto differiscono per la lunghezza di una sincronizzazione CPU. Le prove riguardano il codice del driver con periferica sostituita e la routine ARM isolata. Rimangono da verificare la coerenza sul 6282, le condizioni di arresto e il costo effettivo. Conservare REF. Nessuna immagine avviabile, selettore, attivazione sul NAS o modifica al piano fisico.

[Revisione del contratto](../ownership/dma.md) · [Piano comune](../PLAN.md) · [Risultato e impronte](result.json)

## Le due varianti

Base di lavoro 1fb35a120c25b855d1a21fdc19e540585aff7cc5. L'ingresso effettivo è il driver consolidato H3 8686333b e l'oggetto 79f6b2c8 di ETH-06/96. Dal simulatore [ASYM-01 copybreak](https://github.com/LoreXaI/Revival-OS/tree/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/asym01/copybreak) riprendiamo la selezione, il parcheggio dei descrittori e la ricetta per l'oggetto. Sostituiamo la copia generica in **entrambe** le varianti con la stessa routine ad accessi espliciti. Questo separa la superficie sincronizzata dalla scelta dell'algoritmo di copia.

1. [cb128-full.patch](cb128-full.patch) si applica al driver H3. Sincronizzazione CPU dell'intera finestra da 1536 B.
2. [cb128-prefix.patch](cb128-prefix.patch) è un delta di una riga rispetto a FULL. Sincronizzazione CPU di `ALIGN(byte_cnt, 32)` B dalla stessa base. Il dispositivo riottiene sempre 1536 B. Nessun uso di SKIP. Il replay inverte ogni delta con confronto byte per byte allo stadio immediatamente precedente. Il ritorno a REF richiede prima l'inversione di PREFIX se presente e poi di FULL.

Il predicato accetta un singolo descrittore valido da 20 a 128 B inclusi, senza ERROR_SUMMARY. Base CPU e handle DMA devono essere allineati a 32, dimensione 1536. Rifiuta originali e copie dalle riserve e copie con allineamento inatteso. La dimensione identifica anche dati brevi e controllo diverso da ACK. Non si può inferire da questi conteggi la quota di ACK durante TX.

### Dove terminano gli accessi

Sia `n = byte_cnt`. Dopo OWN restituito e rmb la CPU legge l'intervallo [2, n − 4), lungo `L = n − 6`. Il cursore di entrambi gli SKB è a 2 modulo 4. Una lettura a 16 bit porta entrambi gli indirizzi a 0 modulo 4. Seguono `floor((L − 2) / 4)` letture allineate a 32 bit e `(L − 2) mod 4` letture di un byte. L'ultimo byte letto è n − 5. Per n = 72 si leggono 66 B a partire dall'offset 2 su 96 B sincronizzati in PREFIX. La finestra CPU comprende anche le linee del prefisso e del FCS. I dati copiati li escludono.

Gli offset seguenti sono esadecimali in mv643xx_eth.o. Quando il dispositivo richiede la sincronizzazione, i due rami usano queste chiamate.

| Oggetto | text B | Sync CPU | Copia | Sync device |
|---|---:|---|---|---|
| REF | 21444 | unmap ordinario | assente | map ordinario |
| FULL | 22020 | 3894 | 38ac | 38d4 |
| PREFIX | 22024 | 3898 | 38b0 | 38d8 |

Il corpo ARM di 116 B ha SHA256 `3087c214b5e4d720ab7b5f8acda1b33cfe173cc442b616a101d59681d1fd080e`. Le tre istruzioni di lettura dati sono LDRH a 1cc, LDR a 1e4 e LDRB a 224. Mancano chiamate, rilocazioni e PLD. In PREFIX add e bic a 388c e 3890 arrotondano la misura a 32 B. Per device si rilegge buf_size in entrambi i casi. Ramo ordinario con unmap a 384c e deinit a 2a18. Controllo manuale insieme all'estrazione ELF automatica.

[arm-copy.c](arm-copy.c) richiama le parole della funzione originale estratte dall'oggetto e ricontrollate dopo il collegamento statico. Per ogni lunghezza, 128 partenze allineate modulo pagina e una posizione con il termine del prefisso esattamente contro una pagina inaccessibile. Sorgente di sola lettura e confronto dell'intera destinazione incluse le sentinelle. Risultano 14.061 casi positivi per variante in qemu-arm user, CPU ARM926. La pagina protegge i confini di pagina. La verifica interna alla linea si basa sul disassemblato e sulla strumentazione della copia nel test C.

### Proprietà, scarti e rientro

L'originale resta mappato, il suo cursore non avanza una seconda volta e solo il nuovo SKB arriva allo stack. Dopo la copia la sincronizzazione completa per device precede la pubblicazione, anche se il riarmo è rinviato. Gli slot parcheggiati attendono il credito di refill come gli altri. Un buco precedente in OOM impedisce di saltarlo. Il riarmo conserva la sequenza wmb, OWN, wmb. Il driver conta gli slot parcheggiati separatamente dagli attivi. Dopo quiescenza li include nella verifica di rilascio, con unmap completo una sola volta per slot mappato. In caso di rinuncia alla copia rimangono unmap completo e consegna o scarto ordinari. Questo evita di affidare la coda non sincronizzata a skb_try_coalesce o all'allocatore. Il caso RX-SYNC con unmap SKIP e consegna dell'originale resta sospeso.

[fixture.c](fixture.c) esegue su host con UBSan le funzioni estratte rxq_process, rxq_refill, mv643xx_eth_refill_turn e rxq_deinit. Le sostituzioni modellano driver e stack alle interfacce di allocazione, DMA, descrittori, barriere e GRO. Ogni READ_ONCE della copia è controllata per ordine, larghezza, allineamento e proprietà. Si verificano anche i byte, le statistiche, il checksum segnalato e l'indipendenza dopo una scrittura dello stack. Non si esegue il poll NAPI completo. Le barriere vengono contate, senza simulare l'ordine sul bus.

- Tutte le lunghezze 0–1537 e 65535 per otto combinazioni FIRST, LAST ed errore. Sui 109 candidati anche fallimento della copia, riserve, disallineamenti e finestra da 1504 B.
- Tutti i suffissi di buchi e parcheggiati su anelli 1, 2, 4 e 8, con quattro varianti di interruzione, fallimento e ripresa. Su 128 slot, sedici giri misti con errori, lunghezze 95/96/97 e 127/128/129, esaurimento del credito e ultimo giro senza refill. Controlli di OWN e budget nullo. L'arresto della periferica è assunto.
- Sei alterazioni isolate nella sola fixture PREFIX devono essere respinte dal controllo atteso. Lettura del FCS, sync CPU corto, sync device corto, unmap corto, contabilità dei parcheggiati persa e barriera mancante.

Ogni variante elabora 29.907 descrittori sintetici, scarta 10.859 trame e consegna 13.437.152 B Ethernet prima della rimozione dell'intestazione. I 2.980 arresti lasciano zero mappe vive. Map e unmap sono 35.735 ciascuno in REF e 32.383 ciascuno nelle due varianti. I fallimenti indotti si contano solo se si raggiunge una nuova allocazione o un map, perciò le frequenze differiscono rispetto a REF. Sulle 8.989 copie la superficie delle sole sync CPU esplicite passa da 13.807.104 a 885.920 B. Le sync device restano a 13.807.104 B. Gli zeri di REF indicano assenza di queste chiamate esplicite. Map e unmap fanno comunque manutenzione della cache. Questi byte non misurano il traffico DRAM o cicli risparmiati.

## Come verificare

Da questa directory, `python3 -B replay.py --verify` controlla impronte degli ingressi locali e invarianti del confronto pubblicato. Per riprodurre le prove servono anche il driver e gli oggetti ETH-06/96, gli header Linux compatibili con la ricetta, il compilatore originale Bootlin GCC 13.3.0 con binutils e librerie statiche, patch, GCC host con UBSan e qemu-arm 10.2.1. Usare esclusivamente un albero Kbuild fidato perché il replay usa il comando registrato. Il riferimento ricompilato deve coincidere interamente. Sotto sono indicati i percorsi relativi alla radice principale del laboratorio R. Usare un TMPDIR eseguibile.

```sh
set -eu
umask 077
D="$R/out/lab-results/eth-06/a/napi96/a"
H="$R/out/lab-results/hr-softirq-01/a/target/src"
Q="$R/out/legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm"
TMPDIR=$(mktemp -d /tmp/diag-cb128.XXXXXXXX)
export TMPDIR
nice -n 19 python3 -B replay.py "$D/driver.c" "$H" "$D/obj" "$Q" "$TMPDIR/replay" > "$TMPDIR/result.json"
cmp "$TMPDIR/result.json" result.json
```

Due esecuzioni complete producono gli stessi oggetti e lo stesso JSON. Il disassemblato grezzo include il percorso privato dell'oggetto nella seconda riga. Archivio privato DIAG-V3-RX, c/dma, con replay.json, objects e SHA256SUMS di impronta `bf4cd7ae05410ec269b6c0b47c960b861c488dafd003b5fb687a897f6233df19`. L'estratto pubblico [result.json](result.json) ha SHA256 `3abcd89304a6b58477315eead3045fc69f810099436b78309f8666cfa75b7726`. La prima costruzione dell'adattatore host si è fermata in compilazione per un campo mancante nella struttura simulata. I risultati si riferiscono all'adattatore corretto.

Nessuna osservazione delle scritture del MAC, della prelettura speculativa o del comportamento sotto pressione reale. Prima di considerare un confronto fisico separato occorrono verifica su configurazione finale, spegnimento e riapertura, cambio MTU e link, misure dirette della quota idonea e del costo anche sulle trame escluse. Né la sostituzione del MAC né qemu-arm validano la coerenza del 6282. Nessun dato di questa prova entra nelle stime di prestazioni.
