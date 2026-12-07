# Generare la wiki

La wiki usa MkDocs con Material. Le pagine sono in `wiki/docs/`, il menu in `wiki/mkdocs.yml` e le dipendenze Python con le versioni fissate in `wiki/requirements.txt`.

## Compilazione e anteprima

Dalla radice del repository, crea un ambiente Python locale e genera il sito.

```sh
python3 -m venv out/wiki-venv
out/wiki-venv/bin/python -m pip install -r wiki/requirements.txt
out/wiki-venv/bin/python -m mkdocs build --strict -f wiki/mkdocs.yml
```

Il sito statico viene scritto in `wiki/site/`. Per navigarlo in anteprima, avvia il server locale e apri `http://127.0.0.1:8020/`.

```sh
out/wiki-venv/bin/python -m mkdocs serve -f wiki/mkdocs.yml -a 127.0.0.1:8020
```

## Aggiornare le pagine

- Modifica i Markdown sorgente e aggiungi al menu le nuove pagine. Fra pagine MkDocs usa collegamenti Markdown relativi.
- Collega le schede tecniche mantenute accanto al codice dalla pagina pertinente o dai [riferimenti](../reference/index.md). Conserva il dettaglio tecnico presso il componente che lo implementa.
- Indica la versione, l'ambiente e la fonte per i risultati di prova. Usa le [evidenze RC25](../testing/rc25.md) come esempio di attribuzione di una prova a un ambiente preciso.
- Esegui `mkdocs build --strict` prima di consegnare le modifiche. I file versionati sono le pagine sorgente, la configurazione e gli eventuali allegati pubblicabili. `wiki/site/` è l'output ricostruibile usato per ospitare il sito.
