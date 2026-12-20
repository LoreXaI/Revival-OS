# Riproduzione delle evidenze SMB di chiusura

[Piano congelato](../../../docs/evidence/v1.91-rc1/smb-closure-plan.md) · [Fattibilità CESA](../../../docs/evidence/v1.91-rc1/smb-close-backend.md) · [Prototipo RAM](../../../docs/evidence/v1.91-rc1/smb-close-ram.md) · [Qualifica stream32](../../../docs/evidence/v1.91-rc1/smb-closure-stream32.md)

## Piano, confronti e controlli locali

Eseguire da un checkout pulito. I lotti in `sim06` appartengono alla nuova campagna di chiusura e si aggiungono ai lotti precedenti. `fit_allowed` è falso. Gli input di rete e i log grezzi privati restano al responsabile del banco. Le coppie di prestazione si riducono a partire da `run.json`, `close-provenance.json` e dalle ricevute del guardiano in una directory privata chiusa. Il piano dichiara tutte le finestre richieste, incluse quelle che un arresto può impedire di raggiungere.

```sh
T=tools/smb-datapath/closure
python3 -B "$T/plan.py"
python3 -B "$T/test_reduce.py"
python3 -B "$T/test_p4_export.py"
python3 -B "$T/reconcile.py" "$T/sim06/closure-os-1" "$T/sim06/closure-os-2"
python3 -B "$T/pairs.py" "$T/sim06/closure-os-1" "$T/sim06/closure-os-2"
```

Per il replay host e ARM, collegare gli artefatti r4 con i percorsi indicati nella [qualifica stream32](../../../docs/evidence/v1.91-rc1/smb-closure-stream32.md). Per riesportare una directory privata già chiusa, passare il nome esatto del lotto e una destinazione nuova al riduttore appropriato. Il confronto del manifest avviene sulla rappresentazione anonima. Provider, coppie a tempo, lavoro fissato e prove di disconnessione mantengono provenienze e verifiche distinte.
