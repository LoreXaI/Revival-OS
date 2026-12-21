# ETH-06 F2.1 · Immagine ARM di H3 e ETH-T0 v4

L'immagine compressa di H3, Linux 6.12.119, coincide byte per byte con il riferimento di servizio. La variante con ETH-T0 v4 compilata aggiunge 2.416 B alla zImage e 111.968 B all'ingombro residente. Due esecuzioni offline hanno restituito il medesimo [risultato](result.json). La variante resta diagnostica. L'avvio e il costo sul TS-419P+ sono aperti.

## Cosa viene verificato

[image.py](image.py) estende in memoria la fixture di collegamento `eth06/t0/clock/link/link.py` verificata per SHA-256. Conserva tutte le verifiche di origine e impone gli stessi 941 membri, l'identità aggregata degli ingressi comuni, le impronte del driver, del kernel collegato, della mappa e delle note. La prima selezione di un archivio alternativo è stata scartata. Riproduceva l'ELF di riferimento ma l'impronta degli ingressi comuni differiva. Entrambe le esecuzioni valide usano l'archivio della prova di collegamento, con impronta `44d5ca1071e695f7cb92e292ad2720224a0817c8c41bbd1bd10702db29ab0c90`.

La prova riestrae Image con objcopy, comprime con il profilo ARM di scripts/xz_wrap.sh, aggiunge la lunghezza little-endian e ricompila piggy.o. Ricollega il decompressore con 12 oggetti comuni e lo stesso script di collegamento. Il simbolo `_kernel_bss_size` segue la differenza fra `__bss_stop` e `__bss_start` come in arch/arm/boot/compressed/Makefile. Questa misura comprende 12 B aggiuntivi rispetto alla colonna BSS di GNU size in entrambe le configurazioni.

Per ciascuna zImage la prova controlla limiti, magic ARM, tabella di espansione, CRC32 XZ, dimensione e uguaglianza della decompressione con Image. Rifiuta separatamente quattro alterazioni in memoria di magic, campo BSS, flusso XZ e lunghezza finale. Per procedere alla variante T0, il decompressore ELF e la zImage H3 devono coincidere esattamente con i riferimenti. Le immagini temporanee vengono ritirate all'uscita.

| Grandezza in byte | H3 | T0 v4 |
| --- | ---: | ---: |
| Image | 5.135.764 | 5.152.148 |
| BSS da simboli | 222.428 | 318.012 |
| Residente da _text a _end | 5.358.192 | 5.470.160 |
| Flusso XZ | 1.627.152 | 1.629.568 |
| zImage | 1.653.560 | 1.655.976 |
| Con DTB e header, proiezione | 1.665.316 | 1.667.732 |
| Margine sul prefisso di 1.792 KiB, proiezione | 169.692 | 167.276 |
| Margine sullo slot di 2.048 KiB, proiezione | 431.836 | 429.420 |

## Riprodurre

Usare la fixture T0 da una copia scrivibile e fidata. Preparare le stesse variabili assolute esportate descritte in `eth06/t0/clock/link/README.md`, con Linux 6.12.119, toolchain GNU Buildroot 13.3.0, GNU patch, Python 3.10 o successivo, xz, un core e almeno 250 MiB di spazio temporaneo. La compressione XZ a thread singolo specifica un dizionario da 128 MiB e richiede RAM aggiuntiva. Oltre agli ingressi del collegamento occorrono i sorgenti del decompressore in TREE, i relativi oggetti e comandi Kbuild salvati in BUILD, e i riferimenti H3 `receipt.json`, `decompressor.elf` e `zImage` in H3DIR. Le sorgenti storiche delle fixture C e Orion in HISTORIC e il driver H3 isolato si preparano secondo `eth06/t0/README.md`. L'archivio di build e i binari di confronto restano separati dagli estratti. FIXTURE punta alla radice di `eth06/t0`.

Dalla cartella di questa prova eseguire in una directory scrivibile senza privilegi e con uscite nuove.

```sh
set -eu
umask 077
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
sha256sum -c SHA256SUMS
nice -n 12 python3 -B image.py > replay.json
cmp result.json replay.json
(cd "$FIXTURE" && sha256sum -c SHA256SUMS && sh verify.sh > replay-host.txt && cmp REPLAY.txt replay-host.txt)
```

La regressione host coincide con `eth06/t0/REPLAY.txt`, SHA-256 `4bf32720b9bdb20a011a8942e8179a47bfa447a829a07ffe2827f080c7c35b56`. Include 1.750 tracce Orion e 2.688 casi ring con 30.762 callback per il confronto senza sonda, con sonda disattivata e attiva, oltre ai 17 casi TX e al decoder con 19 catture errate respinte. Il replay esercita il codice C della revisione usata per gli oggetti ARM. Non esegue la zImage.

## Limiti e passo successivo

La proiezione assume il DTB H3 della ricevuta di riferimento, 11.692 B, e 64 B di header. Non sono stati prodotti wrapper, RootFS1 o immagini NOR. Prima di ogni proposta di avvio vanno verificati il DTB della macchina, il suo legame con la build, indirizzi, allineamenti, CRC e spazio effettivo di decompressione con RootFS1, compatibilità dei moduli e ripristino qualificato. Il rilink con oggetti conservati non equivale a una ricostruzione pulita.

Anche a cattura disattivata T0 conserva le banche in BSS e il codice dei controlli. La coincidenza funzionale nelle fixture non stabilisce un costo nullo. Per decidere servono H3, T0 disattivata e T0 attiva a pari lavoro con ordine bilanciato, copertura e perdite dei campioni, clock verificato e controllo della deriva. Prima il confronto H3 contro T0 disattivata, poi l'incremento della raccolta attiva. In caso di ordine dei risvegli alterato o di variazione oltre il margine del riferimento, mantenere la raccolta diagnostica. Nessun avvio, costo fisico, fit o promozione acquisito da questa prova.
