# Kirkwood K6 · guida agli esperimenti offline

[Consegna A6](HANDOFF-A6.md) · [Pagina wiki](kirkwood-k6.md) · [Protocollo](PROTOCOL.md) · [Fonti](sources.json) · [Impronte K5](frozen.json)

## Ripetere le verifiche

Dalla directory tools/kirkwood-sim nel worktree experimental/kirkwood-sim. Usare Python 3.11+ standard e Git locale con la storia dei rami Ethernet, Samba, SATA e policy. Servono anche gli oggetti precedenti elencati dai manifest K5. Nessun programma apre connessioni al banco. Riservare il PC fuori dalle finestre fisiche. SA e PO sono le radici dei worktree SATA e policy.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 -B -m k6.freeze --policy "$PO" --sata "$SA" | cmp k6/frozen.json -
python3 -B -m unittest discover
python3 -B runner.py physical "$out/physical"
python3 -B sim05.py full "$out/full5" --physical-v1 "$out/physical"
python3 -B -m k6.migrate "$out/full5" "$out/migration"
cmp k6/examples/migration.json "$out/migration/manifest.json"
python3 -B -m k6.provider "$out/provider"
diff -qr k6/examples/provider "$out/provider"
git show e59c357c24b91d59f337e7b0a034f603fa247321:docs/evidence/v1.91-rc1/sata-mv/k6/arbiter.py > "$out/arbiter.py"
python3 -B -m k6.sim06 "$out/sim06" --arbiter "$out/arbiter.py"
cmp k6/examples/sim06/manifest.json "$out/sim06/manifest.json"
python3 -B -m k6.producer "$out/provider/production.json" "$out/producer"
cmp k6/examples/producer.json "$out/producer/manifest.json"
```

Per la wiki, usare l'ambiente con le dipendenze di wiki/requirements.txt e lanciare `bash k6/wiki.sh "$out/guide"`. Le due build strict incorporano la pagina nuova nella copia privata della navigazione. I file e l'indice originali sono congelati. La pagina è consultabile anche direttamente nel ramo.

## Linea di provenienza

- [Migrazione](migrate.py) controlla i 13 digest scientifici della campagna K5 prima dell'import. Il [manifest](examples/migration.json) associa file, trasformazione e hash. Conserva valori e tabelle originali, comprese le stringhe dei TSV, gli identificatori di riga e le assenze. Non unire versioni sostituite di uno stesso lotto. La riserva s3 resta storica.
- [Provider](provider.py) verifica l'estensione fisica cesa-trial-1 tramite i sei manifest, l'ancoraggio al preflight e l'identità di ogni finestra. I derivati sono [finestre](examples/provider/windows.jsonl), [esclusioni e coppie](examples/provider/manifest.json) e [sola proiezione s12/s13](examples/provider/production.json). Nessuna inferenza dai soli IRQ. I digest di libreria provengono dal controllo r4 di B, senza rilettura del NAS da parte di A.
- [SIM-06](sim06/SIM06.md) conserva i risultati precedenti alla cronologia fisica. [Costo del produttore](producer/README.md) separa l'effetto del servizio dalla fase TX. Le tabelle complete si rigenerano fuori dal repository.
- [ML-01](https://github.com/LoreXaI/Revival-OS/tree/fb5bef5daa0a9059251bd892900b46a2f67f2681/tools/kirkwood-policy) si riproduce con bash reproduce.sh nel ramo policy. Le [istruzioni ML-02](https://github.com/LoreXaI/Revival-OS/tree/0a2005424135a423e7c2c3cc8c48110efdad6287/tools/kirkwood-policy/ml02) distinguono fit, riserva e verifica C. [SATA-06](https://github.com/LoreXaI/Revival-OS/tree/e59c357c24b91d59f337e7b0a034f603fa247321/docs/evidence/v1.91-rc1/sata-mv/k6) ha una procedura indipendente.

## Cronologia ETH-T0

Il [contratto K6](telemetry.py) richiede unità, identità di build, SHA-256 del contenuto e motivo per ogni valore mancante. La chiave comprende sessione, run e campione. Una finestra fisica richiede esplicitamente kind physical nel manifest verificato alla fonte. I casi [ETH-T0](synthetic/eth-t0) e [CESA](synthetic/cesa) sono sintetici e contengono casi negativi intenzionali. L'esempio ETH-T0 conserva tre righe e ne respinge una per ordine temporale. Non converte l'assenza del riarmo in una scrittura. Il seguente comando è pronto anche per un nuovo pacchetto conforme, sostituendo revisione, percorso e digest con i tre riferimenti ricevuti.

```bash
python3 -B -m k6.telemetry 4c63272344a972e69fc3bb9888a64966bdbdfc1b \
  tools/kirkwood-sim/k6/synthetic/eth-t0 \
  af07c70433371c73f96f94d67d5d98ced18142a4df0fca58c178fbcf7246bdae "$out/eth-t0"
```

L'importatore non trasforma dati aggregati in un tracciato. La cronologia applicativa va correlata a parte con una base tempi certificata. Conservare separatamente richiesta/esito del completamento, scrittura della maschera, eventuale visibilità MMIO e linea. Con timestamp mancanti, clock incompatibili, perdite o costo della sonda ignoto il lotto resta diagnostico.
