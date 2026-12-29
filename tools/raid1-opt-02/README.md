# RAID1-OPT-02 · Controlli riproducibili

[Metodo e criteri](PLAN.md) · [Dossier](../../wiki/docs/testing/raid1-opt-02.md) · [Composizione USB](root/README.md) · [QEMU](guest/README.md) · [Guasti della scorta](reuse/README.md)

Dalla radice del ramo, usare Python 3 e un deposito nuovo. I comandi di lettura non contattano il banco. Gli ingressi di costruzione devono provenire dall'archivio fidato di H3 perché contengono comandi Kbuild eseguibili.

```sh
tool=tools/raid1-opt-02
data=wiki/docs/testing/evidence/raid1-opt-02
python3 -B "$tool/pcie.py" "$data/v1/pcie.json" --check
python3 -B "$tool/guest/report.py" "$data/v2"
(cd "$tool" && python3 -B -m unittest test_plateau test_observer test_retrospective)
(cd "$tool/guest" && python3 -B -m unittest test_opt02)
```

Per ricompilare servono `OBJ` (oggetti Kbuild 96), `SRC` (sorgenti 6.12.119 già preparati per H3) e `WORK` esterno al checkout. Conservare i percorsi della toolchain Bootlin registrati nei file .cmd.

```sh
for i in 1 2; do
    python3 -B "$tool/build.py" "$OBJ" "$SRC" "$WORK/build$i"
    cmp "$WORK/build$i/modules.json" "$data/v1/modules.json"
done
```

La ricetta ripete le compilazioni e i link dei due moduli nel deposito nuovo. Ricalcola modpost escludendo dal catalogo i due moduli esaminati. I file .mod.c devono coincidere prima di riusare i rispettivi oggetti. Verifica oggetti e link completi di REF, ELF ridotti, importazioni consentite, simboli esportati, metadati, chiamate e note di build. Il primo modulo R aggiunge yield. U aggiunge mempool_resize e mempool_alloc_preallocated. Non distribuire .ko, immagini e materiale firmato con gli allegati.

Le riduzioni dai grezzi privati richiedono l'archivio sigillato di ciascuna sessione e il digest del manifesto corrispondente. Il riduttore retrospettivo accetta soltanto la coppia di manifesti esclusa della prima prova REF. La copia del contenuto e la ricevuta della sua provenienza rimangono nel deposito riservato. Omettendo il contenuto manca la verifica dei byte.

```sh
python3 -B "$tool/plateau.py" "$SOLO" "$PIN" REF
python3 -B "$tool/retrospective.py" "$MIXED01" --payload "$PAYLOAD"
python3 -B "$tool/pair.py" "$MIXED_ADMITTED" "$MIXED_PIN"
```

Conservare distinti tempo del client, intervallo misurato da due snapshot e lavoro fra bordi di quiete. La durata del comando SSH include l'avvio e il ritorno locale. Una perdita di osservabilità non trasforma in zero un dato mancante.
