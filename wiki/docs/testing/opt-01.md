# Quale variante Samba entra nella 1.91?

**OPT-01 · TS-419P+ · 29 dicembre 2026.** La candidata [85c4a56](https://github.com/LoreXaI/Revival-OS/commit/85c4a56ea1b64bdcffd78e5ef6b3923533624447) adotta **CTR in C** per preparare i contatori delle risposte cifrate di Samba S1. Nei due ordini, rispetto alla [1.91 LDMIA-U](raid1-191.md), la banda utile è cresciuta del 7,31% e del 12,98%. Il costo CPU di Samba per MiB è sceso del 5,68% e del 9,89%. Il confronto riguarda un lettore in serie e dati in RAM. La [stabile 1.90](v1.90.md) rimane invariata.

[Changelog](../changelog.md) · [Servizio S1](samba-s1.md) · [rTorrent](rtorrent.md) · [Root e ripristino](#come-si-riconosce-la-composizione)

## Che cosa misura il confronto fisico?

Un client sulla rete GE0 ha letto sei volte lo stesso file sintetico da 49 MiB, una sessione per posizione e un listener isolato per sessione. Stesso avvio H3 con p1 `2e6dee83`, SMB 3.11 cifrato, Direct120, nessuna traccia server o attività richiesta al RAID. Il limite READ era 8 MiB. I dati mostrano sei letture da 8 MiB e una da 1 MiB, con una sola richiesta in volo (QD1). La seconda terna inverte l’ordine della prima.

| Ordine | MiB/s utili | Tick worker | CPU worker ms/MiB | CPU globale ms/MiB¹ | Prima consegna ms | p95 e max ms | Ritrasmissioni NAS / PC |
|---|---:|---:|---:|---:|---:|---:|---:|
| REF | 11,590 | 176 | 35,92 | 104,49 | 611,08 | 976,10 | 89 / 0 |
| CTR | 12,437 | 166 | 33,88 | 100,82 | 605,41 | 768,07 | 452 / 0 |
| U8 | 12,354 | 168 | 34,29 | 90,00 | 633,18 | 825,98 | 499 / 0 |
| U8 | 13,035 | 169 | 34,49 | 96,94 | 673,12 | 673,12 | 0 / 1 |
| CTR | 13,273 | 164 | 33,47 | 87,35 | 589,04 | 653,27 | 0 / 0 |
| REF | 11,747 | 182 | 37,14 | 101,43 | 636,11 | 895,52 | 0 / 0 |

¹ L’intervallo globale comprende osservatori e lavoro esterno al GET. I limiti dei contatori del worker sono riportati separatamente. La banda usa il tempo dall’inizio alla fine del GET, inclusi i 10–16 µs successivi all’ultima consegna. Per le pause si considerano sette intervalli, compreso quello iniziale. Il p95 al rango superiore coincide con il massimo. Il primo ordine ha molte ritrasmissioni. La seconda terna conferma la direzione del confronto senza ritrasmissioni del NAS.

**Integrità e chiusura.** Sei digest corretti su sei file, profondità e lunghezze verificate, identità del listener e del processo associate ai file caricati ai due estremi. I sei rientri hanno superato le verifiche di arresto, rimozione dell’autenticazione di prova e rilascio dello spazio temporaneo. Prima del test il client di laboratorio verificava sempre l’impronta REF. Dopo la correzione in entrambi i punti di controllo, il client ha ammesso i tre abbinamenti corretti e respinto sei librerie scambiate.

**Fasi della consegna.** Sui sei blocchi pieni, la mediana dal submit al primo header scende da 537 a 517 ms e da 538 a 500 ms. Dal primo header alla fine del transito passa da 78,5 a 81,2 ms e da 76,6 a 75,4 ms. Nel [dataset SMB](evidence/opt-01/v1/smb.json) ogni intervallo in ns separa preparazione locale, attesa dell’header, transito, ritorno al client e consegna applicativa. L’attesa include più attività. La durata della sola trasformazione sul server rimane ignota. I driver Marvell CBC ed ECB erano stati attestati nello stesso avvio. Il delta di 932–934 interrupt CESA per finestra è un riscontro aggregato.

Nel [ricalcolo per fase](evidence/opt-01/v1/phases.json) di CTR senza ritrasmissioni si osservano 63,754 ms/MiB prima dell’header, 9,477 ms/MiB nel transito e 1,644 ms/MiB fra fine transito e ritorno al client. Ai dodici bordi TCP del NAS risultano zero byte ancora da inviare e zero segmenti in attesa di conferma. Restano ignote le code interne alla finestra. Con QD1 il client richiede la risposta successiva dopo aver consegnato la precedente. La valutazione della sovrapposizione con più richieste pendenti resta differita.

## Perché CTR supera U8 nel servizio?

Il [test locale](evidence/opt-01/v1/local.json) ha isolato preparazione e percorso TX. In RAM il costo mediano della preparazione è sceso da 6,954 a 1,644 ms/MiB con CTR e a circa 0,724 con U4 e U8. Nel percorso TX completo con Marvell, CTR ha risparmiato il 12,17 e 12,29% di CPU del processo rispetto a REF. U4 ha peggiorato tempo trascorso, tick globali e pause. U8 ha limato ancora il 2,10 e 2,41% rispetto a CTR. Il lotto TX comprendeva 392 risposte da 1 MiB e 7 056 interrupt CESA. La geometria differisce dal GET.

Prima delle prove SMB il piano ha fissato il confronto entro ogni terna. In entrambi gli ordini il risparmio doveva superare quattro tick e la dispersione fra i riferimenti, oppure la banda doveva guadagnare più del 2% e della deriva relativa senza un peggioramento sistematico del costo worker. Una perdita di banda oltre il 2% in un ordine o un aumento del massimo oltre il 10% in entrambi sospendeva la scelta. CPU globale oltre +5% in entrambi da riesaminare.

CTR risparmia 10 e 18 tick contro una dispersione di 6. Il massimo si riduce del 21,31 e 27,05%. U8 spende 2 e 5 tick in più di CTR e cede lo 0,67 e l’1,79% di banda. Il vantaggio locale di U8 non si ripete nel servizio. Con due terne restano incerte la causa dei singoli ritardi e la ripetibilità su altre reti.

## Quali file cambiano?

- **Samba S1.** La preparazione copia il prefisso una volta per lotto e lo riusa nel ciclo. Il buffer è a 32 byte dall’inizio dello spazio allocato. Nel binario ARM la chiamata alla copia del nonce precede il ciclo. Algoritmo, ordine dei blocchi, provider, limite READ e ripiego restano invariati. [Impronte del servizio e delle copie isolate](evidence/opt-01/v1/libraries.json) e [controlli funzionali](evidence/opt-01/v1/vectors.csv).
- **MC-14.** In [569d75c](https://github.com/LoreXaI/Revival-OS/commit/569d75cedb4d70f4ed6649484e44f2a9c5bfd9ed) libtorrent 0.13.8 legge la pagina corrente invece di tornare sempre all’indirizzo iniziale. Su 1 MiB allineato visita 256 pagine anziché 2, su quello disallineato 257. Il precaricamento resta spento. Nessun vantaggio di prestazioni attribuito al profilo ordinario. La [verifica separata](evidence/opt-01/v1/mc14.json) copre 13 disposizioni, trasferimenti, ripresa, errore di hash e servizio. Quattro avvii di preparazione esclusi per problemi della fixture. La ricostruzione mirata ha ricollegato il solo oggetto modificato dopo avere riprodotto byte per byte la libreria di partenza. L’albero pulito storico per una build integrale era indisponibile.

## Come si riconosce la composizione?

L’[immagine sperimentale](evidence/opt-01/v1/root.json) deriva dalla p1 LDMIA-U da 128 MiB. La distinta si riferisce alla costruzione offline. Cambiano `tx.so`, il suo catalogo e `libtorrent.so.21.0.0`. La p1 risultante inizia con `f831bdda`. Da conservare per il ritorno la precedente `2e6dee83`. Demone Samba, moduli RAID1, kernel e configurazioni restano invariati.

Due [avvii ARM926](evidence/opt-01/v1/guest.json) su copie della stessa p1 hanno verificato separatamente rTorrent con MC-14 e Samba su RAID1 sintetico. GET da 49 MiB e PUT da 1 MiB più 15 byte integri con il launcher ordinario in software e con la copia CTR adattata ad AF_ALG generico. Profondità osservata 2. Nel secondo percorso la risposta 2 precede la 1, con riordino completato correttamente. Le due radici sono risultate integre. QEMU non riproduce il controller Marvell.

Il [writer ARM926](evidence/opt-01/v1/update.json) ha verificato entrambe le direzioni, ciascuna con ritorno all’origine. Quattro scritture rilette, due firme errate e quattro tentativi con p2 montata respinti. Contenuto di p2 e tabelle GPT conservati. Le firme di prova valgono solo per il guest.

**Limite fisico della prova su disco.** NFS esporta la radice del volume e il titolare del percorso superiore può rinominare un figlio, anche se questo appartiene a root. Nessuna directory di prova già protetta risultava disponibile. L’area privata disattivata resta esclusa. Nessuna lettura SMB da disco o scrittura SMB sul RAID reale in questo lotto.

## Che cosa ha verificato il riavvio del NAS?

Il [riscontro dopo l’installazione](evidence/opt-01/v1/install.json) attesta il nuovo avvio con p1 `f831bdda`, le tre impronte attese e lo stato `installed`. La versione visibile resta `1.91-rc1`. I moduli MD e RAID1 coincidono con LDMIA-U. Kernel, FDT e GPT invariati, p2 montata. Entrambi i membri RAID1 sono sincronizzati, array inattivo, nessun degrado, mismatch o errore ext4. Protezione e sensore termico regolari. Samba S1, web, Media e rTorrent attivi, aMule fermo.

Il pacchetto inverso firmato per `2e6dee83` è disponibile per il ripristino mediante il normale aggiornamento USB. Il banco resta sulla nuova candidata. I sei GET sono stati eseguiti prima dell’installazione, con copie isolate dei binari. Il controllo finale sul dispositivo verifica file e servizi avviati. Resta distinta la prestazione del servizio ordinario sotto carico.

## Come verificare le misure?

Scaricare la cartella completa con [manifesto](evidence/opt-01/v1/manifest.json), [SHA-256](evidence/opt-01/v1/SHA256SUMS.txt), [inventario rispetto alla 1.90](evidence/opt-01/v1/changes.tsv) e [programma di verifica](evidence/opt-01/v1/replay.py.txt). Eseguire `python3 -B replay.py.txt` nella cartella. Il programma controlla le impronte e ricalcola i confronti dai campioni. Il controllo di identità, socket, contenuto ricevuto e liberazione degli oggetti si basa sui grezzi privati. Il confronto riguarda i file del ramo fino al commit del codice, esclusi gli aggiornamenti documentali successivi.
