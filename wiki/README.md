# Wiki di Revival OS

Prototipo archiviato in `experimental/sys-01-wake`. [Risveglio dopo risposta ATA incerta](docs/testing/sys-01-functional.md#sata-02-risveglio-dopo-risposta-ata-incerta). Il riscontro fisico riguarda la [base 1.91](https://github.com/LoreXaI/Revival-OS/blob/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad/wiki/docs/testing/sys-01-functional.md).

La candidata 1.91 include il [riepilogo delle concessioni Samba per account](docs/testing/accounts.md) e le [aree private opzionali sul RAID](docs/testing/private-areas.md). La [wiki ufficiale](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/index.md) raccoglie la documentazione consolidata.

La [wiki di progetto](docs/index.md) documenta Revival OS 1.90, il Manager e le evidenze storiche RC25 per il QNAP TS-419P+. Le pagine si leggono anche come Markdown su GitHub. Il menu MkDocs è definito in [mkdocs.yml](mkdocs.yml).

La [mappa dei riferimenti](docs/reference/index.md) collega schede tecniche ed evidenze mantenute nelle sottocartelle del repository. I [collaudi della RC25](docs/testing/rc25.md) distinguono i risultati sul NAS dalle prove in emulazione.

## Build locale

Esegui questi comandi dalla radice del repository.

```sh
python3 -m venv out/wiki-venv
out/wiki-venv/bin/python -m pip install -r wiki/requirements.txt
out/wiki-venv/bin/python -m mkdocs build --strict -f wiki/mkdocs.yml
```

Il sito generato è in `wiki/site/`. Per l'anteprima locale usa il comando seguente.

```sh
out/wiki-venv/bin/python -m mkdocs serve -f wiki/mkdocs.yml -a 127.0.0.1:8020
```

La [guida della wiki](docs/generation/index.md) e il [processo di contribuzione](../CONTRIBUTING.md) descrivono i controlli per i contenuti da pubblicare.
