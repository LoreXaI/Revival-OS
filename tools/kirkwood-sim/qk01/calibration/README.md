# Calibrazione progressiva · qk-cal-v1

Interfaccia sperimentale per TS-419P+. Aggiunge un registro ai [dataset](../../dataset/README.md) e a [K6](../../k6/README.md). Non cambia un coefficiente del simulatore, non contiene un algoritmo di fit e non scrive sul NAS. La prima verifica è sintetica. In SIM-07 il custode dei dati fisici dovrà identificare domini confrontabili, definire precisione e deriva del banco, costi e intervalli richiesti, scegliere la soglia prima del fit e qualificare il confronto sulle misure. Una classe priva di previsioni entra nel catalogo anche quando non è valutabile.

## Storico

Da qk01, `python3 -B -m calibration catalog "$K6"` legge l'archivio privato descritto in K6. Convalida il dataset 1.1 tramite il validatore originale e le impronte scientifiche, poi i 13 flussi migrati e i lotti provider con i manifest K6 congelati. I record storici restano nella propria classe, senza esporre al fit i campioni della riserva. Confrontare gli esiti con [la verifica indipendente](../audit/README.md). Nessuna somma fra una serie e la sua migrazione, nessun errore predittivo ricostruito a posteriori per previsioni assenti. Usare l'operazione `index` per registrare separatamente il contratto, il digest del manifest e un codice di esclusione. Una fonte esclusa non può poi essere abilitata nello stesso registro.

## Scambio

**Il registro è un indice di confronti.** Conservare fuori da Git il contratto originale, misure, profilo completo, manifest di origine, codice e report. Il validatore di ciascuna campagna resta responsabile di provenienza, corrispondenza fra digest e file, integrità e copertura. Importare esclusivamente un riepilogo verificato. L'interfaccia JSON tipizzata è in [Registry](./__init__.py), con [esempio eseguibile](test_protocol.py). Gli oggetti usano lo schema `qk-cal-v1`, `source_kind` physical oppure synthetic, `op` e `data`. Unità in scala intera esplicita, per esempio ns o milli-MiB/s. Identificatori stabili, niente percorsi o informazioni personali.

| Operazione | Dati e regole |
|---|---|
| profile | Impronte SHA-256 separate di hardware, firmware, kernel, driver e configurazione. Il primo profilo è il riferimento dichiarato del dominio. Ogni proposta lega versione, impronta del modello, coefficienti completi, genitore attivo, lotti di sviluppo e miglioramento minimo preregistrato in punti base. Un altro modello richiede una linea di confronto distinta. |
| register | Prima della misura creare ID e manifest del piano con digest univoco comprensivo di sessione. La sessione madre è globale e indivisibile, anche tra nuove revisioni. Un ID per metrica, carico, sottosistema, confine semantico, unità e clock della misura. Lo split è development, validation, history o reserve. Soltanto development ammette fit. |
| forecast | Bloccare sotto lo stesso piano, prima della validazione, la baseline semplice identificata dal suo SHA, la stima con profilo corrente e la stima con profilo proposto. Specificare i valori corrispondenti alle singole perturbazioni di costo solo nello sviluppo. Confrontare quantità omologhe, ad esempio durate fra estremi equivalenti. Mai sottrarre due orologi. |
| observe | Aggiungere una volta il digest di origine e tutte le osservazioni, incluse quelle assenti come null con motivo. Confronto automatico con le previsioni già depositate. Nello storico e nello sviluppo si ammette la riproduzione a posteriori. Una campagna di validazione già osservata alla creazione di un nuovo profilo diventa controllo storico per quel profilo. |
| freeze | Prima dell'accesso alla riserva, copertura integrale, nessuna regressione MAE in alcun gruppo storico e miglioramento minimo contro **entrambi** i riferimenti per ciascun gruppo di almeno due sessioni madri di validazione. Stesso insieme di metriche della riserva e stessa baseline semplice. Non accorpare carichi, unità o campagne per compensare regressioni. |
| review | Operazione del solo custode indipendente. Confronta una sola sessione madre riservata con la previsione bloccata. Applica la stessa prova di miglioramento, consuma il lotto anche in caso di esito negativo o incompleto e conserva solo ricevuta, esito e impronte nel registro. Un esito positivo rende attivo il profilo nel solo registro. La distribuzione richiede ulteriore revisione. |
| restore | Ripristinare esplicitamente il genitore già accettato, registrando la motivazione e conservando la cronologia. Non rimette in gioco la riserva. |

