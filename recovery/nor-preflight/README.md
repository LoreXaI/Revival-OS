# Preflight NOR su copie locali

Questi controlli modellano la NOR del **TS-419P+ con QTS 4.0.1 build 20130604**. Lavorano su file regolari del PC. Non acquisiscono la flash, non scrivono sul NAS e non verificano autonomamente la provenienza delle copie.

## Layout fisico

Gli intervalli della [mappa stock](../nor-lab/simulate.py) sono ordinati per indirizzo. L’estremo finale è escluso. I blocchi di cancellazione misurano `0x40000` byte, pari a 256 KiB. La concatenazione in ordine numerico MTD darebbe una mappa errata.

| MTD e nome in QTS | Inizio | Fine | Trattamento storico |
| --- | --- | --- | --- |
| mtd0 U-Boot | `0x000000` | `0x080000` | Conservare |
| mtd4 U-Boot Config | `0x080000` | `0x0c0000` | Conservare |
| mtd5 NAS Config | `0x0c0000` | `0x200000` | Conservare |
| mtd1 Kernel | `0x200000` | `0x3c0000` | uImage e riempimento fino al termine del settimo blocco |
| mtd1 Kernel | `0x3c0000` | `0x400000` | Conservare l’ottavo blocco |
| mtd2 RootFS | `0x400000` | `0xd00000` | RootFS1, archivio CPIO gzip con zeri fino a 9 MiB |
| mtd3 RootFS2 | `0xd00000` | `0x1000000` | Conservare |

## Due risultati attesi per lo stesso kernel

La [uImage RC11](../rescue/README.md) misura 1 664 692 byte. Le due riletture fisiche mostrano **170 316 byte `0x00`** dopo la uImage, fino al limite di 1 835 008 byte. Il [preflight generico del kit](../../kit/preflight-nor.py) completa lo stesso prefisso con **`0xff`**. Cambiano gli SHA-256 del prefisso, di `mtd1` e della NOR completa. A parità di input restano identici la uImage originale, l’ottavo blocco, RootFS1 e tutte le altre regioni.

Scegli il modello in base al comportamento accertato del programmatore. Se il riempimento è ignoto o la rilettura differisce anche di un solo byte dal modello previsto, fermati prima del riavvio. Non cambiare modello a posteriori per accettare una discrepanza.

## Ripetere i controlli

Prepara in una directory privata una copia di `/proc/mtd` di QTS e due acquisizioni indipendenti, concordi, da 16 777 216 byte della NOR della stessa unità. Copiare due volte lo stesso file non verifica l’acquisizione. La directory `rescue` deve contenere la coppia del [kit](../../kit/README.md#package-the-rescue-environment) e il suo `SHA256SUMS`. Dalla radice del repository adatta il percorso agli input locali.

```bash
(
  set -eu
  umask 077
  private="$HOME/qnap-private"
  reports=$(mktemp -d "$private/reports.XXXXXXXX")
  printf 'Rapporti privati %s\n' "$reports"
  set -- --mtd-map "$private/mtd.txt" \
    --nor-first "$private/nor-first.bin" --nor-second "$private/nor-second.bin"
  python3 recovery/scripts/zero-prefix-preflight.py "$@" \
    --bundle "$private/rescue" > "$reports/historical.json"
  python3 kit/preflight-nor.py "$@" \
    --rescue "$private/rescue" > "$reports/generic.json"
)
```

Il [modello storico](../scripts/zero-prefix-preflight.py) riusa i controlli del kit su geometria, coppia di letture, SHA-256, CRC della uImage, lunghezze e formato RootFS1. Nel JSON storico `full.expected_sha256` riguarda tutta la NOR, `prefix.expected_sha256` i primi sette blocchi di `mtd1` e `regions` comprende anche l’ultimo blocco. Nel JSON generico gli equivalenti sono `nor.expected_sha256`, `replacement_ranges[0].expected_sha256` e `regions`.

Prima di riavviare, confronta le riletture complete indipendenti con il risultato atteso e ricontrolla ogni regione da preservare rispetto alla situazione iniziale. Conserva privatamente rapporti e acquisizioni. Un esito coerente non certifica l’avvio, il contenuto funzionale di RootFS1 o la compatibilità con la USB.

## Evidenza archivistica e test

Il replay offline usa la baseline QTS ricostruita dalle sei regioni storiche e una sua copia di lavoro. La verifica indipendente viene dalle **due riletture fisiche successive** dell’intero insieme RC11. Il modello a zero riproduce entrambe. Riapplicato alle due riletture con la stessa coppia non prevede cambiamenti. Se cambia il kernel e la RootFS1 resta identica, il modello prevede la sola variazione del prefisso di `mtd1`. La verifica dell’avvio richiede un riscontro sul NAS.

Per i test sintetici, senza acquisizioni private, esegui dalla radice del repository entrambi i comandi.

```sh
python3 kit/test-preflight-nor.py
python3 recovery/scripts/test-zero-prefix-preflight.py
```
