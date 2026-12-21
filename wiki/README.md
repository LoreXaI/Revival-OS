# Wiki di Revival OS

Ramo `experimental/kirkwood-sim`. Per le prove correnti partire dal [registro ETH-06](docs/testing/eth06-coverage.md). [SYS-01 e SATA-02](docs/testing/eth06.md#passaggio-a-sys-01) separano le misure fisiche dai replay QK-01 e dai modelli. La [wiki ufficiale](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/index.md) raccoglie i risultati consolidati.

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
