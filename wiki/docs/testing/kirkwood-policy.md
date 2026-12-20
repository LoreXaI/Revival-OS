# Politiche Ethernet per Kirkwood

**Le tre campagne sperimentali conservano C2 con crediti 64/64/64 e turno interno di 16.** Il [simulatore Kirkwood](kirkwood-sim.md) stima il lavoro sulla CPU. Le percentuali indicano il risparmio medio simulato rispetto a C2. Per stabilire il costo sul NAS servono misure fisiche.

| Ricerca | Esito e limite | Quando riaprire |
| --- | --- | --- |
| ML-01 · Scelta fra r4, C1 e C2 | L’albero si astiene in 144 casi su 144. Anche conoscendo gli esiti in anticipo, la scelta ideale guadagna solo lo 0,00132519% in validazione e lo 0% nel test. | Prima di addestrare un altro modello verificare che nuovi carichi offrano un margine utile rispetto al miglior profilo fisso. |
| ML-02 · Crediti TX, RX e refill | Tra 384 terne, l’albero risparmia lo 0,524% su cinque carichi di test. In validazione supera però la durata massima della callback con NFS senza limite di banda. | Richiedere un vantaggio sul miglior profilo fisso rispettando i limiti di latenza e includendo il costo della scelta. |
| ML-03 · Turno di 32 | La campagna comprende 10.000 replay. Il turno doppio risparmia lo 0,288% sui 100 casi di test per ipotesi. Il tempo massimo sotto lock cresce in 376 episodi su 500 in entrambe le ipotesi di visibilità delle code. | Misurare il costo delle chiamate e il ritardo delle code prima di estendere la campagna. |

## Prove consultabili offline

[Risultati](evidence/kirkwood-policy/ml01-03/results.json) · [Fonti e calcolo](evidence/kirkwood-policy/ml01-03/manifest.json) · [Impronte SHA-256](evidence/kirkwood-policy/ml01-03/SHA256SUMS.txt)

Per controllare gli allegati dalla radice del ramo, esegui il comando seguente. Per ricalcolare i risultati dai dati originali usa la revisione e le colonne indicate nel manifesto.

```sh
(cd wiki/docs/testing/evidence/kirkwood-policy/ml01-03 && sha256sum -c SHA256SUMS.txt)
```
