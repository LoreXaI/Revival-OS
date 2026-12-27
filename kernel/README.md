# Kernel Revival · Linux 6.12

La base riproducibile del kernel Kirkwood è conservata a `8e196b6` e nel tag `v1.91-rc1-r4`. La [composizione 96](candidate-191/README.md) della candidata usa H3, il riarmo condizionale e il DTB SATA-01B. Il [laboratorio](https://github.com/LoreXaI/Revival-OS/tree/experimental/kirkwood-sim) conserva gli esperimenti e il tag `archive/191-96/experimental/kernel-network` ne fissa gli strumenti storici. La linea stabile resta separata.

## Sorgente, serie e configurazioni

Il [manifest](upstream/manifest.json) fissa l’archivio originale di Linux 6.12.119 e il suo SHA-256. La [serie](patches/6.12/series) indica l’ordine effettivo delle patch TS-419P+. I file risiedono nella directory già usata da Buildroot e dal kit. Il [catalogo](patches/6.12/catalog.json) registra origine, base, dipendenze, perimetro di qualifica e condizioni di rimozione anche per i due interventi di avvio fuori dalla serie ordinaria. La storia importata nel repository pubblico inizia con `9679191`. I riferimenti del catalogo documentano le revisioni precedenti disponibili.

| Classe | Significato |
| --- | --- |
| `UPSTREAM` | Correzione ufficiale importata |
| `BACKPORT` | Intervento adattato dalla serie upstream o da una base successiva |
| `BUGFIX` | Correzione mantenuta da Revival |
| `OPTIMIZATION` | Ottimizzazione qualificata per il profilo indicato |
| `EXPERIMENTAL` | Intervento circoscritto al percorso in qualificazione |

- [Configurazioni Buildroot](../buildroot/configs/) e [frammenti TS-419P+](../buildroot/board/ts419/)
- [Configurazione del kit](../kit/kirkwood-services.defconfig) e [ricette per kernel e moduli](../buildroot/full-system/kernel/)
- [Riproduttore della contabilità MD](../docs/evidence/v1.91-rc1/tools/check_md_clone_accounting.py) e [rapporto sulla profondità 4](../docs/evidence/v1.91-rc1/storage-md-depth4.md)
- [Qualifica delle geometrie e moduli](../docs/evidence/v1.91-rc1/storage-raid-modules.md) e [ciclo di aggiornamento e recupero](../wiki/docs/flows/update-recovery.md)

## Controllo e ricostruzione

Dalla radice del repository, con Python 3.11 o successivo, controlla il catalogo. Con l’archivio originale, il controllo lo apre in una directory temporanea dopo la verifica SHA-256 e applica tutti i diff senza ammettere fuzz. `--firstboot` include il Device Tree in RAM del profilo TS-419P+.

```sh
python3 kernel/scripts/verify-patches.py
python3 kernel/scripts/verify-patches.py --archive "$LINUX_ARCHIVE" --firstboot
bash kit/build-kernel.sh "$LINUX_ARCHIVE" "$TOOLCHAIN_BIN" "$KIRKWOOD_DTB" "$NEW_OUTPUT"
```

Il [kit](../kit/README.md) descrive anche la ricostruzione con configurazione LCD per una root compatibile con il kernel già in NOR. La qualifica distingue configurazione, ABI e moduli, installazione firmata della root ed eventuale modifica del kernel in NOR.

A ogni cambio della base Linux, confronta l’ordine della serie e gli hash dopo il rinnovo del manifest. Una patch che si applica al contrario può essere già presente. Una patch che richiede adattamenti o che è stata sostituita da codice diverso va confrontata con il riferimento upstream e con la sua regressione. Il catalogo riporta la verifica necessaria prima di ritirarla. Conserva evidenze e riproduttori anche dopo la rimozione dei diff.
