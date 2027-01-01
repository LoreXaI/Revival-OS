# Wiki di Revival OS

[RAID1-READ-03](docs/testing/raid1-read-03.md) documenta il derivato sperimentale con p1 `464d73db`.

**Candidata 1.91 · H3 e p1 `bfbc1f3f`.** [Registro dei blocchi difettosi](docs/testing/raid1-bbl-02.md) · [Changelog](docs/changelog.md) · [Registro e prova LCD-EVENT](docs/testing/h3-191.md#lcd-event) · [Porte eSATA](docs/testing/sata-01-r.md#scheda)

**Base storica r5.** [Consegna dei campioni storage e recupero dopo contesa](docs/testing/sys-01-functional.md) · [Avvio e ripristino di Samba S1](docs/testing/samba-s1.md) · [Indice delle qualifiche](docs/testing/index.md).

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
