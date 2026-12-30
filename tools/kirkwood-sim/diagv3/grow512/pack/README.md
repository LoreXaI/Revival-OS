# GROW512 · coppia privata DIAG v3-TX-RA-512

Il profilo sperimentale aggiunge il modo 3 alla sorella TX-RA.
L’immagine ha un kernel diverso e un nome U-Boot proprio.
La p1 attesa è N256 `809b8018`. RootFS1, MAC, ABI dei moduli, catalogo
di p1 e ritorno H3 coincidono con la [sorella originale](../../packra/README.md).
RR-LBA rimane fuori dalla coppia. Nessun caricamento, firma o
autorizzazione fisica. Prima del banco servono ammissione specifica
da A e B e confronto tra il profilo atteso e quello effettivo.

| Verifica | Esito |
|---|---|
| Ricevuta TX-RA preservata | `9ed16e98d3b0e1d4865f2867030d156820599d07a50ca4a66c279072e85418a6` |
| Nuova ricevuta | `bc4eb77a5571948c287a6b227961d13d7effa6f0659fb4454b19aea9ae48f0dc` |
| Andata, digest di SHA256SUMS | `7ff535a6a444bda8228ba0d491e0a6d46f3079ef03e83a2611ef62be124dfecf` |
| Ritorno, digest di SHA256SUMS | `ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87` |
| Etichetta | `Revival 1.91 DIAG v3-TX-RA-512` |
| Spazio nel prefisso | 1.668.452 B usati, 166.556 B liberi |

## Riproduzione privata

Dalla directory di questo file, con Python 3.11 o successivo e
gli strumenti previsti dalla [ricetta di laboratorio](../../README.md).
R indica il checkout candidato con gli otto script vincolati dai digest
in `packra/package_ra.py`, L il deposito privato di laboratorio e J una
directory di lavoro con le due compilazioni `target` e `replica` di
[build.py](../build.py). Riservare una destinazione nuova e privata.

```bash
set -eu
umask 077
export TMPDIR="$J"
G="$L/diag-v3/c/grow512"
T=$(mktemp -d "$J/replay.XXXXXXXX")
nice -n 19 python3 -B package_512.py "$R" "$L" "$J" "$T/kit" >"$T/public.json"
cmp "$T/public.json" "$G/public.json"
nice -n 19 python3 -B check.py "$L/diag-v3/c/tx-ra-final" "$G/kit" "$T/kit"
```

Per la prima consegna, le destinazioni nuove erano `$G/kit` e
`$G/public.json`. Non sovrascriverle. Il primo script verifica sulle due
build le impronte del sorgente readahead e delle note ELF. Riusa la verifica
completa v2, inclusi ricostruzione H3, geometria RAM, DTB SATA-01B e
50 moduli. Il suo manifesto intermedio è identificato da
`input_manifest_sha256`. L’etichetta definitiva cambia solo nome e CRC
di intestazione rispetto a questo intermedio. I digest con riempimento
FF e 00 sono separati. La rilettura controlla entrambe le direzioni.

Il secondo script confronta i sette file con una replica distinta e
rifiuta 13 alterazioni in memoria, comprese la sorella sbagliata, variazioni
della configurazione di ritorno, del MAC e dei digest ABI, corruzioni
dei CRC, del nome e del corpo. La verifica offline non dimostra l’avvio
sul Kirkwood né il rendimento della nuova finestra.
