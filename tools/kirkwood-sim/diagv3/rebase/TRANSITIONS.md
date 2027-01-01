# DIAG-V3-FINAL · compatibilità e recupero su immagini

**Esito offline del 1 gennaio 2027, Revival OS 1.91.** Le immagini di
RootFS1 di H3, TX riallineata e RX2 ridotta coincidono. Secondo il
riscontro di B il TFTP QNAP iniziale sostituisce RootFS1. Ne consegue
che sulla via vendor **il vincolo di zero scritture su mtd2 rimane
insoddisfatto**, anche passando per H3. Dopo TFTP saltare il ripristino
dei 36 blocchi può lasciare la RootFS1 sbagliata. Nessun via fisico.

[transitions.py](transitions.py) riusa la validazione offline di
[preflight-nor](../../../../kit/preflight-nor.py) per CRC, CPIO, ingombri
e SHA256. La coppia di soccorso H3 è recuperata dal kit 96 indipendente
e la p1 dal deposito BBL-02. Tutte le inverse fornite devono coincidere
byte per byte. I prefissi qui sotto servono per orientarsi. Il replay
verifica le impronte complete e le emette nel campo `profiles`.

| Destinazione | Manifesto | Coppia NOR | p1 | Prefisso FF | Prefisso 00 |
|---|---|---|---|---|---|
| H3 | Kit 96 | ec53dde3 | bfbc1f3f | 14ecc302 | 7ee29a05 |
| TX | 8252a9b2 | 7ff535a6 | bfbc1f3f | 8c374c25 | a917a939 |
| RX | 0b33a75c | 2f45427c | ffc2a5b8 | 9168f52b | 8d918cbc |

Da `tools/kirkwood-sim`, con `$L` riferito a `out/lab-results` privato,
eseguire offline a priorità bassa.

```sh
nice -n 19 python3 -B -m unittest diagv3.rebase.test_transitions
nice -n 19 python3 -B -m diagv3.rebase.transitions "$L"
```

Le cinque regressioni pubbliche usano contenuti sintetici. Il replay
privato legge `diag-v3-final/c/{tx,rx/pack/kit}` e produce su stdout JSON
con SHA256 `c38fc8e56bec079fafcf9be73e07dad6dca5979b5c28beded11a263acc5775b6`.
Per una futura derivata compatibile con lo schema RX, l'opzione
`--combined DIR --manifest SHA256` aggiunge H3 ↔ ONE. Fornire solo il
digest del manifesto già esaminato indipendentemente. È una matrice
ulteriore con una propria impronta.

## Che cosa dimostra il replay

- 32 percorsi su H3 ↔ TX, TX → RX e H3 ↔ RX, con padding FF e 00.
  Oltre al confronto dei soli blocchi diversi fra immagini finali, si
  considera un passaggio intermedio vendor con contenuto fittizio su
  mtd1 e mtd2. Per le tratte RX si alternano p1 prima e dopo NOR.
  Entrambi gli ordini attraversano configurazioni incompatibili.
- 8.880 punti di interruzione, incluse ripetizioni, dopo erase, metà e
  fine blocco NOR da 256 KiB e a metà e fine di ciascuno dei 92 blocchi
  p1 diversi da 4 KiB. A ogni punto il modello esclude l'avvio operativo
  e verifica la ricostruibilità usando le immagini H3. In 37 punti i
  byte coincidono già col bersaglio prima della conferma finale, anche
  per effetto del padding FF. Nessun avanzamento sul solo confronto dei byte.
- 98 controlli negativi per destinazione errata, miscela kernel/p1,
  alterazioni in coda, padding opposto e regioni protette. Per p2, GPT,
  ultimo blocco mtd1 e altre regioni NOR si usano sentinelle simboliche.
  Un cambiamento estraneo impone arresto anche al soccorso modellato.

Il modello opera solo in RAM su immagini già disponibili. Non simula il
bootloader, i comandi e l'ordine del writer, le firme, le interruzioni
elettriche o le copie residue nelle cache. La verifica di recupero presuppone
la disponibilità delle tre immagini integre e l'accesso alle rispettive
regioni. L'esclusione dell'avvio misto è una regola di ammissione simulata.
A e B devono dimostrare separatamente la custodia, la fattibilità del
soccorso, le riletture indipendenti e il blocco effettivo dell'avvio prima
della riconciliazione. Solo B opera sul banco.
