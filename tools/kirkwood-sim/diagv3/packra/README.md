# Come identificare la sorella DIAG v3-TX-RA?

**Solo laboratorio offline.** Questo pacchetto deriva dalla sorella
`fe802db1` che conteneva già TX e readahead selettivo su Linux 6.12.119.
La consegna precedente V3-TX `377a61ca` rimane integra e separata.
La nuova etichetta richiede una procedura di ammissione propria di A e B.
Non riutilizzare i loro adattatori TX o autorizzazioni precedenti.

| Prodotto | Identità |
|---|---|
| Nome U-Boot | `Revival 1.91 DIAG v3-TX-RA` |
| Manifesto privato diag.json | `9ed16e98d3b0e1d4865f2867030d156820599d07a50ca4a66c279072e85418a6` |
| SHA256SUMS di andata | `6c9b16f5672604fa759c4c77c3cde5fddac057bf3875dfe835b706cced2e57e9` |
| uImage di andata | `61f6126a8c635fbcb3ba2aae82cc53804c9433512f8c7aa4409c27e63c3b13bc` |
| Note del kernel | `97e94d94e631728f71a1dd82d360ce63c26d84d3db1a975d0444291b11f91446` |
| Ritorno H3 | `ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87` |

La ricetta [DIAG v3](../README.md) ha già confrontato due build ARM etichettate
v2 dal confezionatore storico. Qui si controlla l'identità di quei risultati.
I byte da 64 in avanti dell'immagine RA restano identici. Cambiano solo
il nome e il CRC dell'intestazione legacy. Margine nel prefisso di sette
blocchi pari a 166.908 B. Il CRC dei dati vale `a201ce90`. Il CRC della
nuova intestazione vale `c0550b15`. Il riempimento FF del kit e il modello
a zero del writer producono digest diversi. Nessun byte del supporto fisico
è stato letto o scritto. Le impronte verificano l'identità degli artefatti.
L'immagine rimane senza firma per il dispositivo e fuori dalla candidata.

## Quali verifiche si possono ripetere?

Il controllo pubblico dalla directory di questo file confronta le ricevute
V3-TX ed entrambe le build della prima consegna con
[packra.json](../../../../wiki/docs/testing/evidence/diag-v3/v2/packra.json).

```sh
python3 -B public_check.py
```

Per rigenerare il pacchetto servono il deposito privato originale L,
la candidata R al commit `945201bcf34f338502726c65f19698ecd184e0ab`
e il ramo del simulatore per questi script. Usare una directory locale nuova
in un ambiente Linux Python 3.11 o successivo, senza dispositivi o rete.

```bash
set -eu
umask 077
export TMPDIR=$(mktemp -d /dev/shm/v3-pack.XXXXXXXX)
C="$L/diag-v3/c"
TX="$L/diag-v3/a/tx"
DTB="$L/eth-06/a/napi96/dtb-a/H3-01B.dtb"
nice -n 19 python3 -B package_ra.py "$R" "$C/kit-ra" "$DTB" "$TMPDIR/replica"
nice -n 19 python3 -B audit.py "$C/kit-ra" "$TX" "$C/tx-ra-final" "$TMPDIR/replica" > "$TMPDIR/replay.json"
cmp "$TMPDIR/replay.json" ../../../../wiki/docs/testing/evidence/diag-v3/v2/packra.json
nice -n 19 python3 -B controls.py "$R" "$C/kit-ra" "$DTB" "$TX" "$TMPDIR/replica"
```

Per il primo confezionamento la directory di uscita era `$C/tx-ra-final`,
prima inesistente. Conservare le due sorgenti, gli oggetti di compilazione
e le ricevute della v1.

* `package_ra.py` riusa le dipendenze verificate del confezionatore TX di A
  senza modificare i suoi vincoli. L'ingresso è ristretto al manifesto RA.
  Verifica zImage e DTB SATA-01B, formato, indirizzi di carico, margini,
  entrambe le coppie e il ritorno H3.
* `audit.py` ricostruisce autonomamente l'intestazione ARM, i CRC e la
  distinta attesa con la sola libreria standard. Confronta tutti e sette
  i file con la replica e impedisce di riusare i medesimi inode per le due
  uscite. Configurazione, Module.symvers, note MD e digest dei 50 moduli
  risultano uguali secondo i manifesti di build. Il controllo include
  anche p1 N256, catalogo del soccorso ed digest dell'oggetto Ethernet indicato
  dalle ricevute. Non ricompila o carica i moduli.
* `controls.py` include la replica positiva e i rifiuti per scambio di
  profilo, file troncati, DTB errato, collisione delle destinazioni, file
  estranei e confronti della stessa uscita con sé stessa.

## Cosa resta da fare?

Prima di un eventuale turno A verifica indipendentemente la composizione.
B riqualifica con A gli adattatori, i modelli di lettura e l'intero ritorno.
Il primo riferimento usa entrambi i controlli disarmati. Per la prova di
storage seguire [la scheda RA](../ra/README.md), con custodia esterna,
senza esperimenti TX o proprietario HR sovrapposto. Anche a riposo la
sorella RA conserva i nuovi punti di controllo. Misurarne separatamente
il costo. Nessuna inclusione del modulo RR-LBA. Questa verifica lascia
aperta la decisione fra V3-TX e V3-TX-RA.
