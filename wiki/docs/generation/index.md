# Generare la wiki

## Mantenere la wiki ufficiale

Organizza la guida per domande. La home distingue stabile, candidata e ricerca. Usa **Collaudi e qualifiche** per le verifiche di versione e **Laboratorio e ricerca** per stato, limiti e decisioni. Conserva i dettagli di sviluppo nel ramo che li produce. Porta qui solo una sintesi verificata, il riferimento immutabile e le [prove essenziali](../testing/metodo-laboratorio.md#dove-depositare-le-prove), compresi gli esiti negativi che cambiano una decisione.

Aggiorna la pagina tematica e il suo indice. Riusa gli allegati identici e crea una nuova cartella solo se cambiano le prove. Verifica entrambe le edizioni con `--strict`, i collegamenti locali e i digest prima della pubblicazione.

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

## Consultazione senza rete

Per generare l’edizione da distribuire come ZIP usa la configurazione offline.

```sh
out/wiki-venv/bin/python -m mkdocs build --strict -f wiki/mkdocs-offline.yml
```

Comprimi il contenuto di `wiki/site/` con `index.html` alla radice dello ZIP. Escludi i file del server web `404.html`, `sitemap.xml` e `sitemap.xml.gz`. Per leggere la wiki, estrai tutti i file e apri `index.html` nel browser. Questa edizione usa i caratteri del sistema e la ricerca nella pagina del browser. I collegamenti a GitHub e i download richiedono la rete.

## Aggiornare le pagine

- Modifica i Markdown sorgente e aggiungi al menu le nuove pagine. Fra pagine MkDocs usa collegamenti Markdown relativi.
- Collega le schede tecniche mantenute accanto al codice dalla pagina pertinente o dai [riferimenti](../reference/index.md). Conserva il dettaglio tecnico presso il componente che lo implementa.
- Indica la versione, l'ambiente e la fonte per i risultati di prova. Usa le [evidenze RC25](../testing/rc25.md) come esempio di attribuzione di una prova a un ambiente preciso.
- Esegui `mkdocs build --strict` prima di consegnare le modifiche. I file versionati sono le pagine sorgente, la configurazione e gli eventuali allegati pubblicabili. `wiki/site/` è l'output ricostruibile usato per ospitare il sito.
