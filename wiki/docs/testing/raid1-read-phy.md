# Come si distribuiscono le letture del RAID1?

**RAID1-READ-01/02 · Candidata 1.91 · DIAG v2.** Il riferimento fisico
è l’anticipo di 128 KiB su md0. A 512 e 1.024 KiB misuriamo separatamente
il lavoro dei due membri. Se entrambi leggono, i contatori disponibili
lasciano indeterminata la durata della sovrapposizione.

[Indice dei collaudi](index.md) · [Controllo precedente](opt-02-phy.md#quante-operazioni-arrivano-al-7042) ·
[DIAG v2](hr-softirq-01.md) · [Ottimizzazioni residenti](opt-03.md)

## Cosa distingue il confronto?

Sul TS-419P+ il controllo precedente a 128 e 256 KiB aveva dimezzato
le letture completate e gli interrupt del 7042. In tutti i passaggi
aveva letto soltanto rd0. Una richiesta più grande può quindi costare
meno lavoro al sistema anche quando il secondo disco resta inattivo.

Le previsioni [READ-01](https://github.com/LoreXaI/Revival-OS/blob/9c279ea23a8aca876a2f6b2d6824b059c1317ab6/wiki/docs/testing/raid1-read-01.md)
e [READ-02](https://github.com/LoreXaI/Revival-OS/blob/9c279ea23a8aca876a2f6b2d6824b059c1317ab6/wiki/docs/testing/raid1-read-02.md)
derivano dal guest ARM926. Sul Kirkwood, con RX128, softirq originali
e NFSv3 TCP N256, si varia soltanto l’anticipo del volume. I controlli
a 128 KiB precedono i due ordini 128 → 512 → 1.024 e 1.024 → 512 → 128.
La geometria locale prevede letture da 128 KiB sullo stesso tratto di
264 MiB a partire da 1 GiB di un file sintetico da 5 GiB. La verifica
delle pagine residenti riguarda la cache del sistema operativo.
La cache interna dei dischi resta ignota.

## Quali tempi vede il kernel?

Per ogni dose si conservano le statistiche dei membri prima della
lettura, alla fine e dopo il drenaggio. MD e dischi interi servono
a controllare i totali. Le quote si calcolano sui soli settori di
rd0 e rd1. Se uno dei due non completa alcuna lettura nell’intera
finestra isolata e drenata, manca il contributo di quel membro.
Quando entrambi contribuiscono, gli stessi totali sono compatibili
con richieste alternate e con richieste contemporanee.

Il campo 9 di `stat` indica le operazioni in corso all’istante del
campione. Il campo 10 contabilizza l’attività con un tick di 10 ms.
I campi 4 e 11 accumulano tempi di richieste che possono sovrapporsi
anche sullo stesso dispositivo. L’IRQ del 7042 è comune al controller.
Dividere la somma di questi tempi per la durata della lettura darebbe
un’indicazione fuorviante del parallelismo.

Le [sonde della DIAG v2](https://github.com/LoreXaI/Revival-OS/blob/2d720e8f43df65148a85bc1719ab9c9977767f2a/kernel/hr-softirq-01/events.patch)
coprono rete, scheduler, tick e softirq. Il kernel installato non
espone gli eventi di invio e completamento delle richieste a blocchi.
Solo se la distinzione cambia la decisione serve una finestra separata,
con identificativo della richiesta, dispositivo, intervallo di settori,
invio, eventuale riaccodamento e completamento sullo stesso orologio.
Si intersecherebbero le unioni degli intervalli per disco, controllando
copertura, perdite e costo della sonda. Anche questo misurerebbe richieste
in volo, senza rivelare i movimenti delle testine.

Sono disponibili il [metodo e le versioni](evidence/raid1-read-phy/members-v1/METHOD.txt),
il [riduttore](evidence/raid1-read-phy/members-v1/members.py),
i [test sintetici](evidence/raid1-read-phy/members-v1/test_members.py)
e le [impronte](evidence/raid1-read-phy/members-v1/SHA256SUMS.txt).
