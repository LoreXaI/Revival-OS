# GROW512 · ARM926 isolato

Linux 6.12.119 VersatilePB, 256 MiB, p1 RC2 `67d1d758`, md0 ext4 su RAID1 1.0 LDMIA-U, due membri sintetici, NFSv3 N256 su loopback con due worker e QEMU senza interfacce. Il [dossier](../../../wiki/docs/testing/grow512-191.md) distingue queste prove funzionali dalla misura del servizio fisico.

## Riproduzione

Il trial predefinito usa E256-M16. Per riprodurre G512 esportare `GROW_PROFILE=G512` prima della build. Il generatore legge `e256.sha256` accanto alla directory kernel e conserva il limite storico di 160 pagine per G512. E256-M16 consente fino a 192 pagine in corrispondenza del marcatore largo. Restano invariati i controlli su REF e le altre esclusioni. I risultati storici sotto si riferiscono a G512.

Dalla radice della candidata con il deposito privato di laboratorio. Servono gli ingressi di [READ-03B-C](https://github.com/LoreXaI/Revival-OS/tree/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/tools/raid1-read-03b), i worktree READ-03, Kirkwood Simulator e RAID1-OPT-02 e la toolchain originale. Destinazione nuova sul disco locale. I programmi generati appartengono esclusivamente al guest usa e getta. La suite stress simula un errore in entrambi i membri del guest e non va eseguita direttamente sul sistema ospitante o sul NAS.

```sh
set -eu
umask 077
X="$PWD/tools/grow512-191/guest"
G=$(mktemp -d "$PWD/out/grow-guest.XXXXXXXX")
for mode in ref trial; do
    nice -n 19 bash "$X/build.sh" "$G/$mode" "$mode" > "$G/$mode.log"
    nice -n 19 python3 -B "$X/guest.py" "$G/$mode/kernel" "$G/${mode}02" "$mode"
done
for mode in stress severe; do
    nice -n 19 python3 -B "$X/guest.py" "$G/trial/kernel" "$G/${mode}01" "$mode"
done
python3 -B "$X/pressure.py"
python3 -B "$X/reduce.py" "$G/ref02" "$G/trial02" "$G/stress01" "$G/severe01" > "$G/receipt.json"
```

Per ricalcolare la ricevuta originale usare solo l'ultimo comando con G pari a `out/lab-results/grow512-191/guest` e una nuova destinazione. La configurazione guest è `50f26a7e`. La prova del 2 gennaio 2027 usava la patch `af5d3bf3`, prima del riordino di un commento nell’header finale `08ccdc9a`. Le due unità modificate mm/readahead.c e mm/fadvise.c, ricompilate con il nuovo header, producono oggetti guest identici al byte (`870d13d8` e `736ef1b4`). I numeri di riga dell’header possono cambiare altre unità e l'immagine completa. Gli hash delle console e i conteggi I/O dipendono anche dall’esecuzione.

## Interpretazione

I quattro avvii di riferimento, prova, stress ed estrema pressione hanno verificato 6, 8, 3 e 1 casi. Ogni avvio include verifica dei dati sintetici, ripristino di MD128, riassemblaggio e controllo filesystem. In `case` i campi sono percorso, modalità storica disarmata, MD in KiB, dose in KiB oppure indice speciale da 1 a 6, dimensione della richiesta in KiB. Gli indici indicano rispettivamente controllo MD, memoria anonima, EIO sintetico, consigli e salti, due aperture e troncamento, limite MD64. Le liste `reads` e `sectors512` riportano le differenze dei contatori dei due dischi sintetici in ordine sdb e sdc, includendo eventuale I/O concorrente.

Il controllo `TAIL` legge con mincore le pagine contigue residenti da 4 KiB oltre i byte richiesti. `PEAK` registra il massimo su quattro passi da 128 KiB, dopo una pausa di 20 ms per campione. Queste osservazioni indirette dipendono dalla fase e dalla cache. A 264 MiB il primo pilota REF aveva 63 pagine e il confronto finale 32. Il primo trial si era fermato a SEQUENTIAL per un limite errato di 64 pagine. Linux raddoppia la finestra con SEQUENTIAL e due finestre possono coesistere. Sullo stesso schema sia REF sia GROW512 hanno mostrato 96 pagine. RANDOM e NOREUSE hanno mostrato rispettivamente 0 e 32 pagine in entrambi, NORMAL 32 e 128. WILLNEED anticipa esplicitamente le pagine per esercitare la ripresa, senza tracciare il singolo marcatore.

Con 218 MiB di anonime il picco è rimasto a 128 pagine. Con 228 MiB è sceso a 32 e dopo il rilascio è tornato a 128. Il controllo host sul predicato C estratto dalla patch copre separatamente 36 confini. La prova in memoria non attribuisce da sola l'esito al ramo preciso. Il test di errore verifica EIO a 8 MiB dalla base tramite FIEMAP, poi un tratto sano senza crescita osservata e una nuova sequenza dopo NORMAL. La prova NFS usa due cache nello stesso guest e non misura né la continuità dei marcatori né la latenza del Feroceon.
