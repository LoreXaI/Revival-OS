# Generare la wiki

## Aggiornare la guida di questo ramo

La [wiki ufficiale su main](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/index.md) raccoglie le decisioni consolidate. Qui documenta il contesto di [SCHED-01](../testing/sched01.md) su `experimental/sched-01`, derivato da `candidate/1.91` con versione, limiti e collegamenti dalle sezioni interessate. Distingui sempre prove fisiche, emulazione e simulazione.

Per nuove qualifiche collega dall’[indice](../testing/index.md) la pagina tematica. Da quella pagina collega con percorsi relativi il minimo necessario in `wiki/docs/testing/evidence/<tema>/<versione>/` (estratto, `manifest.json`, `SHA256SUMS.txt`). Preserva le serie precedenti. Segui il [metodo ufficiale](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/metodo-laboratorio.md#dove-depositare-le-prove) per fonti e verifica. Compila in modalità rigorosa anche con `-f wiki/mkdocs-offline.yml` e controlla i collegamenti senza rete.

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
