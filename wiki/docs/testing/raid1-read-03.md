# RAID1-READ-03 · Conviene anticipare solo le letture lunghe?

**Decisione successiva del 2 gennaio 2027.** Lore ha ammesso [GROW512 alla qualifica per efficienza](grow512-191.md). Il verdetto di banda e i criteri di questa campagna restano quelli originali.

**TS-419P+ · 1.91 RC2 · 2 gennaio 2027.** Resta H3 con MD128 e NFS N256. Nelle quattordici letture locali sul Feroceon, GROW512 e COMPACT hanno ridotto il numero di richieste al disco ma il margine di banda di MD512 è rimasto sotto la dispersione dei riferimenti in entrambi gli ordini. La [prova precedente](raid1-read-phy.md) riguardava un altro avvio e resta separata.

## Cosa ha misurato il Feroceon?

File sintetico verificato da 5 GiB, nuova apertura a cache fredda per ogni lettura di 264 MiB dall’offset 1 GiB, richieste da 128 KiB. Ogni serie inizia e termina con REF a MD128. I controlli MD512 separati hanno racchiuso le due serie, con ritorno verificato a MD128. Tutti i valori della tabella sono in MiB/s. Le colonne identificano la variante anche quando cambia la sequenza.

| Ordine | REF iniziale | GROW512 | COMPACT | REF finale | MD512 | Media REF | Dispersione | Margine MD512 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0–3–8–0 | 85,74 | 98,28 | 98,78 | 98,90 | 98,23 | 92,32 | 13,15 | 5,91 |
| 0–8–3–0 | 85,28 | 96,60 | 98,08 | 98,00 | 98,58 | 91,64 | 12,72 | 6,94 |

La prima lettura di ogni lotto ha impiegato fra 419 e 439 ms per consegnare il primo MiB, le successive fra 24 e 47 ms. Il primo MiB è incluso nella decisione. Considerando a parte i successivi 263 MiB, il primo ordine va da 99,29 a 99,62 MiB/s e il secondo da 97,81 a 99,32 MiB/s. La causa del ritardo iniziale rimane aperta.

| Configurazione | Richieste a rd0 | IRQ SATA 7042 | KiB oltre la dose | CPU lettore ms/MiB |
|---|---:|---:|---:|---:|
| MD128 | 2.113 | 2.113 | 128 | 4,95–5,19 |
| MD512 | 531 | 531 | 896 | 4,15–4,22 |
| GROW512 | 627 | 627 | 384 | 4,05–4,10 |
| COMPACT | 629 | 629 | 384 | 4,06–4,14 |

Il lavoro osservato è tutto su rd0. Il risparmio di CPU del lettore riguarda il processo locale. La CPU globale include gli altri processi e il drenaggio. In entrambi gli ordini GROW512 ha iniziato a 16,25 MiB e COMPACT a 16,50 MiB. Entrambe hanno registrato 496 concessioni per lettura con ultimo marcatore a 263,75 MiB. Le concessioni precedono l’allocazione. Per misurare il lavoro effettivo si usano i settori dei membri dopo il drenaggio.

## Perché fermarsi qui?

Il margine di MD512 rispetto alla media REF deve superare la differenza assoluta fra i due REF in ciascun ordine. In quel caso si richiede alla variante almeno il 75% del margine e un guadagno superiore alla dispersione. Il primo criterio è fallito due volte. Calcolare una percentuale di recupero sarebbe fuorviante.

Nessuna finalista passa ai tagli a 16 MiB e +192 KiB, a NFS esterno o al secondo lettore. Rimangono quindi ignoti anticipo effettivo alla chiusura breve, p99 NFS, coda dopo 117 MiB sul client esterno e concorrenza. I campioni fisici non contengono i contatori VM di pressione e refault. Il [supplemento 03C](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/wiki/docs/testing/raid1-read-03.md) resta in laboratorio.

Riaprire la selezione se riferimenti confrontabili separano il costo iniziale dal servizio sostenuto e mostrano un margine ripetibile, oppure se un carico reale rende decisivo il costo CPU. Prima di promuovere servono ancora le prove brevi, NFS, concorrenza e la qualifica della modifica autonoma in una composizione ordinaria. Un peggioramento del p99 NFS oltre la dispersione in entrambi gli ordini esclude la promozione generale.

## Qual è la base fisica?

Il 1° gennaio 2027 l’aggiornamento firmato ha installato la p1 RC2 `67d1d758`. Il riavvio ha conservato kernel H3, DTB SATA-01B, GPT, identità di p2 e [turno SMART completo](smart-final-01.md). La [verifica passiva](evidence/raid1-read-03/entry-v1/h3.json) sul medesimo avvio conferma RAID1 pulito e inattivo, BBL senza allarmi e servizi disponibili. La [CPU a riposo](opt-03.md) è un dato di contesto, senza sottrazione dalle misure.

