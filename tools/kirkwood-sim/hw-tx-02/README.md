# HW-TX-02 · Controprova offline su H3 e RAID1-READ-03B-C

Prototipo esterno alla serie Linux, senza installatore. Non caricato. Esito e limiti in
[HW-TX-01](../../../wiki/docs/testing/hw-tx-01.md#hw-tx-02).
La patch sysfs di HW-TX-01 resta invariata. Il nuovo lettore riusa il suo campo
`shared->tx_bw_control` senza dipendere da `netdev_priv`, dalla portante o da ethtool.

## Riproduzione

Dalla radice di experimental/kirkwood-sim. Servono gli archivi privati di H3 96 e 03B-C,
il toolchain Bootlin GCC 13.3.0, GNU Make e qemu-arm. Usare una directory nuova.
Il programma non carica il modulo e non richiede privilegi. L'ambiente di laboratorio
imposta CROSS_COMPILE e QEMU. Riprodurre fuori dai kit e da qualsiasi directory servita.

```sh
(
  set -e
  L=$(git rev-parse --path-format=absolute --git-common-dir)/../out/lab-results
  dest=$(mktemp -d)
  . "$L/hr-softirq-01/a/env"
  export QEMU
  nice -n 19 python3 -B tools/kirkwood-sim/hw-tx-02/check.py "$L" "$dest/replay" > "$dest/result.json"
  cmp "$dest/result.json" wiki/docs/testing/evidence/hw-tx-01/passive-v1/result.json
)
```

Per H3 si ripristinano nella sola vista temporanea i due originali di 03B-C
(`include/linux/fs.h` e `mm/readahead.c`). Ogni albero usa i propri header generati,
script Kbuild e Module.symvers copiati. Si compila soltanto M= esterno. Dal sorgente
Marvell fissato per digest si estrae la dichiarazione della struttura condivisa e i tre
valori. I due ELF vmlinux attestano gli export effettivamente collegati e la scrittura
nel probe. Le istruzioni attese sono specifiche di queste build. Anche una variazione
del compilatore può richiedere nuova ispezione. Disassemblati privati in H3 e 03B-C
come probe.asm e module.asm. Conservare modello e prove separate dai firmware.

La fixture compila le stesse funzioni dell'osservatore con oggetti sintetici e primitive
simulate in ARMv5TE. Verifica valori indipendenti, errori su ciascun controller, rilascio
di lock e riferimenti, nessuna emissione parziale. Non esegue il caricatore o il MAC.
Il prototipo non verifica da sé l'identità di un kernel in esecuzione. Il vermagic comune
non autorizza altre immagini. Nessuna prova fisica autorizzata.
