# SATA Marvell · laboratorio TS-419P+ r4 LCD Lab

Patch **indipendenti**, ciascuna rispetto a Linux 6.12.119 con la [serie r4](../../patches/6.12/series) applicata. Nessun inserimento automatico nella build. Il piano r4 originale usa SATA-01 (ora 01A). Per la r5 H3 seguire il confronto seguente. [Piano e criteri di adozione](../../../docs/evidence/v1.91-rc1/sata-mv/phase2.md)

## SATA-01 · isolare il conflitto con GE1

[Patch](SATA-01-ts419-6282.patch) · [Sorgenti e revisione indipendente](../../../docs/evidence/v1.91-rc1/sata-mv/board-research.md)

Il solo DTS TS419-6282 elimina la selezione pinctrl ereditata dal TS219 per il nodo SATA. GE1 conserva MPP20–23. Nessuna nuova richiesta per 4–5 o 15–16. Il firmware potrebbe aver lasciato un mux impostato. Il cablaggio, i LED e la presenza delle unità richiedono riscontro fisico.

Dalla radice del ramo, con Python 3.11+, GNU patch, cpp e dtc 1.7.2 con fdtget e fdtput nel PATH. SRC indica la sorgente r4 e KOBJ la directory configurata LCD Lab. Il test richiede le protezioni NOR della r4. Esegue compilazione, applicazione senza fuzz, confronto con una seconda compilazione che elimina direttamente le due righe ereditate, personalizzazione LCD con indirizzi sintetici, controllo negativo su GE1 e inversione. Opera su copie temporanee e non conserva immagini.

```sh
lab=kernel/experiments/sata-mv
python3 -B "$lab/check_dt.py" "$SRC" "$KOBJ/.config"
```

Con `--zimage "$ZIMAGE_STOCK"` prepara anche il contenitore in memoria e applica il [limite del kit](../../../kit/provision-kernel.py#L46-L49) di oltre sei e al massimo sette blocchi da 256 KiB. Con `--reference "$UIMAGE_R4"` verifica CRC e indirizzi della uImage originale e confronta il DTB finale dopo aver sostituito entrambi i MAC su copia privata. Usare un contenitore già estratto e verificato dal banco. Il controllo riguarda il DTB, non l’identità del kernel.

| Compilazione | Byte | SHA-256 |
| --- | ---: | --- |
| r4 | 11.620 | `efed24ce092603a520508613507ec0363709bd1fceeb000392086e7a745ba799` |
| SATA-01 | 11.548 | `bfdb3a05a9585e6c86ff44910e463b6101692dd0ea2384e5542eb89f17f89de2` |
| LCD r4 sintetico | 11.692 | `5149f1f9ebe725505d1b3e8a78b57f7bee2bdf67e4c91aff77fbc414ea5a9b79` |
| LCD SATA-01 sintetico | 11.620 | `0866aa3eead50c191762dbbb62675cbf906578b20bfe62129b5c210216ba5870` |

La copia di riferimento del banco supera il confronto con LCD r4 dopo la sola sostituzione dei due MAC. La zImage di controllo ricompilata da 1.653.264 B con LCD SATA-01 produce 1.664.948 B e lascia 170.060 B nei sette blocchi. Il test verifica i due MAC sintetici con i rispettivi PHY, i due rami PCIe, i PHY SATA, le sei partizioni NOR per nome, indirizzo, dimensione e sola lettura. Il controllo negativo spegne GE1 su una copia temporanea già compilata e deve essere respinto. Mai avviare queste fixture.

Per una build DTB distinta, partire da una copia di sviluppo della sorgente r4 e dalla relativa directory di build. Applicare solo questa patch e compilare il target seguente con la toolchain ARM della r4.

```sh
p="$PWD/kernel/experiments/sata-mv/SATA-01-ts419-6282.patch"
patch -d "$SRC" -p1 --fuzz=0 --forward < "$p"
make -C "$SRC" O="$KOBJ" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" marvell/kirkwood-ts419-6282.dtb
patch -d "$SRC" -R -p1 --fuzz=0 < "$p"
make -C "$SRC" O="$KOBJ" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" marvell/kirkwood-ts419-6282.dtb
```

## SATA-00 · sonda temporanea

[Patch](SATA-00-diagnostics.patch) · [Compilazione Kbuild separata, interfaccia sysfs e ritorno](../../../docs/evidence/v1.91-rc1/sata-mv/driver-review.md) · [Modello, parser e campagne](../../../docs/evidence/v1.91-rc1/sata-mv/performance/README.md)

La sonda riguarda il modulo. Il DTB resta quello della r4. Nessuna regolazione delle soglie a caldo. L’opzione `diag` parte spenta. Per togliere la sonda dal banco tornare alla root con il modulo originale. Il profilo con tracciamento globale degli IRQ è una terza compilazione isolata.

## 01A e 01B sulla r5 H3

[Scelta e piano di verifica](../../../docs/evidence/v1.91-rc1/sata-mv/ts419-r5.md). Applicare al massimo una fra [01A](SATA-01-ts419-6282.patch) e [01B](SATA-01B-ts419-6282.patch), entrambe alternative al DTS stock. La patch Debian serve solo come controllo. Il confronto richiede gli stessi strumenti elencati sopra, H3 originale e il file Debian [4.19.20-1](https://sources.debian.org/data/main/l/linux/4.19.20-1/debian/patches/bugfix/arm/arm-dts-kirkwood-fix-sata-pinmux-ing-for-ts419.patch). Il test ne verifica l’impronta e tiene conto dello spostamento dei DTS sotto marvell. Non scrive immagini avviabili.

```sh
lab=kernel/experiments/sata-mv
python3 -B "$lab/check_dt.py" "$SRC" "$H3/.config" --zimage "$H3/zImage" --reference "$H3/pair/revival-direct.uImage"
python3 -B "$lab/compare_855017.py" "$SRC" "$H3/.config" "$DEBIAN_PATCH" "$H3/zImage"
python3 -B "$lab/profile_6282.py"
```

La tabella riporta i dispositivi che ottengono i pin in ciascun ordine. Una cella SATA vuota corrisponde a nessuna richiesta ausiliaria. Il confronto normalizza i MAC. La prova privata aggiuntiva verifica l’intero modello NOR senza produrre un kit per il banco.

## Profilo sperimentale selezionato H3-01B

Il profilo usa SATA-01B sul TS-419P+ 6282. SATA-01A rimane disponibile per il confronto storico. Il [piano di qualifica](../../../docs/evidence/v1.91-rc1/sata-mv/ts419-r5.md) distingue l'enumerazione a porte vuote dalle prove con dispositivi esterni.

Dalla radice del ramo sperimentale, con sorgenti Linux 6.12.119, distinta H3 qualificata e checkout r5 di riferimento, usare una directory privata nuova per ogni build.

```sh
lab=kernel/experiments/sata-mv
python3 -B "$lab/build_h3_01b.py" "$SRC" "$H3" "$NEW_PRIVATE_DIR"
python3 -B "$lab/test_disk_identity.py" "$R5"
```

La build incrementale ricompila il Device Tree, riusa kernel, moduli e RootFS1 di H3 e produce la coppia sperimentale. Conservare il DTB di controllo estratto e la coppia H3 originale completa per il rollback. Tenere fuori da Git immagini, DTB personalizzati e ricevute locali. Nessuna modifica alla build ordinaria r5.
