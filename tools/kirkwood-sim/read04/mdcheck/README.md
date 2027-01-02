# Quale rivalutazione conserva il trattamento degli errori?

In Linux 6.12.119 il selettore può terminare la ricerca su rd0 prima di
osservare la seconda copia. Proseguire la visita può attivare
`R1BIO_FailFast` anche se alla fine sceglie ancora rd0. Il caso
`fast0-1-3-1` mostra la conseguenza sulla [sonda storica](../../diagv3/hdd/next/hdd-next.patch).
Con rd0 sequenziale e FailFast, entrambi occupati, il fallimento di una
lettura speculativa da 128 KiB entra nel percorso di retry. Nel codice
originale quella lettura si conclude senza retry. Il controllo dei due
flag precede quello su `REQ_RAHEAD` in `raid1_end_read_request`.

## Varianti sperimentali in ordine di applicazione

1. `next` usa il differenziale storico sul sorgente H3.
2. [keep](keep.patch) riusa il valore di pending già disponibile. Quando
   il membro sequenziale è libero lo conserva. Durante la visita aggiuntiva
   mantiene il bit FailFast della decisione nativa sullo stesso stato
   iniziale. Ripiega sul selettore originale per retry, membro FailFast,
   membro assente o fuori sincronia e BBL popolata anche fuori intervallo.
   Resta il perimetro di due HDD su md0. Il controllo del secondo puntatore
   ha costo costante. Nessuna nuova scansione né storia per lettore.
3. [relative](relative.patch) verifica anche il settore atteso e limita la
   rivalutazione alla prima BIO che inizia entro la propria lunghezza dal
   confine di gruppo relativo a `seq_start`. Il gruppo è una potenza di due.
   Con taglie variabili questa regola può perdere o duplicare occasioni.
4. [relative512](relative512.patch), chiamata `wide` nella matrice, ammette
   solo BIO di 1.024 settori. Mantiene quindi il comportamento nativo sui
   128 KiB iniziali. Anche altre sorgenti possono produrre BIO da 512 KiB.

[RR-LBA](../../raid1read/md/RR-LBA.patch) è un confronto separato a partire
dal sorgente nativo. Il numero di visite aggiuntive nella matrice aiuta
a stimare il lavoro di selezione. Il valore del bit dopo la protezione è
verificato qui sul C.

## Riproduzione

Da `tools/kirkwood-sim`, con MD che indica `src/drivers/md` del target
GROW512, GNU patch, compilatore host e TMPDIR eseguibile, eseguire

```sh
nice -n 19 python3 -B -m read04.mdcheck.replay "$MD" > "$OUT/mdcheck.json"
```

[replay.py](replay.py) vincola i sorgenti per impronta e applica le patch
in uno spazio temporaneo. Riusa la [fixture delle geometrie](../../diagv3/hdd/layouts/README.md)
ed estende il confronto a `read_balance`, copie parziali, ripiego sui
membri lenti, impostazione di MD_FAILFAST e decisione sul completamento
fallito. Nessun caricamento di moduli. Il modello simula i bit, le
operazioni atomiche, la lista dei due membri e un intervallo BBL.
Il limite restituito è in settori da 512 byte. Per le righe senza
copia utilizzabile, il disco è −1 e gli altri campi sono sentinelle a zero.

Per ciascuno dei 22 scenari, le maschere di sequenzialità e occupazione
variano indipendentemente da 0 a 3. Seguono le quattro combinazioni di
REQ_RAHEAD e REQ_NOWAIT e le lunghezze 128 e 512 KiB. Gli esempi riportano
scenario, maschera sequenziale, maschera di occupazione e flag della BIO
in questo ordine. Il controllo dei confini varia il gruppo da 512 a
4.096 KiB e la distanza a passi di 64 KiB.

Si confrontano singole decisioni su ingressi identici. Le storie future
possono divergere con la destinazione. Restano da verificare in guest le
corse, i guasti effettivi, la persistenza BBL, il retry completo, le
sostituzioni e la ricostruzione. Nessuna ammissione al banco.
