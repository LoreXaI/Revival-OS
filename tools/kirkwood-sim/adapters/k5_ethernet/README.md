# Serie Ethernet · importazione della fase 5

**99 finestre fisiche distinte.** Le 76 osservazioni di fase 4 mantengono dati, identificatori e split. Si aggiungono 23 finestre C2 da cinque acquisizioni successive. Le 84 coppie di campioni TCP riguardano due servizi nelle stesse 42 finestre di coalescenza.

## Provenienza e riconciliazione

Le copie in [tables](tables) sono i tre TSV anonimi a [5ae610359aea6580335a93343b0538ef2c437ac5](https://github.com/LoreXaI/Revival-OS/tree/5ae610359aea6580335a93343b0538ef2c437ac5/docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series), con licenza del progetto. [sources.json](sources.json) conserva i digest di 88 ingressi verificati, gli intervalli relativi per acquisizione e le impronte delle nuove riduzioni. Le misure locali restano aggregate. L'importazione pubblica richiede solo i file inclusi. I grezzi privati servono a ripetere l'estrazione facoltativa.

| Origine | Finestre | Già in fase 4 | Aggiunte |
|---|---:|---:|---:|
| [native-windows](tables/native-windows.tsv), tre immagini C0 | 18 | 18 | 0 |
| [coalescence-windows](tables/coalescence-windows.tsv), sette serie C2 | 42 | 24 | 18 |
| Tentativi esclusi della campagna C2 | 7 | 2 | 5 |
| Altri dati di fase 4, inclusi OFF, osservatore e storage | 32 | 32 | 0 |
| Totale | **99** | **76** | **23** |

Il [piano](plan.json) fissa la corrispondenza tra build o numero di serie e acquisizione. La ricostruzione usa l'ordine documentato della campagna, i log di rilettura, lo stato della guardia e l'indice della finestra. Il TSV conserva 60 s nominali. Gli estremi locali effettivi vengono dal file di fase dell'acquisizione, con origine relativa al primo inizio. Le vecchie acquisizioni mantengono lo stesso digest d'archivio. Una modifica alla durata o una seconda associazione alla stessa finestra blocca l'importazione. Seguono verifiche di coerenza su byte, contatori, pausa SMB e numerosità della dashboard. La corrispondenza temporale dipende da questo inventario, poiché nei TSV pubblicati non sono presenti gli estremi assoluti. I due controlli 250/0 appartengono a sessioni distinte.

Ogni riga di [tcp-windows](tables/tcp-windows.tsv) è un delta tra due campioni di un socket. La chiave comprende serie, finestra e servizio. L'adattatore verifica anche timer, offerta, intervallo in µs, byte inviati, byte ritrasmessi e conteggio di ritrasmissioni. La riduzione dei grezzi richiede una singola coppia continua senza regressione. Gli identificativi originali dei socket restano esclusi. Le tabelle di mediane non alimentano l'importazione.

### Arresti, intervalli e mancanti

- Il primo TX 128 era già documentato nella fase 4, una finestra integra e una fermata per scadenza del controllo di salute.
- RX 64 conserva due finestre integre e una interrotta dopo 26,590 s. Lo stato `unhandled` cambia da 0 a 45 con variazione di `last_unhandled`. Il primo controllo finale conserva una finestra integra e una interrotta dopo 30,791 s, da 45 a 0 con `last_unhandled` invariato. Si registrano gli stati agli estremi della sessione senza calcolare un delta cumulativo. Le sessioni interrotte restano interamente escluse dal confronto, compresa la parte con prefisso integro.
- Il totale include 95 esiti `success` e quattro `guard_stop`, contando anche l'arresto r4 dell'osservatore di fase 4. Le finestre troncate per arresto mantengono byte non verificati a parte. Il taglio SMB programmato con prefisso integro conserva il flag `smb_bench_cutoff`.
- Nelle 18 nuove finestre complete i client coprono 60,000066–60,000117 s, i contatori server 62,455–63,725 s e le coppie TCP circa 49,58–50,70 s. I rapporti storici CPU/MiB del TSV restano disponibili solo nel dato sorgente. Il campo normalizzato rimane mancante per mancata coincidenza degli intervalli. Sei nuove finestre hanno un contatore TX byte regressivo, cinque nelle tre serie complete. Il numero di wrap è ignoto.
- Le misure SATA riguardano l'array e i due membri sotto 7042 nella configurazione C2. I due indici degli elementi sono logici. Il cablaggio fisico e le porte eSATA restano da accertare. Le sintesi C0 non identificano l'istante del riarmo, la durata del poll, le cause EXT o l'effetto elettrico. Nessuna etichetta locale viene creata.

## Validazione esterna

Il [piano congelato](plan.json) precede il calcolo degli errori. Lo split `validation` della famiglia `physical-tcp` mantiene unite tutte le serie TCP, incluse le nuove. All'interno di questo split le serie 5, 6 e 7 costituiscono la nuova riserva. Non potranno servire come test indipendente del futuro modello. Train e test della fase 4 restano invariati. Sono ammesse alla verifica solo le posizioni a cache fredda delle serie complete. La prima posizione RX 500 è esclusa, rimangono 17 finestre.

Si applica la [formula aggregata congelata](../physical/calibrate.py) con coefficienti stimati dalle sole finestre fredde di train MAC. Per IRQ/s, poll/s e frazione softirq il tasso di frame osservato nella finestra esterna entra come covariata. Le altre stime conservano la mediana train per build e offerta. Si tratta di un controllo condizionale di trasferibilità. Mancano ancora i tempi per validare direttamente il motore temporale.

| NFS | RX/TX µs | n | MAE IRQ/s | MAPE IRQ/s | MAPE poll/s | Inversioni IRQ |
|---|---|---:|---:|---:|---:|---:|
| 8 MiB/s | 125/0 | 3 | 104,54 | 14,12% | 11,47% | 1/3 |
| 8 MiB/s | 500/0 | 2 | 110,54 | 21,15% | 17,97% | 0/2 |
| 8 MiB/s | 250/0 finale | 3 | 57,47 | 7,89% | 5,76% | 2/3 |
| libero | 125/0 | 3 | 539,36 | 30,18% | 21,07% | 1/3 |
| libero | 500/0 | 3 | 18,10 | 1,48% | 5,86% | 2/3 |
| libero | 250/0 finale | 3 | 366,35 | 22,61% | 13,53% | 2/3 |

Il [dettaglio delle nove metriche](validation.tsv) riporta estremi, mediane, errori assoluti medi e percentuali assoluti medi con denominatore positivo. Una inversione confronta i segni delle differenze misurate e previste rispetto al controllo iniziale 250/0 nella stessa posizione fredda. Le parità sono a parte. Il 1,48% a 500/0 coesiste con due inversioni su tre. Lo stesso controllo 250/0 deriva fra inizio e fine. I risultati non giustificano una nuova impostazione della coalescenza.

## Riproduzione

Dalla directory `tools/kirkwood-sim` con Python 3 e libreria standard

```bash
python3 -B -m unittest -v tests.test_k5_ethernet
python3 -B -m adapters.k5_ethernet.validate | diff -u adapters/k5_ethernet/validation.tsv -
```

Per creare l'unione v1.1 chiamare `adapters.k5_ethernet.add_physical(campaign)` una sola volta su una campagna priva di dati fisici. Le righe di origine v1 usano ancora la riduzione `physical-1`. Le 23 [aggiunte](additions.jsonl) sono marcate `physical-1.1` e richiamano il nuovo inventario. Si riutilizzano le regole dello [schema v1](../../dataset/README.md) per tutte le finestre. Per ricontrollare anche gli archivi occorrono la directory privata della campagna della serie C e un repository Git locale con l'oggetto 5ae6103.

```bash
python3 -B -m adapters.k5_ethernet.extract "$ARCHIVE" "$REPO"
```
