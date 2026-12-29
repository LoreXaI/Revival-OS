# Quale p1 serve per provare R e U sul profilo USB della 96?

**RAID1-OPT-02 · Linux 6.12.119 H3 · TS-419P+ · composizione offline.** La p1 operativa di partenza è `b4a5403a` (c2d0cab). R cambia `md-mod.ko`, U cambia `raid1.ko`. Tutte le copie derivano direttamente dalla stessa p1. Conservare separatamente il riferimento immutato. La procedura non firma per il dispositivo e non installa immagini.

Il [selettore USB](../../../buildroot/full-system/direct-rootfs1/usb-root) della RootFS1 `217a0435` usa il gruppo di 12 moduli USB, privo di MD. Il gruppo di soccorso `raid` contiene `md-mod.ko` (`212c0b97`) e `raid1.ko` (`017fd7f2`). Sia `/init` sia il selettore rifiutano MD precaricato attraverso la presenza di `/proc/mdstat`. Dopo il passaggio alla root USB in sola lettura [S37](../../../buildroot/full-system/revival-raid-startup) può caricare la personalità via `modprobe raid1`. Il core risolto nella p1 di riferimento è `49d31b94`. Il controllo al nuovo avvio deve riguardare **entrambe** le note GNU caricate, anche quando si sostituisce un solo modulo.

## Come comporre e verificare una copia?

Usare Python 3, modinfo ed e2fsprogs 1.47.2 in una directory temporanea locale. Partire da questa directory con `LAB` che indica la radice privata `out/`, `PHY01` il checkout verificato di [PHY-01-DIAG](https://github.com/LoreXaI/Revival-OS/blob/01728f3fee48c6d4e506a11a4c54e12a95b4410a/kernel/phy01/package.py), `BUILD` la cartella della build con `modules.json`, `WORK` una directory nuova. Per ogni variante usare una destinazione distinta e controllare il codice di uscita prima di conservare un risultato.

```sh
set -eu
umask 077
REF=$LAB/lab-results/eth-06/b/deploy-c2d0cab/candidate.ext4
RAM=$LAB/lab-results/eth-06/a/napi96/kit/pair-forward/RootFS1-stock.bin
V=LDMIA-R
nice -n 19 python3 -B compose.py "$PHY01" "$REF" "$RAM" "$WORK/$V" \
    --md-mod "$BUILD/$V/md-mod.ko" --raid1 "$BUILD/$V/raid1.ko"
nice -n 19 python3 -B verify.py "$REF" "$RAM" "$BUILD" "$WORK/$V" "$V"
nice -n 19 python3 -B test_delta.py "$REF" "$WORK/$V"
```

Omettere un modulo equivale a conservarne la versione REF. Passare entrambi i moduli della variante evita ambiguità. Un insieme senza differenze è respinto. Per confrontare due varianti verificare sempre il manifesto della build e gli SHA-256 della **coppia** desiderata.

* `compose.py` riusa [p1.py](../../raid1-opt-01/root/p1.py), la ricetta PHY-01-DIAG e il [controllo delle dipendenze MD](../../../buildroot/full-system/kernel/check-raid-modules.py). Sulla p1 REF e sul core originale applica `--lcd-r4`. R usa le medesime verifiche del catalogo con il proprio SHA-256 indicato separatamente. L'indice rimane quello della 96. La prova della compatibilità dei simboli e del codice macchina è della build.
* `verify.py` ricontrolla le informazioni della build, digest dei due ELF, note, dimensioni, indici, delta, lettura completa degli ELF e `e2fsck -fn`. La verifica dei metadati è specifica di questa geometria ext4 da 128 MiB. Si ricostruiscono inode, contenuto, code azzerate, mappa di allocazione e contatori del gruppo. Restano variabili la contabilità delle scritture e i checksum controllati da e2fsck. `test_delta.py` inietta singole alterazioni in copie in memoria e deve respingerle tutte.
* Il rapporto `p1.json` esprime il risultato atteso. Per l'identificazione fisica servono un nuovo boot, entrambe le letture di `initstate` uguali a `live`, le impronte delle note in `/sys/module/{md_mod,raid1}/notes/.note.gnu.build-id`, la p1 riletta per intero e la conferma degli altri invarianti del [piano](../PLAN.md). Per le varianti con R non riusare l'attesa fissa del vecchio core in OPT-01.

## Come verificare una transizione privata?

```sh
nice -n 19 python3 -B rehearsal.py "$LAB" "$RAM" "$REF" "$WORK/$V/candidate.ext4" \
    "$WORK/rescue" "$REF_SHA256" "$VARIANT_SHA256"
```

Con i digest completi indipendenti di sorgente e destinazione questo comando controlla l'accoppiamento senza avviare il guest. Per collaudare un passaggio fra varianti usare al posto di REF la precedente `candidate.ext4` con il suo pin e il rapporto accanto. Solo per il turno guest previsto aggiungere `--run`, in un percorso breve con almeno 4 GiB disponibili. Il [runner di OPT-01](../../raid1-opt-01/root/rescue96.py) usa chiavi effimere, ARM926 senza scheda di rete e il writer RAM `1d6514b5`. Verifica installazione e rollback del medesimo pacchetto, firme errate, p2 montata e invarianza di p2 e GPT. Questa prova non esercita l'assemblaggio RAID, l'avvio operativo sul NAS o la distinta transizione firmata verso REF. Tali verifiche restano separate.

## Quali identità distinguere?

Impronte SHA-256 abbreviate per consultazione. Le due colonne centrali indicano i digest dei 36 byte della nota GNU **attesa** in sysfs. Un cambio R lascia invariata la nota della personalità, un cambio U lascia invariata quella del core. Usare le impronte complete del rapporto e del manifesto per ogni verifica.

| Variante | p1 | Nota md_mod | Nota raid1 | Blocchi da 4 KiB modificati rispetto a REF |
| --- | --- | --- | --- | ---: |
| REF | `b4a5403a` | `e2596268` | `adc0974d` | 0 |
| C4 | `65e2d0f0` | `e2596268` | `44063455` | 12 |
| LDMIA | `fa8d7e51` | `e2596268` | `a004b288` | 12 |
| LDMIA-R | `69e8c7e7` | `8bed48ef` | `a004b288` | 51 |
| LDMIA-U | `2e6dee83` | `e2596268` | `6cbc134a` | 12 |
| LDMIA-R-U | `079beea4` | `8bed48ef` | `6cbc134a` | 51 |
| C4-R | `6fd54ce3` | `8bed48ef` | `44063455` | 51 |

Il core R (`655547eb`, 156.172 B) rientra nei 39 blocchi esistenti in due estensioni. LDMIA-U (`ed294392`, 40.664 B) rientra nei dieci blocchi della personalità. Le sei composizioni ricostruite due volte hanno dato gli stessi digest. Le dodici alterazioni di controllo su LDMIA-R-U sono state respinte. Il controllo dei percorsi con `rehearsal.py` senza `--run` verifica solo la selezione degli ingressi.