Errore firmato = previsione meno misura. Per ogni gruppo si riportano numerosità totale e utile, somma degli errori firmati, somma dei moduli, MAE ed errore assoluto massimo. Le riduzioni di errore per perturbazione singola identificano coefficienti da indagare. Non dimostrano causalità né identificabilità. In SIM-07 aggiungere sensibilità congiunta, rumore, baseline congelata e criterio di numerosità specifico. L'attuale filtro per sessione e per metrica è deliberatamente conservativo.

Il custode mantiene il registro autorevole e il materiale non pubblicabile. Verifica prima di ogni importazione firme o riferimenti Git, equivalenze fra nomi di sessione, versioni, manifest, supersessioni e provenienza dei profili. Conserva separatamente il digest della testa e lo confronta con la storia custodita. La catena di hash e il lock locale rilevano errori ordinari. Non autenticano chi scrive, non impediscono di copiare un archivio o di dichiarare provenienze false. Mantenere anche una riserva futura mai aperta. Depositarne solo piano e assegnazione. Nessuna riserva K5/K6 passa da review.

## Esempio locale sintetico

Usare un percorso privato nuovo e lanciare dalla directory qk01. Il formato del file di review è riservato al custode. Per un registro fisico il comando richiede anche `--source physical` e i relativi contratti. Il registro conserva solo metadati e riepiloghi ed è riletto a ogni comando. Un array di eventi è una transazione unica. I dati della dimostrazione non sono previsioni del TS-419P+.

```sh
set -eu
umask 077
D=$(mktemp -d)
python3 -B -m unittest calibration.test_protocol
python3 -B -m calibration.test_protocol > "$D/demo.json"
python3 -B - "$D" <<'PY'
import json, pathlib, sys
p=pathlib.Path(sys.argv[1])
for k,v in json.loads((p/"demo.json").read_text()).items():
    (p/(k+".json")).write_text(json.dumps(v))
PY
python3 -B -m calibration append "$D/book" "$D/append.json"
python3 -B -m calibration review "$D/book" "$D/review.json"
python3 -B -m calibration append "$D/book" "$D/restore.json"
python3 -B -m calibration status "$D/book"
```

## RC8 su HW1 · controllo retrospettivo

Dal percorso `tools/kirkwood-sim/qk01`, con `MAIN` impostato alla radice del checkout ufficiale che contiene [l'estratto pubblico](https://github.com/LoreXaI/Revival-OS/tree/925a55ab45a341757f16c56fc66a710a6b2b33cb/wiki/docs/testing/evidence/archivio-hw1/v1), eseguire il confronto senza scritture.

```bash
SERIE="$MAIN/wiki/docs/testing/evidence/archivio-hw1/v1"
python3 -B -m calibration.rc8 "$SERIE"
python3 -B -m unittest calibration.test_rc8
```

Il comando controlla il digest del TSV sia nel manifesto sia contro il valore fissato nel codice. Verifica gli 82 ID ordinati, le modalità dei due servizi, il carico costante e il divieto di taratura. Le quattro righe A/B con entrambi i percorsi CESA attivi definiscono le mediane di riferimento di ciascun servizio. Il controllo riporta per i 33 GET e i 33 PUT prolungati media degli errori assoluti, errore medio con segno (riferimento meno osservazione) e massimo assoluto, tutti in MiB/s. La [scheda QK-01](../../../../wiki/docs/testing/qk01.md) riporta i risultati e i limiti.

L'opzione `--event` restituisce unicamente la voce `index` del manifesto per un catalogo fisico. Se occorre controllarne l'importazione, usare un registro di prova vuoto nella propria directory temporanea, con `OUT` impostato a tale directory.

```bash
python3 -B -m calibration.rc8 "$SERIE" --event > "$OUT/rc8.json"
python3 -B -m calibration append "$OUT/history.json" "$OUT/rc8.json" --source physical
python3 -B -m calibration status "$OUT/history.json" --source physical
```

L'esito atteso è un evento di catalogo con `fit_allowed=false` e `comparable=false`, senza profili o punteggi ufficiali. Per il ripristino basta ritirare il registro temporaneo a prova conclusa. K5 e K6 restano invariati.
