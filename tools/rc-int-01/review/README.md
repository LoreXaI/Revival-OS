# Revisione intermedia F1 del download

Il secondo e il quarto avvio acquisiscono le repliche in ordine inverso.
Confrontare per passo e identificativo della replica. L’immagine da sola
confonde andata e ritorno. Il primo riepilogo provvisorio per posizione
è stato rettificato nel [dossier di B](https://github.com/LoreXaI/Revival-OS/blob/0c43922b2946c584eed6b09d4a61923f8b646a95/docs/evidence/v1.91-rc1/rc-int-01-f0.md).

Usare solo dopo la verifica di integrità, provenienza, ordine di acquisizione,
guardie e chiusura di ogni lotto. Passare le righe già ridotte e il modulo
`pairs` di B, con `matrix`, `exchange`, `plan`, `offline` e `policy.json`
dallo stesso commit. La funzione riutilizza piano, soglie e contrasti,
senza cambiare i lotti o autorizzare promozioni.

```python
from f1_review import compare
import pairs

andata = compare(righe_chiuse, 3, calibrazione_download_ack, pairs)
```

Per i test sintetici eseguire `python3 -B tools/rc-int-01/review/test_f1_review.py`.
Le prove coprono le permutazioni, il verso di ritorno, le derive, i duplicati
e i mancanti. Il giudizio finale richiede comunque il validatore di B sui
cinque lotti completi nella sequenza fisica prevista.