Il [kit 03B-C](evidence/raid1-read-03/entry-v1/kit.json) conserva nel manifesto la p1 `464d73db` precedente. Il [confronto RC2](evidence/raid1-read-03/entry-v1/usb.json) mostra un solo byte diverso nell’etichetta. Coincidono i 50 moduli delle due build, il catalogo dei 49 moduli USB e le dipendenze. Su ARM il credito occupa 4 byte liberi all’offset 20. La posizione precedente rimane all’offset 24 su 32 byte. La p1 attesa in entrambi i versi è RC2 e non richiede scritture USB.

Per riprodurre la verifica seguire la [consegna 03B-C](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/tools/raid1-read-03b/HANDOFF-B.md) con i due alberi oggetto del laboratorio. I valori di riempimento 00 riguardano il percorso QTS. Il passaggio vendor richiede anche il ripristino di RootFS1. Le prove offline non attestano una transizione fisica. [Manifesto](evidence/raid1-read-03/entry-v1/manifest.json) · [Impronte](evidence/raid1-read-03/entry-v1/SHA256SUMS.txt). Verificare con `sha256sum -c SHA256SUMS.txt` nella cartella.

## Come verificare la decisione?

Scaricare nella stessa cartella le [14 letture e le impronte delle fonti](evidence/raid1-read-03/physical-v1/local.json), la [decisione per ordine](evidence/raid1-read-03/physical-v1/decision.json), la [verifica Python](evidence/raid1-read-03/physical-v1/replay.py), il [manifesto fisico](evidence/raid1-read-03/physical-v1/manifest.json) e le [impronte](evidence/raid1-read-03/physical-v1/SHA256SUMS.txt). Eseguire senza rete con Python 3.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B replay.py
```

La banda copre la consegna dal primo avvio della lettura all’ultimo byte. Il primo MiB è separato dai percentili sui 263 intervalli successivi, con arrotondamento del rango per eccesso. Il p99 è al rango 261. CPU globale, interrupt e contatori dei membri coprono anche il drenaggio. Per ricostruire gli intervalli e la prova di integrità servono le fonti private.

Il modo zero conserva i contatori precedenti. In COMPACT gli zeri per conflitti e altre aperture non attestano l’assenza di concorrenza. La distanza massima fra marcatori non include la coda finale. Quest’ultima si ottiene sottraendo ai 264 MiB utili la posizione dell’ultimo marcatore relativa all’offset iniziale e riportando a parte un eventuale superamento.

Tre preparazioni non hanno prodotto letture comparative. Due mancavano del tempo residuo di validità dei campioni termici e una è scaduta prima dell’armamento. Il materiale temporaneo è stato ritirato. Il rinnovo con una lettura diretta di 4 KiB su disco già attivo è separato dalle misure. Ogni dose ha mantenuto la riserva di chiusura e il controllo del ritorno a zero.

## Com’è rientrato il NAS?

Il [riscontro del rientro](evidence/raid1-read-03/physical-v1/return.json) confronta la RC2 iniziale, il boot diagnostico e la RC2 finale. Il 2 gennaio il NAS è tornato a H3 con MD128, RAID1 pulito e inattivo, BBL senza segnalazioni e servizi avviati. La p1 è rimasta `67d1d758`. GPT, identità di p2 e quattro record persistenti SMART coincidono. Il turno esteso è superato su entrambi i membri. Lo stato iniziale di attesa dell’orologio è rientrato alla pubblicazione naturale.

Su entrambe le tratte, con dischi e USB estratti a freddo, due letture della NOR di soccorso hanno definito il modello della stessa sessione. Il ripristino ha riguardato sette blocchi del kernel e 36 di RootFS1 da 256 KiB. Due riletture integrali per tratta coincidono con il modello, comprese le regioni protette. I metadati ext2 della configurazione QNAP possono variare all’avvio del recupero vendor. Il confronto preserva la copia corrente. Il TFTP temporaneo è stato ritirato e l’avvio di soccorso verificato in entrambe le direzioni.

Il file da 5 GiB è stato ritirato con riscontro indipendente prima del ritorno. Il secondo file non è stato creato. Nessuna modifica amministrativa dei metadati RAID. Al rientro H3 sono stati verificati HTTPS 200 sulla pagina di accesso e TCP 445 con minimo SMB3 e cifratura della condivisione principale su richiesta. Nessuna sessione autenticata. Lo standby è stato rinviato. [Riscontro di rientro](evidence/grow512-191/installed-v1/operation.json). La sola disponibilità dei servizi non attesta un trasferimento SMB cifrato.
