# Revival Storage Discovery

Discovery produce un inventario JSON dei dispositivi a blocchi visibili al sistema Linux da cui viene eseguito. Si può usare su un PC, un NAS Revival o un altro Linux con la shell POSIX, `awk`, `readlink -f`, procfs e sysfs. Un normale account è sufficiente per raccogliere i campi a cui ha accesso. Lo script è autonomo e va eseguito nel contesto del sistema da inventariare.

## Raccogliere l'inventario

Dalla radice del repository, sul sistema da inventariare. La cartella `out/` è ignorata da Git.

```sh
mkdir -p out
sh kit/storage-discovery/discover.sh > out/discovery.json
```

Per raccogliere dal PC via SSH, sostituisci `utente@nas` con un accesso già attivo. Il rapporto viene salvato sul PC.

```sh
mkdir -p out
ssh -T utente@nas 'sh -s' < kit/storage-discovery/discover.sh > out/discovery.json
```

Aggiungi `--include-drive-labels` allo script per includere modello e firmware se disponibili. Via SSH il comando remoto diventa `sh -s -- --include-drive-labels`. Queste etichette sono facoltative e vanno riviste prima di condividere il rapporto. Alcuni provider possono esporre etichette personalizzate. Salva il risultato su un percorso scelto per l'inventario, preferibilmente sul PC quando vuoi evitare scritture sullo storage del NAS.

## Cosa contiene il rapporto

- Gli alias `b1`, `b2` e successivi valgono per la sola raccolta. `parent` descrive la relazione fra partizione e disco, `members` le dipendenze esposte da sysfs per MD e device mapper. I tipi sono rilevati nel contesto del kernel sotto test. Un guest può presentare un disco emulato come endpoint.
- `null` significa campo indisponibile o valore illeggibile. `ata_identify` deriva solo dalla copia di IDENTIFY già conservata da libata su un collegamento diretto riconosciuto. USB, multipath e altri stack possono esporre informazioni parziali. `rotational` è il flag di coda del kernel. Vale come indicazione del dispositivo esposto e differisce dallo stato in rotazione in quel momento. [Semantica dei campi ATA](../../docs/evidence/storage-native/community-qualification.md#catalogo-evidenze-e-raccomandazioni)
- `size_sectors_512` usa settori da 512 B. I settori logico e fisico sono espressi in byte. `sata_link_bps` riguarda il collegamento diretto riconosciuto. `block_fua` riguarda la coda block. La capacità FUA del dispositivo ATA, se disponibile, ha un campo distinto. [ABI del block layer Linux](https://github.com/torvalds/linux/blob/v6.12/Documentation/ABI/stable/sysfs-block)
- `filesystems` elenca solo i tipi di mount associabili a un device mediante major/minor nel namespace corrente. Uno stack di rete, sovrapposto o assente dalla vista corrente può rimanere senza associazione. Il valore di kernel esportato è la versione numerica di base. Per una qualifica comparativa, la revisione pubblica completa della build può essere aggiunta al rapporto di prova. Il rilevamento è una fotografia da interfacce kernel lette in sequenza. Ripetere la raccolta a topologia stabile se un dispositivo viene collegato o rimosso durante il comando.
- La raccolta usa una lista chiusa di attributi. Il rapporto omette nomi dei dispositivi e dei volumi, percorsi, mountpoint, hostname, dati di rete, UUID e seriali. L'IDENTIFY grezzo resta sul sistema. Nessun aggiornamento SMART, test di velocità o comando ATA è richiesto. Il kit non applica impostazioni.

## Verifica e contributi

Il [formato Discovery v1](discovery.schema.json) usa JSON Schema Draft 2020-12 ed è distinto dallo [schema del catalogo ATA](../../docs/evidence/storage-native/profiles/ata-drive.schema.json). Per convalidare un rapporto sul PC con Python 3 e il modulo `jsonschema`, dalla radice del repository:

```sh
python3 - out/discovery.json <<'PY'
import json
from pathlib import Path
import sys
from jsonschema import Draft202012Validator

schema = json.loads(Path("kit/storage-discovery/discovery.schema.json").read_text())
report = json.loads(Path(sys.argv[1]).read_text())
Draft202012Validator.check_schema(schema)
Draft202012Validator(schema).validate(report)
print("Discovery v1 valido")
PY
```

Controlla il rapporto prima di allegarlo a una proposta e indica se proviene da una macchina fisica o da una VM. Un nuovo profilo informativo richiede modello, revisione firmware ed evidenze esaminabili. Le contribuzioni possono limitarsi a osservazioni o alla documentazione del banco. [Contribuire](../../CONTRIBUTING.md) · [Perimetro della qualificazione](../../docs/evidence/storage-native/community-qualification.md#contributi-ed-eventuale-uso-operativo)

Per le regressioni sintetiche esegui `python3 kit/storage-discovery/test-discovery.py` sul PC con `jsonschema`. I test simulano ATA, NVMe, USB, partizioni, MD, device mapper, dispositivi virtuali e attributi mancanti. Python e il validatore servono per la verifica sul PC. Il raccoglitore Linux resta uno script shell.
