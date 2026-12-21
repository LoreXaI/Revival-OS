# Verificare un parametro di modulo nel soccorso ARM926

Il codice di uscita di insmod da solo non attesta la configurazione richiesta. Nel primo avvio X1D per 0011 ON il parametro letto era N, pur avendo passato 1. La prova si è fermata senza associare i loop e prima di creare il RAID. Il tentativo resta fra le interruzioni.

## Origine e perimetro

Nella ricetta di soccorso r5 la BusyBox 1.37.0 include INSMOD. Il profilo di partenza lascia disabilitata FEATURE_CMDLINE_MODULE_OPTIONS. In `modutils/insmod.c` la chiamata a `bb_init_module` riceve gli argomenti da `parse_cmdline_module_options`. In `modutils/modutils.h` righe 53–57, con quella opzione disabilitata la funzione è sostituita da una stringa vuota. La replica usa lo stesso eseguibile statico del soccorso.

La [fixture C](load-param.c) accetta un solo nome di modulo entro la directory temporanea prevista. Passa a Linux un'opzione fissa, con flag zero. Il codice controlla tipo, permessi, proprietario e link del file. Il supervisore esterno verifica separatamente l'identità della directory, le impronte del modulo e del caricatore e la rilettura di sysfs. Nessuna modifica persistente a BusyBox, ai moduli o alla NOR. Non installare il caricatore nella root di servizio.

## Replica in laboratorio

Servono Linux 6.12.119 preparato, la build ARM926 di prova, cross compilatore r5, QEMU ARM con versatilepb, DTB di prova e runtime di soccorso del laboratorio. La directory RUNTIME comprende busybox, runtime-loader, runtime-libc, gen_init_cpio e guest-exit. Lo script controlla le impronte degli ingressi vincolati. WORK è una cartella privata, OUT una nuova sottocartella. Dalla directory di questa guida eseguire

```sh
"${CROSS}gcc" -std=gnu11 -Wall -Wextra -Werror -O2 load-param.c -o "$WORK/load-param"
bash replay.sh "$LINUX" "$GUEST" "$CROSS" "$QEMU_ARM" "$DTB" "$RUNTIME" "$WORK/load-param" "$OUT"
```

La prova usa due moduli inerti, ottenuti dallo stesso sorgente e distinti per nome interno. Il file denominato async_xor.ko nel guest contiene solo il modulo di prova mem03_new. Nessun dispositivo di rete, disco o acceleratore è necessario. Tutti i caricamenti avvengono nel guest. I casi negativi riguardano il percorso sbagliato, un argomento aggiuntivo, un file assente e un modo diverso da 0600. Il risultato atteso è N, poi Y sul secondo modulo, poi ancora N sul primo. Entrambi gli attributi sono leggibili in modalità 0444. La prova non esercita MD o DMA.
