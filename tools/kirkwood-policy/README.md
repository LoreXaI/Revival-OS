# ML-01 · si può scegliere meglio di C2 prima della prova?

**No, sulla famiglia intermittente riservata.** La fissa selezionata nel
training è C2. Nei 144 confronti finali l'albero si astiene sempre e torna
a C2. Anche la scelta a posteriori con esiti noti risparmia lo 0%. La stessa
conclusione vale per il classificatore a contatori ridotti e la foresta.
Si chiude il pilota senza ampliamento a 10–50 mila run. Un solo regime di
test sintetico non dimostra l'ottimalità generale di C2.

[Protocollo](PROTOCOL.md) · [Griglia e semi](split.json) ·
[Scheda dati](DATASET_CARD.md) · [Scheda modello](MODEL_CARD.md) ·
[Albero](results/tree.txt) · [Manifest](results/manifest.json)

## Evidenza e decisione

Il [censimento storico](results/census.json) separa 771 run, 257 triplette
complete e 251 con tutte e tre le build in stato success. Sono presenti
753 successi, 9 errori e 9 timeout. I 12 nomi di carico comprendono 157 hash
distinti di arrivi e si riducono a 7 gruppi conservativi. Le callback non
costituiscono repliche. Nessuna di queste osservazioni addestra il modello.

Il pilota contiene 4.608 run nuove. Per ciascuno dei 1.152 confronti una
finestra precedente C2 fornisce i segnali e tre repliche con la stessa
domanda futura misurano le build. Le finestre correlate condividono la stessa
partizione. Il riferimento di latenza relativo a C2 la favorisce per
costruzione e la decisione vale soltanto sotto questi vincoli.

| Partizione | Famiglie | Tracce future distinte | Confronti | Astensioni albero | Risparmio albero | Risparmio oracle |
|---|---:|---:|---:|---:|---:|---:|
| [Training](results/train.tsv) | 3 | 96 | 864 | 846 | 0,024866% | 0,065635% |
| [Validazione](results/validation.tsv) | 1 | 16 | 144 | 144 | 0% | 0,001325% |
| [Test](results/test.tsv) | 1 | 16 | 144 | 144 | 0% | 0% |

Il training assegna 846 etichette di pareggio e 18 a C1. L'albero sceglie
esplicitamente C1 in 18 casi, con 6 regressioni e una perdita massima
dell'1,408588%. Il risultato medio di training passa da 0% con costi bassi
a −0,029346% con costi medi e +0,103943% con costi alti.
La [curva](results/curve.tsv) a 216, 432 e 864 confronti di training dà lo
stesso guadagno nullo in validazione. Lo spazio oracle è già sotto la soglia
preregistrata dell'1%. La prova finale è stata mantenuta per documentare il
risultato fuori distribuzione, senza ritocchi al modello.

### Riserva intermittente

| Politica | Coppie valide | Violazioni | Astensioni | Risparmio CPU medio | Regressioni | Perdita massima |
|---|---:|---:|---:|---:|---:|---:|
| r4 | 141 | 3 | 0 | −1,052272% | 141 | 3,738254% |
| C1 | 141 | 3 | 0 | −0,980150% | 141 | 2,291818% |
| C2 e fissa train | 144 | 0 | 0 | 0% | 0 | 0% |
| Euristica | 141 | 3 | 0 | −1,052272% | 141 | 3,738254% |
| Albero, ridotto e foresta, ciascuno | 144 | 0 | 144 | 0% | 0 | 0% |
| Oracolo | 144 | 0 | — | 0% | 0 | 0% |

Le astensioni sono tutte per pareggio, con copertura esplicita nulla. Nessuna
domanda è rimasta insoddisfatta. Le tre violazioni per r4 e C1 sono la stessa
condizione ripetuta alle tre posizioni di riarmo, fase TX di 80 µs, costo alto,
scala doppia, 7042 attivo, nessun debito iniziale. Si supera la soglia di
latenza applicativa in entrambe, e anche quella SATA per r4. I tassi e le
latenze per servizio figurano nei TSV con la numerosità dei confronti validi.
Latenze medie su sottoinsiemi diversi non sono un confronto appaiato.

### Quanto conta il riarmo

