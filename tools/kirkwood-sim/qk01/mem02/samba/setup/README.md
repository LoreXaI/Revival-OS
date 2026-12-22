# MEM-02 · costo del ciclo di vita AF_ALG

**Sonda sperimentale autonoma per una READ sintetica.** Estende la [sonda di TX netto](../net/README.md) per localizzare il lavoro di apertura e chiusura dei socket nel percorso originale. La prova host verifica il metodo e l’integrità. I costi sul Kirkwood richiedono un turno fisico separato. Nessuna modifica a Samba, alla candidata o agli estratti MEM-02 esistenti.

## Come riprodurre la verifica locale

Dalla radice di QK-01 impostare gli stessi percorsi assoluti `HEADERS`, `CC`, `QEMU` e `REPLAY` della prova net. Usare un percorso `NEW` nuovo, assoluto e privato fuori dal checkout. La prova richiede il supporto AF_ALG AES-NI preesistente sull’host, senza caricamento di moduli.

```bash
bash mem02/samba/setup/build.sh "$NEW"
(cd "$NEW" && sha256sum -c SHA256SUMS)
python3 -B -m unittest mem02.samba.setup.test_setup test_mem02
```

[prepare.py](prepare.py) riusa il generatore originale, fissandone le impronte insieme a quelle della sorgente e del validatore. Il sorgente TX r5 a `d6d3286878136ba77f5cbbb78daa9b6342ef4c23` coincide con quello della candidata a `5344b79185b401789551d58f9d736167f8036b97` (SHA-256 `8f3240bfb5c9b13c9d1b3a9596d053b2db6eb5293b36bb80f040bea9d4bc3d78`). Le modifiche agli ingressi generati restano nella directory di lavoro. Si possono confrontare `tx.c`, `observe.h` e `setup.c` con i corrispondenti `tx.c`, `observe.h` e `probe.c` di net. Le uniche aggiunte riguardano osservazione e resoconto.

La ricetta genera `setup.host` e `setup.arm`. Due compilazioni hanno prodotto lo stesso ELF ARM, SHA-256 `92dcb636d6f576872322e378cc436b160184ce320bcaac935f2f645cb7296393`. QEMU user-mode ARM926 verifica il caricamento delle librerie. Su host, in ciascuna build, i dodici casi net (quattro geometrie per tre profili) hanno superato il confronto byte per byte con Nettle e il controllo della nuova raccolta. Il validatore H3 rifiuta le righe host. I profili `stock`, `align32` e `direct` usano tutti un nuovo socket figlio per lotto. Nessun caso esercita il riuso dei figli.

## Cosa conta ogni intervallo

Schema JSON `mem02-s1-setup-v1`, una riga per processo al successo. Restano i campi e gli argomenti della sonda net. Il vettore `stages` contiene per ogni nome il conteggio `n` e le somme grezze `cpu_ns` (CLOCK_THREAD_CPUTIME_ID) e `wall_ns` (CLOCK_MONOTONIC). Ogni intervallo è compreso fra le letture del clock monotono, con le letture CPU all’interno. Una durata pari a zero può dipendere dalla risoluzione disponibile.

| Campo | Confine | Conteggi in una READ da 8 MiB / 1 MiB |
|---|---|---|
| `start` | Chiamata completa, incluse creazione e configurazione dei due genitori | 1 / 1 |
| `socket`, `bind`, `alg_set_key` | Singole chiamate ai rispettivi servizi di sistema, annidate in start | 2 / 2 per voce |
| `accept4_first`, `close_child_first` | Primo figlio di ciascun genitore CBC ed ECB | 2 / 2 per voce |
| `accept4_repeat`, `close_child_repeat` | Figli successivi dello stesso genitore | 136 / 16 per voce |
| `finish` | Rilascio dei genitori, azzeramento della struttura e controllo del risultato | 1 / 1 |
| `close_parent` | Chiusure dei due genitori, annidate in finish | 2 / 2 |
| `empty` | Intervalli vuoti dopo la verifica di integrità, fuori dal TX | 256 / 256 |

Le quattro letture dei budget dei socket avvengono dopo le prime accept4 e rimangono nel TX complessivo. L’oracolo Nettle resta fuori dal TX. Il codice non esporta chiavi, buffer o descrittori. [check.py](check.py) applica i controlli net e verifica conteggi, annidamento e somme. Il chiamante usa `mem02.samba.setup.check.validate({"argv": [variant, stage, offset]}, result)` con offset in formato stringa e richiede anche uscita zero ed evidenza del binario approvato. Errori o output incompleti escludono la prova.

## Interpretazione e limiti

Per sommare intervalli disgiunti usare solo start, finish e i quattro gruppi dei figli. Le tre voci di configurazione sono già in start e le chiusure dei genitori in finish. I tempi CPU e monotoni sono due viste dello stesso lavoro. L’eventuale differenza non identifica il tempo del motore crittografico.

Nel GET da sei READ piene e un residuo, i gruppi ripetuti descrivono 832 accept4 e 832 close. Il [riuso per messaggio](../../../mem03/socket/README.md) mantiene due aperture e due chiusure per READ. La durata dei gruppi ripetuti è un indicatore del lavoro interessato. Il figlio riusato si chiude a fine fase e il costo può cambiare. Anche i due genitori restano necessari per ogni messaggio. La sonda non stima il vantaggio netto né dimostra la sicurezza di un riuso fra messaggi.

La strumentazione aggiunge quattro letture di clock per intervallo, 286 intervalli nel TX pieno e 46 nel residuo. I campi `empty_loop_cpu_ns` e `empty_loop_wall_ns` comprendono tutto il ciclo di 256 controlli vuoti, inclusa la contabilizzazione. La voce `empty` somma solo gli intervalli interni. Conservare entrambi senza sottrazione automatica. Per quantificare la perturbazione confrontare setup con net originale nella stessa geometria, allo stesso offset e con ordine bilanciato. Separare le invocazioni a freddo, i casi ravvicinati e le finestre applicative. Nessuna calibrazione automatica. Per il rientro rimuovere solo gli artefatti temporanei del turno dopo le verifiche di proprietà, con la sonda net originaria sempre disponibile.
