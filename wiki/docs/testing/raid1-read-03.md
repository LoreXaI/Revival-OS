# RAID1-READ-03 · Conviene anticipare solo le letture lunghe?

**TS-419P+ · 1.91 RC2.** Il riferimento ordinario è H3 con MD128 e NFS N256. La [prova precedente](raid1-read-phy.md) aveva rilevato un vantaggio locale di MD512 e un peggioramento su NFS. GROW512 e COMPACT provano a conservare la risposta alle letture brevi. Il risultato del guest non decide la promozione.

## Qual è la base fisica?

Il 1° gennaio 2027 l’aggiornamento firmato ha installato la p1 RC2 `67d1d758`. Il riavvio ha conservato kernel H3, DTB SATA-01B, GPT, identità di p2 e [turno SMART completo](smart-final-01.md). La [verifica passiva](evidence/raid1-read-03/entry-v1/h3.json) sul medesimo avvio conferma RAID1 pulito e inattivo, BBL senza allarmi e servizi disponibili. La [CPU a riposo](opt-03.md) è un dato di contesto, senza sottrazione dalle misure.

Il [kit 03B-C](evidence/raid1-read-03/entry-v1/kit.json) conserva nel manifesto la p1 `464d73db` precedente. Il [confronto RC2](evidence/raid1-read-03/entry-v1/usb.json) mostra un solo byte diverso nell’etichetta. Coincidono i 50 moduli delle due build, il catalogo dei 49 moduli USB e le dipendenze. Su ARM il credito occupa 4 byte liberi all’offset 20. La posizione precedente rimane all’offset 24 su 32 byte. La p1 attesa in entrambi i versi è RC2 e non richiede scritture USB.

Per riprodurre la verifica seguire la [consegna 03B-C](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/tools/raid1-read-03b/HANDOFF-B.md) con i due alberi oggetto del laboratorio. I valori di riempimento 00 riguardano il percorso QTS. Il passaggio vendor richiede anche il ripristino di RootFS1. Le prove offline non attestano una transizione fisica. [Manifesto](evidence/raid1-read-03/entry-v1/manifest.json) · [Impronte](evidence/raid1-read-03/entry-v1/SHA256SUMS.txt). Verificare con `sha256sum -c SHA256SUMS.txt` nella cartella.

## Quale risultato cambia la scelta?

Nei due ordini REF–GROW512–COMPACT–REF e REF–COMPACT–GROW512–REF si usa la media dei riferimenti comparabili e la loro differenza assoluta come dispersione. Per ciascun ordine il margine di MD512 deve superare la dispersione. Una finalista deve recuperare almeno il 75% del margine e superare il rumore. Controllare anche anticipo a 16 MiB e a 16 MiB + 192 KiB, settori inutili, primo MiB, pressione di memoria e concorrenza. Un peggioramento del p99 NFS oltre la dispersione in entrambi gli ordini esclude la promozione generale.

La modalità zero conserva i contatori precedenti. Per misurare la coda senza crescita sottrarre alla posizione dell’ultima concessione l’offset iniziale di 1 GiB e confrontare il risultato con i 264 MiB utili. Una lettura lunga senza concessioni lascia aperto il confronto. In COMPACT i contatori di conflitti e altre aperture restano a zero anche in presenza di concorrenza. Il [supplemento 03C](https://github.com/LoreXaI/Revival-OS/blob/6b7ffb755453a87fcba8f433d2cdf6e2d044fb03/wiki/docs/testing/raid1-read-03.md) resta in laboratorio. La rimozione del recupero diretto di memoria ha aumentato le letture ai membri in quattro confronti su quattro.
