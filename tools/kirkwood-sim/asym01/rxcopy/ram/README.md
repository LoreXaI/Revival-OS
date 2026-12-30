# RX-COPY · quanto costa dividere 256 KiB?

**Prova di meccanismo in RAM.** Il ramo ARM esegue in spazio utente i 932 byte di
`__memcpy` del kernel H3/96 (Linux 6.12.119). La dose sintetica con prefisso 132
richiede 245 chiamate tutte allineate a parola, 61 con la stessa fase modulo 32.
Il controllo che compatta fino a una chiamata per pagina cambia anche la provenienza
dei dati e presuppone che la compattazione sia gratuita. Nessuna previsione di
tempo sul Feroceon, banda di servizio o promozione.

## Riproduzione

Dalla directory del kit, con gli oggetti H3/96 conservati nel deposito del laboratorio,
GCC Bootlin 13.3.0, GNU binutils, Python 3 e qemu-arm 10.2.1. Impostare R alla radice
principale. La directory di uscita deve essere nuova, fuori dal checkout.

```sh
. "$R/out/r4-smb-copies/env.sh"
export CC QEMU
export O="$R/out/lab-results/eth-06/a/napi96/a/obj"
nice -n 19 sh build.sh "$OUT"
python3 -B reduce.py "$OUT" | cmp - "$OUT/summary.json"
python3 -B reduce.py --verify "$OUT/summary.json"
```

Per verificare le geometrie e gli ordini senza compilare, sostituire l'ultimo
argomento con il percorso del riepilogo archiviato. Le misure temporali variano.
La ricompilazione completa richiede `arch/arm/lib/memcpy.o` e `vmlinux`.
Il sorgente Linux è [memcpy.S](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/lib/memcpy.S)
con [copy_template.S](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/lib/copy_template.S).
Il controllo blocca oggetti diversi. Rinominando soltanto la funzione per
l'ELF statico, confronta il codice al simbolo effettivo in entrambi gli ELF,
verifica gli indirizzi a multiplo di 32 e la chiamata diretta. Il testo fissato
è privo di rilocazioni e istruzioni privilegiate, usa PLD fino a +124,
LDM/STM e il percorso di ricomposizione a shift per sorgenti disallineate.
Riservati margini di almeno 32 B prima e 128 B dopo ogni segmento sorgente.
L'ELF host usa la libc locale come controllo funzionale separato.

## Cosa si misura

Si preparano dati e lista di chiamate fuori cronometro. Per profilo si effettuano
un passaggio di riscaldamento e 64 passaggi da 256 KiB sugli stessi indirizzi,
16 MiB per tratto, 15 profili in andata e poi in ritorno. CPU di processo e
tempo monotono comprendono la scansione del piano. Si verificano tutti i byte e
le sentinelle dopo il riscaldamento e dopo il tratto. L'iniezione di un errore
sull'ultimo byte deve fallire nell'ELF host di controllo. Il riduttore Python
ricalcola le chiamate come unione delle frontiere. Riporta a ogni tratto CPU e
durata in ns, fault minori e cambi di contesto volontari e involontari. Major
fault durante un tratto o dati differenti interrompono il programma.

- `rpc` ipotizza marker a inizio segmento, MSS 1.448, slot di 1.824 B,
  dati TCP a +100 (32+2+14+20+32), prefisso TCP utile alla simulazione di
  4 B di marker e 128 B di XDR. Si parte a +232 nella prima cella e a +100
  nelle successive. Il payload va a offset zero con tagli di destinazione a
  4.096 B. `xdr128` parte a +128 nella destinazione. `continuous` omette il
  prefisso per cambiare la fase di segmentazione.
- `m0`…`m28` insieme a `rpc` (+4 modulo 32) coprono le otto fasi a parola.
  `half` sposta la sorgente di due byte. `matched` varia l'offset per
  segmento per pareggiare la fase di destinazione senza cambiare i tagli.
- `packed` usa memoria contigua già pronta conservando i 245 tagli.
  `pages` ne usa 64 sulla stessa memoria. Questo confronto isola meglio il
  frazionamento. `xdrpages` simula un altro stadio eventuale da pagine con
  offset 128 a pagine allineate. I doppi tagli danno 128 chiamate. Non sommare
  stadi senza dimostrarne la presenza.

Il confronto presuppone buffer indipendenti, indirizzi virtuali regolari e
pagine già residenti. Il piano non osserva GRO, skb, mapping, allocazione,
pressione sulla cache, lock, TCP o storage. La RAM sintetica non dimostra
l'uso di una specifica funzione sul percorso vivo. Anche la differenza fra
`half` e `rpc` è sensibile alla traduzione QEMU.

## Proposta per B

Solo dopo ammissione dedicata. ELF statico ARM senza argomenti, dati sintetici,
nessun accesso di rete o file applicativo, 480 MiB utili complessivi, timer
interno 30 s. Verificare hash e ABI, eseguire una volta in RAM con watchdog
esterno e carico stabile, conservare stdout, stderr, rc e stato ai bordi.
Richiedere rc 0, stderr vuoto, intestazione RXCOPY1 linux-arm, 30 righe e DONE.
Validare separatamente il log fisico con `read(path, "linux-arm")` di
`reduce.py`, senza inserirlo fra i risultati QEMU. Dati di ordine inverso
discordanti, fault o preemption richiedono riesame prima di confrontare le
durate. Ritirare il solo eseguibile temporaneo e verificare il rientro.
