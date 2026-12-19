# Verificare il Live CD QNAP e l’immagine TS-419P+

Questi SHA-256 sono misure di laboratorio sui file indicati. Non costituiscono firme QNAP. Usa la [fonte ufficiale](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas) e interrompi il confronto se il contenuto è cambiato.

| File | Dimensione in byte | Manifest |
| --- | ---: | --- |
| `live-cd-20130730.iso` | 532873216 | [ISO](live-cd-20130730.iso.sha256) |
| `tftpboot/F_TS-419P+_20130611-1.1.10.img` nel filesystem SquashFS | 16777216 | [TS-419P+](ts-419p-plus.sha256) |

## Controllo sul PC Linux

Dalla radice del repository, con `curl`, GNU coreutils e `unsquashfs` del pacchetto `squashfs-tools`, esegui il blocco in una shell Bash. La directory privata viene creata nella home. Per la procedura ufficiale basta verificare la ISO. L’estrazione successiva consente di confrontare il file servito via TFTP senza avviare o montare la ISO.

```bash
(
  set -eu
  umask 077
  checks="$PWD/recovery/checksums"
  media=$(mktemp -d "$HOME/qnap-recovery.XXXXXXXX")
  printf 'Directory privata %s\n' "$media"
  cd "$media"
  curl --fail --location --proto '=https' --proto-redir '=https' \
    --output live-cd-20130730.iso https://eu1.qnap.com/Storage/tsd/live_cd/live-cd-20130730.iso
  sha256sum --check "$checks/live-cd-20130730.iso.sha256"
  image='F_TS-419P+_20130611-1.1.10.img'
  unsquashfs -offset 21925888 -cat live-cd-20130730.iso "tftpboot/$image" > "$image"
  sha256sum --check "$checks/ts-419p-plus.sha256"
)
```

L’offset 21 925 888 corrisponde al settore ISO 10 706 da 2 048 byte del solo file verificato sopra. Il comando estrae un file normale. Per una copia TFTP salvata con il nome originale, ripeti il controllo del secondo manifest dalla directory della rilettura. Il file da 16 MiB è un input della [procedura vendor](../qnap-vendor/README.md). Non usarlo come dump personale della NOR o come immagine USB Revival.

Le impronte dei due componenti storici Revival sono riportate nella [scheda RC11](../rescue/README.md). Per una nuova installazione valgono i checksum prodotti dal proprio assemblaggio.