Nel pilota, variando soltanto la posizione della scrittura 0/50/100% entro il
costo di riarmo, nessuna delle 384 terne cambia il vettore dei costi CPU.
Il [controllo separato SIM-06](results/sensitivity.json) contiene 81 triplette
di build. Anche qui i costi rimangono identici in tutte le 27 terne di
riarmo, fissando fase, seme e lettura MAIN. Variando invece MAIN, a 400 µs
cambia il vincitore in 3 delle 9 terne a fase, seme e riarmo fissati.

| Fase | C1 meno costosa | C2 meno costosa | Risparmio C2 rispetto a r4 |
|---|---:|---:|---:|
| 320 µs | 0 | 27 | 4,400–4,435% |
| 400 µs | 12 | 15 | 1,964–3,613% |
| 402 µs | 27 | 0 | 1,152–1,980% |

Qui si confrontano i soli costi a servizio completo. Non si può applicare
il predittore a queste righe senza un profilo antecedente. Il risultato è
limitato alla griglia. Servono ancora cronologie ETH-T0 indipendenti per
valutare la collocazione delle letture e delle scritture sul Kirkwood.

## Riproduzione

Richiesti Git, Bash, tar, cmp, sha256sum e CPython 3.14.4 con sola libreria
standard. Nessun pacchetto da installare. Il codice e il modello bloccati
prima del test sono nel commit `0e440c9dd342528fb6ae0011f4c76350a3db372a`.
Il protocollo è stato fissato in `a9e42a5e700c1e038d86918b5db023b057fd4f1d`.

Da un clone completo del solo ramo policy, importare gli oggetti dei due rami
di A se assenti. Questa operazione preliminare richiede il remoto. Il replay
successivo è interamente locale.

```bash
git fetch --no-tags origin experimental/kirkwood-sim experimental/sata-mv
bash tools/kirkwood-policy/reproduce.sh
```

[Lo script](reproduce.sh) usa gli SHA fissati e un clone locale temporaneo
per SIM-05, estrae SIM-06 e l'arbitro SATA-06 senza cambiare checkout e
controlla i digest prima di procedere. Stampa il percorso della directory di
output esterna a Git. L'arbitro riguarda i confronti applicativi separati di
A1. ML-01 legge dal suo export solo la matrice Ethernet verificata.
Per rieseguire da esportazioni esistenti, nella directory di questo documento
con `FULL5` e `SIM06` impostate alle rispettive directory assolute, usare

```bash
set -eu
export PYTHONDONTWRITEBYTECODE=1
OUT=$(mktemp -d)
python3 -m unittest -v
python3 pilot.py "$OUT" train
python3 pilot.py "$OUT" validation
LOCK=$(python3 experiment.py fit "$OUT" "$FULL5" "$SIM06")
cmp results/lock.json "$OUT/lock.json"
python3 pilot.py "$OUT" test
python3 experiment.py test "$OUT" "$LOCK"
cmp results/manifest.json "$OUT/manifest.json"
```

Due directory indipendenti hanno prodotto gli stessi file byte per byte.
Il digest SHA-256 del manifest è
`f39f26477113c5906b99d556ec4a2c4050a45c584b853fc414f8ad8f78c65c3b`.
Il lock dell'esperimento è
`e322b00cf7f102d41a3aeef3c0d84efb86ce5e2016fe3a20d2c9763d7fc5debc`.
La replica verifica il determinismo dello stesso test, senza aggiungere una
nuova riserva.

## Diagnosi successiva e prossime campagne

La [diagnosi delle astensioni](diagnosis/README.md) legge soltanto training e
validazione, senza addestramento. Confronta il margine CPU grezzo a lavoro
equivalente, il massimo dopo i vincoli e il limite delle decisioni basate
sugli stessi contatori precedenti. Il modello ufficiale rimane bloccato.

**Per ogni nuova campagna calcolare il massimo beneficio teorico prima di
addestrare.** Confrontare la migliore scelta a posteriori con la migliore
fissa su lavoro equivalente e vincoli preregistrati, senza aprire la riserva.
Il comando indipendente è

```bash
python3 -B precheck/oracle.py PATH_DATI OUT_JSON
```

Con esito `NO_GO` fermarsi e conservare la diagnosi. Una risposta favorevole
richiede comunque la verifica della prevedibilità con segnali disponibili
prima della decisione. La regola vale per nuove campagne. Il replay di
ML-01 conserva integralmente il protocollo originario.
